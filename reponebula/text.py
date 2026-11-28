"""Small, dependency-free text tools: tokens, TF-IDF vectors, cosine."""
from __future__ import annotations

import math
import re
from collections import Counter

STOP = set("""
a an and are as at be but by for from has have in into is it its of on or that the this to with
your you we our can will via using use used based new more most all any not no other than then
their them they which who what when where why how about over under also just only very
tool tools library framework project projects repo repository open source simple easy fast
github code app apps awesome list collection official support supports written built
""".split())

TOKEN = re.compile(r"[a-z][a-z0-9+#]{1,30}")


def tokens(text: str) -> list[str]:
    """Lowercase word tokens, stop words removed, with simple plural folding."""
    out = []
    for t in TOKEN.findall(text.lower().replace("-", " ").replace("_", " ")):
        if t in STOP:
            continue
        if len(t) > 4 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        out.append(t)
    return out


Vector = dict[str, float]


class Vocab:
    """Inverse document frequencies learned from a corpus."""

    def __init__(self, docs: list[list[str]]):
        n = len(docs) or 1
        df: Counter[str] = Counter()
        for d in docs:
            df.update(set(d))
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1.0 for t, c in df.items()}
        self.default_idf = math.log(1 + n) + 1.0

    def vector(self, toks: list[str]) -> Vector:
        tf = Counter(toks)
        v = {t: (1 + math.log(c)) * self.idf.get(t, self.default_idf) for t, c in tf.items()}
        return normalize(v)


def normalize(v: Vector) -> Vector:
    norm = math.sqrt(sum(x * x for x in v.values()))
    if norm == 0:
        return {}
    return {t: x / norm for t, x in v.items()}


def cosine(a: Vector, b: Vector) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(t, 0.0) for t, x in a.items())


def mean(vectors: list[Vector], weights: list[float] | None = None) -> Vector:
    acc: dict[str, float] = {}
    for i, v in enumerate(vectors):
        w = weights[i] if weights else 1.0
        for t, x in v.items():
            acc[t] = acc.get(t, 0.0) + w * x
    return normalize(acc)


def top_terms(v: Vector, k: int, exclude: set[str] | None = None) -> list[str]:
    exclude = exclude or set()
    return [t for t, _ in sorted(v.items(), key=lambda p: (-p[1], p[0])) if t not in exclude][:k]


def shared_terms(a: Vector, b: Vector, k: int = 4) -> list[str]:
    common = {t: a[t] * b[t] for t in a.keys() & b.keys()}
    return [t for t, _ in sorted(common.items(), key=lambda p: (-p[1], p[0]))][:k]
