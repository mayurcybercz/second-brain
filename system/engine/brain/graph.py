"""The link graph, vitality scores and lexical similarity for link suggestions."""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

from .util import parse_dt

STOP = set("""a about above after again against all also am an and any are as at be because been
before being below between both but by can could did do does doing down during each few for from
further had has have having he her here hers him his how i if in into is it its itself just like
me more most my no nor not now of off on once only or other our out over own same she should so
some such than that the their them then there these they this those through to too under until up
very was we were what when where which while who whom why will with would you your yours note notes
idea ideas thing things make made get got use used one two new way ways also really""".split())
WORD_RX = re.compile(r"[a-zA-Z][a-zA-Z0-9'-]{2,}")


@dataclass
class Edge:
    src: str
    dst: str
    rel: str
    kind: str              # "link" (typed frontmatter) or "wikilink" (in the body)
    data: dict = field(default_factory=dict)


class Graph:
    def __init__(self, vault):
        self.vault = vault
        self.edges: list[Edge] = []
        self.out: dict[str, list[Edge]] = {}
        self.inc: dict[str, list[Edge]] = {}
        for n in vault.live():
            for item in n.links:
                target, _how = vault.resolve(item["to"])
                if target and target.id != n.id:
                    self._add(Edge(n.id, target.id, str(item.get("rel") or "related"), "link", item))
            for wl in n.wikilinks():
                target, _how = vault.resolve(wl.target)
                if target and target.id != n.id:
                    self._add(Edge(n.id, target.id, "related", "wikilink"))

    def _add(self, e: Edge):
        self.edges.append(e)
        self.out.setdefault(e.src, []).append(e)
        self.inc.setdefault(e.dst, []).append(e)

    def neighbors(self, nid: str) -> set[str]:
        return {e.dst for e in self.out.get(nid, [])} | {e.src for e in self.inc.get(nid, [])}

    def degree(self, nid: str) -> int:
        return len(self.neighbors(nid))

    def linked(self, a: str, b: str) -> bool:
        return b in self.neighbors(a)

    def to_json(self, vitality: dict[str, float]) -> dict:
        nodes = [{
            "id": n.id, "title": n.title, "type": n.type, "status": n.status,
            "path": str(n.path), "archived": n.archived,
            "vitality": round(vitality.get(n.id, 0.0), 3),
        } for n in self.vault.live()]
        edges = [{"from": e.src, "to": e.dst, "rel": e.rel, "kind": e.kind} for e in self.edges]
        return {"nodes": nodes, "edges": edges}


# ---------------------------------------------------------------- vitality
def last_touched(node, tz):
    stamps = [parse_dt(node.fm.get(k), tz) for k in ("updated", "reviewed", "created")]
    stamps = [s for s in stamps if s]
    return max(stamps) if stamps else None


def vitality(vault, graph: Graph, node, now) -> float:
    """0..1. Recency (exponential decay, Generative-Agents style) + connectedness
    + importance, damped for finished nodes."""
    ch = vault.charter(node)
    half_life = ch.half_life_days if ch else 30
    touched = last_touched(node, vault.brain.tz)
    days = max(0.0, (now - touched).total_seconds() / 86400) if touched else 365
    recency = 0.5 ** (days / half_life)
    deg = graph.degree(node.id)
    connected = min(1.0, math.log1p(deg) / math.log1p(10))
    try:
        importance = int(node.fm.get("importance") or 3) / 5
    except (TypeError, ValueError):
        importance = 0.6
    score = 0.5 * recency + 0.3 * connected + 0.2 * importance
    if ch and ch.is_terminal(node.status):
        score *= 0.3
    if node.archived:
        score *= 0.5
    return round(score, 4)


# ---------------------------------------------------------------- similarity
def _tokens(node) -> Counter:
    c = Counter()
    for w in WORD_RX.findall(node.title):
        w = w.lower()
        if w not in STOP:
            c[w] += 3
    for t in node.fm.get("tags") or []:
        c[str(t).lower()] += 2
    for w in WORD_RX.findall(node.body):
        w = w.lower()
        if w not in STOP:
            c[w] += 1
    return c


def similar_pairs(nodes, graph: Graph, min_sim: float, limit: int) -> list[tuple[float, object, object]]:
    """Top unlinked pairs by TF-IDF cosine similarity. O(n^2): fine for a
    personal brain of a few thousand nodes; swap for embeddings later."""
    docs = {n.id: _tokens(n) for n in nodes}
    df = Counter()
    for c in docs.values():
        df.update(c.keys())
    total = max(1, len(docs))
    vecs = {}
    for nid, c in docs.items():
        v = {w: tf * math.log((1 + total) / (1 + df[w])) for w, tf in c.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs[nid] = {w: x / norm for w, x in v.items()}
    ids = [n.id for n in nodes]
    by_id = {n.id: n for n in nodes}
    pairs = []
    for i, a in enumerate(ids):
        va = vecs[a]
        for b in ids[i + 1:]:
            if graph.linked(a, b):
                continue
            vb = vecs[b]
            small, big = (va, vb) if len(va) < len(vb) else (vb, va)
            sim = sum(x * big.get(w, 0.0) for w, x in small.items())
            if sim >= min_sim:
                pairs.append((round(sim, 3), by_id[a], by_id[b]))
    pairs.sort(key=lambda p: (-p[0], str(p[1].id), str(p[2].id)))
    return pairs[:limit]
