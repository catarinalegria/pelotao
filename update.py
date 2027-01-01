"""Daily data update: fills in results of the current season from Wikipedia.

Only empty results are filled; nothing already stored is changed. A table is
saved only if it passes the checks in `check`, otherwise it is reported.

    python update.py                  # what the daily job runs
    python update.py --backtest 2026  # compare Wikipedia with stored results, writes nothing
"""
import datetime, json, pathlib, re, sys, time, unicodedata, urllib.parse, urllib.request
from html.parser import HTMLParser

DATA = pathlib.Path(__file__).parent / "data"
AGENT = "PelotaoBot/0.1 (https://github.com/catarinalegria/pelotao)"
GRAND_TOURS = ("c-giro-d-italia", "c-tour-de-france", "c-vuelta-a-espana")
JERSEYS = (("points classification", "Points"), ("mountains classification", "Mountains"),
           ("young rider classification", "Young rider"))


class Tables(HTMLParser):
    """Collects every table as (caption or preceding heading, rows of cell texts)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.stack, self.heading, self.buf, self.skip = [], [], "", None, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        hidden = tag in ("sup", "style") or "display:none" in (a.get("style") or "").replace(" ", "")
        if self.skip or hidden:
            if tag not in ("br", "img", "hr", "meta", "link", "input"):
                self.skip += 1
            return
        if tag == "table":
            self.stack.append({"title": self.heading, "section": self.heading, "rows": []})
        elif tag == "tr" and self.stack:
            self.stack[-1]["rows"].append([])
        elif tag in ("td", "th", "caption", "h2", "h3", "h4"):
            self.buf = []

    def handle_endtag(self, tag):
        if self.skip:
            self.skip -= 1
            return
        if tag == "table" and self.stack:
            self.tables.append(self.stack.pop())
        elif tag in ("td", "th", "caption", "h2", "h3", "h4") and self.buf is not None:
            text = " ".join("".join(self.buf).split())
            if tag in ("td", "th"):
                if self.stack and self.stack[-1]["rows"]:
                    self.stack[-1]["rows"][-1].append(text)
            elif tag == "caption" and self.stack:
                self.stack[-1]["title"] = text
            else:
                self.heading = text
            self.buf = None

    def handle_data(self, data):
        if self.buf is not None and not self.skip:
            self.buf.append(data)


def tables(html):
    p = Tables()
    p.feed(html)
    return p.tables


def ranking(table):
    """Rows of a rider classification as dicts, or None if it is not one."""
    rows = [r for r in table["rows"] if r]
    if len(rows) < 2:
        return None
    head = [c.lower() for c in rows[0]]
    if "rider" not in head or "team" not in head:
        return None
    rider, team = head.index("rider"), head.index("team")
    out = []
    for r in rows[1:]:
        if len(r) != len(head) or not r[0].rstrip(".").isdigit():
            continue
        m = re.search(r"\(\s*([A-Z]{3})\s*\)", r[rider])
        name = re.sub(r"\(\s*[A-Z]{3}\s*\)", "", r[rider]).strip(" *†‡#")
        time_ = r[-1].replace("'", "′").replace('"', "″")
        out.append({"pos": int(r[0].rstrip(".")), "name": name, "nat": m[1] if m else "",
                    "team": r[team], "gap": re.sub(r"′(?=\d)", "′ ", re.sub(r"^\+\s*", "+", time_))})
    return out


def parse(html, last_stage=None):
    """{'stages': {n: rows}, 'gc': rows, 'jerseys': {title: rows}} from one page."""
    found = {"stages": {}, "gc": None, "jerseys": {}}
    for t in tables(html):
        title, rows = t["title"].lower(), ranking(t)
        # standings copied in from another page are all captioned "Result"; the heading says which is which
        if title.strip() == "result" and "classification" in t["section"].lower():
            title = t["section"].lower()
        if not rows:
            continue
        rows = [r for r in rows if r["pos"] <= 10]
        stage = re.match(r"stage (\d+) result", title)
        if stage or title.startswith("prologue result"):
            found["stages"][int(stage[1]) if stage else 0] = rows
            continue
        after = re.search(r"after (?:stage )?(\d+)", title)
        if after and int(after[1]) != last_stage:
            continue  # standings part-way through the race
        if "general classification" in title or (last_stage is None and re.match(r"result\b", title)):
            found["gc"] = rows
        for words, label in JERSEYS:
            if words in title:
                found["jerseys"][label] = rows
    return found


def fold(name):
    name = name.replace("ø", "o").replace("Ø", "O").replace("ł", "l").replace("æ", "ae")
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())


def rider_id(name):
    plain = re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFD", name)).lower()
    return "r-" + re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def check(rows, known):
    """Why a table must not be saved, or None."""
    if [r["pos"] for r in rows] != list(range(1, 11)):
        return "not exactly places 1 to 10"
    if len({fold(r["name"]) for r in rows}) != 10:
        return "a rider appears twice"
    if not all(r["name"] and r["team"] for r in rows):
        return "a rider or team is blank"
    if sum(fold(r["name"]) in known for r in rows) < 3:
        return "fewer than 3 known riders (wrong table?)"
    return None


def fetch(title):
    """Rendered HTML of a Wikipedia article, or None if it does not exist yet."""
    query = urllib.parse.urlencode({"action": "parse", "page": title, "prop": "text", "format": "json",
                                    "formatversion": 2, "redirects": 1, "maxlag": 5})
    request = urllib.request.Request("https://en.wikipedia.org/w/api.php?" + query, headers={"User-Agent": AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body = json.load(response)
            if "parse" in body:
                time.sleep(1)
                return body["parse"]["text"]
            code = body.get("error", {}).get("code")
            if code == "missingtitle":
                return None
            raise OSError(code)
        except OSError:
            if attempt == 2:
                raise
            time.sleep(20 * (attempt + 1))


class Store:
    def __init__(self, folder=DATA):
        self.folder, self.raw = folder, {}
        for name in ("races", "riders", "stages", "wikipedia"):
            self.raw[name] = (folder / f"{name}.json").read_text(encoding="utf-8")
            setattr(self, name, json.loads(self.raw[name]))
        self.known = {fold(n): key for key, r in self.riders.items() for n in [r["name"], *r.get("aka", [])]}
        self.notes = []

    def save(self):
        for name in ("races", "riders", "stages"):
            data, old = getattr(self, name), self.raw[name]
            if data == json.loads(old):
                continue
            indent = re.match(r'\{\n( +)"', old)
            text = json.dumps(data, ensure_ascii=False, indent=len(indent[1]) if indent else None,
                              separators=None if indent else (",", ":"))
            (self.folder / f"{name}.json").write_text(text, encoding="utf-8")

    def results(self, rows, url, today):
        """Stored form of a checked table, adding riders seen for the first time."""
        out = []
        for r in rows:
            key = self.known.get(fold(r["name"]))
            if not key:
                key = rider_id(r["name"])
                surname, initial = fold(r["name"].split()[-1]), fold(r["name"])[:1]
                like = [x["name"] for x in self.riders.values()
                        if fold(x["name"].split()[-1]) == surname and fold(x["name"])[:1] == initial]
                if like:
                    self.notes.append(f"new rider {r['name']} may be the same person as {', '.join(like)}: "
                                      "if so, add it to that rider's \"aka\" list in riders.json")
                self.riders[key] = {"name": r["name"], "nat": r["nat"], "source": "Wikipedia", "sourceUrl": url,
                                    "status": "to verify", "checked": today}
                self.known[fold(r["name"])] = key
            out.append({"rider": key, "team": r["team"], "gap": r["gap"]})
        return out


def pages(store, key, year):
    base = f"{year}_{store.wikipedia[key]}"  # a list holds other names the article may have
    titles = [base] if isinstance(store.wikipedia[key], str) else [f"{year}_{name}" for name in store.wikipedia[key]]
    if key in GRAND_TOURS:
        titles += [f"{base},_Stage_{a}_to_Stage_{b}" for a, b in ((1, 11), (12, 21))]
    return titles


def last_stage_of(store, key, year):
    numbers = [int(s["n"]) for s in store.stages.values() if s["race"] == key and int(s["year"]) == year]
    return max(numbers, default=None)


def read_race(store, key, year, one_day, fetch=fetch):
    """Everything Wikipedia has for one edition, with the page each part came from."""
    merged, last = {"stages": {}, "gc": None, "jerseys": {}, "urls": {}}, None if one_day else last_stage_of(store, key, year)
    for title in pages(store, key, year):
        html = fetch(title)
        if html is None:
            continue
        url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title, safe=",_()'")
        if not one_day and last is None:
            numbers = [int(m) for m in re.findall(r"Stage (\d+) [Rr]esult", html)]
            last = max(numbers, default=-1)
        page = parse(html, None if one_day else last)
        for n, rows in page["stages"].items():
            merged["stages"].setdefault(n, rows)
            merged["urls"].setdefault(n, url)
        if page["gc"] and not merged["gc"]:
            merged["gc"], merged["urls"]["gc"] = page["gc"], url
        merged["jerseys"].update(page["jerseys"])
    return merged


def span(race, year):
    e = race["editions"].get(str(year), {})
    if not e.get("from") or not e.get("to"):
        return None
    return tuple(datetime.date.fromisoformat(f"{year}-{e[x]}") for x in ("from", "to"))


def update(store, today, fetch=fetch):
    saved, skipped = [], []
    for key, race in store.races.items():
        for year in (today.year - 1, today.year):
            dates = span(race, year)
            if not dates or today <= dates[0]:
                continue
            start, end = dates
            edition = race["editions"][str(year)]
            one_day = start == end
            stored = [s for s in store.stages.values() if s["race"] == key and int(s["year"]) == year]
            complete = edition.get("gc") and (one_day or all(s.get("result") or s.get("teamResult") for s in stored))
            if complete or today > end + datetime.timedelta(days=10):
                continue
            try:
                found = read_race(store, key, year, one_day, fetch)
            except Exception as error:  # one race failing must not stop the others or the build
                skipped.append(f"{race['name']} {year}: could not fetch ({error})")
                continue
            stamp = today.isoformat()
            for n, rows in sorted(found["stages"].items()):
                doc_id = next((i for i, s in store.stages.items()
                               if s["race"] == key and int(s["year"]) == year and int(s["n"]) == n),
                              f"{key.removeprefix('c-')}-{year}-{n}")
                doc = store.stages.get(doc_id, {})
                if one_day or doc.get("result"):
                    continue
                problem = check(rows, store.known)
                if problem:
                    skipped.append(f"{race['name']} {year} stage {n}: {problem}")
                    continue
                doc = store.stages.setdefault(doc_id, {"race": key, "year": year, "n": n, "name": "", "type": ""})
                url = found["urls"][n]
                doc.update(result=store.results(rows, url, stamp), source="Wikipedia", sourceUrl=url,
                           status="to verify", checked=stamp)
                saved.append(f"{race['name']} {year} stage {n}")
            # the final standings are only taken the day after the race ends or later
            if found["gc"] and not edition.get("gc") and today > end:
                problem = check(found["gc"], store.known)
                if problem:
                    skipped.append(f"{race['name']} {year} final: {problem}")
                    continue
                url = found["urls"]["gc"]
                edition.update(gc=store.results(found["gc"], url, stamp), source="Wikipedia", sourceUrl=url, checked=stamp)
                jerseys = [{"title": t, "rider": store.results(r[:1], url, stamp)[0]["rider"]}
                           for t, r in found["jerseys"].items() if r and r[0]["pos"] == 1]
                if jerseys:
                    edition["jerseys"] = jerseys
                saved.append(f"{race['name']} {year} final")
            elif today > end + datetime.timedelta(days=2) and not edition.get("gc"):
                skipped.append(f"{race['name']} {year}: finished, no final standings found")
            if today > end + datetime.timedelta(days=2) and not one_day:
                empty = [int(s["n"]) for s in store.stages.values() if s["race"] == key and int(s["year"]) == year
                         and not (s.get("result") or s.get("teamResult"))]
                if empty:
                    skipped.append(f"{race['name']} {year}: no result for stage {', '.join(map(str, sorted(empty)))}")
    return saved, skipped + store.notes


def backtest(store, year, fetch=fetch):
    total = same = 0
    for key, race in store.races.items():
        edition = race["editions"].get(str(year), {})
        stored = {int(s["n"]): s["result"] for s in store.stages.values()
                  if s["race"] == key and int(s["year"]) == year and s.get("result")}
        try:
            found = read_race(store, key, year, not stored, fetch)
        except Exception as error:
            print(f"{race['name']}: could not fetch ({error})")
            continue
        pairs = [(f"stage {n}", rows, found["stages"].get(n)) for n, rows in sorted(stored.items())]
        if edition.get("gc"):
            pairs.append(("final", edition["gc"], found["gc"]))
        for label, mine, theirs in pairs:
            total += 1
            ids = [r["rider"] for r in mine if r.get("rider")]  # team time trials have none
            if theirs is not None and [store.known.get(fold(r["name"])) for r in theirs][:len(ids)] == ids:
                same += 1
            else:
                print(f"DIFFERS {race['name']} {label}: {'not found' if not theirs else 'order or names differ'}")
    print(f"{same} of {total} stored results matched")


def validate(store):
    def ids(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "rider" and v:
                    yield v
                else:
                    yield from ids(v)
        elif isinstance(node, list):
            for v in node:
                yield from ids(v)

    unknown = sorted(set(ids([store.races, store.stages])) - set(store.riders))
    if unknown:
        sys.exit(f"Unknown riders in data: {unknown}")


def main():
    store = Store()
    validate(store)
    if "--backtest" in sys.argv:
        backtest(store, int(sys.argv[sys.argv.index("--backtest") + 1]))
        return
    saved, skipped = update(store, datetime.date.today())
    validate(store)
    store.save()
    print(f"Saved {len(saved)} results")
    for line in saved:
        print("  saved:", line)
    for line in skipped:
        print("::warning::" + line)  # shows on the run's summary page on GitHub


if __name__ == "__main__":
    main()
