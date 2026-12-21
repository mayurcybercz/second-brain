"""Self-repair: apply class-A fixes until the brain converges.

Every fix is mechanical and meaning-preserving (assign an id, normalize a
status spelling, rewrite a link after a rename, stamp a done date, archive a
processed capture). Fixes never touch `updated`, because they are upkeep, not
new thinking. Each one is logged; in a git repo the whole pass is one commit.
"""
from __future__ import annotations

from pathlib import PurePosixPath

from .lint import Finding, lint
from .util import new_id
from .worklist import stamp_done, sweep_done

MAX_PASSES = 5


def apply_fix(vault, node, fix: dict) -> str:
    kind = fix["kind"]
    today = vault.brain.clock.today()
    if kind == "new_id":
        nid = new_id(vault.brain.clock.now(), vault.all_ids())
        old = node.id
        node.set("id", nid)
        return f"id {old} -> {nid}" if old else f"id assigned {nid}"
    if kind == "set_field":
        node.set(fix["field"], fix["value"])
        return f"{fix['field']} = {fix['value']!r}"
    if kind == "set_link":
        links = node.fm.get("links") or []
        links[fix["index"]][fix["key"]] = fix["value"]
        node.dirty = True
        return f"links[{fix['index']}].{fix['key']} = {fix['value']!r}"
    if kind == "rewrite_wikilink":
        node.set_body(node.body.replace(fix["old"], fix["new"]))
        return f"{fix['old']} -> {fix['new']}"
    if kind == "stamp_done":
        node.set_body(stamp_done(node.body, fix["line"], today))
        return f"stamped line {fix['line'] + 1} done:{today}"
    if kind == "sweep_done":
        body, moved = sweep_done(node.body, today, fix["days"])
        node.set_body(body)
        return f"swept {moved} finished item(s) under '## Done'"
    if kind == "adopt_category":
        from .taxonomy import Taxonomy
        tax = Taxonomy(vault.brain)
        parent = None
        for part in [p for p in str(fix["value"]).strip("/").split("/") if p.strip()]:
            existing = tax.resolve(f"{parent}/{part}" if parent else part)
            parent = existing or tax.create(part.strip(), parent, [part.strip().lower()], by="you",
                                            now=vault.brain.clock.now(), status="established")
        tax.save()
        node.set("category", parent)
        return f"category {fix['value']!r} adopted as {parent!r}"
    if kind == "move_to_folder":
        return "move"  # handled after saving, see run()
    if kind == "archive":
        return "archive"  # handled after saving, see run()
    raise ValueError(f"unknown fix kind {kind}")


def run(vault, journal, dry_run: bool = False) -> tuple[list[dict], list[Finding]]:
    """Repair until no class-A findings remain (or MAX_PASSES).

    Returns (applied fixes, remaining findings)."""
    applied: list[dict] = []
    for _ in range(MAX_PASSES):
        if not dry_run:
            vault.sync_registry(journal)
        findings = lint(vault)
        auto = [f for f in findings if f.cls == "A" and f.fix]
        if dry_run:
            return [{"code": f.code, "path": f.path, "would": f.message} for f in auto], findings
        if not auto:
            return applied, findings
        by_path: dict[str, list[Finding]] = {}
        for f in auto:
            by_path.setdefault(f.path, []).append(f)
        for path, group in by_path.items():
            node = next((n for n in vault.nodes if str(n.path) == path), None)
            if node is None:
                continue
            # a node needs a stable id before anything else is logged against it
            group.sort(key=lambda f: (f.fix["kind"] != "new_id", f.fix["kind"] == "archive"))
            archive = False
            move_to = None
            for f in group:
                if f.fix["kind"] == "archive":
                    archive = True
                    continue
                if f.fix["kind"] == "move_to_folder":
                    move_to = f.fix["folder"]
                    _feedback(vault, node, f.fix.get("feedback"), journal)
                    continue
                if f.fix.get("feedback"):
                    _feedback(vault, node, f.fix["feedback"], journal)
                what = apply_fix(vault, node, f.fix)
                journal.log("engine", "repair", node.id or path, f"{f.code} {what}", path=path)
                applied.append({"code": f.code, "path": path, "node": node.id, "did": what})
            if node.dirty:
                vault.save(node)
            if move_to:
                dest = vault.unique_path(move_to, node.stem)
                old = node.path
                vault.move(node, dest)
                journal.log("engine", "repair", node.id, f"F005 moved {old} -> {dest}", path=str(old))
                applied.append({"code": "F005", "path": str(old), "node": node.id, "did": f"moved to {dest}"})
            if archive:
                today = vault.brain.clock.today()
                node.set("archived", today.isoformat())
                vault.save(node)
                dest = PurePosixPath("archive") / node.path
                if (vault.brain.root / dest).exists():
                    dest = dest.with_name(f"{dest.stem}-{node.id}{dest.suffix}")
                old = node.path
                vault.move(node, dest)
                journal.log("engine", "archive", node.id, f"{old} -> {dest}")
                applied.append({"code": "T004", "path": str(old), "node": node.id, "did": f"archived to {dest}"})
        vault.reload()
    vault.sync_registry(journal)
    return applied, lint(vault)


def _feedback(vault, node, fb, journal):
    """Corrections you make are remembered: the classifier learns from them."""
    if not fb:
        return
    import json
    from .util import iso
    p = vault.brain.path("system", "state", "feedback.jsonl")
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"ts": iso(vault.brain.clock.now()), "node": node.id, "title": node.title, **fb},
                           ensure_ascii=False) + "\n")
    journal.log("engine", "learned", node.id, f"you changed {fb['field']} {fb['was']!r} → {fb['now']!r}")
