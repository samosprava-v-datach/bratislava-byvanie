# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx", "xlrd"]
# ///
"""Write data/schools.json: kindergarten capacity by year and children in every Bratislava school.

Run once a year, in December, when the state education centre (CVTI) publishes new files:
uv run scripts/schools.py 2026
"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

import httpx
import xlrd

OUT = Path(__file__).resolve().parent.parent / "data" / "schools.json"
SITE = "https://skoly-obce.cvtisr.sk/"
LISTS = {"kindergartens": "zoznam_materske_skoly.xls", "primary": "zoznam_zakladne-skoly.xls"}
DISTRICTS = {
    528595: "Staré Mesto",
    529311: "Podunajské Biskupice",
    529320: "Ružinov",
    529338: "Vrakuňa",
    529346: "Nové Mesto",
    529354: "Rača",
    529362: "Vajnory",
    529371: "Devínska Nová Ves",
    529389: "Dúbravka",
    529397: "Karlova Ves",
    529401: "Devín",
    529419: "Lamač",
    529427: "Záhorská Bystrica",
    529435: "Čunovo",
    529443: "Jarovce",
    529460: "Petržalka",
    529494: "Rusovce",
}
OKRES_CODES = {"101", "102", "103", "104", "105"}
FIRST_YEAR = 2018  # capacity is known since then
FOUNDERS = {"5": "súkromná", "6": "cirkevná"}


def district_name(miesto: str) -> str:
    cleaned = re.sub(r"^Bratislava\s*[-–]\s*(?:mestská časť\s+)?", "", miesto.strip())
    if cleaned in DISTRICTS.values():
        return cleaned
    for full in DISTRICTS.values():
        if full.startswith(cleaned):
            return full
    return cleaned


def series(client: httpx.Client) -> tuple[list[dict], dict[str, dict]]:
    """Query the Školy-obce table for all 17 Bratislava districts."""
    page = client.get(SITE + "data/materske-skoly/").raise_for_status().text
    config = json.loads(re.search(r"var SO_Config\s*=\s*({.*?});", page)[1])
    years: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    by_district_year: dict[str, dict[int, dict[str, int]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    number, last = 1, 1
    while number <= last:
        form = {
            "table": "materske_skoly",
            "token": config["token"],
            "filter[0][field]": "obec",
            "filter[0][type]": "like",
            "filter[0][value]": "Bratislava",
            "page": str(number),
            "size": "100",
        }
        answer = client.post(config["ajax_url"], data=form).raise_for_status().json()
        last = answer["last_page"]
        for row in answer["data"]:
            code = int(row["kod_obce"])
            yr = int(row["rok"])
            if code in DISTRICTS and yr >= FIRST_YEAR:
                dname = DISTRICTS[code]
                for ours, theirs in (
                    ("capacity", "kapacita_skol"),
                    ("children", "deti"),
                    ("applied", "ziadosti_o_prijatie"),
                    ("refused", "zamietnute_ziadosti"),
                ):
                    if row[theirs] is not None:
                        val = int(row[theirs])
                        years[yr][ours] += val
                        by_district_year[dname][yr][ours] += val
        number += 1

    yearly = [
        {"year": y, **{k: years[y].get(k) for k in ("capacity", "children", "applied", "refused")}}
        for y in sorted(years)
    ]
    latest_year = max(years)
    latest_by_district = {
        name: {k: by_district_year[name][latest_year].get(k, 0) for k in ("capacity", "children", "applied", "refused")}
        for name in DISTRICTS.values()
    }
    series_by_district = {
        name: [
            {"year": y, **{k: by_district_year[name][y].get(k) for k in ("capacity", "children", "applied", "refused")}}
            for y in sorted(by_district_year[name])
        ]
        for name in DISTRICTS.values()
    }
    return yearly, latest_by_district, series_by_district


def schools(body: bytes, year: int) -> list[dict]:
    sheet = xlrd.open_workbook(file_contents=body).sheet_by_index(0)
    head = [str(v) for v in sheet.row_values(1)]
    rows = [dict(zip(head, (str(v).strip() for v in sheet.row_values(i)))) for i in range(2, sheet.nrows)]
    found = [
        {
            "district": district_name(r["miesto"]),
            "address": r["ulica"],
            "founder": FOUNDERS.get(r["zriadz"], "mestská"),
            "children": int(float(r["ziaci"])),
        }
        for r in rows
        if r["okres"] in OKRES_CODES and r["rok"] == str(year)
    ]
    if len(found) < 50:
        raise SystemExit(f"only {len(found)} schools found, the format of the file has probably changed")
    return sorted(found, key=lambda s: (-s["children"], s["district"], s["address"]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int, help="CVTI publication year (e.g. 2026)")
    parser.add_argument("--insecure", action="store_true", help="skip TLS verification if local clock is skewed")
    args = parser.parse_args()

    with httpx.Client(timeout=120, follow_redirects=True, verify=not args.insecure) as client:
        yearly, kg_latest, series_by_district = series(client)
        data = {"year": args.year, "series": yearly, "series_by_district": series_by_district}
        for kind, name in LISTS.items():
            data[kind] = schools(
                client.get(f"{SITE}wp-content/uploads/{args.year}/12/{name}").raise_for_status().content,
                args.year,
            )

    by_district = {}
    for name in DISTRICTS.values():
        kgs = [s for s in data["kindergartens"] if s["district"] == name]
        prim = [s for s in data["primary"] if s["district"] == name]
        by_district[name] = {
            "kindergartens": len(kgs),
            "kg_children": sum(s["children"] for s in kgs),
            "kg_capacity": kg_latest[name]["capacity"],
            "kg_refused": kg_latest[name]["refused"],
            "primary": len(prim),
            "primary_children": sum(s["children"] for s in prim),
        }
    data["by_district"] = by_district
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(
        data["series"][-1],
        {kind: (len(data[kind]), sum(s["children"] for s in data[kind])) for kind in LISTS},
    )


if __name__ == "__main__":
    main()
