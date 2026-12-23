# Contributing

Thank you for looking. Reports of something filed wrongly are as useful as code.

## Never send your own notes

Your brain and the engine share one folder, so take care with every report and pull request:

- **Work in a second clone** that has never held a note of yours.
- In reports, invent an example that shows the same problem. Never paste your own notes, `derived/`, `system/log/` or `system/state/`.
- Make pictures of the example brain: `./brain example ../example-brain`.

## Try things on a practice brain

```bash
./brain example ../example-brain        # a healthy one, with invented notes
./brain demo ../practice                # a broken one, for repairs
./brain --root ../practice cycle weekly
```

## Tests

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s system/engine/tests      # the engine: one to four minutes
node system/engine/tests/browser/run.mjs                # the page and the phone, in a real Chrome
node system/engine/tests/browser/run.mjs phone pin      # only some of them
python panel/tests/run.py                               # the panel by the clock, on Windows; skipped elsewhere
```

The second needs Node 22 or newer and Chrome (or `CHROME=/path/to/chrome`). Both work in temporary folders.

A new check has to be able to fail: break the thing on purpose once and see it go red.

## The guide

The visual guide is built from `guide/`: the page's own island, web and code, on the example brain, with a stand-in for the engine
(`helper.js`, `sorter.js`), because a web page cannot run Python.

```bash
python guide/build.py                   # writes guide/out/index.html, one file
python guide/build.py --check           # its sorter against the engine, sentence by sentence
node guide/check.mjs                    # clicks through the built page
```

When you change `classify.py`, `textparse.py` or `evolve.py`, run `--check`: the two must agree.

## Something is filed wrongly

Add the line, with what it should have been, to `system/engine/tests/samples.yaml`, then improve
`system/classify/rules.yaml` or the taxonomy until it passes. Do **not** tune on `heldout.yaml`: it is there to give an honest score.

## What fits

- **Small.** Python 3.10+ with PyYAML (and tzdata on Windows), nothing else. No build step, no server, no database.
  Only the panel by the clock is built, by whoever wants it, with what Windows brings.
- **Rules first.** What the engine may do to somebody's notes is in [CONSTITUTION.md](CONSTITUTION.md). It never deletes, and it never
  changes meaning.
- **No new way out.** Only `ai.claude` sends text to a hosted service, after `privacy.py`. Only `phone.trim` decides what a phone gets,
  and what is private is stored there only through `lockbox.py`.
  Both have tests that plant secret words and look for them.
- **Windows, macOS and Linux.** Write files with `encoding="utf-8", newline="\n"`, move them with `os.replace`.
- **Plain words** on the page, no jargon. [DESIGN.md](DESIGN.md) says how it looks and why.

## Good places to start

- the page on an iPhone, which nobody has tested
- cue words for languages other than English (`system/classify/rules.yaml`)
- capture from more places: voice, e-mail, a browser button
