from pip._internal.cli.cmdoptions import python

import os
import time
import json
import csv
from typing import Dict, Any, List, Tuple
import requests

AMAP_KEY = os.getenv("AMAP_KEY", "").strip()
if not AMAP_KEY:
    raise SystemExit("Missing AMAP_KEY. Please set environment variable AMAP_KEY to your AMap Web Service key.")

# 你可以根据需要增减关键词（覆盖率会受关键词影响）
KEYWORDS = [
    "露营地",
    "营地",
    "帐篷营地",
    "星空营地",
    "房车营地",
    "camp",
    "camping"
]

# 深圳各区（用“深圳+区”提高召回覆盖）
DISTRICTS = ["南山区", "福田区", "罗湖区", "盐田区", "宝安区", "龙岗区", "龙华区", "坪山区", "光明区", "大鹏新区"]

# 每页最大 25（高德 text search offset 上限通常为 25）
OFFSET = 25
MAX_PAGES = 60          # 每个(区,关键词)最多翻页数，避免无限跑
SLEEP_SEC = 0.25        # 温和限速，避免触发风控

OUT_JSON = os.path.join("output", "amap_shenzhen_camping_poi.json")
OUT_CSV = os.path.join("output", "amap_shenzhen_camping_poi.csv")


def amap_text_search(city: str, keywords: str, page: int) -> Dict[str, Any]:
    """
    高德地点关键字搜索
    Docs: https://lbs.amap.com/api/webservice/guide/api/search
    """
    url = "https://restapi.amap.com/v3/place/text"
    params = {
        "key": AMAP_KEY,
        "keywords": keywords,
        "city": city,
        "citylimit": "true",
        "offset": str(OFFSET),
        "page": str(page),
        "extensions": "all"
    }
    r = requests.get(url, params=params, timeout=20)
    r.raise_for_status()
    data = r.json()
    return data


def parse_location(loc: str) -> Tuple[float | None, float | None]:
    if not loc or "," not in loc:
        return None, None
    lng_s, lat_s = loc.split(",", 1)
    try:
        return float(lng_s), float(lat_s)
    except ValueError:
        return None, None


def normalize_poi(poi: Dict[str, Any]) -> Dict[str, Any]:
    lng, lat = parse_location(poi.get("location", ""))

    # 常用字段
    return {
        "poi_id": poi.get("id", ""),
        "name": poi.get("name", ""),
        "address": poi.get("address", ""),
        "province": poi.get("pname", ""),
        "city": poi.get("cityname", ""),
        "district": poi.get("adname", ""),
        "location": poi.get("location", ""),   # "lng,lat"
        "lng": lng,
        "lat": lat,
        "tel": poi.get("tel", ""),            # 可能为空
        "type": poi.get("type", ""),          # 类别
        "typecode": poi.get("typecode", ""),
        "business_area": poi.get("business_area", ""),
        "shopinfo": poi.get("shopinfo", ""),  # "0/1" 不稳定
        "distance": poi.get("distance", ""),  # 如果用周边搜索才更稳定

        # 价格：高德 POI 通常不提供，这里置空，方便你后续补充
        "price": None
    }


def main():
    os.makedirs("output", exist_ok=True)

    seen = set()
    results: List[Dict[str, Any]] = []

    for d in DISTRICTS:
        city_query = f"深圳{d}"
        for kw in KEYWORDS:
            print(f"[Query] city={city_query} kw={kw}")
            for page in range(1, MAX_PAGES + 1):
                data = amap_text_search(city_query, kw, page)

                status = data.get("status")
                info = data.get("info")
                if status != "1":
                    # 常见：INVALID_USER_KEY / USERKEY_PLAT_NOMATCH / DAU_LIMIT / etc.
                    raise RuntimeError(f"AMap API error: status={status} info={info} raw={data}")

                pois = data.get("pois") or []
                if not pois:
                    break

                for poi in pois:
                    pid = poi.get("id")
                    if not pid:
                        continue
                    if pid in seen:
                        continue
                    seen.add(pid)
                    results.append(normalize_poi(poi))

                time.sleep(SLEEP_SEC)

    # 保存 JSON
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    # 保存 CSV
    fieldnames = ["poi_id", "name", "address", "district", "city", "province", "tel", "location", "lng", "lat", "type", "typecode", "business_area", "price"]
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in results:
            w.writerow({k: row.get(k) for k in fieldnames})

    print(f"\nDone.")
    print(f"- Total unique POIs: {len(results)}")
    print(f"- JSON: {OUT_JSON}")
    print(f"- CSV : {OUT_CSV}")


if __name__ == "__main__":
    main()