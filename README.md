# Poster bank (@tinkermindset)

Tested design kits for Instagram quote posters and LinkedIn carousel covers. Claude adds new kits once a week;
n8n picks one per poster with plain code. A combination that has not passed the gate and a visual review cannot
reach the feed.

Version 1.3.0 (engine 1.1.0): 46 kits (44 Instagram, 2 LinkedIn), 13 backgrounds, 13 free fonts, 8 layouts; the last
build checked 1137 renders.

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

Every Instagram render reports `design` (INSTA-6 input, audit plan A13): background kind (`paper` or `abstract`, from the
background's `audit_kind`), fonts, quote size, letter height, text block, line count, text colour, weakest contrast and one
entry per text item. The service returns it with the poster, and INSTA-3 passes it to the audit gate, because the auditor's
pixel reader cannot see lines of words on a textured background.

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
