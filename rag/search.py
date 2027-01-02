"""Chunk, embed, store and search the rule articles.

    python -m rag.search                       # build the index
    python -m rag.search "what is a no-ball"   # try a question
"""

import math
import re
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

from ingest.load import ROOT

DOCS = Path(__file__).with_name("docs")
INDEX = ROOT / "data" / "rules_index"
MAX_CHARS = 900        # the embedding model reads about 256 tokens; longer text is cut off
TOP_K, POOL = 5, 20    # passages returned, and how many each search method may suggest
MAX_DISTANCE = 0.62    # cosine distance, set with evals/rag_eval.py. Further away = "no source fits"
SKIP = {"see also", "references", "external links", "notes", "further reading", "bibliography",
        "sources", "footnotes", "citations", "gallery"}


def chunk(text: str) -> list[dict]:
    """Split one article by section, then pack whole paragraphs up to MAX_CHARS."""
    title, url, body = text.split("\n", 2)
    parts = re.split(r"^(=+) *(.+?) *=+ *$", body, flags=re.M)
    sections = [("Introduction", parts[0])] + list(zip(parts[2::3], parts[3::3]))
    chunks = []
    for heading, content in sections:
        if heading.lower() in SKIP:
            continue
        pieces = []
        for para in filter(None, (p.strip() for p in content.split("\n"))):
            # A very long paragraph is split between sentences.
            while len(para) > MAX_CHARS:
                cut = para.rfind(". ", 0, MAX_CHARS) + 1 or MAX_CHARS
                pieces.append(para[:cut].strip())
                para = para[cut:].strip()
            pieces.append(para)
        current = ""
        for piece in pieces:
            if current and len(current) + len(piece) > MAX_CHARS:
                chunks.append((heading, current))
                current = ""
            current = f"{current}\n{piece}".strip()
        if current:
            chunks.append((heading, current))
    return [{"title": title, "section": h, "url": url, "text": t} for h, t in chunks if len(t) > 60]


def _client():
    import chromadb
    return chromadb.PersistentClient(path=str(INDEX), settings=chromadb.Settings(anonymized_telemetry=False))


def build() -> int:
    client = _client()
    if "rules" in [c.name for c in client.list_collections()]:
        client.delete_collection("rules")
    col = client.create_collection("rules", configuration={"hnsw": {"space": "cosine"}})
    chunks = [c for f in sorted(DOCS.glob("*.txt")) for c in chunk(f.read_text(encoding="utf-8"))]
    # The title and heading go into the embedded text: "He is out" means little alone.
    col.add(ids=[str(i) for i in range(len(chunks))],
            documents=[f"{c['title']} - {c['section']}\n{c['text']}" for c in chunks],
            metadatas=chunks)
    return len(chunks)


@lru_cache
def _collection():
    return _client().get_collection("rules")


def _words(text: str) -> list[str]:
    """Lower-case words with simple endings removed, so 'overstepping' meets 'overstepped'."""
    words = (re.sub(r"(ing|ed|es|s)$", "", w) for w in re.findall(r"[a-z]{2,}", text.lower()))
    return [w for w in words if w not in STOP]


STOP = set("the is it in of to and or if on an what how does do can you be by for with at are when who get many "
           "i my that this from as was has have not no".split())


@lru_cache
def _keyword_index():
    """Word counts for BM25: a word scores more if it is rare overall and frequent in this chunk."""
    data = _collection().get()
    docs = [Counter(_words(d)) for d in data["documents"]]
    found_in = Counter(w for d in docs for w in d)
    sizes = [sum(d.values()) for d in docs]
    return data["ids"], docs, found_in, sizes, sum(sizes) / len(sizes)


def _by_keywords(query: str, n: int) -> list[str]:
    ids, docs, found_in, sizes, mean = _keyword_index()
    scores = []
    for i, d in enumerate(docs):
        score = sum(math.log(1 + (len(docs) - found_in[w] + 0.5) / (found_in[w] + 0.5))
                    * d[w] * 2.2 / (d[w] + 1.2 * (0.25 + 0.75 * sizes[i] / mean))
                    for w in set(_words(query)) if w in d)
        if score > 0:
            scores.append((score, ids[i]))
    return [i for _, i in sorted(scores, reverse=True)[:n]]


def by_meaning(query: str, n: int) -> list[tuple[str, float]]:
    found = _collection().query(query_texts=[query], n_results=n)
    return list(zip(found["ids"][0], found["distances"][0]))


def search(query: str, k: int = TOP_K, hybrid: bool = True) -> list[dict]:
    """The best passages, or [] when nothing in the documents is close to the question."""
    meaning = by_meaning(query, POOL)
    if meaning[0][1] > MAX_DISTANCE:
        return []
    lists = [[i for i, _ in meaning]] + ([_by_keywords(query, POOL)] if hybrid else [])
    # Reciprocal rank fusion: being near the top of either list is good, of both is best.
    points = Counter()
    for ranked in lists:
        for place, i in enumerate(ranked):
            points[i] += 1 / (60 + place)
    best = [i for i, _ in points.most_common(k)]
    got = _collection().get(ids=best)
    rows = dict(zip(got["ids"], got["metadatas"]))
    return [rows[i] for i in best]


if __name__ == "__main__":
    if len(sys.argv) == 1:
        print(f"Indexed {build()} chunks")
    else:
        for h in search(" ".join(sys.argv[1:])) or [{"title": "No source fits", "section": "-", "text": ""}]:
            print(f"{h['title']} / {h['section']}: {h['text'][:130]!r}")
