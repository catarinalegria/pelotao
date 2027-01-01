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
        "teams": {},
    }
    data["news"] = {"n1": {"title": "Old", "sourceUrl": "https://x/old", "order": 0}}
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

    def test_route_added_then_only_completed(self):
        self.store.races["c-x"]["editions"]["2027"].update({"from": "03-07", "to": "03-08"})
        head = "<tr><th>Stage</th><th>Date</th><th>Course</th><th>Distance</th><th colspan=2>Type</th></tr>"
        row = lambda n, d, km, kind: f"<tr><th>{n}</th><td>{d} March</td><td>A to B (Spain)</td><td>{km} km (1 mi)</td><td><img></td><td>{kind}</td></tr>"
        page = f"<table><caption>Stage characteristics</caption>{head}{row(1, 7, '171.2', 'Flat stage')}{row(2, 8, '1,140', 'Medium mountain stage')}</table>"
        day = datetime.date(2027, 2, 1)
        self.store.stages["typed"] = {"race": "c-x", "year": 2027, "n": 1, "name": "Typed", "km": 170, "type": ""}
        saved, _ = u.routes(self.store, day, lambda t: page)
        self.assertEqual(saved, ["X 2027 route (2 stages)"])
        typed, new = self.store.stages["typed"], self.store.stages["x-2027-2"]
        self.assertEqual((typed["name"], typed["km"], typed["type"]), ("Typed", 170, "Flat"))
        self.assertEqual((new["name"], new["km"], new["type"], new["date"]), ("A – B", 1140.0, "Hilly", "8 Mar"))
        self.assertEqual(u.routes(self.store, day, lambda t: page), ([], []))

    def test_route_from_wrong_dates_is_refused(self):
        self.store.races["c-x"]["editions"]["2027"].update({"from": "03-07", "to": "03-08"})
        head = "<tr><th>Stage</th><th>Date</th><th>Route</th><th>Distance</th></tr>"
        rows = "".join(f"<tr><th>{n}</th><td>{n} May</td><td>A to B</td><td>10 km</td></tr>" for n in (1, 2))
        saved, skipped = u.routes(self.store, datetime.date(2027, 2, 1), lambda t: f"<table>{head}{rows}</table>")
        self.assertEqual((saved, self.store.stages), ([], {}))
        self.assertTrue(skipped)

    def test_news(self):
        def item(title, link, date="Wed, 20 Jan 2027 10:00:00 +0000"):
            return f"<item><title>{title}</title><link>{link}</link><pubDate>{date}</pubDate></item>"
        self.store.riders["r-long"] = {"name": "Longname Rider"}
        feed = ("<rss><channel>" + item("Longname Rider wins", "https://x/1") + item("Longname Rider wins women's race", "https://x/2")
                + item("Nobody we know", "https://x/3") + item("Longname Rider old", "https://x/4", "Fri, 01 Jan 2027 10:00:00 +0000")
                + item("Longname Rider bad link", "javascript:alert(1)") + "</channel></rss>").encode()
        day = datetime.date(2027, 1, 20)
        saved, _ = u.news(self.store, day, lambda url: feed)
        self.assertEqual(saved, ["News: Longname Rider wins"])
        self.assertEqual([n["title"] for n in self.store.news.values()], ["Longname Rider wins", "Old"])
        self.assertEqual(u.news(self.store, day, lambda url: feed), ([], []))
        self.assertIn("could not read", u.news(self.store, day, lambda url: b"<html>")[1][0])

    def test_grand_tour_startlist(self):
        key = "c-tour-de-france"
        self.store.races[key] = {"name": "Tour", "editions": {"2027": {"from": "07-02", "to": "07-25", "startlist": []}}}
        self.store.wikipedia[key] = "Tour_de_France"
        names = [f"Start Rider{i}" for i in range(184)]
        self.store.known.update({u.fold(n): u.rider_id(n) for n in names[:60]})
        self.store.riders.update({u.rider_id(n): {"name": n} for n in names[:60]})
        row = lambda i: f"<tr><td>{i + 1}</td><td>{names[i]} ‡</td><td><img> Portugal</td><td>Team {i // 8}</td></tr>"
        page = lambda count: "<table><caption>By starting number</caption><tr><th>No.</th><th>Name</th><th>Nationality</th><th>Team</th></tr>" + "".join(map(row, range(count))) + "</table>"
        day = datetime.date(2027, 6, 25)
        self.assertEqual(u.startlists(self.store, datetime.date(2027, 5, 1), lambda t: page(184)), ([], []))
        self.assertIn("incomplete", u.startlists(self.store, day, lambda t: page(40))[1][0])
        saved, _ = u.startlists(self.store, day, lambda t: page(184))
        self.assertEqual(saved, ["Tour 2027 startlist (184 riders)"])
        edition = self.store.races[key]["editions"]["2027"]
        self.assertEqual((len(edition["startlist"]), edition["startlist_full"]), (23, True))
        self.assertEqual(self.store.riders["r-start-rider100"]["nat"], "POR")
        self.assertEqual(u.startlists(self.store, day, lambda t: page(184)), ([], []))


if __name__ == "__main__":
    unittest.main()
