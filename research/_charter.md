---
compartment: research
node_type: research
description: Investigations and their running synthesis, with citations to sources. The AI-maintained wiki layer.
required: []
fields:
  question: {type: str}
statuses: [open, investigating, synthesized, parked]
initial_status: open
terminal_statuses: []
owner: ai
ai_policy: edit
ai_create: allow
expects_links: []
cadence: {review_days: 30, stale_days: 45, stale_statuses: [investigating], half_life_days: 45}
resurface: false
---

# Research

Each research node answers a `question` and keeps a current synthesis of what
is known, citing source nodes (`derived_from` links) for every claim. This is
the LLM Wiki layer: when a new source arrives, the agent updates the relevant
research pages instead of starting over.

**Lifecycle:** `open` → `investigating` → `synthesized`, or `parked`.
Synthesized research stays useful and is never archived automatically.

**Self-maintenance:** investigations untouched for 45 days are flagged stale.
New sources linked to a topic appear in the reflection brief.

**AI may:** create and edit research nodes directly. Every AI-written claim
must cite a source node or say it is unsourced. Set `ai_policy: propose` on a
single research node to protect your own writing there.
