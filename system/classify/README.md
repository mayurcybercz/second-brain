# How things get filed, and how to plug in an AI

## The built-in classifier (default)

Offline and free. For every capture it:

1. **Splits** lists into items (an unticked `- [ ]` line is always a task).
2. **Checks for updates.** Does it refer to something that exists, and does it
   say something happened? See "Updates" below.
3. **Decides the kind** from cue rules in [rules.yaml](rules.yaml) (edit them),
   plus structure (dates, times, repeats, questions, links), plus your existing
   notes: the most similar ones vote for their own kind and category.
4. **Picks a category** from [../taxonomy.yaml](../taxonomy.yaml) by keywords
   and by what similar notes use. No fit → `unsorted`, and recurring unsorted
   themes found new categories on the next organize pass.
5. **Picks tags**: known tags first, then distinctive words and names.
6. **Places it**, first of all where there is a place for it already (ARCHITECTURE,
   section 4): a `- [ ]` line in a worklist (tagged `#category`), a line in a matching
   collection (Books to read, Tools to explore… created when first needed), or a new
   node in the kind's compartment. Tasks for
   today and log entries ("met…", "felt…") go to today's temporary page instead
   (`days/`) and never add tags or categories. Anything it is unsure about is
   kept permanently in `notes/` and listed in `derived/filed.md` for a quick
   check (`unsure_to` in `config.yaml`).

Measured on the 51 labelled captures in `system/engine/tests/samples.yaml`,
before it has learned anything from your notes: 51 of 51 kinds.
The rules were tuned on these same captures, so that number flatters them. On 30
unseen captures (`system/engine/tests/heldout.yaml`) it gets 19 kinds right; the
rest mostly become plain notes, so nothing is lost. A label settles it every time
("goal: …", "note: …", "idea: …"); an AI backend is the real fix.

## Updates: captures that move existing things along

| You write | Existing item | What happens |
| --- | --- | --- |
| started / working on / began … | entry in a list | ticked `[x]`, linked to a new active plan |
| started … | idea | idea → `used`, new active plan linked to it |
| finished / done / watched / read / paid / called … | list entry or task | ticked `[x]` with today's date |
| finished / achieved … | plan, goal | `done`, `achieved` |
| dropped / gave up / no longer … | anything | `[-]`, `abandoned`, `dropped`, `composted` |
| … for now / on hold / paused | plan, goal, idea, habit | `on_hold`, `paused`, `parked`, `paused` |
| meditated / went to the gym / did yoga | habit | ticked `[x]` on today's page |
| skipped gym, late meeting / didn't read | habit | marked `[-]` on today's page, with your words as the reason |

Every change is logged on the item (`## Log`, dated, in your words). When the
match is unclear (two candidates, or a weak overlap), the capture is filed as
new and a one-click question waits in `derived/review.md`. Thresholds are in
`config.yaml` under `evolve`.

## Correcting it

Just change things. Move a file to another folder (its type follows), change
`type:` (the file moves), edit `category:` or `tags:` (locked from then on).
Each correction is written to `system/state/feedback.jsonl`, and because the
classifier learns from your existing notes, it shapes the next decision.

## The two built-in AIs

`backend: ai`, with `enabled: true` under `ai:` in `system/config.yaml`, lets Claude
(through your Claude plan) and a model on your computer (Ollama) do the choosing. Each new
text is checked for anything private first; what is private, or could not be checked,
is never shown to Claude (ARCHITECTURE, section 7). `ai: filing:` sets who is asked
first. Every answer goes through the same checks as below, and a label you type
yourself ("idea: …") always wins.

## Plugging in another AI

Set in `system/config.yaml`:

```yaml
classifier:
  backend: command
  command: "<a program that reads a prompt on stdin and prints JSON>"
```

The program receives a prompt listing the kinds, your categories and tags, the lists and
notes that are there (numbered, without the private ones), today's date, and the items (as data). It must print JSON:

```json
{"items": [{"kind": "task", "title": "Renew passport", "category": "admin",
            "new_category": null, "tags": ["passport"], "due": "2027-01-03",
            "when": null, "recurrence": null, "confidence": 0.9,
            "home": 4, "under": null}]}
```

`home` is the number of a list or note it belongs in as one more line, `under` a section of it;
null makes something new. The engine checks whether it may go there (`homes.py`).

Every field is validated. Anything missing or invalid (an unknown kind, a
malformed tag, a recurrence the engine cannot read) falls back to the
built-in answer for that field, and if the program fails or times out, the
built-in classifier files the item. The model chooses labels only; your words
are always filed verbatim.
