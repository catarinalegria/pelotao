"""Builds dist/index.html from src/page.html and data/*.json."""
import json, pathlib

ROOT = pathlib.Path(__file__).parent
TABLES = ['teams', 'races', 'news', 'profiles', 'stages', 'transfers', 'riders']
data = {t: json.loads((ROOT / "data" / f"{t}.json").read_text(encoding="utf-8")) for t in TABLES}
payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
page = (ROOT / "src" / "page.html").read_text(encoding="utf-8").replace("__DATA__", payload)
head = ('<!doctype html>\n<html lang="en">\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
        '<style>*,*::before,*::after{box-sizing:border-box}body{margin:0}</style>\n')
(ROOT / "dist").mkdir(exist_ok=True)
(ROOT / "dist" / "index.html").write_text(head + page, encoding="utf-8")
print("Built dist/index.html")
