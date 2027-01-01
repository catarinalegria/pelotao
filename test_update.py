"""Offline tests for update.py, using hand-made pages: python test_update.py"""
import datetime, json, pathlib, tempfile, unittest
import update as u

RIDERS = [f"Rider {c}" for c in "ABCDEFGHIJ"]


def table(caption, names=RIDERS):
    rows = "".join(
        f'<tr><th>{i}</th><td><span><img src="f.png"></span> <a>{n}</a> (<abbr>POR</abbr>)<sup>[1]</sup></td>'
        f'<td><a>Team X</a></td><td><span style="display:none">0001</span>+ {i}"</td></tr>'
        for i, n in enumerate(names, 1))
    return f"<table><caption>{caption}<sup>[2]</sup></caption><tr><th>Rank</th><th>Rider</th><th>Team</th><th>Time</th></tr>{rows}</table>"


def store(tmp):
    data = {
        "races": {"c-x": {"name": "X", "editions": {"2027": {"from": "01-19", "to": "01-20"}}}},
        "riders": {u.rider_id(n): {"name": n} for n in RIDERS},
        "stages": {},
        "wikipedia": {"c-x": "X_Race"},
    }
    for name, value in data.items():
        (tmp / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
    return u.Store(tmp)


PAGE = (table("Stage 1 Result") + table("General classification after Stage 1") + table("Stage 2 Result")
        + table("Final general classification (1–10)") + table("Final points classification (1–10)"))


class Tests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = store(pathlib.Path(self.dir.name))

    def tearDown(self):
        self.dir.cleanup()

    def run_on(self, html, day):
        return u.update(self.store, datetime.date(2027, 1, day), lambda title: html)

    def test_parses_cells(self):
        row = u.parse(table("Stage 1 Result"), 1)["stages"][1][0]
        self.assertEqual(row, {"pos": 1, "name": "Rider A", "nat": "POR", "team": "Team X", "gap": "+1″"})

    def test_full_race(self):
        saved, skipped = self.run_on(PAGE, 21)
        self.assertEqual(saved, ["X 2027 stage 1", "X 2027 stage 2", "X 2027 final"])
        self.assertEqual(skipped, [])
        self.assertEqual(self.store.races["c-x"]["editions"]["2027"]["jerseys"], [{"title": "Points", "rider": "r-rider-a"}])

    def test_no_final_while_racing(self):
        self.run_on(table("Stage 1 Result") + table("General classification after Stage 1"), 20)
        self.assertNotIn("gc", self.store.races["c-x"]["editions"]["2027"])

    def test_rejects_short_table(self):
        saved, skipped = self.run_on(table("Stage 1 Result", RIDERS[:7]), 20)
        self.assertEqual(saved, [])
        self.assertIn("places 1 to 10", skipped[0])

    def test_rejects_unknown_field(self):
        saved, _ = self.run_on(table("Stage 1 Result", [f"Other {n}" for n in RIDERS]), 20)
        self.assertEqual(saved, [])
        self.assertEqual(len(self.store.riders), 10)

    def test_never_overwrites(self):
        self.run_on(PAGE, 21)
        before = json.dumps(self.store.stages)
        self.run_on(table("Stage 1 Result", RIDERS[::-1]), 21)
        self.assertEqual(json.dumps(self.store.stages), before)

    def test_other_spelling_and_result_captions(self):
        self.store.known[u.fold("Ridr A")] = "r-rider-a"  # an "aka" entry
        points = '<h3>Points classification</h3>' + table("Result", ["Ridr A"] + RIDERS[1:])
        saved, _ = self.run_on(PAGE.split(table("Final points classification (1–10)"))[0] + points, 21)
        self.assertEqual(self.store.races["c-x"]["editions"]["2027"]["jerseys"], [{"title": "Points", "rider": "r-rider-a"}])
        self.assertEqual(len(self.store.riders), 10)

    def test_flags_possible_duplicate(self):
        _, notes = self.run_on(table("Stage 1 Result", ["Roberto A"] + RIDERS[1:]), 20)
        self.assertTrue(any("may be the same person as Rider A" in n for n in notes), notes)

    def test_missing_page_and_errors(self):
        self.assertEqual(self.run_on(None, 20), ([], []))

        def boom(title):
            raise OSError("429")
        _, skipped = u.update(self.store, datetime.date(2027, 1, 20), boom)
        self.assertIn("could not fetch", skipped[0])


if __name__ == "__main__":
    unittest.main()
