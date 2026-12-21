---
compartment: habits
node_type: habit
description: Behaviours you are building into routines. Checked off on day pages; the engine tracks how well each one sticks.
required: []
fields:
  recurrence: {type: recurrence}
  per_week: {type: int, min: 1, max: 7}
  start: {type: date}
  cue: {type: str}
  minimum: {type: str}
  focus: {type: bool}
statuses: [building, established, paused, dropped]
initial_status: building
terminal_statuses: [dropped]
transitions:
  building: [established, paused, dropped]
  established: [building, paused, dropped]
  paused: [building, established, dropped]
board: daily
owner: human
ai_policy: propose
ai_create: propose
expects_links: []
orphan_ok: true
cadence: {review_days: 30, half_life_days: 30}
archive: {after_terminal_days: 60, auto: false}
resurface: false
---

# Habits

A habit is something you do on repeat until it runs on its own. Each habit
appears on the day pages when it is due, and you tick it there.

```yaml
title: Meditate 10 min
status: building                 # building → established · paused · dropped
recurrence: every day at 07:00   # same language as schedules; or:
per_week: 3                      # any 3 days a week (flexible)
cue: after morning coffee        # the if-then anchor ("after X, I do Y")
minimum: 2 minutes               # the smallest version that still counts
focus: true                      # starred on the page: shows its streak and five weeks
```

With neither `recurrence` nor `per_week`, a habit is daily. A habit with a
time (`at 07:00`) is part of your daily routine; the day page lists those in
time order.

**What the engine tracks** (in `derived/habits.md`, read from the day pages):
how many of the last 14 you did, adherence over 7, 30 and 90 days, misses in
a row, the weekday that fails most, your skip reasons, and how far along you
are (a typical habit takes about two months to feel automatic, many take far
longer). It shows consistency: one missed day barely matters, many misses add
up, and "never miss twice" is the rule of thumb. A habit in focus also shows its
streak: a skipped day pauses it, "4 a week" counts weeks, and the best one stays.

**Focus here:** the habits you starred, or else the two hardest, surface in `derived/now.md` and the
weekly review, each with one concrete suggestion: make it smaller (`minimum`),
anchor it (`cue`), move it off the weekday that fails, or pause one if you are
building too many at once.

**Self-maintenance:**
- Missed twice in a row: flagged on today's view (H001).
- More habits being built at once than `habits.max_building` in
  `system/config.yaml`: flagged for you (H002).
- Under 30% over 30 days: flagged for you to shrink, re-anchor or pause (H003).
- 85% or better over 30 days and at least 66 days in: a one-click proposal to
  mark it `established` (H004).

**AI may:** propose changes, never change a habit's wording, status or
schedule on its own.
