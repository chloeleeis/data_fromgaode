import os
import json
import csv

IN_PATH = os.getenv("IN_PATH", "output/amap_shenzhen_camping_with_photos.json")
OUT_WIDE = os.getenv("OUT_WIDE", "output/shop_photos_wide.csv")
MAX_PHOTOS = int(os.getenv("MAX_PHOTOS", "20"))

def main():
    if not os.path.exists(IN_PATH):
        raise SystemExit(f"Input not found: {IN_PATH}")

    items = json.load(open(IN_PATH, "r", encoding="utf-8"))
    if not isinstance(items, list):
        raise SystemExit("Input JSON must be a list.")

    os.makedirs(os.path.dirname(OUT_WIDE), exist_ok=True)

    wide_fields = ["poi_id", "name", "address", "district", "city", "tel"] + [f"photo_{i}" for i in range(1, MAX_PHOTOS + 1)]
    with open(OUT_WIDE, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=wide_fields)
        w.writeheader()

        for it in items:
            photos = it.get("photos") or []
            row = {
                "poi_id": it.get("poi_id") or it.get("id") or "",
                "name": it.get("name") or "",
                "address": it.get("address") or "",
                "district": it.get("district") or "",
                "city": it.get("city") or "",
                "tel": it.get("tel") or "",
            }
            for i in range(1, MAX_PHOTOS + 1):
                row[f"photo_{i}"] = photos[i - 1] if len(photos) >= i else ""
            w.writerow(row)

    print("Done.")
    print(f"- wide table: {OUT_WIDE}")
    print(f"- rows: {len(items)}  max_photos_per_shop: {MAX_PHOTOS}")

if __name__ == "__main__":
    main()
