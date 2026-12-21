"""Captures that move existing things along.

A capture is not always a new thing. "Started building this project with
Inkscape" is news about "Inkscape plugins" in Tools to explore. Before anything is
filed, this module asks two questions:

1. Is the capture about something that already exists? (subject match: the
   rare words both share, weighted by how distinctive they are)
2. Does it say something happened? (a progress cue: started, finished,
   dropped, paused)

Both clear  → the existing item moves along its lifecycle: a list entry is
              ticked and linked forward, an idea becomes a plan, a plan is
              marked done, and the capture is logged on the item with its date.
Match only  → the capture is filed as usual and linked to the item.
Unsure      → the capture is filed as usual, and a one-click question waits in
              the review queue ("Is this about Inkscape plugins?").
Nothing is deleted: ticked entries stay (and are later swept under "Done").
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .classify import LABEL_STOP, Classification
from .taxonomy import stem
from .worklist import DONE_RX, ITEM_RX

# ordered by priority: "stopped working on it" is a drop, not a start
PROGRESS = [
    ("dropped", re.compile(r"\b(gave up|giving up|dropp(ed|ing)|abandon(ed|ing)?|no longer|not interested|"
                           r"stopped|quit|won'?t (do|pursue)|not going to|scrapp(ed|ing)|cancell?ed (the )?(plan|project|idea))\b", re.I)),
    ("paused", re.compile(r"\b(paus(ed|ing)|on hold|shelv(ed|ing)|parked|parking|putting .{0,30} aside|taking a break from)\b", re.I)),
    ("done", re.compile(r"\b(finished|completed|done with|shipped|wrapped up|achieved|accomplished|read it|watched it|"
                        r"have read|have watched|i read|i watched|watched|listened to|visited|tried out|played through|"
                        r"ran (my|the)|called|emailed|paid|booked|bought|sent|"
                        r"submitted|renewed|fixed|returned|delivered|launched)\b", re.I)),
    ("started", re.compile(r"\b(started|starting|began|begun|kicked off|working on|now building|resumed|"
                           r"picked .{0,25} back up|back (on|to) (it|the)|signed up for|enrolled in)\b", re.I)),
]
UPDATE_STOP = LABEL_STOP | {stem(w) for w in """started starting begin began begun kicked working work worked building build
built finished finish finishing completed complete done shipped launched dropped stopped quit paused pause gave giving
resumed explore exploring explored try tried trying using use used with this that these those it its project projects
thing things today now finally already reading watched watching read signed enrolled taking break weekend
week month morning evening tonight tomorrow yesterday monday tuesday wednesday thursday friday saturday sunday
arrive arrives arrived new idea plan great amazing loved love liked good bad really
min mins minute minutes hour hours page pages km""".split()}
KIND_WORDS = {"idea": {"idea"}, "plan": {"plan", "project"}, "goal": {"goal"}, "interest": {"interest", "hobby"},
              "research": {"question", "research"}, "schedule": {"class", "session", "routine"},
              "habit": {"habit", "routine"}}
VAGUE = re.compile(r"\b(this|that|it|the) (project|thing|idea|one|tool|book|plan)\b|\b(on|with) it\b|^it\b", re.I)
WORD = re.compile(r"[a-zA-Z][a-zA-Z0-9+#.-]*[a-zA-Z0-9+#]|[a-zA-Z]")

# what each cue does to each kind of existing node (status must exist in its charter)
NODE_STATUS = {
    "idea": {"started": "used", "done": "used", "dropped": "composted", "paused": "parked"},
    "plan": {"started": "active", "done": "done", "dropped": "abandoned", "paused": "on_hold"},
    "goal": {"started": "active", "done": "achieved", "dropped": "dropped", "paused": "paused"},
    "interest": {"dropped": "dormant", "paused": "dormant", "started": "active"},
    "research": {"started": "investigating", "done": "synthesized", "dropped": "parked", "paused": "parked"},
    "schedule": {"dropped": "ended", "paused": "paused", "started": "active"},
    "habit": {"dropped": "dropped", "paused": "paused", "started": "building"},
}
# a start on these spawns a plan (the thing becomes current work)
SPAWNS_PLAN = {"idea", "interest", "line"}


@dataclass
class Match:
    kind: str                # "node" or "line"
    node: object             # the node, or the list that holds the line
    line_no: int | None
    text: str                # the subject's words
    score: float


TIME_WORDS = set("""monday tuesday wednesday thursday friday saturday sunday mon tue wed thu fri sat sun
january february march april may june july august september october november december today tonight tomorrow
yesterday weekend morning evening night week month year""".split())


def mstem(word: str) -> str:
    """Matching stem: plurals, -ing and -ed, so 'learning' meets 'Learn'."""
    w = stem(word.lower())
    for suffix in ("ing", "ed"):
        if len(w) > len(suffix) + 3 and w.endswith(suffix):
            w = w[: -len(suffix)]
            if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeiouls":
                w = w[:-1]
            break
    if len(w) > 4 and w.endswith("e"):   # 'meditate' meets 'meditating' and 'meditated'
        w = w[:-1]
    return w


def salient(text: str, is_title: bool = False) -> set[str]:
    """Subject words: distinctive words, plus names. A capitalized word counts as a
    name even if common ("Past Lives"): mid-sentence in captures; in titles when
    it is not just the first word of a sentence-case title."""
    out = set()
    words = WORD.findall(text)
    for i, w in enumerate(words):
        low = w.lower()
        s = mstem(low)
        nxt_cap = i + 1 < len(words) and words[i + 1][:1].isupper()
        is_name = w[:1].isupper() and (i > 0 or (is_title and nxt_cap)) \
            and low not in TIME_WORDS and low not in ("i", "i'm", "i've") and low not in UPDATE_STOP - LABEL_STOP
        if is_name and len(s) >= 2:
            out.add(s)
        elif len(s) >= 2 and s not in UPDATE_STOP and low not in UPDATE_STOP and stem(low) not in UPDATE_STOP \
                and low not in TIME_WORDS and not s.isdigit():
            out.add(s)
    return out


TEMPORARY = re.compile(r"\b(for now|for a while|temporarily|until (next|after)|this (month|week|season))\b", re.I)


def progress_cue(text: str) -> str | None:
    for name, rx in PROGRESS:
        if rx.search(text):
            if name == "dropped" and TEMPORARY.search(text):
                return "paused"   # "gave up on Spanish for now" is a pause, not an ending
            return name
    return None


class Evolver:
    def __init__(self, organizer):
        self.o = organizer
        self.vault = organizer.vault
        self.brain = organizer.brain
        cfg = self.brain.config.get("evolve") or {}
        self.auto_at = float(cfg.get("auto_at", 0.6))
        self.ask_at = float(cfg.get("ask_at", 0.45))
        self.margin = float(cfg.get("margin", 0.12))

    def list_words(self, node) -> set:
        clf = self.o.classifier()
        specs = getattr(clf, "collections", None) or getattr(getattr(clf, "fallback", None), "collections", {}) or {}
        spec = specs.get(node.fm.get("kind")) or {}
        words = set(spec.get("words") or [])
        if node.fm.get("kind") == "books":
            words |= {"reading", "finished"}
        return words

    # ------------------------------------------------------------ matching
    def candidates(self):
        for n in self.vault.live():
            ch = self.vault.charter(n)
            if n.archived or ch.raw or ch.temporary:
                continue
            if n.type in ("worklist", "collection"):
                for i, line in enumerate(n.body.split("\n")):
                    m = ITEM_RX.match(line)
                    if m and m.group(2) == " " and not m.group(1):
                        yield Match("line", n, i, _strip_item(m.group(3)), 0.0)
                    elif re.match(r"^[-*] (?!\[)(.+)$", line) and n.type == "collection":
                        yield Match("line", n, i, _strip_item(line[2:]), 0.0)
            elif n.type in NODE_STATUS and not ch.is_terminal(n.status):
                yield Match("node", n, None, n.title, 0.0)

    def find(self, text: str, idf) -> list[Match]:
        mine = salient(text)
        if not mine:
            return []
        wt = lambda ws: sum(idf(w) for w in ws)
        out = []
        for c in self.candidates():
            theirs = salient(c.text, is_title=True)
            shared = mine & theirs
            if not theirs or not shared:
                continue
            # mostly: how much of the capture's subject points at this item
            score = 0.35 * wt(shared) / wt(theirs) + 0.65 * wt(shared) / wt(mine)
            words = set(re.findall(r"[a-z]+", text.lower()))
            if c.kind == "node" and words & KIND_WORDS.get(c.node.type, set()):
                score += 0.1   # "the habit tracker idea" names what it refers to
            elif c.kind == "line" and words & self.list_words(c.node):
                score += 0.1   # "finished reading ..." fits a reading list
            score = min(score, 1.0)
            if score >= self.ask_at:
                c.score = round(score, 3)
                out.append(c)
        out.sort(key=lambda m: -m.score)
        return out

    # ------------------------------------------------------------ deciding
    def consider(self, cls: Classification, cap):
        """Decide what a capture means for existing items.

        Returns ("applied", (node_id, summary)), ("link", match), ("ask", match, cue) or None."""
        clf = self.o.classifier()
        idf = clf.corpus.idf if hasattr(clf, "corpus") else clf.fallback.corpus.idf
        cue = progress_cue(cls.text)
        matches = self.find(cls.text, idf)
        if not matches:
            return None
        best = matches[0]
        clear = best.score >= self.auto_at and (len(matches) == 1 or best.score - matches[1].score >= self.margin)
        if cue and clear:
            return ("applied", self.apply(best, cue, cls, cap))
        if cue:
            return ("ask", best, cue)
        if clear and best.kind == "node":
            return ("link", best)
        return None

    def question_ops(self, m: Match, cue, filed_id) -> list[dict]:
        """Operations for a one-click question: 'was this about that?'"""
        target = m.node
        ops = []
        if m.kind == "node":
            status = NODE_STATUS.get(target.type, {}).get(cue)
            if status and status in self.vault.charter(target).statuses and status != target.status:
                ops.append({"op": "set_field", "node": target.id, "field": "status", "value": status})
            ops.append({"op": "add_link", "node": filed_id, "rel": "related", "to": target.id})
        else:
            ops.append({"op": "update_item", "node": target.id, "item": m.text,
                        "state": "dropped" if cue == "dropped" else "done", "link_to": filed_id})
        return ops

    # ------------------------------------------------------------ applying
    def apply(self, m: Match, cue: str, cls: Classification, cap):
        o = self.o
        today = self.brain.clock.today()
        target = m.node
        what = []
        new_node = None
        if cue == "started" and (m.kind == "line" or target.type in SPAWNS_PLAN):
            title = m.text if (VAGUE.search(cls.text) or len(salient(cls.text) - salient(m.text)) <= 1) else cls.title
            title = title[:1].upper() + title[1:]
            category = cls.category or o.tax.resolve(target.fm.get("category"))
            plan_cls = Classification(text=cls.text, kind="plan", confidence=cls.confidence, title=title,
                                      category=category, tags=cls.tags, due=cls.due, related=[], private=cls.private)
            cat = o.category_for(plan_cls)
            tags = [t for t in (o.tax.add_tag(t, "organizer", o.now) for t in cls.tags) if t]
            nid, where = o.create_node(plan_cls, cat, tags, cap)
            new_node = self.vault.by_id[nid]
            links = new_node.fm.setdefault("links", [])
            if m.kind == "node":
                links.append({"rel": "derived_from", "to": target.id})
            else:
                links.append({"rel": "derived_from", "to": target.id, "note": f"was '{m.text}' in {target.title}"})
            body = new_node.body.rstrip("\n") + f"\n\nStarted {today:%d %b %Y}. " + (
                f"Came from [[{target.path.with_suffix('')}|{target.title}]]." if m.kind == "node"
                else f"Moved here from [[{target.path.with_suffix('')}|{target.title}]] ('{m.text}').") + "\n"
            new_node.set_body(body)
            self.vault.save(new_node)
            what.append(f"started → new plan '{title}' ({where})")
        if m.kind == "line":
            state = "dropped" if cue == "dropped" else ("done" if cue in ("done", "started") else None)
            if state:
                note = f"→ [[{new_node.path.with_suffix('')}|{new_node.title}]]" if new_node else ""
                update_line(target, m.line_no, state, today, note)
                self.vault.save(target)
                what.append(f"'{m.text}' in {target.title} marked {'moved on' if new_node else state}")
        else:
            status = NODE_STATUS.get(target.type, {}).get(cue)
            ch = self.vault.charter(target)
            if status and status in ch.statuses and status != target.status:
                old = target.status
                target.set("status", status)
                what.append(f"'{target.title}' {old} → {status}")
            log_line = cls.text.strip().replace("\n", " ")
            append_log(target, today, log_line + (f" → [[{new_node.path.with_suffix('')}|{new_node.title}]]" if new_node else ""))
            target.set("updated", self.o.now.isoformat(timespec="seconds"))
            self.vault.save(target)
            self.o.guard(target, cls, target.body.rstrip("\n").split("\n")[-1])
            if not status:
                what.append(f"logged on '{target.title}'")
        summary = "; ".join(what)
        o.log("evolved", (new_node or target).id, summary, cue=cue, about=target.id, capture=cap.id, score=m.score)
        o.report["evolved"].append({"capture": cap.id, "text": cls.text, "cue": cue, "about": target.title,
                                    "item": m.text, "score": m.score, "did": summary})
        return (new_node or target).id, summary


def _strip_item(text: str) -> str:
    text = re.sub(r"\s(?:due|done):\d{4}-\d{2}-\d{2}", "", text)
    text = re.sub(r"\s#[\w/-]+", "", text)
    text = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[\[([^\]]*)\]\]", r"\1", text)
    return text.strip()


def update_line(node, line_no: int, state: str, today, note: str = ""):
    lines = node.body.split("\n")
    line = lines[line_no]
    m = ITEM_RX.match(line)
    mark = "-" if state == "dropped" else "x"
    if m:
        text = m.group(3)
        new = f"{m.group(1)}- [{mark}] {text}"
    else:
        new = f"- [{mark}] {line[2:]}"
    if note:
        new += f" {note}"
    if not DONE_RX.search(new):
        new += f" done:{today.isoformat()}"
    lines[line_no] = new
    node.set_body("\n".join(lines))


def append_log(node, today, text: str):
    body = node.body.rstrip("\n")
    entry = f"- {today:%Y-%m-%d}: {text}"
    if re.search(r"^## Log\s*$", body, re.M):
        head, _, tail = body.partition("\n## Log")
        body = head + "\n## Log" + tail.rstrip("\n") + "\n" + entry
    else:
        body = body + "\n\n## Log\n\n" + entry
    node.set_body(body + "\n")
