# Byty a obyvatelia Bratislavy

A static page about housing, residents, and schools across the 17 city districts
(*mestské časti*) of Bratislava, built from
[Open Data Bratislava](https://data.bratislava.sk/) (CC BY 4.0),
[CVTI SR](https://skoly-obce.cvtisr.sk/), and OpenStreetMap (ODbL).

Adapted from `trnava-byvanie` for Bratislava's 17-district structure.

## Usage

You need Python 3.11 or newer. `schools.py` and `map.py` also use
[uv](https://docs.astral.sh/uv/).

```bash
python scripts/update.py          # download Bratislava open data -> data/housing.json
uv run scripts/schools.py 2026    # download CVTI school & kindergarten data -> data/schools.json
uv run scripts/map.py             # download 17 district boundaries -> data/map.json
python scripts/build.py           # render site/index.html and 17 site/mc/<slug>/index.html pages
python -m unittest discover tests
python -m http.server -d site
```

`update.py` validates row counts and totals before replacing `data/housing.json`.
Use `--stored` to recompute from `data/raw/` without downloading.

## Differences from `trnava-byvanie`

- **17 city districts instead of streets:** Bratislava does not publish live
  per-street resident demographics (GDPR), and building offices are split across
  the 17 city districts with no unified open export of permits/approvals.
- **Map:** Uses the official 17 district polygons (`Mestská_časť_1`) as an
  interactive choropleth with 4 modes (housing growth, population growth, mean
  age, and kindergarten/primary school children).

## Design

`site/samosprava.css`, `site/theme.js`, `site/report.js`, `site/logo/` and the fonts are shared
from the [design repository](https://github.com/samosprava-v-datach/design).
`site/style.css` holds only what this page adds.
