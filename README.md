# MeetMind

MeetMind turns a meeting recording or transcript into draft minutes, decisions, action items, and open questions. A reviewer can check cited dialogue, play the recording from an estimated timestamp, correct the draft, and export approved minutes.

## Start the app

Use Python 3.12 for the tested setup. From this directory, create a virtual environment and install the dependencies.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

Set `GEMINI_API_KEY` in the project-root `.env`. The key stays server-side. `GEMINI_MODEL` defaults to `gemini-3.1-flash-lite`; a substitute needs text, tool-calling, and media support.

```sh
.venv/bin/streamlit run app.py
```

Open [MeetMind on localhost](http://127.0.0.1:8501). The app is configured for local, single-user use.

## Process a meeting

1. Select **Recording** for an MP4, MOV, WebM, MP3, WAV, or M4A. Transcribe it and make any corrections in the transcript editor. For existing text, select **Transcript** and upload or paste a UTF-8 transcript.
2. Select **Generate draft**. The report opens automatically and appears in the meeting library.
3. The **Minutes** tab opens on a TL;DR, a detailed summary, decisions, and an action table. Select **Download Word** or **Copy formatted minutes**. Draft downloads and copies are labeled until the review is finalized.
4. In **Review**, edit the TL;DR or summary and check the evidence for each item. Approve or reject each item and save. Approved minutes exclude rejected items. Markdown and JSON are in **Export**.
5. Use **Transcript** to read, copy, or download the entire transcript as text. For recordings, select the matching segment ID to jump to its estimated playback time.

Gemini receives the input you submit. Use meeting data you have permission to process. The default local database is `.meetmind/meetings.sqlite3` and contains the recording, transcript, draft, and latest saved review. `MEETMIND_DB_PATH` selects a different database. The UI accepts uploads up to 200 MB and analyzes transcripts up to 60,000 characters. Divide larger meetings into agenda sections.

## Project guides
- [Public meeting recordings and source index](meeting-recordings/README.md)

- [Architecture and implementation](docs/ARCHITECTURE.md)
- [Showcase walkthrough and public recordings](docs/SHOWCASE.md)
- [Testing and observed results](docs/TESTING.md)
