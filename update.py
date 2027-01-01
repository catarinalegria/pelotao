"""Daily data update. For now it checks the data and lists finished races with no results.
Fetching from sources is the next step; it will write into data/*.json."""
import datetime, json, pathlib, sys

DATA = pathlib.Path(__file__).parent / "data"
load = lambda t: json.loads((DATA / f"{t}.json").read_text(encoding="utf-8"))
races, riders, stages = load("races"), load("riders"), load("stages")

def rider_ids(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "rider" and v:
                yield v
            else:
                yield from rider_ids(v)
    elif isinstance(node, list):
        for v in node:
            yield from rider_ids(v)

unknown = sorted(set(rider_ids([races, stages])) - set(riders))
if unknown:
    sys.exit(f"Unknown riders in data: {unknown}")

today = datetime.date.today()
for key, race in races.items():
    for year, edition in race["editions"].items():
        end = edition.get("to")
        if end and not edition.get("gc") and datetime.date.fromisoformat(f"{year}-{end}") < today:
            print(f"Missing results: {race['name']} {year}")
