"""Write site/index.html and 17 district pages (site/mc/<slug>/index.html)."""

import json
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTACT = "samosprava.data.opravy@gmail.com"
CATALOGUE = "https://data.bratislava.sk/"


def num(value: int) -> str:
    return f"{value:,}".replace(",", "\u00a0")


def signed(value: int) -> str:
    return ("+" if value > 0 else "−" if value < 0 else "") + num(abs(value))


def dec(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def day(value: date) -> str:
    return f"{value.day}.\u00a0{value.month}.\u00a0{value.year}"


def share(part: int, whole: int) -> int:
    return round(part / whole * 100) if whole else 0


def pct_growth(before: int, after: int) -> int:
    return round((after - before) / before * 100) if before else 0


def table(head: list[str], rows: list[list[str]], summary: str = "Čísla v tabuľke", open_by_default: bool = False) -> str:
    cells = "".join(
        f'<tr><th scope="row">{r[0]}</th>{"".join(f"<td>{c}</td>" for c in r[1:])}</tr>' for r in rows
    )
    inner = (
        f'<div class="scroll"><table class="numbers"><thead><tr>'
        f'{"".join(f"<th>{h}</th>" for h in head)}</tr></thead><tbody>{cells}</tbody></table></div>'
    )
    if open_by_default:
        return inner
    return f"<details><summary>{escape(summary)}</summary>{inner}</details>"


def columns(rows: list[dict], label: str, extra_class: str = "") -> str:
    """Stacked or diverging columns. Each row has `year`, `title` and `parts`: [(class, from, to)]."""
    low = min([0] + [part[1] for r in rows for part in r["parts"]])
    high = max([1] + [part[2] for r in rows for part in r["parts"]])
    span = high - low
    place = lambda value: f"{(value - low) / span * 100:.2f}%"
    items = "".join(
        f'<li title="{escape(r["title"])}"><span class="plot">'
        + "".join(
            f'<i class="{c}" style="bottom:{place(a)};height:{(b - a) / span * 100:.2f}%"></i>'
            for c, a, b in r["parts"]
        )
        + f'</span><span class="year"><span>{str(r["year"])[:2]}</span>{str(r["year"])[2:]}</span></li>'
        for r in rows
    )
    zero = f'<span class="zero" style="--zero:{(0 - low) / span:.4f}"></span>' if low < 0 else ""
    cls = f"chart {extra_class}".strip()
    return f'<div class="{cls}" role="img" aria-label="{escape(label)}">{zero}<ol>{items}</ol></div>'


def bars(rows: list[tuple[str, int, str]]) -> str:
    """Horizontal bar list: (label_html, value, formatted_value)."""
    top = max((n for _, n, _ in rows), default=1)
    return '<ul class="bars">' + "".join(
        f'<li><span>{label}</span><span class="track"><i style="width:{n / top * 100:.1f}%"></i></span><b>{text}</b></li>'
        for label, n, text in rows
    ) + "</ul>"


def stock_chart(series: list[dict], label: str = "Počet bytov podľa sčítaní obyvateľov, domov a bytov.") -> str:
    rows = [
        {"year": s["year"], "title": f'{s["year"]}: {num(s["flats"])} bytov', "parts": [("a", 0, s["flats"])]}
        for s in series
    ]
    return columns(rows, label)


def pop_series_chart(series: list[dict], label: str) -> str:
    rows = [
        {"year": s["year"], "title": f'{s["year"]}: {num(s["residents"])} obyvateľov', "parts": [("a", 0, s["residents"])]}
        for s in series
    ]
    return columns(rows, label)


def migration_chart(people: list[dict]) -> str:
    rows = [
        {
            "year": p["year"],
            "parts": [("a", min(p["moved"], 0), max(p["moved"], 0))],
            "title": f'{p["year"]}: prisťahovaných {num(p["arrived"])}, vysťahovaných {num(p["left"])}, saldo {signed(p["moved"])}',
        }
        for p in people
    ]
    return columns(rows, "Migračné saldo Bratislavy (prisťahovaní mínus vysťahovaní) podľa roka.")


def ages_chart(ages: list[int]) -> str:
    groups = [(a, sum(ages[a : a + 5])) for a in range(0, 85, 5)] + [(85, sum(ages[85:]))]
    top = max(n for _, n in groups)
    return '<ul class="ages">' + "".join(
        f'<li><span>{a}{"–" + str(a + 4) if a < 85 else " a viac"}</span><span class="track"><i style="width:{n / top * 100:.1f}%"></i></span><b>{num(n)}</b></li>'
        for a, n in groups
    ) + "</ul>"


def kg_series_chart(rows: list[dict], label: str) -> str:
    high = max((max(r.get("capacity") or 0, r.get("children") or 0) for r in rows), default=1) or 1
    bars_html = "".join(
        f'<li title="{r["year"]}: {num(r.get("children") or 0)} detí, {num(r.get("capacity") or 0)} miest">'
        f'<span class="plot"><i class="b half" style="bottom:0;height:{(r.get("capacity") or 0) / high * 100:.1f}%"></i>'
        f'<i class="a half right" style="bottom:0;height:{(r.get("children") or 0) / high * 100:.1f}%"></i></span>'
        f'<span class="year"><span>20</span>{str(r["year"])[2:]}</span></li>'
        for r in rows
    )
    return f'<div class="chart low" role="img" aria-label="{escape(label)}"><ol>{bars_html}</ol></div>'


# Choropleth class cutoffs (5 buckets: 0..4) tailored to the 17 Bratislava districts
CLASSES = {
    "flats": [20, 26, 40, 80],
    "pop": [10, 16, 25, 60],
    "age": [39.5, 41.5, 42.8, 43.4],
    "schools": [500, 1500, 4000, 8000],
}


def page_shell(title: str, description: str, body: str, updated: date, prefix: str = "", scripts: tuple[str, ...] = ()) -> str:
    script_tags = "".join(f'<script src="{prefix}{s}"></script>\n' for s in scripts)
    home = f"{prefix}index.html" if prefix else "./"
    return f"""<!doctype html>
<html lang="sk">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<meta name="description" content="{escape(description)}">
<link rel="icon" href="{prefix}logo/favicon.svg">
<link rel="stylesheet" href="{prefix}samosprava.css">
<link rel="stylesheet" href="{prefix}style.css">
<script src="{prefix}theme.js"></script>
<script src="{prefix}report.js" defer></script>
</head>
<body>
<a class="skip" href="#obsah">Preskočiť na obsah</a>
<header class="site-head"><div class="wrap"><img src="{prefix}logo/logo.svg" alt=""><b><a href="https://samosprava-v-datach.github.io/">Samospráva v dátach</a></b><span class="name"><a href="{home}">Byty a obyvatelia Bratislavy</a></span><small>neoficiálny projekt</small><a class="src" href="#zdroje">Odkiaľ sú údaje</a><a class="report" href="https://github.com/samosprava-v-datach/bratislava-byvanie/issues/new?template=chyba.yml" target="_blank" rel="noopener">Nahlásiť chybu</a></div></header>
<main id="obsah">
{body}
</main>
<footer class="site-foot" id="zdroje"><div class="wrap">
<b>Samospráva v dátach</b>
<p class="note">Toto nie je oficiálna stránka mesta. Zdroj: <a href="{CATALOGUE}">Open Data Bratislava</a> (CC BY 4.0), <a href="https://skoly-obce.cvtisr.sk/">CVTI SR</a> a <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> (ODbL). Údaje sme spočítali a upravili. Aktualizované {day(updated)}.</p>
<ul><li><a href="https://samosprava-v-datach.github.io/municipal-tracker/">Hlasovania v mestách a krajoch</a></li><li><a href="https://samosprava-v-datach.github.io/trnava-crzp/">Výdavky mesta Trnava</a></li><li><a href="https://samosprava-v-datach.github.io/bratislava-crzp/">Výdavky mesta Bratislava</a></li><li><a href="https://samosprava-v-datach.github.io/trnava-byvanie/">Byty a obyvatelia Trnavy</a></li></ul>
<p>Našli ste chybu? Napíšte na <a href="mailto:{CONTACT}">{CONTACT}</a>.</p>
</div></footer>
{script_tags}</body>
</html>
"""


def map_section(data: dict, schools: dict, places: dict) -> str:
    level = lambda kind, value: sum(value >= limit for limit in CLASSES[kind])
    by_dist_schools = schools["by_district"]
    drawn = []
    labels = []
    for d in data["districts"]:
        code = d["code"]
        geom = places["districts"].get(code)
        if not geom:
            continue
        f_pct = pct_growth(d["flats_2011"], d["flats_2021"])
        p_pct = pct_growth(d["residents_2011"], d["residents_2021"])
        age = d["mean_age_2021"]
        sc = by_dist_schools.get(d["name"], {})
        sc_kids = sc.get("kg_children", 0) + sc.get("primary_children", 0)
        txt_flats = f"{d['name']}: {num(d['flats_2021'])} bytov v roku 2021 ({signed(d['flats_growth'])}, {signed(f_pct)} % od roku 2011)"
        txt_pop = f"{d['name']}: {num(d['residents_2021'])} obyvateľov v roku 2021 ({signed(d['residents_growth'])}, {signed(p_pct)} % od roku 2011)"
        txt_age = f"{d['name']}: priemerný vek {dec(age)} roka v roku 2021 (v roku 2000: {dec(d['mean_age_2000'])})"
        txt_schools = (
            f"{d['name']}: {sc.get('kindergartens', 0)} MŠ ({num(sc.get('kg_children', 0))} detí, "
            f"{num(sc.get('kg_refused', 0))} zamietnutých žiadostí) a {sc.get('primary', 0)} ZŠ ({num(sc.get('primary_children', 0))} žiakov)"
        )
        drawn.append(
            f'<path class="district" d="{geom["d"]}" '
            f'data-href="mc/{d["slug"]}/" '
            f'data-f="{level("flats", f_pct)}" data-p="{level("pop", p_pct)}" '
            f'data-a="{level("age", age)}" data-sc="{level("schools", sc_kids)}" '
            f'data-flats="{escape(txt_flats)}" data-pop="{escape(txt_pop)}" '
            f'data-age="{escape(txt_age)}" data-schools="{escape(txt_schools)}" '
            f'data-summary="{escape(txt_flats)}"/>'
        )
        lx, ly = geom["label"]
        labels.append(f'<text x="{lx}" y="{ly}">{escape(d["name"])}</text>')

    def legend_html(kind: str, label: str, unit: str = " %") -> str:
        cuts = CLASSES[kind]
        fmt = lambda v: dec(v) if isinstance(v, float) else num(v)
        spans = (
            [f"menej ako {fmt(cuts[0])}{unit}"]
            + [f"{fmt(a)} až {fmt(b)}{unit}" for a, b in zip(cuts, cuts[1:])]
            + [f"{fmt(cuts[-1])}{unit} a viac"]
        )
        return (
            f'<p class="legend" data-for="{kind}"><span>{label}:</span>'
            + "".join(f'<span><i class="c{i}"></i>{text}</span>' for i, text in enumerate(spans))
            + "</p>"
        )

    water = f'<path class="water" d="{places["water"]}"/>' if places.get("water") else ""
    return f"""<section id="mapa">
<h2>Mapa mestských častí</h2>
<fieldset class="modes"><legend class="sr">Čo má mapa ukázať</legend>
<label><input type="radio" name="mapa" value="flats" checked> Rast počtu bytov</label>
<label><input type="radio" name="mapa" value="pop"> Rast počtu obyvateľov</label>
<label><input type="radio" name="mapa" value="age"> Priemerný vek</label>
<label><input type="radio" name="mapa" value="schools"> Deti v MŠ a ZŠ</label>
</fieldset>
<div class="map" data-mode="flats">
<svg viewBox="0 0 {places['width']} {places['height']}" role="img" aria-label="Mapa 17 mestských častí Bratislavy. Rovnaké údaje sú v tabuľke pod mapou.">
<g class="districts-layer">{"".join(drawn)}</g>
{water}
<g class="names">{"".join(labels)}</g>
</svg>
<div class="zoom"><button type="button" data-zoom="in" aria-label="Priblížiť">+</button><button type="button" data-zoom="out" aria-label="Oddialiť">−</button></div>
</div>
<p class="picked" aria-live="polite">Ťuknite na mestskú časť.</p>
{legend_html("flats", "Rast počtu bytov 2011–2021", " %")}
{legend_html("pop", "Rast obyvateľov 2011–2021", " %")}
{legend_html("age", "Priemerný vek 2021", " r.")}
{legend_html("schools", "Deti v MŠ a ZŠ", "")}
<p class="note">Hranice 17 mestských častí: <a href="{CATALOGUE}">Open Data Bratislava</a> (CC BY 4.0). Údaje o bytoch, obyvateľoch a priemernom veku vychádzajú zo SODB 2011 a 2021; počty detí v školách sú z CVTI SR k 15. septembru {schools["year"]}.</p>
</section>"""


def children_section(ages: list[int], schools: dict, slug_by_name: dict[str, str]) -> str:
    small, middle = sum(ages[:3]), sum(ages[3:6])
    rows = schools["series"]
    last = rows[-1]
    now_kg = sum(s["children"] for s in schools["kindergartens"])
    now_prim = sum(s["children"] for s in schools["primary"])
    top = max(ages[:15])
    kids = "".join(
        f'<li title="{a} r.: {num(n)}"><span class="plot"><i class="{"b" if a < 3 else "a"}" style="bottom:0;height:{n / top * 100:.1f}%"></i></span><span class="year">{a}</span></li>'
        for a, n in enumerate(ages[:15])
    )
    history = table(
        ["Jeseň", "Miesta", "Deti", "Žiadosti", "Zamietnuté žiadosti"],
        [
            [
                str(r["year"]),
                num(r["capacity"]),
                num(r["children"]),
                num(r["applied"]) if r["applied"] is not None else "–",
                num(r["refused"]),
            ]
            for r in reversed(rows)
        ],
    )
    by_dist_rows = [
        [
            f'<a href="mc/{slug_by_name[name]}/">{escape(name)}</a>' if name in slug_by_name else escape(name),
            str(info["kindergartens"]),
            num(info["kg_children"]),
            num(info["kg_capacity"]),
            num(info["kg_refused"]),
            str(info["primary"]),
            num(info["primary_children"]),
        ]
        for name, info in sorted(
            schools["by_district"].items(),
            key=lambda kv: -(kv[1]["kg_children"] + kv[1]["primary_children"]),
        )
    ]
    dist_table = table(
        ["Mestská časť", "MŠ", "Deti v MŠ", f"Kapacita MŠ ({last['year']})", f"Zamietnuté ({last['year']})", "ZŠ", "Žiaci v ZŠ"],
        by_dist_rows,
        "Škôlky a školy podľa mestských častí",
    )
    return f"""<section id="deti">
<h2>Deti, škôlky a školy</h2>
<p>V roku 2021 žilo v Bratislave {num(middle)} detí vo veku 3 až 5 rokov a {num(small)} detí mladších ako 3 roky.</p>
<p class="key"><span class="b">deti do 3 rokov</span><span class="a">staršie deti (3 až 14 rokov)</span></p>
<div class="chart low" role="img" aria-label="Počet obyvateľov Bratislavy vo veku 0 až 14 rokov v roku 2021"><ol>{kids}</ol></div>
<p class="note">Vek v rokoch, stav v roku 2021 (Open Data Bratislava).</p>
<h3>Miesta v materských školách</h3>
<p>Na jeseň {last["year"]} mali bratislavské materské školy spolu <strong>{num(last["capacity"])} miest</strong> a chodilo do nich {num(last["children"])} detí. Za predchádzajúci školský rok evidovali <strong>{num(last["refused"])} žiadostí zamietnutých</strong> pre nedostatok miesta. Nejde o počet detí bez škôlky: jedno dieťa môže mať žiadosti vo viacerých škôlkach a voľné miesta nemusia byť v rovnakej mestskej časti.</p>
<p class="key"><span class="b">miesta</span><span class="a">deti</span></p>
{kg_series_chart(rows, "Miesta a deti v bratislavských materských školách podľa roka.")}
{history}
<h3>Kde sú deti teraz</h3>
<p>K 15. septembru {schools["year"]} chodilo do {len(schools["kindergartens"])} materských škôl {num(now_kg)} detí a do {len(schools["primary"])} základných škôl {num(now_prim)} žiakov. Patria sem aj deti, ktoré do Bratislavy dochádzajú z okolia.</p>
{dist_table}
<p class="note">Zdroj: Centrum vedecko-technických informácií SR, <a href="https://skoly-obce.cvtisr.sk/data/materske-skoly/">Školy-obce</a> a <a href="https://www.cvtisr.sk/informacie-o-skolstve/registre/zoznamy-skol-a-skolskych-zariadeni">zoznamy škôl</a>. Údaje nezahŕňajú špeciálne školy.</p>
</section>"""


def render(data: dict, schools: dict, places: dict) -> str:
    updated = date.fromisoformat(data["updated"])
    stock = data["housing_stock"]
    flats_2011 = next(s["flats"] for s in stock if s["year"] == 2011)
    flats_2021 = next(s["flats"] for s in stock if s["year"] == 2021)
    flats_added = flats_2021 - flats_2011

    districts = data["districts"]
    slug_by_name = {d["name"]: d["slug"] for d in districts}
    pop_2011 = sum(d["residents_2011"] for d in districts)
    pop_2021 = sum(d["residents_2021"] for d in districts)
    pop_added = pop_2021 - pop_2011

    people = data["population"]
    total_moved = sum(p["moved"] for p in people if p["year"] >= 2011)
    last_school = schools["series"][-1]
    ages = data["ages"]
    city_flats = data["city_flats"]

    growth_bars = [
        (
            f'<a href="mc/{d["slug"]}/">{escape(d["name"])}</a>',
            d["flats_growth"],
            f"{signed(d['flats_growth'])} ({signed(pct_growth(d['flats_2011'], d['flats_2021']))}\u00a0%)",
        )
        for d in sorted(districts, key=lambda x: (-x["flats_growth"], x["name"]))
    ]

    stock_table = table(
        ["Rok sčítania", "Počet bytov", "Prírastok od predchádzajúceho"],
        [
            [
                str(s["year"]),
                num(s["flats"]),
                signed(s["flats"] - stock[i - 1]["flats"]) if i > 0 else "–",
            ]
            for i, s in enumerate(stock)
        ],
    )

    people_table = table(
        ["Rok", "Obyvatelia (31. 12.)", "Prisťahovaní", "Vysťahovaní", "Migračné saldo"],
        [
            [str(p["year"]), num(p["residents"]), num(p["arrived"]), num(p["left"]), signed(p["moved"])]
            for p in reversed(people)
        ],
    )

    city_flats_table = table(
        ["Objekt", "Byty"],
        [[escape(addr), num(cnt)] for addr, cnt in city_flats["rows"]],
        "Zoznam objektov vo vlastníctve hlavného mesta",
    )

    by_dist_schools = schools["by_district"]
    district_rows = []
    for d in districts:
        sc = by_dist_schools.get(d["name"], {})
        sc_kids = sc.get("kg_children", 0) + sc.get("primary_children", 0)
        f_pct = pct_growth(d["flats_2011"], d["flats_2021"])
        p_pct = pct_growth(d["residents_2011"], d["residents_2021"])
        district_rows.append(
            f'<tr data-name="{escape(d["name"])}">'
            f'<td><strong><a href="mc/{d["slug"]}/">{escape(d["name"])}</a></strong><span class="meta">{escape(d["okres"])}</span></td>'
            f'<td data-v="{d["residents_2021"]}">{num(d["residents_2021"])}</td>'
            f'<td data-v="{d["residents_growth"]}">{signed(d["residents_growth"])}<span class="meta">{signed(p_pct)}\u00a0%</span></td>'
            f'<td data-v="{d["flats_2021"]}">{num(d["flats_2021"])}</td>'
            f'<td data-v="{d["flats_growth"]}">{signed(d["flats_growth"])}<span class="meta">{signed(f_pct)}\u00a0%</span></td>'
            f'<td data-v="{d["mean_age_2021"]}">{dec(d["mean_age_2021"])}</td>'
            f'<td data-v="{sc_kids}">{num(sc_kids)}</td>'
            f"</tr>"
        )

    youngest = min(districts, key=lambda d: d["mean_age_2021"])
    oldest = max(districts, key=lambda d: d["mean_age_2021"])
    fastest_flats = max(districts, key=lambda d: pct_growth(d["flats_2011"], d["flats_2021"]))

    body = f"""<div class="wrap intro">
<h1>Bytov aj prihlásených obyvateľov pribúda</h1>
<p class="lead">Medzi sčítaniami v rokoch 2011 a 2021 pribudlo v 17 mestských častiach Bratislavy <strong>{num(flats_added)} bytov</strong> (+{pct_growth(flats_2011, flats_2021)}\u00a0%) a <strong>{num(pop_added)} obyvateľov</strong> s trvalým pobytom (+{pct_growth(pop_2011, pop_2021)}\u00a0%).</p>
<dl class="figures">
  <div><dt>nových bytov, 2011 až 2021</dt><dd>{num(flats_added)}</dd></div>
  <div><dt>obyvateľov v 17 mestských častiach (SODB 2021)</dt><dd>{num(pop_2021)}</dd></div>
  <div><dt>zamietnutých žiadostí v MŠ (jeseň {last_school["year"]})</dt><dd>{num(last_school["refused"])}</dd></div>
</dl>
<p class="note">V Bratislave spravuje stavebné úrady 17 samostatných mestských častí, preto mesto nezverejňuje jeden spoločný otvorený zoznam stavebných povolení. Prehľad preto stojí na otvorených dátach mesta za všetkých 17 mestských častí a na údajoch CVTI SR. Kliknutím na ktorúkoľvek mestskú časť otvoríte jej samostatný profil.</p>
</div>

<section>
<h2>Ako rastie bytový fond</h2>
<p>V roku 2021 mala Bratislava spolu <strong>{num(flats_2021)} bytov</strong>, kým v roku 2011 ich bolo {num(flats_2011)}. Absolútne najviac bytov pribudlo v Ružinove, Novom Meste a Petržalke; percentuálne najrýchlejšie rástla mestská časť {escape(fastest_flats["name"])} (+{pct_growth(fastest_flats["flats_2011"], fastest_flats["flats_2021"])}\u00a0%).</p>
{stock_chart(stock)}
{stock_table}
<h3>Prírastok bytov podľa mestských častí (2011 až 2021)</h3>
{bars(growth_bars)}
<p class="note">Zdroj: Open Data Bratislava – Vývoj bytového fondu v obciach BSK (SODB 1980–2021, bez výhľadov na roky 2031–2051).</p>
</section>

<section>
<h2>Koľko bytov vlastní hlavné mesto</h2>
<p>V otvorenom zozname majetku k {day(date.fromisoformat(city_flats["date"]))} evidovalo hlavné mesto priamo vo svojej správe (nezverené mestským častiam) <strong>{num(city_flats["total"])} bytov</strong> v {city_flats["buildings"]} objektoch. Ďalšie vyše tisícky obecných bytov spravujú samostatne jednotlivé mestské časti a od roku 2025 pribudli aj nové mestské nájomné byty (napr. Muchovo námestie).</p>
{city_flats_table}
<p class="note">Zdroj: Open Data Bratislava – Objekty a byty vo vlastníctve Hlavného mesta SR Bratislavy nezverené do správy MČ.</p>
</section>

<section>
<h2>Ako sa mení počet obyvateľov</h2>
<p>Medzi rokmi 2011 a 2021 získala Bratislava sťahovaním spolu <strong>{signed(total_moved)} obyvateľov</strong>. Výrazný skok v celkovom počte medzi rokmi 2010/2011 a 2020/2021 spôsobuje najmä spresnenie po sčítaniach obyvateľov.</p>
<p class="key"><span class="a">prisťahovaní mínus odsťahovaní</span></p>
{migration_chart(people)}
<p class="note">Stĺpec pod čiarou znamená, že sa viac ľudí odsťahovalo, ako prisťahovalo. Údaje za roky 2000–2021 (Open Data Bratislava).</p>
{people_table}
</section>

<section>
<h2>Koľko rokov majú Bratislavčania</h2>
<p>V roku 2021 bolo v Bratislave {num(sum(ages[:3]))} detí do 3 rokov, {num(sum(ages[3:6]))} detí vo veku 3 až 5 rokov a {num(sum(ages[65:]))} ľudí vo veku 65 a viac rokov ({share(sum(ages[65:]), sum(ages))}\u00a0% obyvateľov). Najnižší priemerný vek mala mestská časť {escape(youngest["name"])} ({dec(youngest["mean_age_2021"])} r.), najvyšší {escape(oldest["name"])} ({dec(oldest["mean_age_2021"])} r.).</p>
{ages_chart(ages)}
</section>

{children_section(ages, schools, slug_by_name)}

{map_section(data, schools, places)}

<section>
<h2>Vaša mestská časť</h2>
<form id="casti" role="search">
  <label>Názov mestskej časti <input name="q" type="search" autocomplete="off" placeholder="Napr. Petržalka, Ružinov…"></label>
  <label>Zoradiť <select name="zoradit">
    <option value="1">Najviac obyvateľov</option>
    <option value="4">Najviac nových bytov (2011–2021)</option>
    <option value="2">Najvyšší prírastok obyvateľov</option>
    <option value="3">Najviac bytov spolu</option>
    <option value="5">Najvyšší priemerný vek</option>
    <option value="6">Najviac detí v MŠ a ZŠ</option>
    <option value="0">Podľa názvu</option>
  </select></label>
</form>
<p id="pocet" aria-live="polite">17 mestských častí</p>
<div class="scroll">
<table class="districts">
<thead><tr><th>Mestská časť</th><th>Obyvatelia (2021)</th><th>Zmena 2011–2021</th><th>Byty (2021)</th><th>Nové byty 2011–2021</th><th>Priem. vek</th><th>Deti MŠ+ZŠ ({schools["year"]})</th></tr></thead>
<tbody id="zoznam">{"".join(district_rows)}</tbody>
</table>
</div>
<p class="note">Kliknutím na názov mestskej časti otvoríte jej detailnú stránku. Údaje o obyvateľoch, bytoch a priemernom veku sú zo SODB 2011 a 2021; počty detí v MŠ a ZŠ sú za školský rok {schools["year"]}/{str(schools["year"] + 1)[2:]} z CVTI SR.</p>
</section>

<section id="metodika" class="text">
<h2>Ako údaje čítať</h2>
<ul>
  <li><strong>Prečo 17 mestských častí a nie ulice.</strong> Na rozdiel od menších miest Bratislava z dôvodu ochrany osobných údajov nezverejňuje priebežné počty obyvateľov po uliciach. Stavebné úrady zároveň vedie 17 samostatných mestských častí bez jednotného otvoreného exportu povolení a kolaudácií.</li>
  <li><strong>Bytový fond.</strong> Počty bytov za roky 1980–2021 pochádzajú zo Sčítaní obyvateľov, domov a bytov (SODB) publikovaných na portáli Open Data Bratislava. Výhľadové scenáre na roky 2031–2051 do grafov nezahŕňame.</li>
  <li><strong>Obyvatelia.</strong> Ide o obyvateľov s trvalým pobytom. Reálny počet ľudí žijúcich v Bratislave bez prihláseného trvalého pobytu je vyšší.</li>
  <li><strong>Škôlky a školy.</strong> Ročné kapacity a zamietnuté žiadosti v MŠ pochádzajú z portálu Školy-obce (CVTI SR) ako súčet za všetkých 17 mestských častí.</li>
</ul>
</section>"""

    return page_shell(
        "Byty a obyvatelia Bratislavy",
        "Koľko bytov a obyvateľov pribudlo v 17 mestských častiach Bratislavy a ako sa mesto mení.",
        body,
        updated,
        prefix="",
        scripts=("districts.js", "map.js"),
    )


def render_district(d: dict, data: dict, schools: dict, places: dict) -> str:
    updated = date.fromisoformat(data["updated"])
    districts = data["districts"]
    city_pop_2021 = sum(x["residents_2021"] for x in districts)
    city_pop_2011 = sum(x["residents_2011"] for x in districts)
    city_flats_2021 = sum(x["flats_2021"] for x in districts)
    city_flats_2011 = sum(x["flats_2011"] for x in districts)

    f_pct = pct_growth(d["flats_2011"], d["flats_2021"])
    p_pct = pct_growth(d["residents_2011"], d["residents_2021"])
    city_f_pct = pct_growth(city_flats_2011, city_flats_2021)
    city_p_pct = pct_growth(city_pop_2011, city_pop_2021)
    per_flat = d["residents_2021"] / d["flats_2021"] if d["flats_2021"] else 0.0
    city_per_flat = city_pop_2021 / city_flats_2021 if city_flats_2021 else 0.0
    age_delta = d["mean_age_2021"] - d["mean_age_2000"]

    pop_rank = next(i for i, x in enumerate(sorted(districts, key=lambda r: -r["residents_2021"]), 1) if x["code"] == d["code"])
    age_rank = next(i for i, x in enumerate(sorted(districts, key=lambda r: r["mean_age_2021"]), 1) if x["code"] == d["code"])

    sc = schools["by_district"].get(d["name"], {})
    sc_series = schools.get("series_by_district", {}).get(d["name"], [])
    sc_kids = sc.get("kg_children", 0) + sc.get("primary_children", 0)
    last_kg = sc_series[-1] if sc_series else None

    kgs = [s for s in schools["kindergartens"] if s["district"] == d["name"]]
    prims = [s for s in schools["primary"] if s["district"] == d["name"]]

    flats_series = d.get("flats_series") or [{"year": 2011, "flats": d["flats_2011"]}, {"year": 2021, "flats": d["flats_2021"]}]
    pop_series = d.get("pop_series") or [{"year": 2011, "residents": d["residents_2011"]}, {"year": 2021, "residents": d["residents_2021"]}]

    flats_table = table(
        ["Rok sčítania", "Byty", "Prírastok od predchádzajúceho"],
        [
            [
                str(s["year"]),
                num(s["flats"]),
                signed(s["flats"] - flats_series[i - 1]["flats"]) if i > 0 else "–",
            ]
            for i, s in enumerate(flats_series)
        ],
    )
    pop_table = table(
        ["Rok sčítania", "Obyvatelia", "Zmena od predchádzajúceho"],
        [
            [
                str(s["year"]),
                num(s["residents"]),
                signed(s["residents"] - pop_series[i - 1]["residents"]) if i > 0 else "–",
            ]
            for i, s in enumerate(pop_series)
        ],
    )

    kg_block = ""
    if sc_series:
        kg_history = table(
            ["Jeseň", "Miesta", "Deti", "Žiadosti", "Zamietnuté žiadosti"],
            [
                [
                    str(r["year"]),
                    num(r["capacity"] or 0),
                    num(r["children"] or 0),
                    num(r["applied"]) if r.get("applied") is not None else "–",
                    num(r["refused"] or 0),
                ]
                for r in reversed(sc_series)
            ],
        )
        kg_block = f"""<h3>Miesta v materských školách</h3>
<p>Na jeseň {last_kg["year"]} mali materské školy v mestskej časti {escape(d["name"])} spolu <strong>{num(last_kg["capacity"] or 0)} miest</strong> a navštevovalo ich {num(last_kg["children"] or 0)} detí. Evidovali <strong>{num(last_kg["refused"] or 0)} zamietnutých žiadostí</strong> pre nedostatok miesta.</p>
<p class="key"><span class="b">miesta</span><span class="a">deti</span></p>
{kg_series_chart(sc_series, f"Miesta a deti v materských školách v mestskej časti {d['name']} podľa roka.")}
{kg_history}"""

    school_rows = [
        [f"MŠ {escape(s['address'])}", escape(s["founder"]), num(s["children"])] for s in kgs
    ] + [
        [f"ZŠ {escape(s['address'])}", escape(s["founder"]), num(s["children"])] for s in prims
    ]
    schools_list_html = (
        table(["Škola", "Zriaďovateľ", "Deti / žiaci"], school_rows, "Zoznam škôlok a škôl", open_by_default=len(school_rows) <= 15)
        if school_rows
        else "<p>V evidencii CVTI SR nie je v tejto mestskej časti uvedená žiadna bežná MŠ ani ZŠ.</p>"
    )

    # Locator SVG: all 17 districts, current highlighted, others clickable
    loc_paths = []
    for other in districts:
        geom = places["districts"].get(other["code"])
        if not geom:
            continue
        if other["code"] == d["code"]:
            loc_paths.append(f'<path class="loc-active" d="{geom["d"]}"><title>{escape(other["name"])}</title></path>')
        else:
            loc_paths.append(
                f'<a href="../{other["slug"]}/"><path class="loc-other" d="{geom["d"]}"><title>{escape(other["name"])}</title></path></a>'
            )
    current_attr = ' aria-current="page"'
    other_links = "".join(
        f'<li><a href="../{o["slug"]}/"{current_attr if o["code"] == d["code"] else ""}>{escape(o["name"])}</a></li>'
        for o in sorted(districts, key=lambda x: x["name"])
    )

    body = f"""<div class="wrap intro">
<p class="crumb"><a href="../../index.html">← Všetky mestské časti Bratislavy</a> · {escape(d["okres"])}</p>
<h1>{escape(d["name"])}</h1>
<p class="lead">V roku 2021 mala mestská časť <strong>{num(d["residents_2021"])} obyvateľov</strong> ({dec(d["residents_2021"] / city_pop_2021 * 100)}\u00a0% Bratislavy, {pop_rank}. najľudnatejšia zo 17 častí) a <strong>{num(d["flats_2021"])} bytov</strong>. Medzi rokmi 2011 a 2021 tu pribudlo {num(d["flats_growth"])} bytov ({signed(f_pct)}\u00a0%, Bratislava +{city_f_pct}\u00a0%).</p>
<dl class="figures">
  <div><dt>obyvateľov v roku 2021 ({signed(d["residents_growth"])}, {signed(p_pct)}\u00a0%)</dt><dd>{num(d["residents_2021"])}</dd></div>
  <div><dt>nových bytov, 2011 až 2021 ({signed(f_pct)}\u00a0%)</dt><dd>{num(d["flats_growth"])}</dd></div>
  <div><dt>detí v MŠ a ZŠ (jeseň {schools["year"]})</dt><dd>{num(sc_kids)}</dd></div>
</dl>
</div>

<section>
<h2>Bytový fond</h2>
<p>Počet bytov v mestskej časti {escape(d["name"])} vzrástol z {num(d["flats_2011"])} v roku 2011 na <strong>{num(d["flats_2021"])} v roku 2021</strong>. Na jeden byt tu v roku 2021 pripadalo v priemere <strong>{dec(per_flat, 2)} obyvateľa</strong> (priemer Bratislavy je {dec(city_per_flat, 2)}).</p>
{stock_chart(flats_series, f"Počet bytov v mestskej časti {d['name']} podľa sčítaní.")}
{flats_table}
</section>

<section>
<h2>Obyvatelia a vek</h2>
<p>Medzi sčítaniami 2011 a 2021 pribudlo v mestskej časti <strong>{signed(d["residents_growth"])} obyvateľov</strong> ({signed(p_pct)}\u00a0%, priemer Bratislavy +{city_p_pct}\u00a0%). Priemerný vek obyvateľov bol v roku 2021 <strong>{dec(d["mean_age_2021"])} roka</strong> ({age_rank}. najmladšia zo 17 mestských častí), oproti roku 2000 ({dec(d["mean_age_2000"])} r.) sa zmenil o {"+" if age_delta > 0 else "−" if age_delta < 0 else ""}{dec(abs(age_delta))} roka.</p>
{pop_series_chart(pop_series, f"Počet obyvateľov v mestskej časti {d['name']} podľa sčítaní.")}
{pop_table}
</section>

<section>
<h2>Škôlky a školy</h2>
<p>K 15. septembru {schools["year"]} bolo v mestskej časti {escape(d["name"])} <strong>{len(kgs)} materských škôl</strong> ({num(sc.get("kg_children", 0))} detí) a <strong>{len(prims)} základných škôl</strong> ({num(sc.get("primary_children", 0))} žiakov).</p>
{kg_block}
<h3>Zoznam škôlok a škôl ({schools["year"]})</h3>
{schools_list_html}
<p class="note">Zdroj: CVTI SR (<a href="https://skoly-obce.cvtisr.sk/data/materske-skoly/">Školy-obce</a> a zoznamy škôl). Nezahrňuje špeciálne školy.</p>
</section>

<section>
<h2>Poloha a ostatné mestské časti</h2>
<div class="locator-grid">
  <div class="locator">
    <svg viewBox="0 0 {places['width']} {places['height']}" role="img" aria-label="Poloha mestskej časti {escape(d['name'])} v Bratislave">
      {"".join(loc_paths)}
    </svg>
  </div>
  <ul class="district-links">{other_links}</ul>
</div>
</section>"""

    return page_shell(
        f"{d['name']} – Byty a obyvatelia Bratislavy",
        f"Byty, obyvatelia, priemerný vek a školy v mestskej časti Bratislava – {d['name']}.",
        body,
        updated,
        prefix="../../",
    )


def main() -> None:
    load = lambda name: json.loads((ROOT / "data" / f"{name}.json").read_text("utf-8"))
    data, schools, places = load("housing"), load("schools"), load("map")
    site = ROOT / "site"
    (site / "index.html").write_text(render(data, schools, places), encoding="utf-8")
    for d in data["districts"]:
        out_dir = site / "mc" / d["slug"]
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "index.html").write_text(render_district(d, data, schools, places), encoding="utf-8")
    print(f"site/index.html and {len(data['districts'])} district pages written")


if __name__ == "__main__":
    main()
