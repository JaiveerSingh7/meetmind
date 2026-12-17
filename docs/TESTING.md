# Verification

## Repeat the checks

Run the local suite from the repository root. It uses temporary databases, fake speech models, and fake Gemini replies, so it costs nothing. Two audio format tests need FFmpeg and are skipped without it.

```sh
.venv/bin/python -m unittest discover -s tests
```

The remaining checks use Gemini and are billed. This one sends the sample transcript through the full pipeline and confirms that an invented surname is caught. It sends no audio.

```sh
.venv/bin/python -m tests.live_check
```

For the browser checks, install Playwright in the project environment and start the app with a fresh test database.

```sh
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install chromium
MEETMIND_DB_PATH="$(mktemp -d)/browser.sqlite3" .venv/bin/streamlit run app.py --server.port 8502 --server.headless true
```

In a second terminal:

```sh
.venv/bin/python -m tests.browser_smoke
.venv/bin/python -m tests.browser_smoke --recording meeting-recordings/02-foia-advisory-committee-2024-09-09-excerpt.mp4
```

The two browser runs use Gemini. The recording command expects the public clip prepared in the [showcase guide](SHOWCASE.md).

## Observed results

### Review sections and download formats, December 17, 2026

- **Local suite:** 48 tests passed. New tests cover every download format, long and non-English PDF text, changing a saved decision, and escaping in review rows.
- **Chromium:** the sample transcript run passed with live Gemini drafting, review, rejection, JSON, PDF, and Markdown downloads, and reopening. The recording run was not repeated.
- **Layout:** Review had no horizontal overflow at 390 px. An edit followed at once by **Save review** was saved with one click.

### Local transcription and summary check, December 17, 2026

- **Local transcription:** all ten example meetings were transcribed without a Gemini key.
- **Inverted audio:** the Larimer County recording has one inverted channel. Mixing it to mono removed the speech, and Gemini had invented dialogue for it. With the correction, the whole meeting is transcribed.
- **Names:** Whisper heard the FOIA committee chair as “Alina Simo”. Gemini had written “Elena, CMO”, and the draft then invented “Elena Kagan”. The correct name is Alina Semo.
- **Summary check:** across nine live runs on three texts, it flagged the invented surname and all planted errors, with no false alarms.

### Earlier runs

These used the previous method, which sent recordings to Gemini.

- **Local suite** exercised timestamp parsing, review validation, filtered exports, preservation of the original AI draft, stale revision protection, Gemini file cleanup, invalid text encoding, transcript limits, recording replacement, retry after a failed analysis, Word document structure, and rejection filtering in the Word export.
- **Chromium** rendered the intake at 1440 px and 390 px without horizontal overflow. The sample and the FOIA upload both passed navigation, review, approval/rejection, Markdown and JSON download, and opening the saved review from a new browser session. The FOIA run also tested upload, Gemini transcription, and jumping to a recording cue.
- **Sample transcript** produced one substantive decision, PostgreSQL, and two assignments with expected owners and deadlines, Priya on Thursday and Rahul on Friday. The mobile-app proposal remained open.
- **FOIA Advisory Committee excerpt** took about 44 seconds for transcription and analysis in the initial local run. The final extraction yielded three discussion points and one draft decision. The verifier marked the charter renewal unsupported as a new decision because it had already happened. It also flagged a speaker-attribution claim as needs review. The generated transcript spelled committee chair Alina M. Semo's name incorrectly in this run. The National Archives' certified minutes give the correct name. [Certified minutes](https://www.archives.gov/ogis/foia-advisory-committee/2024-2026-term/foiaac-minutes-2024-09-09)
- **National Space Council excerpt** took about 45 seconds for transcription and analysis in the initial local run. The final extraction yielded four discussion points, one open question, and one draft action. The verifier marked the action unsupported because the cited statement described an ongoing OMB responsibility. This is a candidate for rejection during review.

- **Full Wichita Falls special meeting** took about 42 seconds for transcription and analysis of the complete 4:25 recording. MeetMind captured the ordinance vote as one supported decision and recorded zero action items. The vote is visible in the transcript at about 03:08. The draft misspelled candidate Sam Pak as “Sam Pack,” despite passing transcript-based verification. The official agenda confirms the spelling and identifies the ordinance. [Official city agenda](https://www.wichitafallstx.gov/DocumentCenter/View/44340/CC-AGN-Pkt-2024-12-23-Special-Meeting#page=1)

The recording checks cover two excerpts and one complete short meeting. They establish that the paths execute and give representative review cases. Accuracy across full-length meetings, languages, and difficult recordings needs a labeled evaluation set.
