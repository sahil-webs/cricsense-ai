"""Download the rule articles from Wikipedia (licence: CC BY-SA 4.0) into rag/docs.

    pip install mwparserfromhell
    python -m rag.fetch_docs

The files are already in the repository, so you only need this to refresh them.
All articles come in one request, because Wikipedia limits how many you may send.
"""

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import mwparserfromhell

DOCS = Path(__file__).with_name("docs")
ARTICLES = [
    "Leg before wicket", "Caught", "Run out", "Stumped", "Hit wicket", "Obstructing the field",
    "Timed out", "Bowled", "Dismissal (cricket)", "No-ball", "Wide (cricket)",
    "Bye (cricket)", "Leg bye", "Powerplay (cricket)", "Super Over", "Duckworth–Lewis–Stern method",
    "Umpire Decision Review System", "Over (cricket)", "Hit the ball twice", "Substitute (cricket)",
    "Boundary (cricket)", "Net run rate", "Twenty20", "Toss (cricket)", "Retired (cricket)",
]


def plain_text(wikitext: str) -> str:
    """Remove tables, images, references and templates. Keep headings and sentences."""
    # strip_code would drop the == marks ==, and the chunker needs them.
    wikitext = re.sub(r"^=+ *(.+?) *=+ *$", r"@@\1@@", wikitext, flags=re.M)
    code = mwparserfromhell.parse(wikitext)
    for node in code.filter_tags(matches=lambda n: n.tag in ("ref", "table", "gallery", "math")):
        try:
            code.remove(node)
        except ValueError:  # already removed with its parent
            pass
    for link in code.filter_wikilinks(matches=lambda n: re.match(r"(file|image|category):", str(n.title), re.I)):
        try:
            code.remove(link)
        except ValueError:
            pass
    # convert:|20|m -> "20 m". Other templates hold layout, not rules.
    for t in code.filter_templates():
        if str(t.name).strip().lower() in ("convert", "cvt") and len(t.params) >= 2:
            try:
                code.replace(t, f"{t.params[0]} {t.params[1]}")
            except ValueError:
                pass
    text = code.strip_code(keep_template_params=False)
    text = re.sub(r"^@@(.+?)@@ *$", r"== \1 ==", text, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"\(\s*[;,]?\s*\)", "", text)).strip()


def main() -> None:
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "prop": "revisions", "rvprop": "ids|content", "rvslots": "main",
        "redirects": 1, "titles": "|".join(ARTICLES), "format": "json", "formatversion": 2})
    request = urllib.request.Request(url, headers={"User-Agent": "doc-fetcher/1.0"})
    for attempt in range(20):
        try:
            with urllib.request.urlopen(request, timeout=60) as r:
                pages = json.load(r)["query"]["pages"]
            break
        except urllib.error.HTTPError as err:
            if err.code != 429 or attempt == 19:
                raise
            wait = int(err.headers.get("Retry-After") or 60) + 1
            print(f"Wikipedia asks us to wait {wait} seconds", flush=True)
            time.sleep(wait)
    DOCS.mkdir(exist_ok=True)
    for page in pages:
        if page.get("missing"):
            print("MISSING", page["title"])
            continue
        name, rev = page["title"], page["revisions"][0]
        link = (f"https://en.wikipedia.org/w/index.php?title={urllib.parse.quote(name.replace(' ', '_'))}"
                f"&oldid={rev['revid']}")
        body = plain_text(rev["slots"]["main"]["content"])
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        (DOCS / f"{slug}.txt").write_text(f"{name}\n{link}\n\n{body}\n", encoding="utf-8")
        print(f"saved {name}: {len(body)} characters")


if __name__ == "__main__":
    main()
