---
compartment: collections
node_type: collection
description: Curated lists of things (books, quotes, places, tools, recipes), one list per node.
required: []
fields:
  kind: {type: str}
statuses: [active, closed]
initial_status: active
terminal_statuses: [closed]
owner: human
ai_policy: edit
ai_create: allow
expects_links: []
orphan_ok: true
sweep_done_after_days: 30
cadence: {review_days: 60, half_life_days: 60}
archive: {after_terminal_days: 90, auto: false}
resurface: true
---

# Collections

A collection is a list with a theme, one checkbox per item: `- [ ] Atomic Habits`.
Ticking an item (`[x]`) means read, watched, tried or moved on; `[-]` means
dropped. When you say you have started something from a list ("started
building this with Inkscape"), the engine ticks the entry, links it to the new
plan, and keeps it as history.
Link a collection to the interest or area it feeds with `about` or `serves`.

**Self-maintenance:** collections resurface occasionally so lists do not rot.

**AI may:** add items, fix formatting and enrich entries (author, year, link)
directly. Removing items or closing a collection is yours.
