# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx"]
# ///
"""Write data/map.json: polygons of the 17 Bratislava districts and Danube river context.

District boundaries: Open Data Bratislava (Mestská_časť_1, CC BY 4.0).
Danube river & rail context: OpenStreetMap contributors (ODbL).
"""

import argparse
import json
import math
import urllib.parse
from pathlib import Path

import httpx

DATA = Path(__file__).resolve().parent.parent / "data"
ARCGIS_DISTRICTS = (
    "https://services8.arcgis.com/pRlN1m0su5BYaFAS/arcgis/rest/services/"
    + urllib.parse.quote("Mestská_časť_1")
    + "/FeatureServer/0/query"
)
OVERPASS = "https://overpass-api.de/api/interpreter"
WIDTH = 1000


def simplify(points: list[tuple[int, int]], tolerance: float = 1.2) -> list[tuple[int, int]]:
    """Douglas-Peucker simplification."""
    if len(points) < 3:
        return points
    (ax, ay), (bx, by) = points[0], points[-1]
    length = math.hypot(bx - ax, by - ay)
    away = [
        math.hypot(x - ax, y - ay) if not length else abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / length
        for x, y in points
    ]
    far = max(range(len(points)), key=away.__getitem__)
    if away[far] <= tolerance:
        return [points[0], points[-1]]
    return simplify(points[: far + 1], tolerance)[:-1] + simplify(points[far:], tolerance)


def simplify_ring(points: list[tuple[int, int]], tolerance: float = 1.2) -> list[tuple[int, int]]:
    middle = len(points) // 2
    if middle <= 1:
        return points
    return simplify(points[: middle + 1], tolerance)[:-1] + simplify(points[middle:], tolerance)


def polygon_centroid(points: list[tuple[int, int]]) -> tuple[int, int]:
    """Area-weighted centroid of a closed polygon ring."""
    area = 0.0
    cx = 0.0
    cy = 0.0
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        cross = x0 * y1 - x1 * y0
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if abs(area) < 1e-6:
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        return round(sum(xs) / len(xs)), round(sum(ys) / len(ys))
    return round(cx / (3 * area)), round(cy / (3 * area))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--insecure", action="store_true", help="skip TLS verification if local clock is skewed")
    args = parser.parse_args()

    with httpx.Client(timeout=120, follow_redirects=True, verify=not args.insecure) as client:
        res = client.get(
            ARCGIS_DISTRICTS,
            params={
                "where": "1=1",
                "outFields": "NAZOV_UTJ,ZUJ,NAZOV_OKR",
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "json",
            },
            headers={"User-Agent": "bratislava-byvanie/1.0"},
        ).raise_for_status().json()

        features = res["features"]
        all_lon = [pt[0] for f in features for ring in f["geometry"]["rings"] for pt in ring]
        all_lat = [pt[1] for f in features for ring in f["geometry"]["rings"] for pt in ring]
        pad_lon = (max(all_lon) - min(all_lon)) * 0.03
        pad_lat = (max(all_lat) - min(all_lat)) * 0.03
        west, east = min(all_lon) - pad_lon, max(all_lon) + pad_lon
        south, north = min(all_lat) - pad_lat, max(all_lat) + pad_lat

        scale_x = WIDTH / (east - west)
        scale_y = scale_x / math.cos(math.radians((south + north) / 2))
        height = round((north - south) * scale_y)

        def project(lat: float, lon: float) -> tuple[int, int]:
            return round((lon - west) * scale_x), round((north - lat) * scale_y)

        districts = {}
        for f in features:
            attrs = f["attributes"]
            code = str(int(attrs["ZUJ"]))
            name = attrs["NAZOV_UTJ"].strip()
            path_parts = []
            largest_ring: list[tuple[int, int]] = []
            largest_area = -1.0
            for ring in f["geometry"]["rings"]:
                pts = simplify_ring([project(lat, lon) for lon, lat in ring], 1.3)
                if len(set(pts)) < 3:
                    continue
                area = abs(sum(ax * by - bx * ay for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]))) / 2
                if area > largest_area:
                    largest_area = area
                    largest_ring = pts
                path_parts.append("M" + "L".join(f"{x} {y}" for x, y in pts) + "Z")
            cx, cy = polygon_centroid(largest_ring)
            districts[code] = {
                "name": name,
                "d": "".join(path_parts),
                "label": [cx, cy],
            }

        # Fetch Danube river water polygon from OSM for visual orientation
        water_path = ""
        try:
            bbox = f"{south:.4f},{west:.4f},{north:.4f},{east:.4f}"
            q = f'[out:json][timeout:60];(way["water"="river"]["name"~"Dunaj"]({bbox});relation["water"="river"]["name"~"Dunaj"]({bbox}););out geom;'
            osm = client.post(
                OVERPASS,
                data={"data": q},
                headers={"User-Agent": "bratislava-byvanie/1.0"},
            ).raise_for_status().json()
            parts = []
            for item in osm.get("elements", []):
                rings = (
                    [item["geometry"]]
                    if "geometry" in item
                    else [m["geometry"] for m in item.get("members", []) if m.get("role") == "outer" and "geometry" in m]
                )
                for ring in rings:
                    pts = simplify_ring([project(p["lat"], p["lon"]) for p in ring], 1.5)
                    if len(set(pts)) > 2:
                        parts.append("M" + "L".join(f"{x} {y}" for x, y in pts) + "Z")
            water_path = "".join(parts)
        except Exception as exc:
            print(f"Warning: Danube overlay skipped ({exc})")

    result = {
        "width": WIDTH,
        "height": height,
        "water": water_path,
        "districts": districts,
    }
    (DATA / "map.json").write_text(json.dumps(result, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"{len(districts)} districts, height {height}, water {len(water_path):,} chars, {(DATA / 'map.json').stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
