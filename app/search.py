"""BM25 keyword search over policy sections."""
import math, re
from collections import Counter
from pathlib import Path

STOP = set("a an the is are do does can i my me you your of to for in on it and or what how if with be will we our this that there".split())

def tokens(text):
    return [w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]

CHUNKS = []
for path in sorted((Path(__file__).parent.parent / "policies").glob("*.md")):
    title, *sections = path.read_text(encoding="utf-8").split("\n## ")
    for s in sections:
        head, body = s.split("\n", 1)
        CHUNKS.append({"cite": f"{title[2:].strip()} {head.split()[0]}", "text": f"{head}. {body.strip()}"})

DOCS = [Counter(tokens(c["cite"] + " " + c["text"])) for c in CHUNKS]
AVG = sum(sum(d.values()) for d in DOCS) / len(DOCS)

def search(query, k=5):
    scores = [0.0] * len(DOCS)
    for t in set(tokens(query)):
        n = sum(t in d for d in DOCS)
        idf = math.log(1 + (len(DOCS) - n + 0.5) / (n + 0.5))
        for i, d in enumerate(DOCS):
            scores[i] += idf * d[t] * 2.5 / (d[t] + 1.5 * (0.25 + 0.75 * sum(d.values()) / AVG))
    top = sorted(range(len(DOCS)), key=lambda i: -scores[i])[:k]
    return [{**CHUNKS[i], "score": round(scores[i], 2)} for i in top if scores[i] > 1.0]
