# Poster bank (@tinkermindset)

Tested design kits for Instagram quote posters and LinkedIn carousel covers. Claude adds new kits once a week;
n8n picks one per poster with plain code. A combination that has not passed the gate and a visual review cannot
reach the feed.

Version 1.12.0 (engine 1.3.0): 1301 kits (1299 Instagram, 2 LinkedIn), 158 backgrounds (58 drawn by code, 100 stored
pictures), 32 free fonts, 10 palettes, 8 layouts; the gate checked 34311 renders. With the 986 kits of 1.10.0 no kit was used twice for about 791 posts (worst 5% of
simulated runs; median 801); the target was 600 (500 posts plus 20%). The 118 kits of 1.11.0 and the 197 of 1.12.0 add to that.

## How it works

| Step | Who | Cost |
|---|---|---|
| Invent ideas, make parts (backgrounds, fonts, layouts, palettes), combine them into kits | Claude, weekly | Claude tokens, weekly |
| `qa/validate_kits.py`: refuses kits that break a rule (13 rules, `bank/atoms/rules.json`) | code | free |
| `qa/gate.py`: renders every kit with every test quote it promises to handle, on each of its 3 seeds, and checks WCAG contrast, safe zone, Instagram grid crop, overlaps, word preservation, glyphs, minimum sizes. Instagram kits follow INSTA-6's picture rules: every word at 4.5:1 or more against the worst bit of background behind it, and quote letters (median line, cap height) of 49 px or more, which is 18 px on a 390 px phone | code | free |
| `qa/review.py`: Claude looks at each kit's contact sheet and approves it; the approval is locked to the kit's fingerprint | Claude | once per kit |
| `qa/build.py`: writes `dist/`; leaves out any kit that failed, was not approved, or changed after review | code | free |
| n8n: tag the copy (1 small model call), check it (`copy_check.js`), pick a kit (`selector.js`), render, check again, post | n8n + Poster Studio | 1 call per poster |

There are four safety nets. First, kits are built only from parts that suit each other. Second, the gate tests
every kit. Third, a person-style visual review approves it. Fourth, the same checks run again on the real poster
at runtime. A poster that fails the runtime check is never posted: n8n tries the next candidate, then a safe kit,
then skips the quote and sends an alert.

## Design facts for the auditor

Every Instagram render reports `design` (INSTA-6 input, audit plan A13): background kind (`paper`, `abstract`, `painting` or `photo`,
from the background's `audit_kind`), fonts, quote size, letter height, text block, line count, text colour, weakest contrast and one
entry per text item. The service returns it with the poster, and INSTA-3 passes it to the audit gate, because the auditor's
pixel reader cannot see lines of words on a textured background.

## Backgrounds (`engine/bg.py`, recipes in `bank/atoms/backgrounds.json`)

Most backgrounds are drawn by code from a recipe and a seed. Since engine 1.3.0 a recipe can also name a stored
picture (kind `image`, files in `bank/images`). Nothing is generated when a poster is made: no image model, no
network, no cost. The same recipe and seed always give the same picture.

| Kind | Looks like | Recipes |
|---|---|---|
| `grunge` | dark wall with scratches and dust, optional tally marks | 14 |
| `paper` | paper or plaster grain in one colour | 11 |
| `orb` | a soft glow of light in one part of the poster | 8 |
| `light_wall` | window light falling on a wall | 5 |
| `gradient` (1.2.0) | two or three colours blending top to bottom, at an angle, or from a point; optional soft colour clouds (mesh) | 9 |
| `paint` (1.2.0) | wide brush strokes in nearly the base colour, optional accent stroke at an edge | 5 |
| `geo` (1.2.0) | flat-print shapes: rings, arcs, dots, stripes, a sun circle, a band | 6 |
| `image` (1.3.0) | a stored picture (photo, painting or paper craft) with one calm area for the words | 100 |

Shapes and strokes behind the words stay close to the base colour; strong colour stays at the edges, so every word
still meets 4.5:1 against the worst pixels behind it. Engine 1.2.0 only added the three new kinds: the 38 older
recipes draw pixel-identical (114 of 114 renders compared with 1.1.0).

Engine 1.3.0 only added the kind `image`. The 20 pictures were made once with an image model (no words in them),
approved by the owner from two collages, and measured before they came in: 4.5:1 or more for the text colour in the
space for words and under the handle. A recipe names the file (`params.file`), the space for words (`calm_zones`),
dark or light (`tone`) and the picture's type (`audit_kind`: photo, painting or paper). The 4K originals are in the
owner's Google Drive (`Instagram-Backgrounds/Approved`, with a manifest). The 58 code-drawn recipes draw
pixel-identical under 1.3.0: 2958 of 2958 renders compared with 1.2.0 (every one of the 986 older kits, one quote,
every seed), and a real gate run of 62 older kits gave the same numbers and byte-identical contact sheets. The gate
numbers of the other 924 older kits were carried from 1.10.0 on that proof; CI reruns the full gate on every push.

Bank 1.12.0 adds 80 more pictures (100 in all). Every picture file is
pixels only: no EXIF, XMP, colour profile or content credentials, checked by `qa/clean_image.py`. New pictures come in
with `tools/add_pictures.py`: it fits the 4K browser capture to 1080 x 1350 with the same JPEG settings as the first
20 (it makes those 20 byte for byte), refuses a file that is not pixels only, and writes the recipe. The space for
words is moved 3% of the height away from the picture's object, so words never touch it.

## Files for n8n (`dist/`)

| File | What | Use |
|---|---|---|
| `bank.json` | Everything: kits with limits and tags, palettes, background recipes, layouts, fonts with download URLs, vocabulary, rotation rules, safe kits | the one file n8n fetches |
| `manifest.json` | version, gate result, kit count, renders checked, review file, sha256 of `bank.json` | check before use |
| `kits.csv` | one row per kit | Data Table import, Sheets, a quick look |
| `previews/<kit>.jpg` | contact sheet per kit (4 test quotes) | human review, the critic's reference |
| `selector.js` | picks kits: limits, themes, rotation memory | paste into a Code node |
| `copy_check.js` | proves the tagger kept every word, cleans emphasis/themes/mood | paste into a Code node |

Fetch with an HTTP Request node (public repo, no credential needed):
`GET https://raw.githubusercontent.com/satvik-jain-iitd/poster-bank/main/dist/bank.json`
Check `manifest.json` first (same folder): `gate` must be `PASS` and `version` must match `bank.json`.
To pin a version, create a release tag on GitHub (for example `v1.0.0` on this commit) and fetch
`.../poster-bank/v1.0.0/dist/bank.json` instead of `main`.

## Daily n8n flow

1. Pick quote (as today).
2. Tag the copy: one LLM call returning `{hero, support, author, breaks, emphasis_candidates, themes, mood}`,
   with themes and moods picked from `bank.vocab`.
3. Check copy: Code node with `copy_check.js`.
4. Recent posts: last 14 rows of PosterLog with `kit_id, background, family, fonts, energy, tone, days_ago`.
5. Pick kit: Code node with `selector.js`. It returns up to 3 candidates plus a safe kit.
   Background once ever (owner, 16 Dec 2026): pass `{ used_backgrounds: [...] }` as the 6th argument, with the
   background of every posted poster and every poster still waiting. A kit on one of them is never offered, at any
   rotation level, safe kit included; stored pictures come before code-drawn backgrounds; when no unused background
   fits, no candidate comes back and the quote waits. Without the argument nothing changes.
   `ONCE=1 node qa/simulate.js 2 <used,backgrounds>` measures it: on 158 backgrounds with 8 already posted, 0
   repeats in every run, and the first slot with no fitting background on day 65 at 2 posts a day (day 74 when
   20 quotes are waiting to choose from), day 130 to 151 at 1 a day.
6. Render: the bank's own service on the n8n box, `POST http://127.0.0.1:8776/bank/poster_any` with the
   candidates; it returns the first poster that passes every check, in the Poster Studio's `/recreate` answer
   shape. `integration/ensure_service.sh` (run by INSTA-3 before rendering) pulls the repo, sets up a private
   venv on first run, and starts or restarts the service; it never touches the Poster Studio.
7. Post or dry run as today. Log `kit_id`, seed and scores to PosterLog.

## Adding kits (weekly, Claude)

1. Write `bank/kits/<ID>.json`, adding new atoms if needed.
2. `python3 -m qa.validate_kits`
3. `python3 -m qa.gate <ID>`
4. Look at `qa/out/sheets/<ID>.jpg` and add the verdict to `qa/review.py`, then run `python3 -m qa.review`.
5. `python3 -m qa.build`, then run the tests, then commit and push. CI reruns everything.

### Growing the bank in batches (target: about 700 Instagram kits)

The goal set on 10 Dec 2026: no kit used twice in 500 posts, with a 20% margin. The simulation says about 700
Instagram kits, added where the quote mix needs them (1 to 3 words at least 120 kits, hero + support at least 108).

1. `python3 -m qa.generate_kits --count 150 --write [--backgrounds a,b]` proposes kits (`--backgrounds` limits a batch to
   new backgrounds) from the existing parts: every kit passes R1 to
   R12, differs from every other kit in 2 of 5 cues (R13), and fills the quote lengths with the fewest kits first.
   Pairings the gate, the review or the audit refused are rules in `bank/atoms/generator_rules.json`. Then it fits
   each new kit's word limit to the letter size it really gives (`qa/trim_limits.py`): the longest quote a kit may
   take is the longest one that keeps letters of 67 px or more (INSTA-6's small-letter tip line: 24 px on a 390 px
   phone). A kit left with fewer than 3 test quotes is removed.
2. `python3 -m qa.gate <new ids>`; delete the kits that fail.
3. Look at every contact sheet; write verdicts to `reviews/verdicts_generated.json` (rejected ones are deleted).
4. `AUDITOR_DIR=<local copy of INSTA-6> python3 -m qa.batch_report <n>`: yield, INSTA-6 audit of two renders per
   kit (the shortest and the longest quote it may take), letter size, part reliability. A batch is good at yield
   85%+, no picture fault, and letters under INSTA-6's phone tip line in at most 5% of renders. Turn every refusal
   into a rule in `generator_rules.json`; the generator also reads the reports and picks fewer kits from parts
   that failed, and caps each layout at 30% of a batch.
5. `python3 -m qa.review`, `python3 -m qa.build --reuse-gate` (reruns the gate only for kits whose fingerprint
   changed), tests, commit, push.

What batch 5 taught (10 Dec 2026): on backgrounds with a half-height calm zone (the orbs), long quotes shrink.
Editorial center fell to 52 px letters at 15 words where the same kit on a full background keeps 80 px. The gate
let them through (its floor is 49 px), INSTA-6 would only tip them, and the old batch report never saw them: it
audited the middle quote, and it counted every VIS-C12 tip as "small letters" although most were short quotes in a
small block of big letters. Now the generator fits the word limit (16 kits of batch 5 and 13 shipped kits trimmed,
H18 retired), the report audits the longest quote, and it splits small letters from small blocks. All batches
below are scored with that ruler.

What batch 6 taught: Bodoni Moda lost the bars of 't' and 'e' at the optical size the engine picks for big
text ('matters' read as 'mallers'). The fix is in the font: Bodoni now uses a fixed text-size instance (optical
size 11, weight 600, made with fontTools), and all 36 Bodoni kits were re-gated. Keyword spotlight kits draw
INSTA-6's small-letter tip on purpose (the words around the keyword are about 50 px); they are left out of the fit.
The 19 'weak' verdicts in batch 6 are all W17 (a caption check) on the test caption for one quote, not the poster.

What batch 7 taught (11 Dec 2026): the first batch on the new code-drawn backgrounds (gradient, paint, geo). Shapes
with a strong colour need two checks the gate cannot make: room around them (words came close to the sun circle,
so `geo_sun_cream` now keeps text below 0.17 of the height) and colour harmony (plum fought the orange sun: rule
G10). The 8 small-letter renders are all keyword spotlight kits (the open design question above); without them the
share is 0%. The 17 'weak' verdicts are again W17 on one test caption (q16), not the poster.
Also found: CI failed for bank 1.9.0 because `tools/fetch_fonts.py` saved Bodoni's variable font under the name of
the fixed text instance, so CI (and the n8n box) drew Bodoni differently from the reviewed renders. The fetcher now
makes the instance itself (`instance` in `fonts.json`) and remakes a fixed file that is still variable; the made file
draws pixel-identical to the reviewed one. `qa.build --check` now names the kits that differ.

| Batch | Proposed | Gate pass | Approved now | Yield | INSTA-6 picture faults | Small letters | Short quote, small block | Median letter |
|---|---|---|---|---|---|---|---|---|
| 0 (hand-made) | 44 | 44 | 44 | - | 0 of 88 | 15.9% | 42.0% | 97.5 px |
| 1 | 150 | 124 | 117 | 78.0% | 0 of 234 | 3.4% | 50.9% | 100 px |
| 2 | 150 | 148 | 147 | 98.0% | 0 of 294 | 0.0% | 41.8% | 121 px |
| 3 | 150 | 148 | 139 | 92.7% | 0 of 278 | 0.0% | 38.1% | 106 px |
| 4 | 150 | 150 | 138 | 92.0% | 0 of 276 | 0.0% | 44.2% | 106.0 px |
| 5 | 150 | 148 | 148 | 98.7% | 0 of 296 | 0.0% | 51.7% | 103.0 px |
| 6 | 100 | 100 | 100 | 100.0% | 0 of 200 | 0.0% | 61.0% | 107.0 px |
| 7 (new backgrounds) | 154 | 154 | 151 | 98.1% | 0 of 302 | 5.3% (keyword spotlight only) | 36.4% | 105 px |
| 8 (stored pictures) | 149 | 119 | 118 | 79.2% | not run | not run | not run | 50 px (64 keyword spotlight kits) |
| 9 (80 more pictures) | 284 | 200 | 197 | 69.4% | not run | not run | not run | 93 px |

What batch 8 taught (15 Dec 2026): the first batch on stored pictures. A picture with a subject leaves about half
the poster for words, so the fit removed every long-quote kit before the gate (all 78 editorial left, all 8 modern
label): the 20 pictures carry short quotes and hero + support only. For long quotes a picture needs a calm area of
60% of the height or more. The gate refused 30 of 149, all on contrast, of two kinds: an accent colour too close to
the picture's colour (a mid-tone picture such as terracotta, ruby or ochre takes few palettes; a clearly dark or
clearly light calm area takes all of them), and small lines that reach the picture's subject. Rules G11 to G19.
The review refused one kit for two reds that fight (G20). Yield 79%, under the 85% mark, so the next pictures are
made with a larger and clearly dark or light calm area. The INSTA-6 audit of two renders per kit was not run (no
local copy of the auditor where the batch was made); the first night on the box shows it.

What batch 9 taught (16 Dec 2026): 80 more pictures, made with a large calm area that is clearly dark or clearly
light. Four generator rounds, each limited to the pictures that still had no design: 546 picked, the fit removed 264
(again every long-quote layout), 282 to the gate, 198 passed. Of the 84 refused, 62 were 'nofit': keyword spotlight
with a wide hero font (Bricolage Grotesque, Archivo Black) cannot make the keyword big enough on any test set. That
is rule G21; without those the yield is 88.7% (197 of 222). The other 22 were contrast, a coloured hero word or a
small line over a bright part of the picture. The visual review found what the gate cannot: words touching the
object (a rocket trail, seaweed tips, a sand plate, clay pots, a glass pane, bridge cables). A space measured row by
row ends right at the object's edge. Every space of the 80 moved 3% away from the object, four were set by eye
(chalk rocket, coloured light, match flame, underwater rays), all kits were re-fitted and re-gated (198 of 198 pass,
H426 lost its last test quote). The second review refused H319 and H348: the banyan's thin roots run through the
words even with the gap. The owner wanted the banyan in, so its longest roots were shortened (v2: a smooth squeeze
below 0.44 of the height, the paper copied from beside each root so the grain stays; lowest root 0.591 to 0.505),
and two new kits passed on it (H476, H477). The salt flat's space
ended at the horizon line and was moved up (0.53 to 0.49). Contrast at the 5th percentile is 4.99, the median letter
93 px. The INSTA-6 audit was not run (no local copy of the auditor).

Parts on 16 Dec 2026: 158 backgrounds (100 of them stored pictures), 32 fonts, 10 palettes, 8 layouts.
Parts on 15 Dec 2026: 78 backgrounds (20 of them stored pictures), 32 fonts, 10 palettes, 8 layouts.
Parts on 11 Dec 2026: 58 backgrounds, 32 fonts, 10 palettes, 8 layouts. Batch 7 alone found 10,564 valid candidates
on the 20 new backgrounds, so the parts allow far more kits than the bank needs.

## Variety: how many kits are enough

Monte Carlo on the real selector (`qa/simulate.js`), one post a day, using the quote-length mix of 42 scraped
quotes: 1 to 3 words 19%, 4 to 8 words 36%, 9 to 12 words 12%, 13 to 16 words 17%, longer 16%.

| Instagram kits | First forced repeat of a look (median) | Worst 10% of months |
|---|---|---|
| 29 (today) | 22 days | 16 days |
| 44 | 35 days | 28 days |
| 58 | 42 days | 33 days |
| 71 (balanced) | 58 days | 49 days |
| 80 (balanced) | 68 days | 57 days |

Targets: about 50 kits for 31 days without a repeat even in a bad month, and about 90 for 60 days. Add kits
where the quote mix needs them; long quotes and hero + support quotes are the thinnest today. Backgrounds today
repeat after 6 days (median): aim for 15 backgrounds for 31 days and about 24 for 60. Every new kit must differ
from all others in at least 2 of 5 visible cues (rule R13), so it is really new.

## Commands

    pip install pillow numpy fonttools && python3 tools/fetch_fonts.py
    python3 -m qa.validate_kits && python3 -m qa.test_engine
    python3 -m qa.build            # gate + dist
    node selector/test_selector.js
    node qa/simulate.js            # variety
