@AGENTS.md

## Developing the engine

This folder can be two things at once: somebody's brain (their notes) and the engine that maintains it. When the task
is engine work (code in `system/engine/`, rules in `system/classify/`, `system/taxonomy.yaml`, charters, documents):

- **Start with** `ARCHITECTURE.md` (how it works), `CONSTITUTION.md` (the rules the engine enforces) and, for the page, `DESIGN.md`.
- **Spec first.** A change in behaviour starts in `ARCHITECTURE.md`; a change to the rules needs the owner's agreement.
- **Tests:** `python -m unittest discover -s system/engine/tests` and `node system/engine/tests/browser/run.mjs`. All must pass.
  When you fix a misfiling, add it to `system/engine/tests/samples.yaml`. Never tune on `heldout.yaml`; it is the honest score.
- **Experiment on a throwaway brain, never on the owner's notes:** `python brain example <new folder>` or `python brain demo <new folder>`,
  then `python brain --root <that folder> cycle weekly`.
- **Three systems.** It runs on Windows, macOS and Linux. Write text as `encoding="utf-8", newline="\n"`, move files with `os.replace`;
  the engine never deletes.
- **Keep it small:** Python 3.10+, PyYAML only (plus tzdata on Windows). Ask before adding a dependency, a database or a server.
- **Invented examples only.** Nothing from anybody's real notes goes into code, tests, documents or pictures.
- **The rules in AGENTS.md still hold for the owner's notes** while you develop.
- Commit engine changes on their own, apart from notes. Engine cycles commit themselves with an `Actor:` trailer. Never push a folder
  that holds notes.
