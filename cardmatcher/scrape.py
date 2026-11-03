"""Download card images from the Fandom wiki through the public MediaWiki API.

Please check the wiki's terms of use before using the images, and keep the downloaded
images out of the public repo (data/ is git-ignored).
"""
import re
import time
from pathlib import Path

import requests

API = "https://anime-card-clash-official.fandom.com/api.php"
HEADERS = {"User-Agent": "PatternAI-personal-project/1.0 (card quiz helper)"}


def _get(params):
    r = requests.get(API, params={**params, "format": "json"}, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()


def list_categories():
    """Print all categories so you can find the one that holds the cards."""
    cont = {}
    while True:
        data = _get({"action": "query", "list": "allcategories", "aclimit": 500, **cont})
        for c in data["query"]["allcategories"]:
            print(c["*"])
        if "continue" not in data:
            break
        cont = data["continue"]


def _category_page_images(category):
    """Yield (title, image_url) for every page in the category (uses the page's main image)."""
    cont = {}
    while True:
        data = _get({
            "action": "query", "generator": "categorymembers", "gcmtitle": f"Category:{category}",
            "gcmlimit": 50, "gcmtype": "page", "prop": "pageimages", "piprop": "original", **cont,
        })
        for page in data.get("query", {}).get("pages", {}).values():
            if "original" in page:
                yield page["title"], page["original"]["source"]
        if "continue" not in data:
            break
        cont = data["continue"]


def _all_images():
    """Yield (title, url) for every uploaded image file on the wiki."""
    cont = {}
    while True:
        data = _get({"action": "query", "list": "allimages", "ailimit": 500, **cont})
        for im in data["query"]["allimages"]:
            if im["name"].lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                yield re.sub(r"\.[a-z]+$", "", im["name"], flags=re.I), im["url"]
        if "continue" not in data:
            break
        cont = data["continue"]


def _fetch_page_html(page):
    data = _get({"action": "parse", "page": page, "prop": "text"})
    return data["parse"]["text"]["*"]


def _img_url(tag_html):
    """Full-size image URL from an <img> tag (lazy-loaded images keep it in data-src)."""
    m = re.search(r'data-src="([^"]+)"', tag_html) or re.search(r'src="(https?://[^"]+)"', tag_html)
    if not m:
        return None
    return re.sub(r"/scale-to-width-down/\d+", "", html_unescape(m.group(1)))


def html_unescape(s):
    import html
    return html.unescape(s)


def parse_card_index(page_html):
    """Card Index page -> [(card name, image url)]. Cells link to 'Card Index - <Name>'."""
    out = []
    for cell in re.findall(r"<td[^>]*>(.*?)</td>", page_html, flags=re.S):
        link = re.search(r'title="Card[ _][Ii]ndex[ _]-[ _]([^"]+)"', cell)
        img = re.search(r"<img[^>]*>", cell)
        if link and img:
            url = _img_url(img.group(0))
            if url:
                out.append((html_unescape(link.group(1)).replace("_", " ").strip(), url))
    return out


def parse_skin_page(page_html):
    """Skin page -> [(character name, theme, image url)]. Rows are 'Character Name | image'."""
    out = []
    for chunk in re.split(r"(?=<h3)", page_html):
        head = re.match(r"<h3.*?</h3>", chunk, flags=re.S)
        theme = re.sub(r"<[^>]+>", "", head.group(0)).replace("[", "").replace("]", "").strip() if head else "Unknown"
        theme = re.sub(r"\s*Theme Skin Collections?\s*$", "", theme).strip() or "Unknown"
        for row in re.findall(r"<tr>(.*?)</tr>", chunk, flags=re.S):
            tds = re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S)
            if len(tds) >= 2:
                img = re.search(r"<img[^>]*>", tds[1])
                lines = [l.strip() for l in html_unescape(re.sub(r"<[^>]+>", "", tds[0])).splitlines() if l.strip()]
                if img and lines:
                    # first line = character name; extra lines are notes like "( Bundle Exclusive Skin )"
                    name, note = lines[0], " ".join(lines[1:]).strip("() ")
                    url = _img_url(img.group(0))
                    if url:
                        out.append((name, f"{theme} - {note}" if note else theme, url))
    return out


def _clean(title):
    title = re.sub(r"[\\/:*?\"<>|]", "", title).replace("_", " ")
    return re.sub(r"\s+", " ", title).strip()


def download(out_dir, category=None, all_images=False, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    source = _all_images() if all_images else _category_page_images(category)
    n = 0
    for title, url in source:
        dest = out / f"{_clean(title)}.png"
        if dest.exists():
            continue
        try:
            img = requests.get(url, headers=HEADERS, timeout=60)
            img.raise_for_status()
        except requests.RequestException as e:
            print(f"failed: {title}: {e}")
            continue
        dest.write_bytes(img.content)
        n += 1
        print(f"saved {dest.name}")
        if limit and n >= limit:
            break
        time.sleep(0.2)  # be polite to the wiki
    print(f"Downloaded {n} images to {out}")


def _save(url, dest):
    if dest.exists():
        return False
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    dest.write_bytes(r.content)
    return True


def download_index(out_dir, card_page="Card_Index", skin_page="Miscellaneous_Page"):
    """Download EVERY card (Card Index) and EVERY skin (Skin Index) into out_dir.

    cards: 'Name.png'                 skins: 'Name__Theme.png'  (the part before '__' is the answer name)
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jobs, seen = [], {}
    for name, url in parse_card_index(_fetch_page_html(card_page)):
        n = _clean(name)
        seen[n] = seen.get(n, 0) + 1
        jobs.append((url, out / (f"{n}.png" if seen[n] == 1 else f"{n}__v{seen[n]}.png")))
    n_cards = len(jobs)
    for name, theme, url in parse_skin_page(_fetch_page_html(skin_page)):
        n, t = _clean(name), _clean(theme)
        key = f"{n}__{t}"
        seen[key] = seen.get(key, 0) + 1
        jobs.append((url, out / (f"{key}.png" if seen[key] == 1 else f"{key}_{seen[key]}.png")))
    print(f"Found {n_cards} cards and {len(jobs) - n_cards} skins")
    done = failed = 0
    for i, (url, dest) in enumerate(jobs, 1):
        try:
            _save(url, dest)
            done += 1
        except requests.RequestException as e:
            failed += 1
            print(f"failed: {dest.name}: {e}")
        if i % 25 == 0:
            print(f"{i}/{len(jobs)}", end="\r")
        time.sleep(0.05)
    print(f"\nDone: {done} images in {out}, {failed} failed")
