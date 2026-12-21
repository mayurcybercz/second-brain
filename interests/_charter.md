---
compartment: interests
node_type: interest
description: Topics and curiosities you follow, each a hub for related research, collections and ideas.
required: []
fields: {}
statuses: [active, dormant, retired]
initial_status: active
terminal_statuses: [retired]
owner: human
ai_policy: propose
ai_create: propose
expects_links: []
orphan_ok: true
cadence: {review_days: 60, half_life_days: 30}
archive: {after_terminal_days: 180, auto: false}
resurface: true
---

# Interests

An interest is a thread of curiosity. It earns its place through what links to
it: research, collections, ideas.

**Self-maintenance:** each interest has a vitality score (recent activity plus
connections). The monthly cycle suggests marking low-vitality interests
`dormant`; dormant interests resurface now and then in the weekly review.

**AI may:** link material to interests and suggest new ones as proposals.
