# Design of the visual page

How `derived/brain.html` looks and behaves, and why, so that later changes keep it whole.

The code is in `system/engine/brain/`: `ui.py` (data),
`scenes.py` (drawings and their colours), `page/` (markup, styles, behaviour):
`stage.js` (light and the one loop), `island.js`, `web.js`, `wall.js`, `pictures.js`, `grove.js`, `review.js`, `page.js`, `pin.js`, `three.min.js`,
and on the phone `phone.js`, `waiting.js`, `lockbox.js`, `sw.js`. What each does: ARCHITECTURE, section 12.

## The idea

**Places.** Every life area is a place you recognise by its picture before you
read a word. The picture and colour of an area are the same on every tab. The
pictures carry the colour and the richness; everything around them stays quiet.

| Area (by its main category) | Scene | Accent light / dark |
| --- | --- | --- |
| health | a run over sunrise hills | `#17693f` / `#7fe0ab` |
| mind | someone on a jetty, moon over still water | `#5a44b6` / `#bfb1ff` |
| money | growing coin stacks, a plant bearing a coin | `#7a4f00` / `#f0c25a` |
| work | a desk by a window | `#1f55b0` / `#93bbff` |
| home | a lit house at dusk | `#9a3412` / `#ffa689` |
| travel | a road into snowy mountains, a plane | `#08626f` / `#6fd6e4` |
| entertainment | two people at the cinema | `#a82566` / `#ff9cc8` |
| anything else | an open field with a signpost | `#4c5672` / `#b4bfdb` |
| not placed yet | an open moving box | `#4c5672` / `#b4bfdb` |

**The island** gives each shelf of Daily life a place: notice board (to-dos), market
stall (shopping), bath corner (routines), outdoor cinema (watch next), giant notebook
(scratch). The tower in the middle shows the real time. Every habit is a tree that
blossoms when it is done today; a starred one is bigger and carries a sign with its streak.
Opening a place flies there, and its lists come in a pane on the right.

**The web** has a brain in the middle, strung from the same threads: rim, folds, cerebellum and stem, drawn from the side and turning a little.
Each life area is tied to its own part of it and gives that part its colour; pointing at
an area lights both. Around it one round picture per life area. Every note's title hangs on the outside of its area, on its own label, and can be read without zooming. Threads are real
links between notes, and light runs along them.

**The wall** (the Brain tab) is made of cards in as many columns as fit, two on the phone. The newest
change comes first, finished things last. A card with a picture has the picture's own shape; two or
more make a small collage; one without a picture is a few lines of text on a soft tint of its area's
colour. A picture without words is only the picture. A private note is a closed card: its picture, its
name and a lock, never a word of it. Without a picture it is only the name and the lock: nothing on the wall
is blurred, because a blurred strip looks like a picture that is being kept from you. The round-ended buttons on top show
one life area at a time, then with its picture as a band above.

**The trees** (Habits, *In detail*): every habit stands on the same ground, a sprout on the first days and
taller with every day in a row, fast in the first weeks and slower later. Below it a plate with the number.
One that ended shows its best, and *Start again today*. The pressed one opens beside the trees (below them on the phone):
its months, its weekdays, its longest streaks and one sentence.

**Your week** is a small stack of cards in the middle: a drawing on top, one question, two or three
answers. One press answers and turns to the next card; the arrow goes back, and an answer can be changed.

**The sky** is behind every tab and follows the clock: morning 5-11, afternoon 11-16,
evening 16-20, night. Evening and night use the dark colours. The sun button
keeps it day or night, whatever the computer is set to.

## Rules

- **Drawings:** original SVG on a 320 x 200 canvas, subject between x=70 and
  x=250, ground at the bottom, because a narrow column crops the sides and a
  banner crops the sky. Flat layered shapes, light from the right, no outlines.
  Each colour is a variable with a day and a night value in `scenes.PALETTE`.
- **Type:** Candara for names and headings where it is installed (it ships with Windows; always
  with `lnum`, its default figures are old-style), then the system's own humanist face; the
  system font for reading. Nothing is downloaded.
- **Colour:** panes of frosted glass over the sky, white by day, deep blue by night.
  Accents are for an area's small labels and lines, never decoration.
  Every text colour is at least 4.5:1 on the brightest and darkest thing that can be
  behind its pane; when glass makes that hard, the glass gets thicker, not the text.
- **Glass only where something floats** over the sky: today, habits, an open shelf or
  area, menus. The cards on the wall are nearly solid, so their text stays easy to read over the sky. Long text (the reader) is on nearly solid glass.
- **Everything at once:** the wall shows every note there is with its name, and the web every note's
  title. A card shows at most a handful of lines and says how many more there are.
- **Pictures are yours, and lead:** whole on the wall, never tinted, no words laid over them. On top of an open note a tall
  one is cropped to at most half the window, so the text starts in sight; pressing it shows it whole. Your own picture takes the place of the
  area's drawing.
- **A dropped picture says where it will land** before you let go: on the open note, or as a new card.
- **It is alive, and it never gets in the way.** Clouds, water, light and threads move on
  their own; text, lists and panes do not. Panes come in within 560 ms and leave in 220;
  ticking, typing, tabs and search answer at once. Things appear from where they belong:
  a pane from the side of its place, a new note from its area.
- **It rests.** One loop draws one thing at a time, at most 60 pictures a second (120 while
  you move something). It stops in a hidden tab, twenty seconds after the window lost the
  keyboard (a game may need the graphics card), and on *Calm*, which is also what
  someone gets who asked their system for less movement.
- **Buttons that save:** a round 38 px + in the health green beside each habit;
  done is the same circle filled, with a tick. A click shows its result at once.
  If it could not be saved, nothing is ticked and the page says why. The adding
  box stays open for the next item; Esc closes it.
- **Adding and editing:** one outlined field in the top bar, the only one with an ink
  border, opens a larger box below it. Editing happens in the note as it looks, on a
  tinted ground with the same type and spacing as reading; no markdown is shown.
  Four tools are enough: Heading, Bold, List, Checklist. The page offers no way out
  to other programs: one place to think in.
- **Correcting and removing** happens in the same box as adding. It lists every place with a
  tick box and the note's name; what goes is struck through on red, a new wording sits in a
  field that can be typed over. Only certain matches come ticked, never what the AI suggests.
  The button says what will happen ("Remove 2"), and the message afterwards has Undo.
- **Deciding** in Sync: *Approve* (filled), *Not now*, *No thanks*, right under what is
  suggested. The card slides away, the message says what changed, and has Undo.
- **Asking:** one box for searching and asking. Results come as you type; a question
  offers *Ask your brain* as the first row, other words offer *Summarise these* as the last.
  The answer sits above the results on a tinted ground, with small numbered marks that open
  the note behind each fact, the notes by name, and who answered. Three dots pulse while it
  reads: the one thing that moves on its own, because it says that work is going on.
- **Backup and upkeep:** one quiet line at the foot of Daily life and on Sync says when the last copy was made. It moves to
  the top, on yellow, only when there is no copy or the last one is more than three days old. On Sync a second line says that the
  brain looks after itself, if it does, and when it last did.
- **A private line** on an open list keeps its words and gets a small lock; pressing the lock
  opens it up.
- **A note's name is a button and looks like one:** on the Brain a
  card; in the panes and lists a see-through tile in the colour of its life area; on the Mind map a
  see-through label beside its dot, so the dot still says where it is shown.
- **A new habit** has its own + beside *Habits*: what, how often, and a time for a daily one.
- **Habits stay on Daily life** and the Mind map. The Brain tab
  counts what an area has on Daily life; pressing that line unfolds the names there.
- **Private notes:** the title, the pictures and a lock stay in sight; the text is replaced by
  scrambled letters and blurred, in previews, search and before/after views too. *Show it*
  asks for the PIN, every time, on the computer and the phone; closing the note covers it again. The pictures
  stay out of that on purpose: you know a note by its picture. Beside a password, and on a day page on the phone, they wait for the PIN too.
- **Names:** the page is called *Second brain*, the box for
  adding, changing and removing is *Modify brain*, the one for searching and asking is
  *Access brain*. What used to be the tab *Waiting on you* is *Sync*, at the right of the
  bar: the three places to be stand left, what keeps them up to date stands right. What each does stands in its tooltip and inside the opened box.
- **Words:** plain, sentence case, no greeting, no small capitals above
  headings. Habits read "12 of last 14", and only a habit you star also shows a streak. A streak that ended shows the best one, never a zero (see the habits
  research). Empty states say what to do next.

## On the phone

The same page, the same sky and pictures; only the places of things change.

- **In reach of a thumb:** the four tabs stand in a bar at the bottom, with the round + for
  *Modify brain* in the middle. Search stays on top. Adding opens as a sheet from below.
- **Bigger to press:** ticks are 26 pixels in a field of 46, habit buttons 48, other buttons 44.
- **The island** takes 43% of the height, so the day starts above the fold.
- **Out of reach** is said in one yellow line on top that stays while you scroll: which copy
  this is and how many things wait. What waits is listed on Daily life and can be taken back,
  with undo. A changed note says in its own header that the change waits.
- **Private notes without the computer** look and behave as with it: a lock, *Show it*, the keypad. What
  waits is named, never quoted; in Sync *Show both* comes before the two versions.
- **A note changed in two places** gets a card in Sync with both versions, one below the other;
  what only one of them has is marked in yellow, never struck through: neither is wrong.
- **The PIN** has its own keypad (on the computer the keyboard works too), so no keyboard slides in and no password manager asks.
- **A shared picture** asks *Where should this picture go?*: a new card, or one of your notes, the newest first,
  with a box to find one by its name.
- **Android's back** closes what is open: the sheet, the note, the shelf.
- **Drawing rests** 20 seconds after the last touch, to spare the battery.
- **The icon** is the lake at night (`icon-512.png`, drawn from the scene in `scenes.py`).

## Safety of the page

Notes are data. The page builds elements with `textContent` only, the data
cannot close its script tag, and a content security policy allows the page's
own two scripts (by hash: three.js and the page), talking to nothing but its own helper.
Private text is not in the page at all until the PIN is given (ARCHITECTURE, section 9). Only http, https and
mailto links work. The helper's rules are at the top of `helper.py`.

## Checking a change

1. `python -m unittest test_ui` in `system/engine/tests`, and `node system/engine/tests/browser/run.mjs`:
   it clicks through the page, the wall and pictures, habits, the weekly review, the PIN, Sync, the mind map and the phone (with the computer in and out of
   reach) in a real Chrome. A check has to be able to fail: one of these once turned out to
   compare nothing at all.
2. Look at it with the demo brain and with bad data: very long titles, one-letter
   titles, Hindi, an emoji as a title, 200 notes in one area, an empty brain.
3. Morning and night, 1366 and 360 pixels wide, keyboard only (`/`, arrows, Enter, Esc),
   *Calm*, and without 3D graphics (Chrome with `--disable-gpu --disable-software-rasterizer`).
4. Open every note once by script and look for stray text (`[object`, `undefined`, a lone `0`).
   A links list that printed as `[object HTMLHeadingElement]` once got past points 1-3.
