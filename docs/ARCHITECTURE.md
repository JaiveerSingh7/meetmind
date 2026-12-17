# MeetMind architecture

For a simpler overview, start with [How MeetMind works](HOW_IT_WORKS.md).

MeetMind implements the P30 meeting intelligence workflow. Its final output is minutes that a person has reviewed and approved.

```mermaid
flowchart LR
  A[Audio or video] --> B[Local transcription]
  B --> C[Editable transcript]
  T[Uploaded or pasted text] --> C
  C --> D[Numbered transcript segments]
  D --> E[CrewAI decisions, actions, and minutes]
  E --> F[Evidence verifier]
  F --> G[SQLite draft]
  G --> H[Human review and playback]
  H --> I[Word, PDF, text, Markdown, JSON, and clipboard]
  H --> G
```

## Workflow

- [app.py](../app.py) provides the Streamlit intake, meeting library, review cards, source playback and export. The layout and colors are defined in [interface.css](../interface.css) and [.streamlit/config.toml](../.streamlit/config.toml).
- [core/gemini.py](../core/gemini.py) loads the project-root environment and configures CrewAI's native Google provider. [core/transcription.py](../core/transcription.py) runs on this computer and sends nothing to Gemini. faster-whisper recognizes the words and their times, sherpa-onnx finds who spoke when, and the two are joined into labeled lines. It also corrects recordings with one inverted channel.
- [core/segmenter.py](../core/segmenter.py) turns transcript lines into an ordered set of segments such as `S7`. Plain text and timestamps in the form `[03:15] Speaker: Text` both work. Video and audio playback use timestamps from the saved transcript.
- [MeetingFlow](../flows/meeting_flow.py) runs the decision, action, and minutes crews in sequence. Each receives the whole transcript in one request and has no tools, because every tool use would send the transcript again. They return Pydantic outputs with evidence IDs. Invalid evidence IDs are removed, and an item left without evidence is kept and marked unsupported. The verifier then checks each item against its evidence, and each TL;DR and summary sentence against the whole transcript. Sentence verdicts use IDs such as `T1` and `M1`.
- [core/library.py](../core/library.py) saves transcript, recording, and initial report together in SQLite. A separate review snapshot preserves the AI draft, and a revision check prevents one browser session from overwriting another session's newer review. The local database stores the latest review, so save after editing.
- [core/review.py](../core/review.py) validates approvals and builds the shared report. [core/minutes_document.py](../core/minutes_document.py) renders its Word, PDF, formatted clipboard, and plain-text representations and lists the download formats. The PDF uses the Noto Sans font in [assets/fonts](../assets/fonts), because a hosted copy may have no fonts. Draft exports carry an explicit status and approved exports exclude rejected items. Exports keep original claim IDs and include evidence for approved items only. An edited item carries an edit marker. Its original AI verdict applies to the draft wording and is omitted from the edited export item.

## Operating limits

- Reviewers should listen around a cue, particularly near overlapping speech or interruptions. Speaker labels and spellings need review. One person can receive two labels, and short replies can be given to the wrong speaker.
- One recording is transcribed at a time. Transcription used up to 1.8 GB of memory for an 11-minute recording, and longer recordings need more.
- The verifier compares claims to the generated or provided transcript. A transcription error can still affect the verifier.
- SQLite stores uploads without encryption. [core/access.py](../core/access.py) opens the app without a password only for a browser on the same computer. Anywhere else it requires `MEETMIND_PASSWORD`. Everyone who signs in shares one library. Back up the database to retain past meetings.
- Analysis runs while the browser request is active. Long meetings can exceed file, context, or request limits. Split those meetings by agenda section. The public evaluation covers two seven-minute excerpts and one complete short meeting.
