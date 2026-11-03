"""Download every card image from the Anime Card Clash wiki into library/<name>.png."""
import re
import sys
from pathlib import Path

import requests

API = "https://anime-card-clash-official.fandom.com/api.php"
LIB = Path(__file__).resolve().parent.parent / "library"
S = requests.Session()
S.headers["User-Agent"] = "PatternAI-card-library/0.1"


def api(**params):
    r = S.get(API, params={"format": "json", **params}, timeout=30)
    r.raise_for_status()
    return r.json()


def card_pages():
    titles, cont = [], {}
    while True:
        d = api(action="query", list="allpages", apprefix="Card Index - ", aplimit=500, **cont)
        titles += [p["title"] for p in d["query"]["allpages"]]
        if "continue" not in d:
            return titles
        cont = d["continue"]


def page_contents(titles):
    out = {}
    for i in range(0, len(titles), 40):
        d = api(action="query", titles="|".join(titles[i:i + 40]), prop="revisions", rvprop="content", rvslots="main")
        for p in d["query"]["pages"].values():
            out[p["title"]] = p["revisions"][0]["slots"]["main"]["*"]
    return out


def image_urls(files):
    out = {}
    for i in range(0, len(files), 40):
        d = api(action="query", titles="|".join(files[i:i + 40]), prop="imageinfo", iiprop="url", redirects=1)
        for p in d["query"]["pages"].values():
            if "imageinfo" in p:
                out[p["title"]] = p["imageinfo"][0]["url"]
    return out


def main():
    LIB.mkdir(exist_ok=True)
    pages = page_contents(card_pages())
    print(len(pages), "card pages")
    cards = {}  # file title -> card name
    for title, text in pages.items():
        name = re.search(r"\|title1=([^|\n]+)", text)
        name = (name.group(1) if name else title.removeprefix("Card Index - ")).strip()
        for f in re.findall(r"\|image\d*=(?:\[\[)?(?:File:)?([^|\]\n]+?\.(?:png|jpe?g|webp|gif))", text, re.I):
            cards.setdefault("File:" + f.strip(), name)
    urls = image_urls(list(cards))
    print(len(cards), "image refs,", len(urls), "resolved")
    for f, url in urls.items():
        name = re.sub(r'[<>:"/\|?*]', "", cards.get(f) or cards.get(f.replace("_", " ")) or f.removeprefix("File:").rsplit(".", 1)[0])
        dest = LIB / f"{name}__{re.sub(r'[^A-Za-z0-9._ -]', '', f.removeprefix('File:'))}"
        if dest.exists():
            continue
        dest.write_bytes(S.get(url, timeout=60).content)
    print("done ->", LIB)


if __name__ == "__main__":
    sys.exit(main())
