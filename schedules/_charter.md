---
compartment: schedules
node_type: schedule
description: Things that happen at a time, once or on repeat (routines, rituals, appointments).
required: []
fields:
  when: {type: datetime}
  recurrence: {type: recurrence}
  start: {type: date}
  until: {type: date}
  duration: {type: str}
  track: {type: bool}
statuses: [active, paused, ended]
initial_status: active
terminal_statuses: [ended]
board: daily
owner: human
ai_policy: propose
ai_create: propose
expects_links: []
orphan_ok: true
cadence: {review_days: 90, half_life_days: 60}
archive: {after_terminal_days: 30, auto: false}
resurface: false
---

# Schedules

A schedule has either a one-off `when` or a `recurrence`:

| recurrence | meaning |
| --- | --- |
| `every day at 22:00` | daily |
| `every weekday at 07:30` | Monday to Friday |
| `every week on mon,thu at 07:00` | weekly on those days |
| `every 2 weeks on sat` | fortnightly, counted from `start` |
| `every month on 15` | monthly on the 15th |
| `every year on 03-21` | yearly |

Add `until: YYYY-MM-DD` to end it. The engine expands the next seven days into
`derived/now.md`.

Add `track: true` to a routine you want to follow (a class, a standing
practice): each occurrence then appears on that day's page as a checkbox and
counts toward routine adherence in `derived/habits.md`, like a habit.

**Self-maintenance (automatic):** a schedule whose `until` date has passed is
set to `ended`. A schedule with neither `when` nor `recurrence`, or with a
recurrence the engine cannot read, is flagged for you.

**AI may:** propose new schedules and changes; nothing applies without you.
