---
compartment: days
node_type: day
description: One page per day for today's habits, today's tasks and a log of what happened. Temporary - closed when the day ends, archived after 30 days, never deleted.
temporary: true
required: []
fields:
  date: {type: date}
statuses: [open, closed]
initial_status: open
terminal_statuses: [closed]
board: daily
owner: human
ai_policy: edit
ai_create: allow
expects_links: []
orphan_ok: true
cadence: {half_life_days: 3}
archive: {after_terminal_days: 30, auto: true}
resurface: false
---

# Days

The fast, temporary part of the brain. Everything else is permanent; only day
pages are marked `temporary: true`.

Each page is `days/YYYY-MM-DD.md`, made by the engine on the first cycle,
capture or `./brain today` of that day:

```
# Sat 13 Dec 2026

## Habits
- [ ] 07:00 [[habits/meditate-10-min|Meditate 10 min]]
- [ ] [[habits/gym|Gym]] · 3 a week

## Today
- [ ] Call the bank ↻2

## Log
- 09:14 Met Tom at the cafe, he suggested trying Obsidian Canvas

## Notes
```

**What goes where (automatic):**
- **Habits:** every habit due that day, and schedules marked `track: true`.
  Tick `[x]` when done, `[-]` when skipped (add ` — reason` after it). A line
  left unticked when the day closes counts as missed. `./brain add "meditated"`
  or `./brain add "skipped gym, late meeting"` ticks the line for you.
- **Today:** tasks for today ("…today", "…tonight", due today). Tasks for
  later go to worklists, as before.
- **Log:** what happened ("met…", "had…", "felt…", "today I…"), timestamped.
  End a line with `#keep` and the next pass files it into the permanent brain.
  Captures the classifier is unsure about do not come here: they are kept in
  `notes/` (`unsure_to` in `system/config.yaml`).
- **Notes:** free writing; the engine never touches it.

**Self-maintenance (automatic):**
- When a day is over, its page is closed. Open tasks move to today's page
  marked `[>]`, with a carry count (`↻2`). At the third carry a task moves to
  the To do worklist instead: it is never dropped silently.
- Closed pages move to `archive/days/` after 30 days. They stay readable and
  searchable, and habit history is read from them.
- Day pages never train the classifier, never grow categories and are never
  labelled.

**AI may:** add lines and keep the structure; never rewrite what you wrote.
