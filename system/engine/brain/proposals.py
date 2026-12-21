"""Agents propose; the engine disposes.

An AI agent never edits human-owned nodes directly. It writes a proposal file
to system/proposals/pending/. The engine validates every operation against the
schema, the charters and the node's AI policy, then either applies it, holds
it for your decision, or rejects it with reasons. Everything is logged.

Proposal file (markdown with frontmatter; the body is free-form rationale):

    ---
    proposal: p-20261212-k3f9        # optional, assigned if missing
    actor: gardener                  # who wrote it
    protocol: reflect                # which protocol it followed
    rationale: one line on why
    decision: pending                # you set approve | reject
    ops:
      - {op: add_link, node: <id>, rel: supports, to: <id>}
      - {op: set_field, node: <id>, field: next_action, value: "Call the physio"}
      - {op: append_section, node: <id>, heading: Connections, text: "..."}
      - {op: create_node, type: research, title: "...", fields: {question: "..."}, body: "...",
         links: [{rel: derived_from, to: <id>}]}
      - {op: mark_processed, node: <capture id>, into: [<id>, ...]}
      - {op: add_tag, node: <id>, tag: running}
      - {op: remove_link, node: <id>, rel: related, to: <id>}       # always needs you
      - {op: archive, node: <id>}                                   # always needs you
      - {op: supersede, node: <old id>, by: <new id>}               # always needs you
      - {op: replace_body, node: <id>, was: <hash>, text: "..."}    # a tidy; always needs you
    ---
"""
from __future__ import annotations

import re
from datetime import timedelta
from pathlib import PurePosixPath

from .model import Node, parse_markdown, render_markdown
from .util import iso, new_id, parse_date, replace, slugify, text_hash

OPS = {"add_link", "remove_link", "set_field", "append_section", "add_tag", "create_node",
       "mark_processed", "archive", "supersede", "create_compartment", "update_item", "replace_body"}
ALWAYS_HUMAN = {"remove_link", "archive", "supersede", "create_compartment", "replace_body"}
CHARTER_TEMPLATE = """---
compartment: {name}
node_type: {node_type}
description: {description}
required: []
fields: {{}}
statuses: [active, archived]
initial_status: active
terminal_statuses: [archived]
owner: human
ai_policy: propose
ai_create: allow
expects_links: []
orphan_ok: true
cadence: {{half_life_days: 60}}
archive: {{after_terminal_days: 90, auto: false}}
resurface: false
---

# {title}

Created on {date} from the category '{category}', after it collected enough
notes to deserve its own place. Edit this charter to give the compartment its
own fields, lifecycle and rules; the engine picks the changes up on its next run.
"""
PROP_DIR = ("system", "proposals")


def _dir(brain, state):
    d = brain.path(*PROP_DIR, state)
    d.mkdir(parents=True, exist_ok=True)
    return d


def load(path) -> tuple[dict, str]:
    fm, body, err, _ = parse_markdown(path.read_text(encoding="utf-8"))
    if err:
        return {"_error": err}, body
    return fm, body


def pending_proposals(brain, vault=None) -> list[dict]:
    """Pending proposals, annotated with whether they need a human (no writes)."""
    out = []
    files = sorted(_dir(brain, "pending").glob("*.md"))
    if not files:
        return out
    if vault is None:
        from .vault import Vault  # local import: avoids a cycle at module load
        vault = Vault(brain)
    for f in files:
        fm, _ = load(f)
        fm.setdefault("proposal", f.stem)
        errors, needs = validate(vault, fm)
        fm["_errors"], fm["_needs_human"], fm["_file"] = errors, bool(needs) and not errors, f
        until = parse_date(fm.get("later"))             # "not now": out of sight until that day
        fm["_later"] = until.isoformat() if until and until > brain.clock.today() else None
        out.append(fm)
    return out


# ---------------------------------------------------------------- validation
def validate(vault, prop: dict) -> tuple[list[str], list[str]]:
    """Return (errors, reasons a human must approve)."""
    brain = vault.brain
    errors, needs = [], []
    if prop.get("_error"):
        return [prop["_error"]], []
    ops = prop.get("ops")
    if not isinstance(ops, list) or not ops:
        return ["no ops"], []
    if prop.get("confirm"):
        needs.append("this is a question for you")
    protected = set(brain.schema.get("protected_fields") or [])
    rels = brain.relations
    link_human = (brain.config.get("links") or {}).get("ai_may_link_human_nodes", True)

    def node(i, key="node"):
        nid = op.get(key)
        n = vault.by_id.get(str(nid)) if nid else None
        if n is None:
            errors.append(f"op {i}: {key} {nid!r} not found")
        return n

    for i, op in enumerate(ops):
        kind = op.get("op") if isinstance(op, dict) else None
        if kind not in OPS:
            errors.append(f"op {i}: unknown op {kind!r} (allowed: {', '.join(sorted(OPS))}; there is no delete)")
            continue
        if kind in ALWAYS_HUMAN:
            needs.append(f"op {i}: {kind} is a judgment call")
        if kind == "create_compartment":
            name = str(op.get("name") or "")
            if not re.fullmatch(r"[a-z][a-z0-9-]{1,30}", name):
                errors.append(f"op {i}: compartment name {name!r} must be lowercase letters, digits and dashes")
            elif name in brain.charters or brain.path(name).exists() or name in ("system", "derived", "archive"):
                errors.append(f"op {i}: {name!r} already exists")
            continue
        if kind == "create_node":
            ch = brain.by_type.get(op.get("type"))
            if not ch:
                errors.append(f"op {i}: unknown type {op.get('type')!r}")
                continue
            if not op.get("title"):
                errors.append(f"op {i}: create_node needs a title")
            for k in (op.get("fields") or {}):
                if k in protected or k in ("id", "status"):
                    errors.append(f"op {i}: create_node may not set {k!r}")
            if ch.ai_create != "allow":
                needs.append(f"op {i}: creating a {ch.node_type} needs approval")
            for j, l in enumerate(op.get("links") or []):
                if l.get("rel") not in rels:
                    errors.append(f"op {i}: links[{j}] relation {l.get('rel')!r} unknown")
                if not vault.resolve(str(l.get("to", "")))[0] and not _created_in(prop, l.get("to")):
                    errors.append(f"op {i}: links[{j}] target {l.get('to')!r} not found")
            continue
        n = node(i)
        if n is None:
            continue
        ch = vault.charter(n)
        human_owned = vault.policy(n) == "propose"
        if kind in ("add_link", "remove_link"):
            if op.get("rel") not in rels:
                errors.append(f"op {i}: relation {op.get('rel')!r} unknown")
            if not vault.resolve(str(op.get("to", "")))[0] and not _created_in(prop, op.get("to")):
                errors.append(f"op {i}: target {op.get('to')!r} not found")
            if kind == "add_link":
                if (rels.get(op.get("rel")) or {}).get("judgment"):
                    needs.append(f"op {i}: a '{op.get('rel')}' link is a judgment call")
                elif human_owned and not link_human:
                    needs.append(f"op {i}: {n.id} is human-owned")
        elif kind == "set_field":
            f = op.get("field")
            if not f or f in protected:
                errors.append(f"op {i}: field {f!r} cannot be set by a proposal")
            if f == "status":
                if op.get("value") not in ch.statuses:
                    errors.append(f"op {i}: status {op.get('value')!r} not in {ch.statuses}")
                elif ch.is_terminal(op.get("value")):
                    needs.append(f"op {i}: closing a node is a judgment call")
            if human_owned:
                needs.append(f"op {i}: {n.id} is human-owned")
        elif kind in ("append_section", "add_tag"):
            if kind == "append_section" and not (op.get("heading") and op.get("text")):
                errors.append(f"op {i}: append_section needs heading and text")
            if kind == "append_section" and ch.raw:
                errors.append(f"op {i}: raw material is immutable")
            if human_owned and kind == "append_section":
                needs.append(f"op {i}: {n.id} is human-owned")
        elif kind == "update_item":
            if n.type not in ("worklist", "collection"):
                errors.append(f"op {i}: update_item applies to worklists and collections")
            elif _find_item(n, str(op.get("item", ""))) is None:
                errors.append(f"op {i}: no open item {op.get('item')!r} in {n.title}")
            if op.get("state") not in ("done", "dropped"):
                errors.append(f"op {i}: state must be done or dropped")
        elif kind == "mark_processed":
            if n.type != "capture":
                errors.append(f"op {i}: mark_processed only applies to inbox captures")
            for t in op.get("into") or []:
                if str(t) not in vault.by_id and not _created_in(prop, t):
                    errors.append(f"op {i}: processed_into target {t!r} not found")
        elif kind == "supersede":
            if not vault.by_id.get(str(op.get("by"))):
                errors.append(f"op {i}: successor {op.get('by')!r} not found")
        elif kind == "replace_body":
            errors += [f"op {i}: {e}" for e in _tidy_errors(vault, n, ch, op)]
    return errors, needs


# ---------------------------------------------------------------- tidying
LIST_NUMBER_RX = re.compile(r"^[ \t]*\d+[.)][ \t]+", re.MULTILINE)
URL_RX = re.compile(r"https?://[^\s<>()\[\]]+")


def original_of(vault, n):
    """The raw capture that keeps this node's exact original words, if there is one."""
    for l in n.links:
        if l.get("rel") == "derived_from":
            src = vault.by_id.get(str(l.get("to")))
            src_charter = vault.charter(src) if src else None
            if src_charter and src_charter.raw and src.body.strip():
                return src
    return None


def tidy_losses(old: str, new: str) -> list[str]:
    """Facts a tidy may never lose: every link and every number in the old text.
    (Meaning is the owner's to judge, which is why a tidy always waits for them.)"""
    def facts(text):
        urls = {u.rstrip(".,;:!?") for u in URL_RX.findall(text)}
        rest = re.sub(r"(?<=\d),(?=\d)", "", LIST_NUMBER_RX.sub("", URL_RX.sub(" ", text)))
        return urls, {d.lstrip("0") or "0" for d in re.findall(r"\d+", rest)}
    old_urls, old_nums = facts(old)
    new_urls, new_nums = facts(new)
    return sorted(old_urls - new_urls) + sorted(old_nums - new_nums, key=lambda d: (len(d), d))


def _tidy_errors(vault, n, ch, op) -> list[str]:
    text = op.get("text")
    if not isinstance(text, str) or not text.strip():
        return ["replace_body needs the tidied text"]
    if ch is None or ch.raw or ch.temporary:
        return ["raw material and day pages are never rewritten"]
    if original_of(vault, n) is None:
        return [f"{n.title}: no raw capture keeps the original words, so it cannot be tidied"]
    if str(op.get("was") or "") != text_hash(n.body):
        return [f"{n.title}: the note changed after this tidy was written (was: should be {text_hash(n.body)})"]
    lost = tidy_losses(n.body, text)
    return [f"{n.title}: the tidy loses {', '.join(lost[:8])}"] if lost else []


def _created_in(prop, ref) -> bool:
    return any(o.get("op") == "create_node" and o.get("ref") == ref for o in prop.get("ops") or [])


# ---------------------------------------------------------------- applying
def _touch(vault, n):
    n.set("updated", iso(vault.brain.clock.now()))


def apply_ops(vault, prop: dict, journal) -> list[str]:
    brain = vault.brain
    pid = prop["proposal"]
    actor = str(prop.get("actor") or "agent")
    now = brain.clock.now()
    done, refs = [], {}
    stamp = f"<!-- added by {actor} via {pid} on {now:%Y-%m-%d} -->"

    def resolve(x):
        x = str(x)
        return refs.get(x) or (vault.resolve(x)[0].id if vault.resolve(x)[0] else x)

    for op in prop["ops"]:
        kind = op["op"]
        if kind == "create_compartment":
            done.append(_create_compartment(vault, op, journal, now))
            continue
        if kind == "create_node":
            ch = brain.by_type[op["type"]]
            nid = new_id(now, vault.all_ids())
            fm = {"id": nid, "type": ch.node_type, "title": op["title"], "status": ch.initial_status,
                  "created": iso(now), "updated": iso(now), "author": "ai"}
            fm.update(op.get("fields") or {})
            links = [{"rel": l["rel"], "to": resolve(l["to"])} for l in op.get("links") or []]
            if links:
                fm["links"] = links
            body = op.get("body") or ch.body_template or ""
            body = f"\n# {op['title']}\n\n{stamp}\n\n{body.strip()}\n"
            rel = vault.unique_path(ch.folder, slugify(op["title"]))
            n = Node(path=PurePosixPath(rel), fm=fm, body=body)
            vault.save(n)
            vault.nodes.append(n)
            vault.by_id[nid] = n
            if op.get("ref"):
                refs[str(op["ref"])] = nid
            done.append(f"created {ch.node_type} {nid} at {rel}")
            continue
        n = vault.by_id[str(op["node"])]
        if kind == "add_link":
            links = n.fm.get("links") or []
            entry = {"rel": op["rel"], "to": resolve(op["to"])}
            if op.get("note"):
                entry["note"] = op["note"]
            if not any(l.get("rel") == entry["rel"] and str(l.get("to")) == entry["to"] for l in links):
                links.append(entry)
                n.set("links", links)
                n.dirty = True
            done.append(f"{n.id} {op['rel']} -> {entry['to']}")
        elif kind == "remove_link":
            target = resolve(op["to"])
            links = [l for l in n.fm.get("links") or [] if not (l.get("rel") == op["rel"] and str(l.get("to")) == target)]
            n.set("links", links)
            done.append(f"{n.id} removed {op['rel']} -> {target}")
        elif kind == "set_field":
            n.set(op["field"], op["value"])
            _touch(vault, n)
            done.append(f"{n.id} {op['field']} = {op['value']!r}")
        elif kind == "add_tag":
            tags = list(n.fm.get("tags") or [])
            if op["tag"] not in tags:
                tags.append(op["tag"])
                n.set("tags", tags)
            done.append(f"{n.id} tagged {op['tag']}")
        elif kind == "append_section":
            block = f"\n## {op['heading']}\n\n{stamp}\n{op['text'].strip()}\n"
            n.set_body(n.body.rstrip("\n") + "\n" + block)
            _touch(vault, n)
            done.append(f"{n.id} appended section {op['heading']!r}")
        elif kind == "replace_body":
            n.set_body("\n" + op["text"].strip("\n") + "\n")
            n.set("tidied", now.date().isoformat())
            _touch(vault, n)
            done.append(f"{n.id} tidied (original kept in {original_of(vault, n).id})")
        elif kind == "update_item":
            from .evolve import update_line
            line_no = _find_item(n, str(op["item"]))
            note = ""
            if op.get("link_to") and str(op["link_to"]) in vault.by_id:
                t = vault.by_id[str(op["link_to"])]
                note = f"→ [[{t.path.with_suffix('')}|{t.title}]]"
            update_line(n, line_no, op["state"], now.date(), note)
            done.append(f"{n.id} item '{op['item']}' marked {op['state']}")
        elif kind == "mark_processed":
            into = [resolve(t) for t in op.get("into") or []]
            n.set("status", "processed")
            n.set("processed_into", into)
            done.append(f"{n.id} processed into {into}")
        elif kind == "archive":
            n.set("archived", now.date().isoformat())
            vault.save(n)
            dest = PurePosixPath("archive") / n.path
            vault.move(n, dest)
            done.append(f"{n.id} archived to {dest}")
            continue
        elif kind == "supersede":
            succ = vault.by_id[resolve(op["by"])]
            n.set("status", "superseded" if "superseded" in vault.charter(n).statuses else n.status)
            n.set("superseded_by", succ.id)
            links = succ.fm.get("links") or []
            if not any(l.get("rel") == "supersedes" and str(l.get("to")) == n.id for l in links):
                links.append({"rel": "supersedes", "to": n.id})
                succ.set("links", links)
                succ.dirty = True
            _touch(vault, succ)
            vault.save(succ)
            done.append(f"{succ.id} supersedes {n.id}")
        if n.dirty:
            vault.save(n)
    for d in done:
        journal.log(actor, "apply", pid, d, via="proposal")
    return done


def process(vault, journal, only: str | None = None) -> dict:
    """Validate and apply pending proposals. Returns a summary."""
    brain = vault.brain
    summary = {"applied": [], "held": [], "rejected": []}
    for f in sorted(_dir(brain, "pending").glob("*.md")):
        prop, body = load(f)
        if "_error" not in prop and not prop.get("proposal"):
            prop["proposal"] = f.stem
        pid = prop.get("proposal", f.stem)
        if only and pid != only and f.stem != only:
            continue
        errors, needs = validate(vault, prop)
        decision = str(prop.get("decision", "pending")).lower()
        if errors or decision == "reject":
            prop["result"] = {"rejected": iso(brain.clock.now()), "errors": errors or ["rejected by you"]}
            _move(brain, f, "rejected", prop, body)
            journal.log("engine", "proposal_rejected", pid, "; ".join(errors) or "rejected by decision")
            summary["rejected"].append((pid, errors or ["rejected by you"]))
            continue
        if needs and decision != "approve":
            summary["held"].append((pid, needs))
            continue
        done = apply_ops(vault, prop, journal)
        prop["result"] = {"applied": iso(brain.clock.now()), "changes": done}
        _move(brain, f, "applied", prop, body)
        journal.log("engine", "proposal_applied", pid, f"{len(done)} change(s) by {prop.get('actor', 'agent')}")
        summary["applied"].append((pid, done))
        vault.reload()
    return summary


def decide(brain, pid: str, decision: str, reason: str = "") -> bool:
    for f in _dir(brain, "pending").glob("*.md"):
        prop, body = load(f)
        if prop.get("proposal") == pid or f.stem == pid:
            prop["decision"] = decision
            if reason:
                prop["decision_reason"] = reason
            f.write_text(render_markdown(prop, body, ["proposal", "actor", "protocol", "rationale", "decision"]),
                         encoding="utf-8", newline="\n")
            return True
    return False


# ---------------------------------------------------------------- deciding on the page, with a way back
PUT_OFF = 7         # days until "not now" is asked again


def _find(brain, pid: str, *states):
    for state in states:
        for f in _dir(brain, state).glob("*.md"):
            prop, body = load(f)
            if prop.get("proposal") == pid or f.stem == pid:
                return f, prop, body
    return None, None, None


def settle(vault, journal, pid: str, what: str) -> tuple[str, dict]:
    """The owner decides about one suggestion: approve, later, now or reject. Returns (what happened,
    how to take it back). Raises ValueError with a reason they can read."""
    brain = vault.brain
    f, prop, body = _find(brain, pid, "pending")
    if f is None:
        raise ValueError("this suggestion is not there any more")
    back = {"pid": pid, "what": what, "file": f.name, "was": f.read_text(encoding="utf-8"), "nodes": [], "made": []}
    if what in ("later", "now"):
        until = brain.clock.today() + timedelta(days=PUT_OFF)
        prop.pop("later", None)
        if what == "later":
            prop["later"] = until.isoformat()
        _write(f, prop, body)
        journal.log("you", "proposal_" + ("put_off" if what == "later" else "taken_up"), pid, prop.get("later") or "", via="page")
        return (f"Put off until {until:%A} {until.day} {until:%B}" if what == "later" else "Back on the list"), back
    if what not in ("approve", "reject"):
        raise ValueError(f"{what!r} is not something you can decide")
    if what == "approve":
        errors, _ = validate(vault, prop)
        if errors:
            raise ValueError("it no longer fits your notes (" + "; ".join(re.sub(r"^op \d+: ", "", e) for e in errors[:2]) + ")")
    touched = {str(op.get(k)) for op in prop.get("ops") or [] for k in ("node", "by") if op.get(k)} & set(vault.by_id)
    before, known = {i: (str(vault.by_id[i].path), _text(vault, i)) for i in touched}, set(vault.by_id)
    decide(brain, pid, what, "on the page")
    done = process(vault, journal, only=prop.get("proposal") or f.stem)
    vault.reload()
    vault.sync_registry(journal)
    if what == "reject":
        return "Turned down. Nothing in your notes changed", back
    if not done["applied"]:
        raise ValueError("it could not be applied; your notes are as they were")
    back["nodes"] = [{"node": i, "path": p, "text": t, "after": text_hash(_text(vault, i))} for i, (p, t) in before.items() if i in vault.by_id]
    back["made"] = sorted(set(vault.by_id) - known)
    if any(op.get("op") == "create_compartment" for op in prop.get("ops") or []):
        back = None                                     # a new folder with its own rules is not taken back with one click
    return "Approved" + _about(vault, prop, back), back


def _about(vault, prop, back) -> str:
    ids = list(dict.fromkeys([str(op["node"]) for op in prop["ops"] if op.get("node")] + (back or {}).get("made", [])))
    names = [f"“{vault.by_id[i].title}”" for i in ids if i in vault.by_id]
    return "" if not names else f": {names[0]} is changed" if len(names) == 1 else f": {len(names)} notes are changed"


def _text(vault, nid) -> str:
    return (vault.brain.root / vault.by_id[nid].path).read_text(encoding="utf-8")


def _write(f, prop, body):
    f.write_text(render_markdown({k: v for k, v in prop.items() if not k.startswith("_")}, body, ["proposal", "actor", "protocol", "rationale", "decision"]),
                 encoding="utf-8", newline="\n")


def unsettle(vault, journal, back: dict) -> str:
    """Take a decision back: the notes as they were, and the suggestion on the list again."""
    brain = vault.brain
    for b in back["nodes"]:
        n = vault.by_id.get(b["node"])
        if n is None or text_hash(_text(vault, b["node"])) != b["after"]:
            raise ValueError("one of these notes was changed again since, so they stay as they are now")
    f, _, _ = _find(brain, back["pid"], "applied", "rejected", "pending")
    if f is None:
        raise ValueError("this suggestion is not there any more")
    for b in back["nodes"]:
        n = vault.by_id[b["node"]]
        if str(n.path) != b["path"]:
            vault.move(n, PurePosixPath(b["path"]))
        (brain.root / b["path"]).write_text(b["text"], encoding="utf-8", newline="\n")
    for nid in back["made"]:                            # nothing is deleted: what it made goes to the archive
        n = vault.by_id.get(nid)
        if n is not None and not n.archived:
            n.set("archived", brain.clock.today().isoformat())
            vault.save(n)
            vault.move(n, PurePosixPath("archive") / n.path)
    f.write_text(back["was"], encoding="utf-8", newline="\n")
    replace(f, _dir(brain, "pending") / back["file"])
    vault.reload()
    vault.sync_registry(journal)
    journal.log("you", "proposal_undone", back["pid"], back["what"], via="page")
    return "Taken back. The suggestion is on the list again"


def _move(brain, f, state, prop, body):
    clean = {k: v for k, v in prop.items() if not k.startswith("_")}
    dest = _dir(brain, state) / f.name
    # Rewrite in place, then move: one rename, no delete (works on mounts that forbid deletion).
    f.write_text(render_markdown(clean, body, ["proposal", "actor", "protocol", "rationale", "decision", "result"]),
                 encoding="utf-8", newline="\n")
    replace(f, dest)


def new_proposal(brain, actor: str, protocol: str, rationale: str, ops: list[dict], body: str = "") -> str:
    """Helper for agents and scripts that prefer calling Python to writing YAML."""
    pid = "p-" + new_id(brain.clock.now())
    fm = {"proposal": pid, "actor": actor, "protocol": protocol, "rationale": rationale,
          "decision": "pending", "ops": ops}
    (_dir(brain, "pending") / f"{pid}.md").write_text(render_markdown(fm, body or "\n", []), encoding="utf-8", newline="\n")
    return pid


def _singular(name: str) -> str:
    special = {"people": "person", "recipes": "recipe", "series": "series", "notes": "note"}
    if name in special:
        return special[name]
    return name[:-1] if name.endswith("s") and not name.endswith("ss") else name


def _create_compartment(vault, op, journal, now) -> str:
    """Make a new compartment (folder + charter) and move a category's notes into it."""
    brain = vault.brain
    name = op["name"]
    node_type = _singular(name)
    if node_type in brain.by_type:
        node_type = f"{node_type}-item"
    cat = op.get("from_category") or ""
    folder = brain.path(name)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "_charter.md").write_text(CHARTER_TEMPLATE.format(
        name=name, node_type=node_type, title=name.replace("-", " ").capitalize(),
        description=f"Notes about {name.replace('-', ' ')}.", date=now.date().isoformat(), category=cat or "-"),
        encoding="utf-8", newline="\n")
    moved = 0
    if cat:
        for n in list(vault.live()):
            if n.type == "note" and str(n.fm.get("category")) == cat and not n.archived:
                n.set("type", node_type)
                vault.save(n)
                dest = vault.unique_path(name, n.stem)
                vault.move(n, dest)
                moved += 1
    brain.reload_charters()
    vault.reload()
    journal.log("engine", "compartment_created", name, f"type {node_type}; {moved} note(s) moved in")
    return f"created compartment {name}/ (type {node_type}) and moved {moved} note(s) into it"


def _find_item(node, text: str):
    """Line number of the open list item whose text matches."""
    from .evolve import _strip_item
    from .worklist import ITEM_RX
    want = _strip_item(text).lower()
    for i, line in enumerate(node.body.split("\n")):
        m = ITEM_RX.match(line)
        if m and m.group(2) == " " and _strip_item(m.group(3)).lower() == want:
            return i
        if not m and line.startswith(("- ", "* ")) and _strip_item(line[2:]).lower() == want:
            return i
    return None
