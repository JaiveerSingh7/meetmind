# MeetMind

MeetMind turns a meeting recording or transcript into draft minutes, decisions, action items, and open questions. A reviewer can check cited dialogue, play the recording from an estimated timestamp, correct the draft, and export approved minutes.

## Start the app

Use Python 3.12 for the tested setup. From this directory, create a virtual environment and install the dependencies.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

Set `GEMINI_API_KEY` in the project-root `.env`. The key stays server-side. `GEMINI_MODEL` defaults to `gemini-3.1-flash-lite`; a substitute needs tool-calling and structured output.

```sh
.venv/bin/streamlit run app.py
```

Open [MeetMind on localhost](http://127.0.0.1:8501). The app is configured for local, single-user use.

## Process a meeting

1. Select **Recording** for an MP4, MOV, WebM, MP3, WAV, or M4A. Transcribe it and make any corrections in the transcript editor. Speakers are labeled Speaker 1, Speaker 2, and so on, so replace the labels with names where you can. For existing text, select **Transcript** and upload or paste a UTF-8 transcript.
2. Select **Generate draft**. The report opens automatically and appears in the meeting library.
3. The **Minutes** tab opens on a TL;DR, a detailed summary, decisions, and an action table. Select **Download Word** or **Copy formatted minutes**. Draft downloads and copies are labeled until the review is finalized.
4. In **Review**, edit the TL;DR or summary and check the evidence for each item. The AI also checks each TL;DR and summary sentence against the transcript and shows the ones it could not confirm. Approve or reject each item and save. Approved minutes exclude rejected items. Markdown and JSON are in **Export**.
5. Use **Transcript** to read, copy, or download the entire transcript as text. For recordings, select the matching segment ID to jump to its estimated playback time.

Recordings are transcribed on this computer. Gemini receives only the transcript text. Use meeting data you have permission to process. The default local database is `.meetmind/meetings.sqlite3` and contains the recording, transcript, draft, and latest saved review. `MEETMIND_DB_PATH` selects a different database. The UI accepts uploads up to 200 MB and analyzes transcripts up to 200,000 characters. Divide larger meetings into agenda sections.

Transcription is free and needs no API key. The first run downloads about 520 MB of speech models to the Hugging Face cache. On an 8-core laptop, five minutes of audio take about 40 seconds. Set `WHISPER_MODEL` in `.env` to use another [faster-whisper model](https://github.com/SYSTRAN/faster-whisper), such as `large-v3-turbo`, which took about twice as long in testing.

## Project guides

- [Public meeting recordings and source index](meeting-recordings/README.md)
- [Architecture and implementation](docs/ARCHITECTURE.md)
- [Showcase walkthrough and public recordings](docs/SHOWCASE.md)
- [Testing and observed results](docs/TESTING.md)
- [Design brief for a new interface](docs/DESIGN_BRIEF.md)
