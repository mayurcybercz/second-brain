# Architecture: how this brain exists, updates and repairs itself

Version 1.1 (0.8 was the first public one. 0.9: what is there already comes first, section 4. 0.10: private notes on the
phone without the computer, locked, section 9. 1.0: it can look after itself, section 2. 1.1: pictures on notes, habits in detail
and the weekly review on the page, section 6; and an extra for Windows, a panel by the clock, section 2). Everything here works with plain files and a
terminal, with any AI or none: the built-in rules are always there underneath. The
visual page is one more view of those files, never a second place they live. Why it is
built this way: [PHILOSOPHY.md](PHILOSOPHY.md). "The owner" is you, the person whose
notes these are.

## 1. How it exists

### Layers

```
 you ─┐            agents (any model) ─┐
      │ capture                        │ proposals
      ▼                                ▼
 ┌──────────┐   triage    ┌───────────────────────┐   engine    ┌──────────────┐
 │   RAW    │ ──────────▶ │        NODES          │ ──────────▶ │   DERIVED    │
 │ inbox/   │             │ areas goals plans     │  regenerate │ now.md       │
 │ sources/ │             │ habits worklists      │             │ brain.html   │
 │immutable │             │ schedules ideas       │             │ today habits │
 │fingerprint│            │ research philosophies │             │ index.md     │
 └──────────┘             │ collections interests │             │ review.md    │
                          │ notes                 │             │ health.md    │
                          │ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ │             │ maps/ graph  │
                          │ days (temporary)      │             └──────────────┘
                          └───────────────────────┘
                                     ▲  ▲
          system/: constitution · schema · charters · config · protocols
                   proposals · log · registry · health history
```

| Layer | Who writes | Rule |
| --- | --- | --- |
| Raw (`inbox/`, `sources/`) | you, capture tools | body immutable; fingerprinted on first sight |
| Nodes | you directly; AI via proposals (or directly where the charter says `edit`) | versioned, typed, linked |
| Derived (`derived/`) | the engine only | disposable; rebuilt every cycle; hand edits saved then replaced |
| System (`system/`) | you; engine writes logs and state | the rules and the memory of the system itself |
| Pictures (`pictures/`) | you, by the page or the phone | never changed, never deleted; a note names the ones it shows. Not in git; in every backup, if you make them |

### Anatomy of a node

```markdown
---
id: 20261212-k3f9            # permanent identity (survives renames)
type: goal                   # must match the compartment's charter
title: Run a half marathon
status: active               # from the charter's lifecycle
created: 2026-12-12T21:46:00+00:00
updated: 2026-12-12T21:46:00+00:00   # bumped by real changes, never by repairs
reviewed: 2026-12-12          # optional; resets the review clock
author: human                 # human | ai | mixed
horizon: quarter              # charter-specific field
links:
  - {rel: serves, to: 20261201-hlth}
---

# Run a half marathon

Free-form body. Wikilinks like [[q1-training-block]] are untyped links.
```

### Compartments as microsystems

Each compartment's `_charter.md` is machine-readable frontmatter plus a human
explanation. The engine has no hard-coded knowledge of goals or ideas; it
reads charters.

| Compartment | Lifecycle | AI policy | Self-maintenance specific to it |
| --- | --- | --- | --- |
| areas | active ↔ dormant | propose | area maps in `derived/maps/`; `category` and `covers` decide what lands in each |
| goals | active → paused / achieved / dropped | propose | must serve an area; stale after 30 days; weekly review |
| plans | draft → active ↔ on_hold → done / abandoned | propose | must serve a goal or area; deadline tracking; stale after 14 days |
| habits | building → established · paused · dropped | propose | listed on day pages when due; adherence, misses in a row, weakest weekday, skip reasons; H001–H004 |
| worklists | active → closed | edit | stamps done dates; sweeps old items under `## Done`; overdue items to now.md |
| schedules | active → paused / ended | propose | recurrence expansion; auto-ends past `until` |
| ideas | seed → sprouting → developed → used / composted | propose | never stale; resurfaced weekly |
| research | open → investigating → synthesized | edit | the AI-maintained wiki layer; stale investigations flagged |
| philosophies | tentative → held → revised / retired / superseded | propose | never overwritten; contradictions held for you; 90-day review |
| collections | active → closed | edit | checkbox entries; ticked when done or moved on; swept after 30 days |
| interests | active → dormant → retired | propose | vitality score; cooling suggestions |
| notes | active → outdated | propose | the catch-all shelf for facts and reference |
| days (temporary) | open → closed | edit (add lines, never rewrite) | one page per date; closed when the day ends; open tasks carried forward; archived after 30 days; never trains the classifier |
| inbox (raw) | new → processed / discarded | edit (frontmatter) | filed automatically; suspicious items held; auto-archive 14 days after processing |
| sources (raw) | unread → read → digested | edit (frontmatter) | injection screening (Q001) |

## 2. How it updates

### Two write paths

1. **You** edit any file directly, in any editor. The engine adapts: it
   assigns missing ids, normalizes fields, follows renames.
2. **Agents** write proposals. The engine validates each operation against the
   schema, the target's charter and its AI policy, then:
   - applies it (logged, committed), or
   - holds it in `derived/review.md` until you `approve` or `reject`, or
   - rejects it with reasons (unknown op, protected field, missing target…).

There is no delete operation. Judgment operations (archive, supersede, remove
a link, close a node, add a `contradicts` or `supersedes` link, tidy a text)
always wait for you.

### Tidying your words

Filing never touches your wording. Cleaning it up is a separate step, the
`replace_body` operation (Constitution, Article 5): spelling, grammar,
punctuation, exact duplicate lines, headings and grouping; never a changed
meaning, a dropped point or new content. The engine enforces what it can:

| Rule | How |
| --- | --- |
| you decide | it always waits; `derived/brain.html` shows the note before and after |
| the original survives | refused unless a `derived_from` link leads to a raw capture that holds the original |
| nothing factual is lost | refused if any number or link in the note is missing from the tidy |
| your newer edits win | the tidy names the text it was written for (`was:` hash); if the note changed since, it is refused |
| undoable | logged and committed; the node gets `tidied: <date>` |

### The metabolism

| Cadence | Command | What happens |
| --- | --- | --- |
| continuous | `./brain capture "…"` | text lands in `inbox/`, fingerprinted |
| on capture | `./brain add "…"` | filed, labelled and checked for updates at once |
| while open | `./brain watch` | files new captures and dropped files as they arrive |
| daily | `./brain cycle daily` | git checkpoint → registry sync → repair → organize (file, learn, label, heal taxonomy) → day step (close past days, carry tasks, open today's page, habit proposals) → apply proposals → repair → health record → regenerate `derived/` → commit |
| on demand | `./brain today` | the day step alone: today's page exists and lists today's habits |
| weekly | `./brain cycle weekly` | daily, plus reflection brief, triage brief and `derived/weekly-review.md` (with resurfaced items) |
| monthly | `./brain cycle monthly` | weekly; cooling interests and archive candidates surface in the review |
| agent passes | protocols in `system/protocols/` | triage (daily), reflect (weekly), ingest (per source), query (on demand) |
| you | 20–30 min weekly review | decide the review queue, update goals and plans |

The split of labor follows the research: cheap deterministic detection runs
every cycle; AI judgment runs weekly on a brief (the "sleep-time" pass); human
judgment is reserved for meaning.

**By itself** (`live.py`, `./brain live on`). Off until you switch it on, and on Windows only; elsewhere a line in the crontab
does the same work (README). Windows' Task Scheduler gets two small tasks, for your account only and without administrator rights:

| When | What happens |
| --- | --- |
| you sign in | the page's helper starts and stays, so the phone can always reach it. The programs under `live: open:` (Tailscale, Google Drive; none at first) open if they are not open yet. Tailscale waits until the taskbar is there: opened earlier it gives up for good |
| every half hour | one look, without a window: the helper is started again if it is gone, and whatever is due gets done |

| Due | When |
| --- | --- |
| today's page | from 06:00 |
| the daily cycle | from 21:30. On Saturday the weekly cycle takes its place |
| a backup | after it, if you set one up (section 8) |
| a test of the newest backup | with the evening's backup, when the last one is over 30 days old. A copy that does not open is made again |

- **Due stays due.** A computer that was off, a game in front, a drive that is away, a job that failed: the next look finds
  the same thing still due. Several missed evenings are made up for with one run.
- **You go first.** Nothing but the helper starts while a game is in front, and the work runs at low priority.
- **What did not come up at sign-in is tried again.** What you close later stays closed.
- **One failure never stops the others.** The page says that something did not finish; the reason goes to
  `system/state/helper.log`, because it can hold words from a note.
- **It belongs to one computer.** `system/state/live.json` remembers it, outside git and the backups, so a brain put back
  elsewhere starts out quiet. The tasks carry a mark made from the folder's path: every brain has its own.
- `./brain live off` takes both tasks away; `./brain live now` does the evening's work at once, started by
  Windows; `./brain live` says when each part last ran. Times and programs: `live:` in `system/config.yaml`.

**A panel by the clock** (`panel/`, Windows only, built by whoever wants it). It shows whether the brain is active, the phone, the
last backup and the Tailscale sign-in, and has a button for each. It is an extra: it goes through the engine's own functions, the
engine never calls it, and everything works the same without it.

- **A pause cannot get stuck.** It is a small program that holds `live.lock`, so the half-hourly look finds somebody at work. When the
  program ends, for whatever reason, the next look starts the brain again.
- **The brain does not read it.** The folder has no charter, so no file in there becomes a note. What the panel makes for itself is neither in
  git nor in a backup.

## 3. How it repairs itself

```
 detect ──▶ classify ──▶ fix ──▶ verify ──▶ record
 (lint)    A / B / C / -  (A only) (lint again,  (log + health history
                                   until clean)   + git commit)
```

### Fix classes

| Class | Meaning | Who fixes | Examples |
| --- | --- | --- | --- |
| A | mechanical, meaning-preserving, reversible | engine, automatically | missing id, status "Active" → "active", link by title → by id, wikilink to a renamed file, relation typo, stamping a done date, ending a schedule past its `until`, archiving a processed capture |
| B | needs judgment an AI can supply | agent, via proposal | goal serving no area, orphan node, candidate connections |
| C | needs your judgment | you, via `derived/review.md` | contradictions, duplicates, edited raw text, unreadable recurrence, stale goals, archive candidates |
| – | a signal, not a defect | nobody | overdue items, reviews due |

### Properties the repair loop guarantees

- **Convergence.** Repair passes repeat until no class-A finding remains (at
  most five). Each fix removes its own finding.
- **Idempotency.** A second run on a clean brain changes nothing (tested).
- **No silent meaning changes.** A-fixes touch frontmatter, link targets and
  checkbox bookkeeping only; they never bump `updated` and never edit prose.
- **Rename resilience.** The registry (`system/state/registry.json`) maps every
  id to its current path and remembers old paths and titles as aliases. A
  renamed or retitled file is detected on the next sync, and links written
  with the old name are rewritten to the new path, keeping the visible text.
- **Recoverability.** Checkpoint commit before, engine commit after; the log
  says which actor changed what and why; hand edits to derived files are
  saved to `system/state/overwritten/` before regeneration; deleted nodes
  leave a tombstone.

### The checks

| Code | Check | Class |
| --- | --- | --- |
| F001 | frontmatter cannot be parsed | C |
| F002 / F003 | missing id / duplicate id (the copy gets a new id) | A |
| F004 / F006 | missing type / unknown type | A / C |
| F007 | required field missing (defaults from the charter, H1, file time) | A or C |
| F008 / F009 | enum or status value not allowed (case fixes are automatic) | A or C |
| F010 / F011 | unreadable date or number / should be a list | C / A |
| L001 / L002 | wikilink or typed link points nowhere (with suggestions) | C |
| L003 | typed link uses a name, not an id | A |
| L004 / L005 | unknown relation (close spellings fixed) / malformed link | A or C |
| L006 | wikilink only resolvable by title, old name or id (rewritten for Obsidian) | A |
| L007 | expected link missing (charter `expects_links`) | B |
| L008 | orphan node | B |
| T001 | stale (charter `stale_days`) | C |
| T002 | due for review (charter `review_days`) | signal |
| T003 | overdue deadline, target or worklist item | signal |
| T004 | finished long ago: archive (auto where the charter says so) | A or C |
| T005 | schedule past `until` or one-off date: set ended | A |
| T006 | superseded without a successor | C |
| S001 / S002 | schedule without time / unreadable recurrence | C |
| R001 | raw text edited after capture | C |
| R002 | inbox item waiting longer than `inbox.max_age_days` | C |
| W001 / W002 | done item without date / old done items to sweep | A |
| X001 | unresolved `contradicts` link | C |
| D001 | near-duplicate titles in one compartment | C |
| Q001 | instruction-like text inside raw material (possible prompt injection) | C |
| H001 | habit missed twice in a row ("don't miss twice") | signal |
| H002 | more habits being built at once than `habits.max_building` | C |
| H003 | habit under `habits.struggling_below` adherence over 30 days | C |
| H004 | habit ready to be established (one-click proposal) | signal + proposal |
| Y001 | task carried over `days.carry_limit` times: moved to the default worklist (done by the day step) | A |

## 4. How it organizes itself

Anything you add finds its place, labels itself, and can move existing things
along. Details and the AI plug-in contract: [system/classify/README.md](system/classify/README.md).

```
 capture ─▶ split into items ─▶ is it an update? ──yes, clearly──▶ move the existing item along
                                       │                            (tick, start a plan, pause, finish)
                                       ├─ unclear ─▶ file as new + one-click question
                                       ▼ no
                              kind · category · tags ─▶ is there a home for it? ─▶ place it ─▶ mark the capture processed
                                                     (a line in a list or note that is there, else a new node)

 every organize pass: learn from corrections ─▶ label unlabelled nodes ─▶ heal the taxonomy
                      (locks + feedback log)                              (grow, promote, merge,
                                                                           split, retire, suggest)
```

Three labels per item:

| Label | Answers | Where it lives | Who grows it |
| --- | --- | --- | --- |
| kind | what is it? | its compartment folder and `type:` | fixed; new compartments are proposed |
| category | what is it about? | `category: fitness/running` (tree in `system/taxonomy.yaml`) | the engine, and you |
| tags | free labels | `tags: [...]`; tasks carry `#category` inline | the engine, and you |

**What is there already comes first** (`homes.py`). Nothing new is made while there is a place for it:

| How a home is found | Example |
| --- | --- |
| the owner says it | "add milk to my groceries" → *milk*, on that list |
| the AI that files sees the names, sections and a few lines of every list and note, and may name one | "Turn the fern once a week" → *Houseplants*, under its heading |
| names and kinds, also without an AI | "To do" is the same list as "My to-dos"; things to buy go on the list for shopping, films on the watchlist (`names` in `rules.yaml`) |

- A home takes in the owner's own words, unchanged, written like the lines around them: bullets, numbers or tick
  boxes, under the section named, or under "Newly added" when the note has sections and none was named.
- `homes.TAKES` says what may go where: a task only onto a list, never into a plain note, where it would be lost. "idea: ...",
  text longer than 300 characters, and anything the AI is less than 60% sure of get a note of their own.
- Claude is shown no private note, not even its name. The small AI on this computer names homes too freely, so its choice
  counts only if that note is also among the three closest by meaning (`second_look`).
- The page says where it went. *Make it its own note* takes the words out again (`organize.set_apart`).
- What stands there already, not ticked off, is not added twice.

**Related notes** find each other by meaning (`homes.close`, `homes.kin`), with the index that questions use, on this computer:
what all notes have in common is taken off, and pairs that are still at least 0.28 alike get a `related` link, at most three
per note. The text is never touched, private notes are left out, and a pair is linked once: a link the owner removes stays
away. The helper does this in a quiet moment after something changed. It needs Ollama; without it, nothing is linked this way.

Taxonomy healing, every organize pass:

- **Grow:** unsorted items sharing a distinctive word found a category; an
  interest founds its own; an AI backend may propose one per item.
- **Promote:** seed and emerging categories become established once used.
- **Merge:** same-name categories, and tag spellings (`books` → `book`).
- **Split:** a category over `split_at` items gets subcategories along strong themes.
- **Retire:** engine-made categories empty for 30 days.
- **Suggest:** a new compartment when 8+ notes share a category; an area when a
  top-level category has 8+ items and no area. Both wait for approval.
- **Areas:** each area owns its `category` and the ones it `covers` (an area
  *Health* can also cover fitness and food), so what you add lands in an area by itself and
  new goals and plans serve it automatically. What the area says wins over
  guessing from its name. A category no area covers shows as "Not placed yet".

Corrections win: change a category, tags, type or folder and the engine
follows, locks it, records it in `system/state/feedback.jsonl`, and the
classifier learns from it because it learns from your notes.

## 5. Temporary day pages and habits

Material changes at different speeds: a belief may hold for years, a grocery
run for an hour. Mixing them lets errands train the classifier, grow
categories and crowd `now.md`. Following pace layering ("fast learns, slow
remembers": Brand, 2018), the brain keeps exactly two groups: **day pages are
temporary; everything else is permanent by default** (Constitution, Article
12). A charter opts in with `temporary: true`; only `days/` does.

### Day pages

```
days/2026-12-13.md          type: day · status: open → closed · date: 2026-12-13

# Sat 13 Dec 2026
## Habits        habits due today and schedules with track: true, in time order
## Today         tasks for today; carried tasks marked ↻N
## Log           what happened, timestamped (end a line with #keep to keep it)
## Notes         free writing, never touched
```

| When | What the engine does |
| --- | --- |
| first cycle, capture or `./brain today` of a date | creates the page from `system/templates/day.md`, listing that date's habits |
| a habit is created during the day | adds its line to today's open page (never removes or edits lines) |
| a capture is a task for today ("…today", due today) | appends it under Today; tasks for later still go to worklists |
| a capture is a log entry ("met…", "felt…", "today I…") | appends it under Log with the time. A capture the classifier is unsure about (below `min_confidence`) is kept permanently in `notes/` and listed for a quick check; `classifier.unsure_to: day` sends short ones to the log instead; captures from `archival_channels` (imports, kept lines) never go to the log |
| a capture reports a habit and nothing else ("meditated", "skipped gym, late meeting") | ticks `[x]` or marks `[-] — reason` on today's habit line. Strict: "finished reading Deep Work" is about the book, "Read the lease" is a task |
| a capture says `whole: true` (an import, a long document) | becomes ONE node in your exact words, never split or read as an update; its `kind:` picks the compartment (your choice), `labels:` become tags, `source:` stays on the node |
| a log or notes line ends with `#keep` | the next organize pass files it as a new capture (channel `day page`), once |
| the day is over (next cycle) | open tasks move to today's page as `[>]` with ↻N+1; at `days.carry_limit` they go to the default worklist instead (Y001); the page is closed |
| 30 days after closing | archived to `archive/days/` (T004, automatic) |

What "temporary" changes elsewhere: day pages are left out of the classifier's
corpus (no votes on kind or category), of labelling, category growth and
splitting, of compartment and area suggestions, of duplicate checks and of
update matching. The index lists only the latest seven. On the page they are not
listed under *What links here* of a habit or a note: that would only be a list of dates.

### Habits

A habit node carries `recurrence` (the schedule language) or `per_week`
(flexible days), plus an optional `cue` (an if-then anchor: implementation
intentions have a medium-to-large effect on reaching goals, d = .65 over 94
tests, Gollwitzer & Sheeran 2006)
and `minimum` (the smallest version that counts). The record is the owner's
ticks on day pages; stats are recomputed from those files on every run, so
the files stay the truth and a renamed habit keeps its history (links resolve
through the registry).

| Measure | Definition |
| --- | --- |
| adherence (7, 30, 90 days) | done ÷ due on closed days; for `per_week`, done ÷ target per completed week |
| last 14 | "12 of 14": consistency, the number every habit shows |
| streak | only for a habit the owner stars (`focus: true`): days in a row, or weeks that reached `per_week`, and the best so far. A skipped day, a day it was not due and a day without a page pause it; a missed day ends it. Because seeing a broken streak lowers motivation (Silverman & Barasch, 2023), the page then shows the best one instead of a zero |
| misses in a row | consecutive due days not done (skips count); two in a row raises H001 |
| weakest weekday | a weekday at least 25 points below the habit's average, with 3+ samples |
| skip reasons | the text after `[-]` lines, counted |
| progress | day N of 66+: typical (median) time to feel automatic is 59–66 days, but the mean is 106–154 and people range from 4 to 335 (Singh et al., 2024, 20 studies). A minimum to wait, not a finish line |
| difficulty | 1 − 30-day adherence, plus misses in a row; ranks the "Focus here" list when nothing is starred |

Each "Focus here" habit gets one suggestion, the most specific evidence first:
a skip reason given three times or more → plan for it; a weak weekday → move it
off that day; low adherence and no `minimum` → make it smaller; no `cue` →
anchor it; otherwise misses in a row → do the smallest version today. Too many
being built → pause one. Status changes stay the owner's: H004 writes a one-click
proposal, it never sets `established` itself.

Views: `derived/today.md` (today's habits and routine with status, today's
events, today's and due tasks, carried tasks), `derived/habits.md` (the
table, routine adherence, focus, skip reasons), a "Habits: focus here"
section in `now.md`, habit, carry and log sections in the weekly review, and *Habits* on the
page (section 6): the streak now and the longest ones with their dates, the share of the last 30
days, every day of the last months, and how each weekday does.

## 6. The visual page

`derived/brain.html` shows the whole brain in a browser: one self-contained file
(markup, styles, script, drawings, data), rebuilt with the rest of `derived/` on
every add, `today` and cycle, and opened by `./brain ui`. Nothing goes online. Its one
dependency is three.js for the 3D island, kept in the engine (`page/three.min.js`, MIT
licence) and copied into the file, never fetched. It is not committed to git: it is rebuilt at any time, and it
holds a copy of every note. How it looks and why: [DESIGN.md](DESIGN.md).

| Tab | Shows |
| --- | --- |
| Daily life | a 3D island with a place for each of five shelves (to-dos, shopping, routines, watch next, scratch); beside it today's tasks, schedule and habits. A starred habit has a tracker: its streak and five weeks |
| Brain | one wall of note cards. A card has the shape of its picture, or is a few lines of text in the colour of its life area; a private one shows its picture and its name, never its words. The buttons on top show one area at a time; what that area has on Daily life is counted there, and unfolds when pressed |
| Mind map | a living web: a brain of threads in the middle, the life areas around it, every note's title on a label at its area, and threads for the links between notes. Opening an area flies there and lists its notes by kind; closing it, or a note, brings the whole map back |
| Sync (at the right of the bar) | held proposals, tidies as before and after, judgment calls, the last backup, the connected phones and the PIN |

Two views open from Daily life: *Habits* (*In detail*, or a habit's dots) and *Your week*.
A reader opens any note over any tab; search covers all titles and text.

What moves is drawn by `page/island.js` and `page/web.js`, one at a time, through one
loop (`page/stage.js`) that rests in a hidden tab, twenty seconds after the window lost
the keyboard, and whenever the owner chose *Calm*. The sky follows the clock, or stays
day or night if you prefer. Without 3D graphics the shelves are plain cards.

Three fields decide where a note shows up. All are optional:

| Field | Values | Default |
| --- | --- | --- |
| `board` | `daily` (used and changed often), `brain` (kept and built on) | the charter's `board:`; daily for days, habits, worklists and schedules |
| `shelf` | `todos`, `shopping`, `routines`, `watch`, `scratch` | judged from the type and title |
| `sensitive` | `true` | not set. The title stays readable; the text needs the PIN (section 9), or a click as long as there is no PIN. Its pictures show |

**Saving from the page.** Habits are ticked with a + next to each one, tasks are
added and ticked under Today, a new habit has its own + (it keeps the name and the pace the
owner gives it), and worklists take new lines and ticks. *Modify brain* takes anything: it is saved at once, filed a moment later exactly as
`./brain add` does, and the page says where it went. *Edit* opens a note as it looks and lets the owner type in it. `./brain ui`
opens the page through a small helper on this computer (`helper.py`), because a page
opened as a file may not write to a folder:

| Step | What happens |
| --- | --- |
| a click | shows at once; the helper appends it to `system/page/events.jsonl`, then `clicks.py` applies it to the file it belongs to, usually within a fifth of a second |
| not saved | the page takes the click back and says why |
| undo | clicking again appends another line; nothing is ever removed from that file |
| a change elsewhere | an edit in another program, a command or a new day shows on the open page within seconds, unless you are typing. It takes in the new data (`data`) and draws again; only a newer engine makes it load again |
| a quiet moment | the helper commits the clicks to git |
| the page is closed | the helper stops about a minute later, or after 30 minutes without a request. With a phone connected it stays for 12 hours after the last request. When the brain looks after itself (section 2), it stays until the computer goes off |

The helper and the commands take turns through a write lock (`lock.py`). The
file `derived/brain.html` on its own is a copy to read.

**Editing a note** (`edits.py`). The owner changing their own note needs no
proposal, as in any editor. They can change the title, the text, the life area, the
board, the state, the tags, how often a habit is due, and whether it is private.

| Rule | How |
| --- | --- |
| nothing is lost on the way | the page turns the text into the editable view and back before it opens; a note that does not come back the same is edited as plain text |
| no silent overwriting | an edit names the version it started from; if the file changed since, the page says so and keeps what was typed |
| the engine's parts stay | id, links, dates and the engine's own comments are kept; an old title keeps working in links |
| raw stays raw | captures and sources cannot be edited, and the page no longer shows captures |

**Correcting and removing by saying so** (`change.py`).
The same box that adds also takes "remove umbrella", "change Tunely to 130", "fix the
spelling in recipes", "remove the note Board games" or "remove duplicates from meals":

| Step | What happens |
| --- | --- |
| find | every place it is in is listed, the named note first, private lines covered. Nothing changes |
| choose | a tick for each place; for a removal the whole line or only those words; for a correction the new wording, which can be typed over |
| ticked already | only what is certain: one single place, "everything about …", or an exact replacement. What the AI on this computer suggests is never ticked |
| apply | all of it or nothing, and only on lines that still read as shown. A whole note is archived, not deleted |
| undo | one click, for the last ten changes, unless the note changed again since |

An ordinary task ("fix the leaking tap") names nothing that is there, so it is simply
added. Wishes the rules cannot read go to the AI on this computer, never to Claude, because
private notes are searched too. Captures keep the first words, and so does git.

**Pictures on notes** (`pictures.py`, `page/pictures.js`, `page/wall.js`).

| Step | What happens |
| --- | --- |
| it comes in | pasted (Ctrl+V), dropped, chosen, or shared from the phone's gallery. With a note open it goes on that note; otherwise it becomes a card of its own. A life area can have one too |
| before it is sent | the page makes it smaller (WebP) and makes a small one for the wall. That also drops what a camera writes into it, such as the place |
| on the computer | the helper looks at the bytes: only a real WebP, JPEG or PNG of a sensible size is taken. It becomes `pictures/<day>-<fingerprint>.webp`, so the same one sent twice is kept once |
| on the note | `pictures:` in the frontmatter lists them; the first is on top, instead of the drawing of the life area. Another can be put on top or taken off, with Undo. Taking off never deletes the file |
| of a private note | **they show like any other, on the computer and the phone, and only the words wait for the PIN.** Two kinds stay behind the PIN with their words (`phone.holds`): those on a note that holds a password or the like, and on the phone those on a day page. The engine cannot see what is in a picture: a photo of a document on a private note can be seen |
| never | to an AI, or into git (it would grow for good; the file never changes, so it needs no history). The backup takes every picture along; without one there is no second copy |

**The weekly review** (`review.py`, `page/review.js`). From Saturday (`live:
weekly:`, on every system) Daily life offers *Your week* until it is finished, put off, or the next one starts. One
card at a time: the week in numbers, at most six questions with one-press answers, last something
old worth another look.

| Asked about | When | Answers |
| --- | --- | --- |
| a task (two at most) | moved on three times or more, or three days late | plan it for Monday · keep it · drop it |
| a plan (two at most) | has not moved for longer than its charter allows (two weeks) | still on it · pause it · drop it |
| a goal | no plan serves it, or nothing in it changed for long. Not again for four weeks | add a first step for today · yes, it is · pause it · drop it |
| a habit | the hardest one to keep, under 70% of the last 30 days. Not again for four weeks | keep going · put it in focus · pause it |
| an interest | cooling off | yes · not right now · let it go |

Every answer is a click like any other, so it is logged, can be taken back (*Change it*) and works on
the phone without the computer. "Drop" is a state, nothing is deleted. Private notes are never asked about. The registry
keeps what was answered this week and what stood there before.

**Deciding in Sync** (`proposals.settle`). Each suggestion has three buttons:

| Button | What happens | Undo |
| --- | --- | --- |
| Approve | the same checks and steps as `./brain approve`; if the note changed since, nothing happens and the page says why | the notes go back word for word and the suggestion returns; what it had created is archived. Not for a new compartment |
| Not now | `later:` a week ahead in the proposal; it leaves the list and the counts until then, and can be taken up sooner | yes |
| No thanks | moved to `proposals/rejected/`; the notes stay as they are | yes |

Only the page can decide, with its secret address; no AI has a way to these buttons.

Notes can still be edited in any program. `sensitive` and the PIN guard the page; they do
not protect the file or git history. That needs encryption.

## 7. The two AIs

Two AIs file new things and answer questions (`ai.py`). Both are
optional and off until you switch them on (`ai.enabled` in `system/config.yaml`), both only pick from what the engine allows, and the rules
of section 4 fill every gap.

| | Claude | The AI on this computer |
| --- | --- | --- |
| Runs as | the installed `claude` program, signed in to the owner's own plan | a model in Ollama, at an address that must be this computer |
| May read | what is not private | everything |
| Gets | a piece of text; no tools, no files, no memory, an empty folder | the same |
| Rests when | signed out, allowance used up, offline | a game is in front: a full-screen window, not a browser, that uses the graphics card |

**What is private** (`privacy.py`). New text is checked before anything is sent:

```
 new text ─▶ rules: password, money, health? ──yes──▶ private: marked, filed on this computer
                     │ no
                     ▼
             the AI on this computer reads it ──private──▶ the same
                     │            └─ cannot read it now ─▶ held back, filed by the rules, read later
                     ▼ open
                  Claude files it
```

The AI is not asked "is this private?" but what the note would reveal (money, health, a
secret, something personal, or nothing); it misses far less that way. When in doubt it
keeps a note here, because the AI on this computer can file it just as well.

A private note gets `sensitive: true`; a private line on an open list ends in
`#private`. One click on the page undoes either, and the owner's word is final.
Notes from before the check stay as the owner left them. Whatever its note says, a line with a
password or card number is never sent. A link to a private note is sent without its
name, and tags that only private notes use are left out.

**Filing.** Saving comes first and needs no AI. The asking happens with nothing
locked, so ticks and other additions are never held up; the answer is then checked
field by field, as for any backend (section 4). "idea: …" is still the owner's own choice, and
"habit: …" also keeps the name and the pace they gave it: the model only finds its place.

**Questions** (`ask.py`, the search box, `./brain ask`). Notes are cut into passages,
each open or private. The best ones are found on this computer, by words and by meaning
(`system/state/ask.json`, numbers only, not in git). If a private passage fits best, or
the question itself looks private, the AI on this computer answers from everything;
otherwise Claude answers from the open passages, and the page says if private notes
also matched. Every fact carries the note it came from; an answer that names no note
is shown as "your notes don't say". Nothing about a question is kept.

## 8. Backups

Off until you name a folder (`backup.folder` in `system/config.yaml`). Then `./brain
backup` (`backup.py`) puts one locked file a day into it: a Google Drive folder on this
computer (`google drive` finds it), any other synced folder, or a USB disk. The file holds the whole
brain folder, its complete git history and a fingerprint of every file.

| Rule | How |
| --- | --- |
| locked before it leaves | AES-256, by gpg (it comes with Git for Windows; Mac and Linux have a package); any computer with gpg and the password can open it, without this engine |
| the password is the owner's | typed by them, never in git, in a backup or in an answer. Windows keeps it locked for their account; on macOS and Linux it is a file only they can read |
| a copy counts only if it opens | each one is unlocked again and compared before it is put in place |
| it can be put back | `--check` restores the newest copy to a spare folder and compares; `--restore` puts one back into a new folder; plain instructions sit beside the files |
| nothing changed, no new file | a day without changes keeps the last copy |
| it does not pile up | the last 14 stay, and the newest of each month for a year; only files with this exact kind of name are ever removed |

The page shows when the last copy was made, and says so on top when it is more
than three days old. When the brain looks after itself, a copy is made every evening (section 2).

## 9. The phone

Optional. The same page, as an app on the owner's Android phone (`phone.py`, `lockbox.py`, `page/phone.js`,
`page/lockbox.js`, `page/waiting.js`, `page/sw.js`). The helper still listens to this computer only;
Tailscale carries the phone's requests to it over a private link between the owner's own
devices (`tailscale serve`, port 8443, never the public `funnel`).

**Coming in.** Every request has to pass all of these:

| Lock | How |
| --- | --- |
| the private link, the owner's account | Tailscale adds the visitor's account to each request and removes a faked one; the helper compares it |
| a connected phone | a one-time code from the computer (Sync, *Connect a phone*; ten minutes, five tries) buys a secret cookie the page's scripts cannot read. The computer keeps only its fingerprint, in `system/state/phone.json` (not in git or backups) |
| the same phone | the cookie works only from the device it was given to |
| the page itself | anything that changes something must come from the page (Origin) |

A phone is disconnected on the computer, on the phone, or with `./brain phone --disconnect NAME`;
its copy is wiped at its next contact; until then what is private in it stays locked with the
PIN. `./brain phone --off` closes the link for all.

**What is private** (`trim`): the words of notes marked `sensitive`, day pages, lines marked `#private`
and lines with a password or the like are taken out on the computer, before anything is sent.
The lists of what may be sent are lists of what is allowed, so a new kind of data stays on
the computer until somebody adds it. What the phone may keep of it for later is locked first; see
*Private notes without the computer* below.

**The PIN** (4 to 12 digits, checked on the computer, five wrong tries mean fifteen minutes'
wait; `page/pin.js`) opens one thing at a time, on one device: a note, a question
with private notes, a change in private places. Today's tasks and the habits need no PIN
so that they can be seen at a glance, unless one is itself private. A private note asks for
it every time, and is covered again when it is closed, when another note opens, when the
page loads again, or after five minutes. It is also needed to
edit or tick what is behind it, to say something is not private and to approve a change to
it. Adding needs no PIN: it shows nothing (only without the computer, to a private list, it does: the
new line has to be locked in with the rest). A page left open asks for new data by itself, and
that alone keeps nothing open.

**The same PIN on the computer** (`cover`): from the moment there is one, the text of notes marked
`sensitive` is not in the page's data, nor in `derived/brain.html`; the helper hands it over
after the PIN. The day, the habits and `#private` lines stay readable there. Changing the PIN
on the page takes the old one; `./brain phone --new-pin` in a terminal does not. This guards
the page, not the files: whoever can open the folder can read them.

**When the computer is out of reach**

| Piece | What happens |
| --- | --- |
| the last copy (`kept`) | notes and lists, today's tasks and the habits. Of what is private only the name can be read, as when the computer is there; its text is locked |
| adding, ticking and changing notes | waits on the phone, visibly, and goes out by itself when the computer is back. A tick from last night finds its task on the new day's page |
| nothing twice | everything carries its own number; the computer remembers the last 800 |
| dates | “tomorrow” counts from when it was typed, not from when it arrived |
| sharing from another app | the page's worker takes it in, with or without a connection. A picture asks which note it belongs to, and waits like everything else |
| pictures | kept on the phone as they are seen or sent, those of private notes too. On a day page they are kept only locked, and show after the PIN; beside a password they are not kept at all. A new one for either needs the computer, so that it never lies there open |
| the weekly review | the same cards; the answers wait. The computer tells the phone which version of a note a click made, so a later change to that note is no false alarm |
| asking, *remove …* and *change …*, suggestions about private notes | need the computer; the page says so |

**Changing a note without the computer.** The copy says which version of each open note
it holds (`was`), so the editor opens as usual.

| Case | What happens |
| --- | --- |
| saved without the computer | the phone shows the new text everywhere and says that it waits. A second change to the same note joins the first; ticks and lines added before it are part of it |
| only what changed is sent | a tag, state or area changed on the computer meanwhile stays |
| the answer got lost | the computer knows the change by its number: nothing twice, and no false alarm |
| the note also changed on the computer | nothing is overwritten. Sync shows both versions with the differences marked: *Keep this phone's* (the other goes into the history first) or *Keep the computer's* (with undo) |
| it is gone or private on the computer by now | Sync says so; the text can be added as a new note, or saved after the PIN |

**Private notes without the computer** (`lockbox.py`, `page/lockbox.js`). Private notes, day pages and
notes with a `#private` line are in the copy too, locked on the computer before they are sent.

| Piece | How |
| --- | --- |
| the key | 32 random bytes, made on the computer and kept in `system/state/phone.json`. The phone gets it sealed with the PIN; the PIN itself is on neither. A guess costs a million rounds of PBKDF2 |
| the lock | each note on its own: a key stream from HMAC-SHA256 and a second HMAC-SHA256 that notices any change. Python's standard library and the browser both have the parts, so nothing has to be installed. What a sealed text is for is part of the seal: one can't stand in for another |
| opening | the PIN opens one note for five minutes, as with the computer. Five wrong tries mean fifteen minutes' wait; the phone counts these itself, which stops a finger, not somebody who copied its data |
| changing | the change waits sealed with the same key, only the note's name readable. The computer takes it without the PIN: nobody could have sealed it without giving the PIN on the phone |
| changed in both places | Sync names the note; both versions show after the PIN |
| day pages | the brain writes there itself (ticks, closing the day), so changes to other lines are put together (`edits.merge`); only a line both changed is a choice |
| a new PIN | makes a new key; the last four still open what is on its way |
| a note with a password or the like in it | never goes to the phone's memory, locked or not: a short PIN is too weak for it |
| a PIN from an older version | the computer never keeps the PIN, only its fingerprint, so it has to be typed once while the computer is there. Until then private notes are not in the copy at all. Daily life on the phone asks for it, says when they have come, and tries again if they did not |

**What this lock is worth.** It keeps out whoever finds the phone, opens the app or reads its storage.
Somebody who gets that storage out of the phone can try PINs on a computer of their own, and a strong
graphics card manages thousands a second: all of 4 digits in seconds, 8 digits in a few hours, 12 digits
in years (an estimate). Against them it is the phone's own encryption and screen lock that count. What you *add*
waits as you typed it, also with `#private`, until the computer has it.

The empty page is all that Google sees when Chrome makes an installed app of it: a name,
an icon and the address. A new version of the page reaches the phone by itself.

## 10. Safety model

| Threat (from the research) | Defense |
| --- | --- |
| Cognitive debt: AI thinks for you | human-owned compartments; AI proposes; a tidy cleans wording only, with your approval and the original kept |
| Memory poisoning: one bad write persists | proposals gate; validation; provenance stamps in bodies; Q001 screening; git revert |
| Compounding errors | raw stays immutable; research claims cite sources; supersede rather than overwrite |
| Context rot | `derived/now.md` is capped and read first; index-first navigation |
| Collector's fallacy | automatic filing; inbox age limit; resurfacing; health trend; passing remarks land on a temporary day page, not the permanent shelf; unsure filings are listed for a quick check |
| The helper as a way in | it answers only this computer, at an address with a random key (kept out of git); it checks the Host and the Origin of every request, shares nothing across sites, and knows a short list of requests (click, add, change, edit, decide, ask, back up, phones, PIN), each checked |
| The phone as a way in, or a lost phone | section 9: the owner's own Tailscale account, a connected phone, the PIN; private text is taken out or locked on the computer before it is sent, and stored on the phone only locked with the PIN; a lost phone is shut out with one click. Tests plant secret words in every private place and fail if one gets through |
| A hosted AI seeing too much | only `ai.claude` sends anything out, and only text that passed the privacy check or comes from an open note; not checked means not sent; tests fail if private text reaches it |
| Something that runs by itself goes wrong unseen | off until you switch it on; the page says when it last ran and whether something did not finish; one command switches it off; it can do no more than the same commands by hand |
| A note that gives an AI orders | the AI has no tools and returns only labels or an answer, which the engine checks; such captures are held and shown to no AI |
| Losing the computer | locked daily copies in a folder of your choice, proven by opening them |
| A note that attacks the page | text is embedded as data, built with `textContent`, under a policy that allows only the page's own script, talking only to its helper |
| Wrong automatic filing | filing moves your words, never rewrites them; low-confidence filings listed in `derived/filed.md`; unclear updates asked, not applied; corrections locked and learned; git revert |
| Abandonment | everything mechanical is automated; the weekly review is pre-digested |
| Vendor or app death | plain files; no database; any model can follow the protocols |

## 11. Deliberately left for later

- **More from the page:** archiving with one button, changing a note's kind.
- **Real protection for private notes on the computer:** the page asks for a PIN, the files are not encrypted.
- **AI for the weekly protocols.** They are model-agnostic; any agent with file access works.
- **Links by meaning.** Questions already find notes by meaning; the same numbers
  can replace `graph.similar_pairs`, which compares words only.
- **Capture channels** beyond the page, the phone and the CLI: voice, email, web clipper.
- **Actor verification.** Git commit trailers record the actor; checking that
  human-owned nodes changed only by human commits is a future check.
- **Temporal facts inside research** (per-claim valid-from / valid-to, as in
  Graphiti), beyond the node-level supersede model.

## 12. Where everything is

**On which device**

| Place | What is there |
| --- | --- |
| this folder on the computer | the brain itself: notes, engine, rules, history (git) |
| the backup folder, if you chose one | locked copies of the whole brain folder and its history (section 8) |
| the phone | the empty page as an app; a copy of the notes, the pictures, today's tasks and habits, with the words of what is private locked; what still waits for the computer |
| Claude | the brain stores nothing there. It is shown open text for filing and questions, one request at a time (section 7); what Anthropic keeps of a request follows its terms and the owner's privacy settings |
| Ollama on the computer | the model that reads private text; it keeps nothing |

**The engine** (`system/engine/brain/`)

| File | What it does |
| --- | --- |
| **Notes on disk** | |
| `model.py` | A node is one markdown file: YAML frontmatter (structure) + body (content). |
| `vault.py` | The vault: every node on disk, the identity registry, and link resolution. |
| `config.py` | Loads the brain's configuration, global schema and compartment charters. |
| `util.py` | Small shared helpers: YAML without date magic, time, ids, slugs, hashes. |
| `lock.py` | One writer at a time: the page's helper and a command in the terminal take turns. |
| `journal.py` | Append-only event log (system/log/YYYY-MM.jsonl) and optional git commits. |
| **What comes in** | |
| `textparse.py` | Pulls structure out of free text: due dates, times, recurrences, URLs, clean titles, and multi-item captures split into separate items. |
| `classify.py` | Decides what a piece of text is, what it is about, and how to label it. |
| `taxonomy.py` | The living taxonomy: a category tree (what things are about) and a tag vocabulary (free labels), stored in system/taxonomy.yaml. |
| `organize.py` | Self-organization: everything you add finds its place and labels itself. |
| `homes.py` | What is there already comes first: finds the list or note something belongs in, and links related notes. |
| `evolve.py` | Captures that move existing things along. |
| `edits.py` | The owner adds to the brain, or edits a note, from the visual page. |
| `change.py` | The owner corrects or removes something by saying so in the Add box. |
| `pictures.py` | Pictures on notes: what you paste, drop or share. |
| `clicks.py` | What the owner clicks on the visual page: habits ticked, tasks added, tasks done. |
| `worklist.py` | Checkbox items inside worklists: parse, stamp done dates, sweep old items. |
| `days.py` | Day pages: the temporary part of the brain (Constitution, Article 12). |
| `habits.py` | Habits: how well each one sticks, read from the ticks on day pages. |
| `review.py` | The weekly review on the page: one question per card, each answered with one press. |
| `schedule.py` | A tiny, human-writable recurrence language and its expansion. |
| **Upkeep** | |
| `lint.py` | Detectors. Each finding says what is wrong and who may fix it. |
| `repair.py` | Self-repair: apply class-A fixes until the brain converges. |
| `proposals.py` | Agents propose; the engine disposes. |
| `graph.py` | The link graph, vitality scores and lexical similarity for link suggestions. |
| `derive.py` | Regenerates everything in derived/. Nothing here is ever edited by hand. |
| `brief.py` | Briefs: the engine does the cheap detection, an AI (or you) does the judgment. |
| **AI and privacy** | |
| `ai.py` | The two AIs, and what each may see. |
| `privacy.py` | What is private, and what may leave this computer. |
| `ask.py` | Questions answered from the owner's own notes. Nothing is kept: each stands alone. |
| **The page and the phone** | |
| `ui.py` | The visual page: derived/brain.html, the whole brain as something you look at. |
| `scenes.py` | The drawings on the visual page: one scene per life area, shelf and time of day. |
| `helper.py` | The page's helper: a tiny local program that lets the visual page save. |
| `phone.py` | The owner's phone: who may come in from outside this computer, and what it gets to see. And the PIN, on both. |
| `lockbox.py` | The lock on what is private in the phone's copy, and on changes that come back from it. |
| `qr.py` | A small QR code maker, for the address the phone scans. Standard library only. |
| **Around it** | |
| `live.py` | Looking after itself: the two Windows tasks, what is due, and what happens when something fails. |
| `backup.py` | Locked copies of the whole project: the software, the notes and their history. |
| `cli.py` | Command line: `./brain <command>`. Run `./brain --help` for the list. |
| `example.py` | The example brain: an invented person's notes, to look around in before adding your own. |
| `demo.py` | Builds a demo brain full of deliberate defects, to watch self-repair work. |
| `panel/` (beside `system/`) | The panel by the clock, for Windows: `bridge.py` asks the engine, `app/` draws. |
| `__init__.py` | The maintenance engine for a self-maintaining second brain. |

**The page** (`system/engine/brain/page/`), joined into one file by `ui.py`

| File | What it does |
| --- | --- |
| `page.html`, `page.css` | the frame, the symbols, the whole look |
| `page.js` | views, reader, editor, adding, searching, asking, Sync, staying fresh |
| `stage.js` | light and movement, and the one drawing loop |
| `island.js`, `three.min.js` | the 3D island on Daily life, and the library that draws it |
| `web.js` | the mind map and its brain of threads |
| `wall.js` | the Brain tab: the wall of cards |
| `pictures.js` | pictures coming in, on top of a note, and which of them the phone keeps |
| `grove.js` | habits in detail: a tree for each, its months, weekdays and longest streaks |
| `review.js` | the weekly review, one card at a time |
| `pin.js` | the PIN pad, and covering private text again |
| `phone.js`, `waiting.js`, `sw.js` | only on the phone: connecting, the last copy, what waits, sharing |
| `lockbox.js` | only on the phone: opens what is locked in the last copy, and locks the changes that wait |
| `brain.ico`, `icon-192.png`, `icon-512.png` | the icons |

**Settings and state** (`system/`): `config.yaml` (what the owner chooses), `schema.yaml` (fields
and links), `taxonomy.yaml` (categories and tags), `classify/` (cue rules), `protocols/` (how
agents work), `proposals/`, `log/` (every change), `page/events.jsonl` (every click), `state/`
(made by the engine; what is secret in there stays out of git and backups).

**The example** (`system/example/`): the invented notes that `./brain example <folder>` turns into a
brain of its own.

**Tests** (`system/engine/tests/`): Python's own `unittest` for the engine, and `browser/` for the
page and the phone in a real Chrome. How to run them: README.
