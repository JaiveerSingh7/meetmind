# MeetMind architecture

MeetMind implements the P30 meeting intelligence workflow. Its final output is minutes that a person has reviewed and approved.

```mermaid
flowchart LR
  A[Audio or video] --> B[Gemini transcription]
  B --> C[Editable transcript]
  T[Uploaded or pasted text] --> C
  C --> D[Numbered transcript segments]
  D --> E[CrewAI decisions, actions, and minutes]
  E --> F[Evidence verifier]
  F --> G[SQLite draft]
  G --> H[Human review and playback]
  H --> I[Word, clipboard, Markdown, and JSON]
  H --> G
```

## Workflow

- [app.py](../app.py) provides the Streamlit intake, meeting library, review cards, source playback and export. The layout and colors are defined in [interface.css](../interface.css) and [.streamlit/config.toml](../.streamlit/config.toml).
- [core/gemini.py](../core/gemini.py) loads the project-root environment and configures CrewAI's native Google provider. [core/transcription.py](../core/transcription.py) uploads an audio or video file to Gemini, waits for processing and requests a transcript in the original language. It requests speaker labels and elapsed timestamps. The app attempts to delete the temporary Gemini file after a result or generation failure.
- [core/segmenter.py](../core/segmenter.py) turns transcript lines into an ordered set of segments such as `S7`. Plain text and timestamps in the form `[03:15] Speaker: Text` both work. Video and audio playback use timestamps from the saved transcript.
- [MeetingFlow](../flows/meeting_flow.py) runs the decision, action, and minutes crews in sequence. Each has access to transcript search and surrounding context. They return Pydantic outputs with evidence IDs. The fourth crew checks cite validity and whether each claim is supported, unsupported, or needs review. The summary remains an editable draft for the reviewer.
- [core/library.py](../core/library.py) saves transcript, recording, and initial report together in SQLite. A separate review snapshot preserves the AI draft, and a revision check prevents one browser session from overwriting another session's newer review. The local database stores the latest review, so save after editing.
- [core/review.py](../core/review.py) validates approvals and builds the shared report. [core/minutes_document.py](../core/minutes_document.py) renders its Word, formatted clipboard, and plain-text representations. Draft exports carry an explicit status and approved exports exclude rejected items. Exports keep original claim IDs and include evidence for approved items only. An edited item carries an edit marker. Its original AI verdict applies to the draft wording and is omitted from the edited export item.

The original standalone Ollama prototypes remain in `agents/decision_agent.py` and `agents/action_agent.py`. Streamlit and the active CrewAI pipeline use Gemini.

## Operating limits

- Gemini timestamps are estimates. Reviewers should listen around the cue, particularly near overlapping speech or interruptions. Speaker labels and spellings need review.
- The verifier compares claims to the generated or provided transcript. A transcription error can still affect the verifier.
- SQLite stores uploads locally without app-level encryption or sign-in. Keep the default localhost binding for the single-user workflow. Back up the database to retain past meetings.
- Analysis runs while the browser request is active. Long meetings can exceed file, context, or request limits. Split those meetings by agenda section. The public evaluation covers two seven-minute excerpts and one complete short meeting.
