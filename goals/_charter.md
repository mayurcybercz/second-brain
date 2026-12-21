---
compartment: goals
node_type: goal
description: Outcomes you have committed to, each at a stated horizon.
required: [horizon]
fields:
  horizon: {type: enum, values: [week, month, quarter, year, multi-year, life], default: year}
  target_date: {type: date}
statuses: [active, paused, achieved, dropped]
initial_status: active
terminal_statuses: [achieved, dropped]
transitions:
  active: [paused, achieved, dropped]
  paused: [active, dropped]
owner: human
ai_policy: propose
ai_create: propose
expects_links:
  - {rel: serves, to_type: [area], severity: warning}
cadence: {review_days: 7, stale_days: 30, half_life_days: 45}
archive: {after_terminal_days: 60, auto: false}
resurface: false
---

# Goals

A goal is a result you would recognize when it happens. It must serve at least
one area; a goal that serves nothing is flagged.

**Lifecycle:** `active` → `paused` | `achieved` | `dropped`. Finished goals are
offered for archiving after 60 days, never archived without you.

**Maintenance:** each active goal appears in `derived/now.md` with the plans
that serve it. Goals untouched for 30 days are flagged stale; every goal comes
up in the weekly review.

**AI may:** propose links, flag a goal with no plans, and draft a weekly
progress note as a proposal. It may never change a goal's wording, horizon or
status on its own.
