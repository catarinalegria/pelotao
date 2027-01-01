"""Temporary: saves the 2026 Wikipedia race pages so the parser can be tested on them."""
import pathlib
import update as u

store = u.Store()
out = pathlib.Path("samples")
out.mkdir(exist_ok=True)
for key in ("c-classic-brugge-de-panne", "c-copenhagen-sprint"):
    for number, title in enumerate(u.pages(store, key, 2026)):
        try:
            html = u.fetch(title)
        except Exception as error:
            print("FAILED", title, error)
            continue
        if html is None:
            print("MISSING", title)
        else:
            (out / f"{key}.{number}.html").write_text(html, encoding="utf-8")
            print("saved", title, len(html))
