---
compartment: philosophies
node_type: philosophy
description: Principles, beliefs, values and mental models you hold, with the reasoning behind them.
required: []
fields:
  valid_from: {type: date}
statuses: [tentative, held, revised, retired, superseded]
initial_status: tentative
terminal_statuses: [retired, superseded]
owner: human
ai_policy: propose
ai_create: propose
expects_links: []
cadence: {review_days: 90, half_life_days: 120}
archive: {after_terminal_days: 180, auto: false}
resurface: true
---

# Philosophies

A philosophy node states one principle and why you hold it. Beliefs change, and
the history of a belief is part of you, so nothing here is ever overwritten:

- A changed belief becomes a new node that `supersedes` the old one; the old
  one is marked `superseded` and kept.
- `valid_from` records when you started holding it.
- Two nodes linked by `contradicts` stay in the review queue until you resolve
  the tension (mark the link `resolved: true`, or supersede one side).

**Self-maintenance:** each philosophy comes up for review every 90 days, and a
few resurface weekly.

**AI may:** point out tensions and evidence for or against, as proposals. It
may never edit, merge or retire a belief.
