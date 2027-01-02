"""Builds dist/index.html from src/page.html and data/*.json."""
import hashlib, json, pathlib, re, shutil, unicodedata

ROOT = pathlib.Path(__file__).parent
TABLES = ['teams', 'races', 'news', 'profiles', 'stages', 'transfers', 'riders']
data = {t: json.loads((ROOT / "data" / f"{t}.json").read_text(encoding="utf-8")) for t in TABLES}

def fold(name):
    name = name.replace("ø", "o").replace("Ø", "O").replace("ł", "l").replace("æ", "ae")
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())


def photos():
    """Copies photos/<rider name>.jpg to dist and returns {rider page key: {src, credit}}."""
    keys = {}
    for r in data["riders"].values():
        plain = re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFD", r["name"])).lower()
        key = "r-" + re.sub(r"[^a-z0-9]+", "-", plain)  # same rule as slug() in the page
        for name in [r["name"], *r.get("aka", [])]:
            keys[fold(name)] = key
    folder, out, found = ROOT / "photos", ROOT / "dist" / "photos", {}
    shutil.rmtree(out, ignore_errors=True)
    credits = {}
    if (folder / "credits.txt").exists():
        for line in (folder / "credits.txt").read_text(encoding="utf-8-sig").splitlines():
            name, sep, text = line.partition(":")
            if sep and not line.startswith("#"):
                credits[fold(name)] = text.strip()
    for f in sorted(folder.glob("*")):
        if f.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            continue
        key = keys.get(fold(f.stem))
        if not key:
            # riders only named in a squad have no record yet, so go by the file name
            plain = re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFD", f.stem)).lower()
            key = "r-" + re.sub(r"[^a-z0-9]+", "-", plain)
            print(f"::notice::Photo {f.name}: no rider record with this name, check the spelling if it does not show")
        out.mkdir(parents=True, exist_ok=True)
        target = key[2:].strip("-") + f.suffix.lower()
        shutil.copyfile(f, out / target)
        version = hashlib.sha1(f.read_bytes()).hexdigest()[:10]  # a new picture gets a new address
        found[key] = {"src": f"photos/{target}?v={version}", "credit": credits.get(fold(f.stem), "")}
    return found


data["photos"] = photos()
payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
def snapshot(name):
    """Hand-checked files the daily update does not touch: announced 2027 riders and rider profiles."""
    text = json.dumps(json.loads((ROOT / "data" / name).read_text(encoding="utf-8")), ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c")


page = (ROOT / "src" / "page.html").read_text(encoding="utf-8")
page = page.replace("__ANNOUNCED__", snapshot("announced.json")).replace("__BIO__", snapshot("bios.json"))
page = page.replace("__DATA__", payload)
head = ('<!doctype html>\n<html lang="en">\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
        '<style>*,*::before,*::after{box-sizing:border-box}body{margin:0}</style>\n')
(ROOT / "dist").mkdir(exist_ok=True)
(ROOT / "dist" / "index.html").write_text(head + page, encoding="utf-8")
print("Built dist/index.html")
