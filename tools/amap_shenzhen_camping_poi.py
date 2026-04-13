import os
import time
import json
import csv
from typing import Dict, Any, List, Optional
import requests

AMAP_KEY = os.getenv("AMAP_KEY", "").strip()
if not AMAP_KEY:
    raise SystemExit("Missing AMAP_KEY. Please set environment variable AMAP_KEY to your AMap Web Service key.")

# 输入：你之前采集的深圳露营地列表（包含 poi_id）
IN_PATH = os.getenv("IN_PATH", "output/amap_shenzhen_camping_poi.json")

# 输出：合并 photos 后的 JSON
OUT_JSON = os.getenv("OUT_JSON", "output/amap_shenzhen_camping_with_photos.json")

# 输出：图片 URL 列表 CSV（便于批量下载/核对）
OUT_CSV = os.getenv("OUT_CSV", "output/amap_shenzhen_camping_photos.csv")

# 可选：是否下载图片到本地（默认 False，只抓 URL）
DOWNLOAD_IMAGES = os.getenv("DOWNLOAD_IMAGES", "false").lower() in ("1", "true", "yes")
DOWNLOAD_DIR = os.getenv("DOWNLOAD_DIR", "output/photos")

SLEEP_SEC = float(os.getenv("SLEEP_SEC", "0.6"))     # 限速，避免 10021
RETRY = int(os.getenv("RETRY", "3"))                 # 重试次数


def amap_place_detail(poi_id: str) -> Dict[str, Any]:
    url = "https://restapi.amap.com/v3/place/detail"
    params = {
        "key": AMAP_KEY,
        "id": poi_id,
        "extensions": "all"
    }
    r = requests.get(url, params=params, timeout=25)
    r.raise_for_status()
    return r.json()


def safe_get_photos(detail_json: Dict[str, Any]) -> List[str]:
    # 你贴出来的返回结构：{"pois":[{"photos":[{"url":...}, ...]}], "status":"1", ...}
    pois = detail_json.get("pois") or []
    if not pois:
        return []
    photos = pois[0].get("photos") or []
    urls = []
    for p in photos:
        u = (p.get("url") or "").strip()
        if u:
            urls.append(u)
    # 去重但保持顺序
    seen = set()
    uniq = []
    for u in urls:
        if u in seen:
            continue
        seen.add(u)
        uniq.append(u)
    return uniq


def download_one(url: str, out_path: str):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with requests.get(url, stream=True, timeout=40) as r:
        r.raise_for_status()
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 128):
                if chunk:
                    f.write(chunk)


def ext_from_url(url: str) -> str:
    lower = url.lower()
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        if ext in lower:
            return ext
    return ".jpg"


def main():
    if not os.path.exists(IN_PATH):
        raise SystemExit(f"Input not found: {IN_PATH}")

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)

    items = json.load(open(IN_PATH, "r", encoding="utf-8"))
    if not isinstance(items, list):
        raise SystemExit("Input JSON must be a list.")

    rows_for_csv = []

    ok = 0
    fail = 0
    for idx, item in enumerate(items, start=1):
        poi_id = (item.get("poi_id") or item.get("id") or "").strip()
        if not poi_id:
            item["photos"] = []
            continue

        print(f"[{idx}/{len(items)}] detail poi_id={poi_id} name={item.get('name','')}")
        last_err: Optional[Exception] = None

        for attempt in range(1, RETRY + 1):
            try:
                detail = amap_place_detail(poi_id)
                if detail.get("status") != "1":
                    raise RuntimeError(f"AMap detail error: {detail.get('info')} ({detail.get('infocode')})")

                photo_urls = safe_get_photos(detail)
                item["photos"] = photo_urls
                ok += 1

                for u in photo_urls:
                    rows_for_csv.append({
                        "poi_id": poi_id,
                        "name": item.get("name", ""),
                        "photo_url": u
                    })

                # 可选：下载图片
                if DOWNLOAD_IMAGES and photo_urls:
                    for j, u in enumerate(photo_urls, start=1):
                        out_file = os.path.join(DOWNLOAD_DIR, poi_id, f"{j:02d}{ext_from_url(u)}")
                        try:
                            download_one(u, out_file)
                        except Exception as e:
                            # 下载失败不影响主流程
                            print(f"  ! download failed: {u} err={e}")

                break

            except Exception as e:
                last_err = e
                # 常见：10021（QPS/配额超限）/ 网络超时
                wait = SLEEP_SEC * (attempt + 1) * 2
                print(f"  attempt {attempt}/{RETRY} failed: {e}. sleep {wait:.1f}s")
                time.sleep(wait)

        else:
            fail += 1
            item["photos"] = []
            print(f"  !! failed poi_id={poi_id}: {last_err}")

        time.sleep(SLEEP_SEC)

    # 输出合并后的 JSON
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)

    # 输出图片 URL CSV
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["poi_id", "name", "photo_url"])
        w.writeheader()
        for r in rows_for_csv:
            w.writerow(r)

    print("\nDone.")
    print(f"- items: {len(items)} ok: {ok} fail: {fail}")
    print(f"- with photos JSON: {OUT_JSON}")
    print(f"- photos CSV: {OUT_CSV}")
    if DOWNLOAD_IMAGES:
        print(f"- downloaded to: {DOWNLOAD_DIR}")


if __name__ == "__main__":
    main()