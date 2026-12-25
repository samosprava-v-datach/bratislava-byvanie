"""Download Bratislava open data exports and write the totals to data/housing.json.

Sources: Open Data Bratislava (data.bratislava.sk, CC BY 4.0) via ArcGIS FeatureServer.
"""

import argparse
import json
import re
import ssl
import unicodedata
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "housing.json"

_ARCGIS = "https://services8.arcgis.com/pRlN1m0su5BYaFAS/arcgis/rest/services/"
SOURCES = {
    "districts": ("Mestská_časť_1", "1=1", "NAZOV_UTJ,ZUJ,NAZOV_ZUJ,OKRES,NAZOV_OKR"),
    "district_pop": ("Vývoj_počtu_obyvateľov_v_obciach_BSK_rokoch_1991_–_2051", "OBEC LIKE '%Bratislava%'", "*"),
    "district_age": ("Priemerný_vek_obyvateľstva_mestských_častí_Bratislavy_v_roku_2000_a_2021", "1=1", "*"),
    "ages_2021": ("Vekova_struktura_obyvatelov_Bratislavy_v_roku_2021", "1=1", "*"),
    "housing_stock": ("Vývoj_bytového_fondu_v_obciach_BSK_v_rokoch_1991_–_2051", "OBEC LIKE '%Bratislava%'", "*"),
    "population": ("Vývoj_počtu_obyvateľov_Bratislavy_v_rokoch_2000_–_2021_(31_12_)", "1=1", "*"),
    "arrived": ("Počty_prisťahovaných_mužov_a_žien_do_Bratislavy", "1=1", "*"),
    "left": ("Počty_vysťahovaných_mužov_a_žien_z_Bratislavy", "1=1", "*"),
    "city_flats": ("Objekty_byty_vo_vlastníctve_Hlavného_mesta_SR_Bratislavy_k_30092020_nezverené_do_správy_MČ", "1=1", "*"),
}
CENSUS_YEARS = (1980, 1991, 2001, 2011, 2021)


class Rejected(Exception):
    """The downloaded dataset must not be used."""


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).lower()


def number(value) -> int:
    if value is None or value == "":
        return 0
    if isinstance(value, (int, float)):
        return int(round(value))
    cleaned = re.sub(r"[^\d\-]", "", str(value))
    return int(cleaned) if cleaned and cleaned != "-" else 0


def decimal(value) -> float:
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return float(str(value).strip().replace("\xa0", "").replace(" ", "").replace(",", "."))


def fix_mojibake(text: str) -> str:
    """Fix Windows-1250 Slovak text mistakenly decoded as Latin-1 in one city export."""
    if not any(ch in text for ch in "èòì¾¹øù»"):
        return text
    try:
        return text.encode("latin-1").decode("cp1250")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", fold(name)).strip("-")


def district_key(name: str) -> str:
    """Normalise district names like 'Bratislava - mestská časť Staré Mesto' -> 'stare mesto'."""
    text = fold(name)
    text = re.sub(r"^bratislava\s*[-–]\s*(?:mestska\s+cast\s+)?", "", text)
    return " ".join(text.split())


def fetch_arcgis(service: str, where: str, fields: str, ctx: ssl.SSLContext | None) -> list[dict]:
    base = _ARCGIS + urllib.parse.quote(service) + "/FeatureServer/0/query"
    rows, offset = [], 0
    while True:
        query = urllib.parse.urlencode({
            "where": where,
            "outFields": fields,
            "returnGeometry": "false",
            "f": "json",
            "resultOffset": offset,
            "resultRecordCount": 1000,
        })
        req = urllib.request.Request(f"{base}?{query}", headers={"User-Agent": "bratislava-byvanie/1.0"})
        with urllib.request.urlopen(req, timeout=60, context=ctx) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if "error" in payload:
            raise Rejected(f"{service}: ArcGIS error: {payload['error']}")
        features = payload.get("features", [])
        rows.extend(f["attributes"] for f in features)
        if not payload.get("exceededTransferLimit") and len(features) < 1000:
            break
        offset += len(features)
    if not rows:
        raise Rejected(f"{service}: no rows returned")
    return rows


def population_series(pop_rows: list[dict], arr_rows: list[dict], left_rows: list[dict]) -> list[dict]:
    arrived = Counter()
    for row in arr_rows:
        arrived[number(row["ROK"])] += number(row["POCET_PRISTAHOVANYCH"])
    left = Counter()
    for row in left_rows:
        left[number(row["ROK"])] += number(row["POCET_VYSTAHOVANYCH"])
    by_year = {number(row["ROK"]): number(row["POCET_OBYVATELOV"]) for row in pop_rows}
    years = sorted(by_year)
    out = []
    for i, year in enumerate(years):
        residents = by_year[year]
        arr, dep = arrived.get(year, 0), left.get(year, 0)
        moved = arr - dep
        total_change = residents - by_year[years[i - 1]] if i > 0 else None
        out.append({
            "year": year,
            "residents": residents,
            "arrived": arr,
            "left": dep,
            "moved": moved,
            "change": total_change,
        })
    return out


def housing_stock_series(stock_rows: list[dict]) -> tuple[list[dict], dict[str, dict[int, int]]]:
    by_district: dict[str, dict[int, int]] = defaultdict(dict)
    totals: Counter[int] = Counter()
    for row in stock_rows:
        year = number(row["ROK"])
        if year not in CENSUS_YEARS:
            continue
        count = number(row["POCET_BYTOV"])
        key = district_key(row["OBEC"])
        by_district[key][year] = count
        totals[year] += count
    series = [{"year": y, "flats": totals[y]} for y in CENSUS_YEARS if y in totals]
    return series, dict(by_district)


def ages_2021(rows: list[dict]) -> list[int]:
    """Single-year age counts (0..100+) for Bratislava in 2021. Men are negative in the source pyramid."""
    counts: dict[int, float] = defaultdict(float)
    for row in rows:
        raw_age = str(row["VEK"]).strip()
        m = re.match(r"(\d+)", raw_age)
        if not m:
            continue
        age = min(int(m.group(1)), 100)
        counts[age] += abs(decimal(row["POCET_OBYVATELOV"]))
    if not counts:
        raise Rejected("ages_2021: no age rows")
    return [round(counts.get(a, 0.0)) for a in range(max(counts) + 1)]


def district_summary(
    district_rows: list[dict],
    pop_rows: list[dict],
    age_rows: list[dict],
    stock_by_district: dict[str, dict[int, int]],
) -> list[dict]:
    pop_by_key: dict[str, dict[int, int]] = defaultdict(dict)
    for row in pop_rows:
        year = number(row["ROK"])
        if year in CENSUS_YEARS:
            pop_by_key[district_key(row["OBEC"])][year] = number(row["POCET_OBYVATELOV"])

    age_by_key: dict[str, dict[int, float]] = defaultdict(dict)
    for row in age_rows:
        year = number(row["ROK"])
        age_by_key[district_key(row["MESTSKA_CAST"])][year] = round(decimal(row["PRIEMERNY_VEK"]), 2)

    districts = []
    for row in district_rows:
        code = str(number(row["ZUJ"]))
        name = row["NAZOV_UTJ"].strip()
        key = district_key(name)
        pops = pop_by_key.get(key, {})
        stock = stock_by_district.get(key, {})
        mean_ages = age_by_key.get(key, {})
        pop_2011 = pops.get(2011, 0)
        pop_2021 = pops.get(2021, 0)
        flats_2011 = stock.get(2011, 0)
        flats_2021 = stock.get(2021, 0)
        districts.append({
            "code": code,
            "slug": slugify(name),
            "name": name,
            "okres": row["NAZOV_OKR"].strip(),
            "residents_2011": pop_2011,
            "residents_2021": pop_2021,
            "residents_growth": pop_2021 - pop_2011,
            "pop_series": [{"year": y, "residents": pops[y]} for y in CENSUS_YEARS if y in pops],
            "flats_2011": flats_2011,
            "flats_2021": flats_2021,
            "flats_growth": flats_2021 - flats_2011,
            "flats_series": [{"year": y, "flats": stock[y]} for y in CENSUS_YEARS if y in stock],
            "mean_age_2000": mean_ages.get(2000),
            "mean_age_2021": mean_ages.get(2021),
        })
    districts.sort(key=lambda d: (-d["residents_2021"], d["name"]))
    return districts


def city_owned_flats(rows: list[dict]) -> dict:
    entries = []
    for row in rows:
        addr_key = next((k for k in row if "objekt" in k.lower()), None)
        cnt_key = next((k for k in row if "bytov" in k.lower()), None)
        if not addr_key or not cnt_key:
            continue
        addr = fix_mojibake(str(row[addr_key] or "").strip())
        if not addr or fold(addr).startswith("spolu"):
            continue
        count = number(row[cnt_key])
        if count > 0:
            entries.append([addr, count])
    entries.sort(key=lambda r: (-r[1], r[0]))
    return {
        "date": "2020-09-30",
        "total": sum(c for _, c in entries),
        "buildings": len(entries),
        "rows": entries,
    }


def summarise(source: dict[str, list[dict]], today: date) -> dict:
    stock_series, stock_by_district = housing_stock_series(source["housing_stock"])
    districts = district_summary(source["districts"], source["district_pop"], source["district_age"], stock_by_district)
    return {
        "updated": today.isoformat(),
        "population": population_series(source["population"], source["arrived"], source["left"]),
        "housing_stock": stock_series,
        "ages": ages_2021(source["ages_2021"]),
        "districts": districts,
        "city_flats": city_owned_flats(source["city_flats"]),
        "rows": {name: len(found) for name, found in source.items()},
    }


def check(new: dict, old: dict | None) -> None:
    """Stop before a broken export replaces good totals."""
    if len(new["districts"]) != 17:
        raise Rejected(f"expected 17 districts, got {len(new['districts'])}")
    total_residents = sum(d["residents_2021"] for d in new["districts"])
    if total_residents < 450_000:
        raise Rejected(f"unexpected total residents: {total_residents}")
    if abs(total_residents - sum(new["ages"])) > 15_000:
        raise Rejected(f"district residents ({total_residents}) and age pyramid ({sum(new['ages'])}) do not agree")
    if not new["housing_stock"] or new["housing_stock"][-1]["flats"] < 200_000:
        raise Rejected("housing stock series is incomplete")
    for d in new["districts"]:
        if d["mean_age_2021"] is None:
            raise Rejected(f"missing 2021 mean age for {d['name']}")
    for name, count in (old or {"rows": {}})["rows"].items():
        if new["rows"].get(name, 0) < count * 0.95:
            raise Rejected(f"{name}: {new['rows'].get(name, 0)} rows, last time {count}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stored", action="store_true", help="use the files in data/raw/ instead of downloading")
    parser.add_argument("--insecure", action="store_true", help="skip TLS certificate verification (only if local clock is skewed)")
    args = parser.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    old = json.loads(OUT.read_text("utf-8")) if OUT.exists() else None
    ctx = ssl._create_unverified_context() if args.insecure else None

    source = {}
    for name, (service, where, fields) in SOURCES.items():
        raw_path = RAW / f"{name}.json"
        if args.stored:
            source[name] = json.loads(raw_path.read_text("utf-8"))
        else:
            source[name] = fetch_arcgis(service, where, fields, ctx)
            raw_path.write_text(json.dumps(source[name], ensure_ascii=False, indent=1), encoding="utf-8")

    today = date.fromisoformat(old["updated"]) if args.stored and old else date.today()
    new = summarise(source, today)
    check(new, old)
    OUT.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(", ".join(f"{name}: {count}" for name, count in new["rows"].items()))


if __name__ == "__main__":
    main()
