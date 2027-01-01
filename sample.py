"""Temporary: saves Grand Tour rider lists and the headlines of the news feed for testing."""
import pathlib
from xml.etree import ElementTree
import update as u

out = pathlib.Path("samples2")
out.mkdir(exist_ok=True)
for name in ("Giro_d'Italia", "Tour_de_France", "Vuelta_a_España"):
    title = f"List_of_teams_and_cyclists_in_the_2026_{name}"
    html = u.fetch(title)
    print(title, html and len(html))
    if html:
        (out / f"{name.split('_')[0]}.html").write_text(html, encoding="utf-8")
try:
    feed = ElementTree.fromstring(u.download("https://www.cyclingnews.com/rss/"))
    # headline, link and date only: no article text is kept
    for parent in list(feed.iter()):
        for child in list(parent):
            if parent.tag == "item" and child.tag not in ("title", "link", "pubDate"):
                parent.remove(child)
    (out / "feed.xml").write_bytes(ElementTree.tostring(feed))
except Exception as error:
    (out / "feed-error.txt").write_text(repr(error))
