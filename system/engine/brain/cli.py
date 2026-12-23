"""Command line: `./brain <command>`. Run `./brain --help` for the list."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path, PurePosixPath

from . import brief, clicks, days, derive, edits, helper, organize, proposals, repair
from .config import Brain
from .graph import Graph
from .journal import Journal, commit, read_log
from .lint import lint
from .lock import writing
from .model import Node
from .util import ME, iso, new_id, parse_dt, slugify
from .vault import Vault

NO_PUSH = "no-push-your-notes-are-private"


def find_root(start: Path) -> Path:
    for p in [start, *start.parents]:
        if (p / "system" / "config.yaml").exists():
            return p
    raise SystemExit("Not inside a brain (no system/config.yaml found). Use --root.")


def open_brain(args) -> Brain:
    root = Path(args.root or os.environ.get("BRAIN_ROOT") or find_root(Path.cwd()))
    now = parse_dt(args.now, None) if args.now else None
    if args.now and now is None:
        raise SystemExit(f"--now {args.now!r} is not a datetime")
    b = Brain(root)
    if now:
        b = Brain(root, now=now.replace(tzinfo=now.tzinfo or b.tz))
    return b


# ---------------------------------------------------------------- cycles
def cycle(brain: Brain, kind: str, quiet=False) -> dict:
    """The metabolism. daily: sync → repair → apply proposals → index.
    weekly adds the reflection brief, triage brief and weekly review.
    monthly is weekly plus a vitality pass (handled inside the weekly review)."""
    run = f"{kind}-{brain.clock.now():%Y%m%d-%H%M%S}"
    journal = Journal(brain, run=run)
    commit(brain, f"brain: checkpoint before {kind} cycle", actor="you")
    vault = Vault(brain)
    journal.log("engine", "cycle_start", kind)
    clicks.consume(vault, journal)
    applied, findings = repair.run(vault, journal)
    organized = organize.organize(vault, journal)
    vault.reload()
    vault.sync_registry(journal)
    day = days.day_step(vault, journal)
    vault.reload()
    prop_summary = proposals.process(vault, journal)
    more, findings = repair.run(vault, journal)
    applied += more
    derive.record_health(brain, vault, findings, applied, run)
    written = derive.generate(vault, findings, journal, applied)
    extra = []
    if kind in ("weekly", "monthly"):
        extra.append(brief.reflect_brief(vault, findings, journal))
        extra.append(brief.triage_brief(vault, journal))
        extra.append(brief.weekly_review(vault, findings, journal))
    journal.log("engine", "cycle_end", kind, f"{len(applied)} repaired, {len(findings)} open")
    committed = commit(brain, f"brain: {kind} cycle ({len(applied)} repairs, "
                              f"{len(prop_summary['applied'])} proposals applied)")
    result = {"run": run, "repaired": applied, "findings": findings, "proposals": prop_summary,
              "written": written + extra, "committed": committed, "organized": organized, "day": day}
    if not quiet:
        print_cycle(result)
    return result


def print_cycle(r):
    from collections import Counter
    sev = Counter(f.severity for f in r["findings"])
    cls = Counter(f.cls for f in r["findings"])
    print(f"cycle {r['run']}")
    org = r.get("organized") or {}
    print(f"  filed from the inbox   : {len(org.get('filed', []))}  (held for you: {len(org.get('held', []))})")
    for line in organize.describe(org)[:30]:
        print("  " + line)
    day = r.get("day") or {}
    if day:
        print(f"  day pages              : {len(day.get('closed', []))} closed, {len(day.get('carried', []))} task(s) "
              f"carried, {len(day.get('moved', []))} moved to a worklist, {len(day.get('proposed', []))} habit proposal(s)")
    print(f"  repaired automatically : {len(r['repaired'])}")
    for a in r["repaired"][:25]:
        print(f"    {a['code']} {a['path']}: {a['did']}")
    if len(r["repaired"]) > 25:
        print(f"    … {len(r['repaired']) - 25} more (see system/log/)")
    p = r["proposals"]
    print(f"  proposals              : {len(p['applied'])} applied, {len(p['held'])} awaiting you, {len(p['rejected'])} rejected")
    print(f"  open findings          : {sev.get('error', 0)} errors, {sev.get('warning', 0)} warnings, {sev.get('info', 0)} notes")
    print(f"    needs you            : {cls.get('C', 0)}   AI can propose: {cls.get('B', 0)}")
    print(f"  wrote                  : {', '.join(r['written'][:6])}{' …' if len(r['written']) > 6 else ''}")
    if r["committed"]:
        print("  committed to git")


# ---------------------------------------------------------------- commands
def cmd_status(brain, args):
    vault = Vault(brain)
    findings = lint(vault)
    from collections import Counter
    by_folder = Counter(n.folder for n in vault.live() if not n.archived)
    sev = Counter(f.severity for f in findings)
    pend = proposals.pending_proposals(brain, vault)
    print(f"brain at {brain.root}")
    spread = ", ".join(f"{k} {v}" for k, v in by_folder.items())
    print(f"  nodes: {len(vault.live())}" + (f" ({spread})" if spread else " (empty: add something with `brain add`)"))
    print(f"  findings: {sev.get('error', 0)} errors, {sev.get('warning', 0)} warnings, {sev.get('info', 0)} notes")
    print(f"  proposals pending: {len(pend)} ({sum(1 for p in pend if p['_needs_human'] and not p['_later'])} need you)")
    inbox = [n for n in vault.live() if n.folder == "inbox" and n.status == "new"]
    print(f"  inbox: {len(inbox)} to triage")
    from . import backup
    b = backup.status(brain)
    print("  backup: " + ("off (choose a folder in system/config.yaml)" if b["off"] else f"last on {b['at'][:16].replace('T', ' at ')}" if b["at"] else "none yet") +
          (f" ({b['problem']})" if b["problem"] else "" if b["ready"] else " (choose a password: brain backup --set-password)"))


def cmd_capture(brain, args):
    """Save first, ask the AIs with nothing locked, then file."""
    journal = Journal(brain)
    text = " ".join(args.text).strip() or sys.stdin.read().strip()
    if not text:
        raise SystemExit("nothing to capture")
    with writing(brain):
        nid, rel, _ = edits.capture(Vault(brain), journal, text, title=args.title, channel=args.channel,
                                    actor=args.actor, file_it=False)
    if args.raw:
        print(f"captured {nid} → {rel} (left in the inbox)")
        return
    print(f"captured {nid}")
    ready = edits.read(brain, nid)
    with writing(brain):
        vault = Vault(brain)
        report = edits.file(vault, journal, nid, ready)
        for line in organize.describe(report):
            print(line)
        derive.generate(vault, lint(vault), journal)
        commit(brain, f"brain: captured and filed {nid}", actor=args.actor)


def cmd_today(brain, args):
    """Make sure today's page exists (closing past days), then show today."""
    if not days.enabled(brain):
        raise SystemExit("this brain has no days/ compartment")
    journal = Journal(brain)
    vault = Vault(brain)
    commit(brain, "brain: checkpoint before today", actor="you")
    vault.sync_registry(journal)
    clicks.consume(vault, journal)
    rep = days.day_step(vault, journal)
    vault.reload()
    vault.sync_registry(journal)
    derive.generate(vault, lint(vault), journal)
    page = days.find_day(vault, brain.clock.today())
    print(f"today: {page.path}")
    if rep.get("closed"):
        print(f"  closed {len(rep['closed'])} earlier page(s); carried {len(rep['carried'])} task(s), "
              f"moved {len(rep['moved'])} to a worklist")
    marks = days.habit_marks(vault, page)
    for m in marks:
        state = {"done": "[x]", "skipped": "[-]"}.get(m.state, "[ ]")
        print(f"  {state} {m.node.title if m.node else days._plain(m.text)}")
    for t in days.open_tasks(page):
        print(f"  [ ] {t}")
    print("  details: derived/today.md")
    commit(brain, "brain: today's page", actor="engine")


def cmd_ui(brain, args):
    """Rebuild the visual page and open it in the default browser."""
    from .ui import PAGE
    journal = Journal(brain)
    vault = Vault(brain)
    vault.sync_registry(journal)
    clicked = clicks.consume(vault, journal)
    if days.enabled(brain) and days.open_today(vault, journal):
        vault.reload()
        vault.sync_registry(journal)
    derive.generate(vault, lint(vault), journal)
    page = brain.path(*PAGE.split("/"))
    for why in clicked["failed"]:
        print(f"  could not apply a click: {why}")
    if clicked["applied"]:
        commit(brain, f"brain: {clicked['applied']} click(s) from the page", actor="you")
        print(f"applied {clicked['applied']} waiting click(s)")
    if args.no_open:
        print(f"your brain: {page} (a copy to read; `brain ui` opens the one that saves)")


def open_page(brain, args):
    """After the rebuild, outside the write lock: the helper needs it too."""
    import webbrowser
    from .ui import PAGE
    url = helper.start(brain)
    if not url:
        print("The page's helper did not start, so this copy can only be read. Details: system/state/helper.log")
        url = brain.path(*PAGE.split("/")).as_uri()
    else:
        print("Your brain is open in the browser. Clicks are saved while the page is open.")
    webbrowser.open(url)


def cmd_live(brain, args):
    """Let the brain look after itself on this computer, or stop that."""
    from . import live
    if args.what in ("start", "run"):               # what Windows calls, with no window to print in
        try:
            r = live.start(brain) if args.what == "start" else live.run(lambda: open_brain(args))
        except Exception as e:  # noqa: BLE001
            helper.note(brain, f"live {args.what}: {type(e).__name__}: {e}")
            raise
        if args.what == "run":
            print("; ".join(r["did"]) or r["why"] or "nothing worked")
            for name, why in r["failed"].items():
                print(f"  {name} did not finish: {why}")
        return
    if args.what == "on":
        live.switch_on(brain)
        print("live: your brain now looks after itself on this computer")
    elif args.what == "off":
        print("off: nothing runs by itself any more" if live.switch_off(brain) else "it was off already")
        return
    elif args.what == "now":
        live.now(brain)
        print(f"Windows has started this evening's work now; {ME} live says how it went, in a minute or so")
        return
    s = live.state(brain)
    if not s.get("on"):
        print(f"not live: nothing runs by itself ({ME} live on)" if live.WINDOWS else f"off: {live.ONLY}")
        return
    c, say = live.config(brain), lambda k: s[k][:16].replace("T", " at ") if s.get(k) else "not yet"
    print(f"live since {say('on')}")
    print(f"  every evening at {c['evening'][0]:02d}:{c['evening'][1]:02d}: upkeep (last: {say('upkeep')})" + (f", then the backup (last: {say('backup')})" if live.backs_up(brain) else ". There is no backup yet: see “Backups” in README.md"))
    print(f"  every {c['weekly'].capitalize()}: the weekly review (last: {say('weekly')})")
    if s.get("asked"):
        print("  at work right now, or about to be")
    if s.get("problem"):
        print(f"  did not finish: {s['problem']}. It tries again every half hour; why is in system/state/helper.log")
    for name in live.tasks(brain).values():
        if not live.there(name):
            print(f"  missing in Windows: the task {name!r}. Put it back with: {ME} live on")


def cmd_ask(brain, args):
    from . import ask
    with writing(brain):
        found = ask.passages(Vault(brain))
    r = ask.answer(brain, found, " ".join(args.question), private=args.private)
    if r["found"]:
        print(r["answer"])
        print("\nfrom: " + "; ".join(f"[{i}] {n['title']}" for i, n in enumerate(r["notes"], 1)))
    else:
        print("Your notes don't say.")
    if r["by"]:
        print("answered by " + {"claude": "Claude", "local": "the AI on this computer"}[r["by"]] + (f" ({r['why']})" if r.get("why") else ""))
    if r["left_out"]:
        print(f"{r['left_out']} private note(s) also matched and were left out; add --private to ask the AI on this computer instead")


def cmd_phone(brain, args):
    """The phones that are connected, and how to shut one out."""
    from .phone import Phones
    phones = Phones(lambda: brain)
    if args.off:
        phones.switch_off()
        print("off: no phone can open your brain now")
        return
    if args.new_pin:
        if not _at_a_keyboard():
            raise ValueError(f"type the PIN yourself, in a terminal window: {ME} phone --new-pin")
        import getpass
        pin = getpass.getpass("New PIN (4 to 12 digits, nothing shows while you type): ")
        if pin != getpass.getpass("The same again: "):
            raise ValueError("the two are not the same; nothing changed")
        phones.set_pin(pin, sure=True)
        print("PIN saved. Private notes ask for it on this computer and on your phone.")
        return
    if args.disconnect:
        mine = [d for d in phones.status()["devices"] if args.disconnect.lower() in (d["name"].lower(), d["id"])]
        if not mine:
            raise ValueError(f"no connected phone is called {args.disconnect!r}")
        for d in mine:
            phones.drop(d["id"])
            print(f"disconnected {d['name']}")
        return
    s = phones.status()
    print(f"phone: {'on' if s['on'] else 'off'}, PIN {'set' if s['pin'] else 'not chosen yet'}")
    for d in s["devices"]:
        print(f"  {d['name']}, connected {d['since'][:10]}, last here {d['seen'][:16].replace('T', ' ')}")
    if not s["devices"]:
        print("  none connected: open the page (brain ui), go to Sync and press Connect a phone")


def cmd_backup(brain, args):
    """Make, check or put back a locked copy. Takes the write lock itself, only while reading files."""
    from pathlib import Path
    from . import backup
    if args.set_password:
        return _choose_password(brain)
    if args.restore:
        if not args.to:
            raise SystemExit("say where it goes: brain backup --restore FILE --to NEW-FOLDER")
        import getpass
        own = brain.path(*backup.KEY).exists()
        r = backup.restore(Path(args.restore), Path(args.to),
                           lambda: backup.password_of(brain) if own else getpass.getpass("Backup password: "))
        print(f"put back {r['files']} files as they were on {r['made'][:16].replace('T', ' at ')}")
        print(f"your brain: {r['root']}")
        return None
    if args.check:
        r = backup.check(brain)
        print(f"{r['name']} opens, and all {r['files']} files in it are whole ({r['nodes']} notes, {r['errors']} errors).")
        print("It matches your brain exactly." if not r["changed"] else
              f"{len(r['changed'])} file(s) changed since it was made: " + ", ".join(r["changed"][:5]) + (" ..." if len(r["changed"]) > 5 else ""))
        return None
    r = backup.make(brain, writing, force=args.force)
    if not r["made"]:
        print(f"nothing changed since {r['name']}, so that copy is still up to date")
        return None
    print(f"made {r['name']}: {r['files']} files, {r['size'] / 1e6:.1f} MB, locked, opened again and checked")
    print(f"in {r['where']}")
    if r["thinned"]:
        print(f"removed {len(r['thinned'])} old copies")
    return None


def _at_a_keyboard() -> bool:
    """Someone can type here. Windows also answers yes for an empty input (NUL), so there the console itself is asked."""
    try:
        if not sys.stdin.isatty():
            return False
        if os.name != "nt":
            return True
        import ctypes
        import msvcrt
        mode = ctypes.c_ulong()
        return bool(ctypes.windll.kernel32.GetConsoleMode(ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdin.fileno())), ctypes.byref(mode)))
    except (AttributeError, OSError, ValueError):
        return False


def _choose_password(brain):
    import getpass
    from . import backup
    if not _at_a_keyboard():
        raise SystemExit("run this in your own terminal window: the password is typed there and never shown")
    print("Choose the password that locks your backups. What you type stays invisible.")
    print("Four unrelated words work well. Write it down somewhere safe: without it nobody can")
    print("open the backups, and nobody can reset it.\n")
    while True:
        first = getpass.getpass("Password: ")
        why = backup.weak(first)
        if why:
            print(f"That one will not do: {why}.\n")
            continue
        if getpass.getpass("Again: ") == first:
            break
        print("The two did not match. Try again.\n")
    had = brain.path(*backup.KEY).exists()
    backup.set_password(brain, first)
    print("\nSaved for your account on this computer. Next: brain backup")
    if had:
        print("Copies made before now still open with the old password.")


def cmd_habits(brain, args):
    from . import habits
    vault = Vault(brain)
    stats = habits.compute(vault)
    if not stats:
        print("no habits yet: brain add \"habit: meditate 10 min every morning\"")
        return
    cfg = habits.config(brain)
    for s in stats:
        a30 = s.adherence(30)
        last = f"{s.this_week} of {s.per_week} this week" if s.per_week else s.last()
        print(f"{s.node.title} ({s.node.status}, day {s.day_n} of {cfg['automatic_after_days']}+): {last}, "
              f"30 days {'-' if a30 is None else f'{a30:.0%}'}, misses in a row {s.misses_in_row}")
        if habits.chosen(s):
            print(f"    in focus: {habits.streak_text(s, brain.clock.today())}")
        if s.suggestion:
            print(f"    {s.suggestion}")
    hard = habits.focus(stats, brain)
    if hard:
        print("focus here: " + ", ".join(s.node.title for s in hard))
    print("details: derived/habits.md")


def cmd_classify(brain, args):
    from .classify import get_classifier
    from .textparse import split_items
    vault = Vault(brain)
    clf = get_classifier(vault)
    text = " ".join(args.text)
    context, items = split_items(text)
    results = clf.classify_many(items, context) if hasattr(clf, "classify_many") else [clf.classify(t, context) for t in items]
    for r in results:
        print(f"{r.title!r}\n  {r.explain()}")
        if r.related:
            print("  similar: " + "; ".join(f"{n.title} ({s:.2f})" for n, s in r.related[:3]))


def cmd_organize(brain, args):
    journal = Journal(brain, run=f"organize-{brain.clock.now():%Y%m%d-%H%M%S}")
    vault = Vault(brain)
    commit(brain, "brain: checkpoint before organize", actor="you")
    clicks.consume(vault, journal)
    report = organize.organize(vault, journal)
    for line in organize.describe(report):
        print(line)
    if not any(report.values()):
        print("  everything is already in its place")
    vault.reload()
    applied, findings = repair.run(vault, journal)
    derive.generate(vault, findings, journal, applied)
    commit(brain, "brain: organize")


def cmd_watch(brain, args):
    """Poll for new captures and dropped files; file them as they arrive."""
    import time
    print(f"watching {brain.root} every {args.interval}s (Ctrl-C to stop)")
    try:
        while True:
            with writing(brain):
                _watch_once(brain)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("stopped")


def _watch_once(brain):
    vault = Vault(brain)
    waiting = [n for n in vault.live() if n.folder == "inbox" and n.status == "new" and not n.fm.get("held")]
    dropped = [p for p in brain.root.glob("*.md") if p.name not in organize.ROOT_DOCS]
    journal = Journal(brain)
    opened = bool(clicks.waiting(vault) and clicks.consume(vault, journal)["applied"])
    opened = days.open_today(vault, journal) or opened
    if opened and not (waiting or dropped):
        derive.generate(vault, lint(vault), journal)
        commit(brain, "brain: today's page")
    if waiting or dropped:
        report = organize.organize(vault, journal)
        for line in organize.describe(report):
            print(line)
        vault.reload()
        derive.generate(vault, lint(vault), journal)
        commit(brain, "brain: filed new captures (watch)")


def cmd_taxonomy(brain, args):
    from .taxonomy import Taxonomy
    vault = Vault(brain)
    tax = Taxonomy(brain)
    from collections import Counter
    counts = Counter(tax.resolve(n.fm.get("category")) for n in vault.live() if not n.archived)
    def show(cid, depth):
        c = tax.categories[cid]
        print(f"{'  ' * depth}{tax.name(cid)} [{cid}] · {counts.get(cid, 0)} · {c.get('status')}")
        for k in sorted(tax.children(cid)):
            show(k, depth + 1)
    for cid in sorted(k for k in tax.live() if not tax.parent(k)):
        if counts.get(cid) or tax.children(cid) or args.all:
            show(cid, 0)
    tags = Counter(t for n in vault.live() for t in n.fm.get("tags") or [])
    print("tags: " + ", ".join(f"{t} ({c})" for t, c in tags.most_common(40)))


def cmd_new(brain, args):
    journal = Journal(brain)
    vault = Vault(brain)
    ch = brain.by_type.get(args.type) or brain.charters.get(args.type)
    if not ch:
        raise SystemExit(f"unknown type {args.type!r}. Known: {', '.join(brain.by_type)}")
    now = brain.clock.now()
    nid = new_id(now, vault.all_ids())
    fm = {"id": nid, "type": ch.node_type, "title": args.title, "status": ch.initial_status,
          "created": iso(now), "updated": iso(now), "author": "human"}
    for kv in args.field or []:
        k, _, v = kv.partition("=")
        fm[k.strip()] = v.strip()
    for link_spec in args.link or []:
        rel, _, target = link_spec.partition(":")
        t, _how = vault.resolve(target)
        if not t:
            raise SystemExit(f"link target {target!r} not found")
        fm.setdefault("links", []).append({"rel": rel, "to": t.id})
    body = ch.body_template or "\n"
    body = f"\n# {args.title}\n\n{body.strip()}\n" if body.strip() else f"\n# {args.title}\n"
    rel = vault.unique_path(ch.folder, slugify(args.title))
    vault.save(Node(path=PurePosixPath(rel), fm=fm, body=body))
    journal.log(args.actor, "create", nid, str(rel))
    print(f"created {ch.node_type} {nid} → {rel}")


def cmd_lint(brain, args):
    vault = Vault(brain)
    findings = lint(vault)
    if args.json:
        print(json.dumps([f.as_dict() for f in findings], indent=1, ensure_ascii=False))
        return
    for f in findings:
        if f.severity == "info" and not args.all:
            continue
        print(f"{f.severity:7} {f.code} [{f.cls or '-'}] {f.path}: {f.message}")
    print(f"{len(findings)} finding(s); class A are fixed by `./brain repair`.")


def cmd_repair(brain, args):
    journal = Journal(brain, run=f"repair-{brain.clock.now():%Y%m%d-%H%M%S}")
    vault = Vault(brain)
    if not args.dry_run:
        commit(brain, "brain: checkpoint before repair", actor="you")
    applied, findings = repair.run(vault, journal, dry_run=args.dry_run)
    verb = "would fix" if args.dry_run else "fixed"
    for a in applied:
        print(f"{verb} {a['code']} {a['path']}: {a.get('did') or a.get('would')}")
    print(f"{len(applied)} {verb}; {sum(1 for f in findings if f.cls == 'C')} need you.")
    if not args.dry_run:
        commit(brain, f"brain: repair ({len(applied)} fixes)")


def cmd_index(brain, args):
    journal = Journal(brain)
    vault = Vault(brain)
    vault.sync_registry(journal)
    written = derive.generate(vault, lint(vault), journal)
    print("wrote " + ", ".join(written))


def cmd_apply(brain, args):
    journal = Journal(brain)
    vault = Vault(brain)
    s = proposals.process(vault, journal, only=args.proposal)
    for pid, done in s["applied"]:
        print(f"applied {pid}: " + "; ".join(done))
    for pid, why in s["held"]:
        print(f"held    {pid}: " + "; ".join(why))
    for pid, why in s["rejected"]:
        print(f"rejected {pid}: " + "; ".join(why))
    if s["applied"]:
        commit(brain, f"brain: applied {len(s['applied'])} proposal(s)")


def cmd_decide(brain, args, decision):
    if not proposals.decide(brain, args.proposal, decision, getattr(args, "reason", "") or ""):
        raise SystemExit(f"no pending proposal {args.proposal}")
    Journal(brain).log("you", f"proposal_{decision}", args.proposal, getattr(args, "reason", "") or "")
    cmd_apply(brain, argparse.Namespace(proposal=args.proposal))  # applies or moves to rejected/


def cmd_brief(brain, args):
    journal = Journal(brain)
    vault = Vault(brain)
    vault.sync_registry(journal)
    findings = lint(vault)
    if args.kind == "reflect":
        print(brief.reflect_brief(vault, findings, journal))
    elif args.kind == "triage":
        print(brief.triage_brief(vault, journal))
    else:
        print(brief.weekly_review(vault, findings, journal))


def cmd_find(brain, args):
    vault = Vault(brain)
    q = " ".join(args.query).lower()
    hits = []
    for n in vault.live():
        hay = (n.title + "\n" + n.body).lower()
        if q in hay:
            hits.append((n.title.lower().count(q) * 5 + hay.count(q), n))
    for _, n in sorted(hits, key=lambda h: -h[0])[: args.limit]:
        print(f"{n.id}  {n.path}  ({n.status})  {n.title}")
    if not hits:
        print("no matches")


def cmd_log(brain, args):
    for e in read_log(brain, args.n):
        print(f"{e['ts']}  {e.get('actor', '?'):9} {e['op']:18} {e.get('target', '')}  {e.get('detail', '')}")


def cmd_graph(brain, args):
    vault = Vault(brain)
    n, _ = vault.resolve(args.node)
    if not n:
        raise SystemExit("not found")
    g = Graph(vault)
    print(f"{n.title} ({n.id}, {n.folder}, {n.status})")
    for e in g.out.get(n.id, []):
        t = vault.by_id[e.dst]
        print(f"  → {e.rel:12} {t.title} ({t.id})")
    for e in g.inc.get(n.id, []):
        s = vault.by_id[e.src]
        inv = (brain.relations.get(e.rel) or {}).get("inverse", e.rel)
        print(f"  ← {inv:12} {s.title} ({s.id})")


def cmd_demo(brain_unused, args):
    from .demo import build
    path = build(Path(args.path), Path(__file__).resolve().parents[3])
    print(f"demo brain created at {path}")
    print(f"try:  ./brain --root {path} lint   then   ./brain --root {path} cycle weekly")


def cmd_example(args):
    """An invented person's brain, to look at before adding anything to your own."""
    from .example import build
    path = build(Path(args.path), Path(__file__).resolve().parents[3])
    brain = Brain(path)
    with writing(brain):
        r = cycle(brain, "weekly", quiet=True)
    print(f"example brain written to {path}: {len(Vault(brain).live())} notes, {len(r['organized']['filed'])} of them filed just now")
    print(f'look around:  {ME} --root "{path}" ui')


def cmd_setup(brain):
    """Checks what is here, and makes sure that notes cannot be uploaded by accident."""
    import shutil
    import subprocess
    from . import ai, phone
    from .journal import QUIET, is_git_repo
    git = lambda *a: subprocess.run(["git", *a], cwd=brain.root, capture_output=True, text=True, **QUIET)
    print(f"your brain: {brain.root}")
    print(f"  Python {sys.version.split()[0]} and PyYAML: fine")
    if not shutil.which("git"):
        print("  git: not found. The brain works without it, but keeps no history. Get it from git-scm.com")
    elif not is_git_repo(brain.root):
        print("  git: this folder keeps no history yet. To keep one: git init")
    else:
        print("  git: keeps the history of every change, on this computer only")
        for key, value in {"user.name": "Second brain", "user.email": "brain@localhost"}.items():
            if not git("config", key).stdout.strip():
                git("config", key, value)                          # only in this folder, and only if there is none
        if git("remote", "get-url", "origin").returncode == 0:
            git("remote", "set-url", "--push", "origin", NO_PUSH)
            git("config", "pull.rebase", "false")                  # an update is merged with your notes...
            git("config", "merge.ours.driver", "true")             # ...and your own categories win (.gitattributes)
            print("       uploading is switched off (git push), so your notes cannot end up on GitHub by accident;")
            print("       updates to the engine still come in with: git pull")
    have = lambda yes: "found" if yes else "not found"
    print("optional, all off until you switch them on (see README.md):")
    print(f"  AI: Claude Code {have(ai.claude_program())}, Ollama {have(shutil.which('ollama'))}; {'on' if ai.enabled(brain) else 'off'}")
    print(f"  phone: Tailscale {have(phone.program())}")
    from .backup import Trouble, gpg, off
    try:
        lock = gpg()
    except Trouble:
        lock = None
    print(f"  locked backups: gpg {have(lock)}; {'off' if off(brain) else 'on'}")
    from . import live
    print(f"  looking after itself: {'on' if live.on(brain) else f'off ({ME} live on)' if live.WINDOWS else 'on Windows only; elsewhere with a crontab line'}")
    print(f"\nNext: {ME} ui")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="brain", description="Maintenance engine for a self-maintaining second brain.")
    ap.add_argument("--root", help="brain folder (default: search upward from here, or $BRAIN_ROOT)")
    ap.add_argument("--now", help=argparse.SUPPRESS)  # pin the clock, for tests and demos
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="one-screen summary")
    sub.add_parser("today", help="today's page: create it (closing past days) and show habits and tasks")
    p = sub.add_parser("ui", help="open the visual page: daily life, the brain by area, mind map, search")
    p.add_argument("--no-open", action="store_true", help="only rebuild derived/brain.html")
    p.add_argument("--stop", action="store_true", help="stop the page's helper now (it also stops by itself)")
    sub.add_parser("helper", help=argparse.SUPPRESS)  # started by `ui`, in the background
    sub.add_parser("habits", help="how well each habit sticks, and where to focus")
    p = sub.add_parser("ask", help="ask a question; the answer comes from your own notes")
    p.add_argument("question", nargs="+")
    p.add_argument("--private", action="store_true", help="use private notes too: only the AI on this computer answers")
    p = sub.add_parser("phone", help="which phones may open your brain; switch that off (connect one on the page, under Sync)")
    p.add_argument("--off", action="store_true", help="close the private link: no phone gets in until you connect one again")
    p.add_argument("--new-pin", action="store_true", help="choose a new PIN, for example when you forgot the old one")
    p.add_argument("--disconnect", metavar="NAME", help="shut out one phone, for example a lost one")
    p = sub.add_parser("live", help="let the brain look after itself on this computer (Windows): on | off | now | status")
    p.add_argument("what", nargs="?", default="status", choices=["on", "off", "now", "status", "start", "run"],
                   help="now: do this evening's work at once. (Windows itself calls start and run)")
    p = sub.add_parser("backup", help="make a locked copy of everything in the folder you chose")
    p.add_argument("--set-password", action="store_true", help="choose the password that locks the copies")
    p.add_argument("--check", action="store_true", help="open the newest copy and compare it with the brain")
    p.add_argument("--force", action="store_true", help="make a copy even if nothing changed")
    p.add_argument("--restore", metavar="FILE", help="put a copy back, into the new folder given with --to")
    p.add_argument("--to", metavar="FOLDER")
    p = sub.add_parser("capture", aliases=["add"], help="add anything: it is filed, categorized and tagged at once")
    p.add_argument("text", nargs="*")
    p.add_argument("--raw", action="store_true", help="leave it in the inbox instead of filing it")
    p.add_argument("--title")
    p.add_argument("--channel", default="cli")
    p.add_argument("--actor", default="you")
    p = sub.add_parser("new", help="create a node from its charter, e.g. new goal \"Run a half marathon\"")
    p.add_argument("type")
    p.add_argument("title")
    p.add_argument("--field", action="append", help="key=value (repeatable)")
    p.add_argument("--link", action="append", help="rel:target (repeatable), e.g. serves:health")
    p.add_argument("--actor", default="you")
    p = sub.add_parser("classify", help="preview how text would be filed, without filing it")
    p.add_argument("text", nargs="+")
    sub.add_parser("organize", help="file the inbox, label everything, heal the taxonomy")
    p = sub.add_parser("watch", help="keep filing new captures and dropped files as they arrive")
    p.add_argument("--interval", type=int, default=10)
    p = sub.add_parser("taxonomy", help="show categories and tags with counts")
    p.add_argument("--all", action="store_true", help="include unused seed categories")
    p = sub.add_parser("lint", help="run every check, change nothing")
    p.add_argument("--json", action="store_true")
    p.add_argument("--all", action="store_true", help="include notes")
    p = sub.add_parser("repair", help="apply mechanical (class A) fixes until clean")
    p.add_argument("--dry-run", action="store_true")
    sub.add_parser("index", help="regenerate derived/")
    p = sub.add_parser("apply", help="validate and apply pending proposals")
    p.add_argument("proposal", nargs="?")
    p = sub.add_parser("approve", help="approve a held proposal and apply it")
    p.add_argument("proposal")
    p = sub.add_parser("reject", help="reject a pending proposal")
    p.add_argument("proposal")
    p.add_argument("--reason", default="")
    p = sub.add_parser("brief", help="write an agent brief: reflect | triage | weekly")
    p.add_argument("kind", choices=["reflect", "triage", "weekly"])
    p = sub.add_parser("cycle", help="run the metabolism: daily | weekly | monthly")
    p.add_argument("kind", choices=["daily", "weekly", "monthly"])
    p = sub.add_parser("find", help="plain-text search over titles and bodies")
    p.add_argument("query", nargs="+")
    p.add_argument("--limit", type=int, default=15)
    p = sub.add_parser("graph", help="show a node's typed links in and out")
    p.add_argument("node")
    p = sub.add_parser("log", help="recent events")
    p.add_argument("-n", type=int, default=30)
    sub.add_parser("setup", help="check this computer, and make sure notes cannot be uploaded by accident")
    p = sub.add_parser("example", help="write an example brain with invented notes into a new folder")
    p.add_argument("path")
    p = sub.add_parser("demo", help="build a practice brain with deliberate defects")
    p.add_argument("path")

    args = ap.parse_args(argv)
    if args.cmd == "ui" and sys.stdout is None:
        return _from_icon(args)
    return _run(args)


def _from_icon(args):
    """`brain ui` started by the desktop icon, with no window to print in: if anything
    goes wrong, write it down and still show the last copy of the page."""
    import webbrowser
    from .ui import PAGE
    brain = open_brain(args)
    try:
        return _run(args)
    except (Exception, SystemExit) as e:  # noqa: BLE001
        helper.note(brain, f"the icon could not open the page: {type(e).__name__}: {e}")
        page = brain.path(*PAGE.split("/"))
        if page.exists():
            webbrowser.open(page.as_uri())


def _run(args):
    if args.cmd == "demo":
        return cmd_demo(None, args)
    if args.cmd == "example":
        return cmd_example(args)
    brain = open_brain(args)
    if args.cmd == "setup":
        return cmd_setup(brain)
    table = {
        "status": cmd_status, "capture": cmd_capture, "new": cmd_new, "lint": cmd_lint,
        "repair": cmd_repair, "index": cmd_index, "apply": cmd_apply, "brief": cmd_brief,
        "find": cmd_find, "log": cmd_log, "graph": cmd_graph, "add": cmd_capture,
        "classify": cmd_classify, "organize": cmd_organize, "watch": cmd_watch, "taxonomy": cmd_taxonomy,
        "today": cmd_today, "habits": cmd_habits, "ui": cmd_ui,
    }
    if args.cmd == "helper":
        return helper.serve(lambda: open_brain(args))
    if args.cmd == "ui" and args.stop:
        print("stopped" if helper.stop(brain) else "the helper was not running")
        return None
    if args.cmd in ("backup", "ask", "phone", "live"):
        try:
            return {"backup": cmd_backup, "ask": cmd_ask, "phone": cmd_phone, "live": cmd_live}[args.cmd](brain, args)
        except (ValueError, TimeoutError) as e:
            raise SystemExit(str(e)) from None
    if args.cmd in ("watch", "status", "lint", "find", "log", "graph", "classify", "taxonomy", "habits"):
        return table[args.cmd](brain, args)      # these only read, or take turns themselves
    if args.cmd in ("capture", "add"):
        try:
            return cmd_capture(brain, args)
        except TimeoutError as e:
            raise SystemExit(str(e)) from None
    try:
        with writing(brain):
            if args.cmd == "cycle":
                cycle(brain, args.kind)
            elif args.cmd in ("approve", "reject"):
                cmd_decide(brain, args, args.cmd)
            else:
                table[args.cmd](brain, args)
    except TimeoutError as e:
        raise SystemExit(str(e)) from None
    if args.cmd == "ui" and not args.no_open:
        open_page(brain, args)
    return None


if __name__ == "__main__":
    main()
