import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build
import update


class Helpers(unittest.TestCase):
    def test_district_key_normalises_prefixes_and_diacritics(self):
        for raw, expected in (
            ("Bratislava - mestská časť Staré Mesto", "stare mesto"),
            ("Bratislava - Nové Mesto", "nove mesto"),
            ("Podunajské Biskupice", "podunajske biskupice"),
        ):
            self.assertEqual(update.district_key(raw), expected)

    def test_mojibake_fix_restores_slovak_diacritics(self):
        self.assertEqual(update.fix_mojibake("Hany Melièkovej 11/A,B,C"), "Hany Meličkovej 11/A,B,C")
        self.assertEqual(update.fix_mojibake("Kopèianska 88"), "Kopčianska 88")
        self.assertEqual(update.fix_mojibake("Rezedova 3"), "Rezedova 3")

    def test_slugify_generates_url_safe_district_slugs(self):
        self.assertEqual(update.slugify("Staré Mesto"), "stare-mesto")
        self.assertEqual(update.slugify("Devínska Nová Ves"), "devinska-nova-ves")
        self.assertEqual(update.slugify("Čunovo"), "cunovo")


class Aggregation(unittest.TestCase):
    def test_ages_2021_combines_negative_men_and_positive_women(self):
        rows = [
            {"POHLAVIE": "muži", "VEK": "0", "POCET_OBYVATELOV": "-100"},
            {"POHLAVIE": "ženy", "VEK": "0", "POCET_OBYVATELOV": "95,5"},
            {"POHLAVIE": "muži", "VEK": "1", "POCET_OBYVATELOV": "-50"},
        ]
        self.assertEqual(update.ages_2021(rows), [196, 50])

    def test_city_owned_flats_skips_summary_row(self):
        rows = [
            {"Objekty_vo_vlastníctve": "Rezedova 3", "Počet_bytov": 193},
            {"Objekty_vo_vlastníctve": "Spolu", "Počet_bytov": 193},
        ]
        found = update.city_owned_flats(rows)
        self.assertEqual(found["total"], 193)
        self.assertEqual(found["buildings"], 1)

    def test_housing_stock_excludes_future_projections(self):
        rows = [
            {"OBEC": "Bratislava - Staré Mesto", "ROK": "2011", "POCET_BYTOV": "22000"},
            {"OBEC": "Bratislava - Staré Mesto", "ROK": "2021", "POCET_BYTOV": "28000"},
            {"OBEC": "Bratislava - Staré Mesto", "ROK": "2051", "POCET_BYTOV": "35000"},
        ]
        series, by_dist = update.housing_stock_series(rows)
        self.assertEqual(series, [{"year": 2011, "flats": 22000}, {"year": 2021, "flats": 28000}])
        self.assertNotIn(2051, by_dist["stare mesto"])


class Validation(unittest.TestCase):
    def test_check_rejects_wrong_district_count_or_shrinking_rows(self):
        good = {
            "districts": [{"name": f"D{i}", "residents_2021": 28000, "mean_age_2021": 42.0} for i in range(17)],
            "ages": [476000],
            "housing_stock": [{"year": 2021, "flats": 248000}],
            "rows": {"districts": 17},
        }
        update.check(good, {"rows": {"districts": 17}})
        with self.assertRaises(update.Rejected):
            update.check(good | {"districts": good["districts"][:16]}, None)
        with self.assertRaises(update.Rejected):
            update.check(good, {"rows": {"districts": 20}})


class Render(unittest.TestCase):
    def test_render_escapes_html_and_includes_17_district_elements(self):
        data = {
            "updated": "2026-12-25",
            "population": [{"year": 2011, "residents": 413000, "arrived": 6000, "left": 5000, "moved": 1000, "change": 0}],
            "housing_stock": [{"year": 2011, "flats": 196910}, {"year": 2021, "flats": 248199}],
            "ages": [5000] * 90,
            "districts": [{
                "code": "528595",
                "slug": "stare-mesto",
                "name": "Staré Mesto <b>",
                "okres": "Bratislava I",
                "residents_2011": 38655,
                "residents_2021": 46080,
                "residents_growth": 7425,
                "pop_series": [{"year": 2011, "residents": 38655}, {"year": 2021, "residents": 46080}],
                "flats_2011": 22287,
                "flats_2021": 28248,
                "flats_growth": 5961,
                "flats_series": [{"year": 2011, "flats": 22287}, {"year": 2021, "flats": 28248}],
                "mean_age_2000": 43.26,
                "mean_age_2021": 43.66,
            }],
            "city_flats": {"date": "2020-09-30", "total": 10, "buildings": 1, "rows": [["Ulica <1>", 10]]},
        }
        schools = {
            "year": 2026,
            "series": [{"year": 2025, "capacity": 19000, "children": 17000, "applied": 11000, "refused": 3655}],
            "series_by_district": {
                "Staré Mesto <b>": [{"year": 2025, "capacity": 60, "children": 50, "applied": 40, "refused": 10}]
            },
            "kindergartens": [{"district": "Staré Mesto <b>", "address": "A 1", "founder": "mestská", "children": 50}],
            "primary": [{"district": "Staré Mesto <b>", "address": "B 2", "founder": "mestská", "children": 300}],
            "by_district": {
                "Staré Mesto <b>": {
                    "kindergartens": 1, "kg_children": 50, "kg_capacity": 60, "kg_refused": 10,
                    "primary": 1, "primary_children": 300,
                }
            },
        }
        places = {
            "width": 1000,
            "height": 1100,
            "water": "",
            "districts": {"528595": {"name": "Staré Mesto <b>", "d": "M0 0L10 0L10 10Z", "label": [5, 5]}},
        }
        html = build.render(data, schools, places)
        self.assertIn("Staré Mesto &lt;b&gt;", html)
        self.assertNotIn("Staré Mesto <b>", html)
        self.assertIn("Ulica &lt;1&gt;", html)
        self.assertIn("51\u00a0289 bytov", html)
        self.assertIn("3\u00a0655 žiadostí zamietnutých", html)
        self.assertIn('href="mc/stare-mesto/"', html)

        detail = build.render_district(data["districts"][0], data, schools, places)
        self.assertIn("<h1>Staré Mesto &lt;b&gt;</h1>", detail)
        self.assertIn("MŠ A 1", detail)
        self.assertIn("ZŠ B 2", detail)
        self.assertIn('href="../../index.html"', detail)


if __name__ == "__main__":
    unittest.main()
