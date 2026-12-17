# MeetMind design brief

Use this brief to redesign every page of MeetMind. It describes the product, each screen, all states and copy, the data behind the screens, and the technical limits. Screenshots of the current interface are in [design-screens/](design-screens/). Attach them together with this file.

## 1. The task

Create a new visual and interaction design for the whole app, at desktop (1440 px) and mobile (390 px) widths.

Deliver:

1. A design for each screen in section 4, including the states listed there.
2. A small design system: colors, type scale, spacing, corner radii, and the components in section 6.
3. The Review screen as the most developed design. It is where users spend the most effort and where the current interface is weakest.

You may change the layout, navigation, visual style, and wording. Keep the behavior and rules in section 5. The current look is a reference, not a requirement.

## 2. The product

MeetMind turns a meeting recording or transcript into draft minutes. A person checks the draft against what was actually said, corrects it, and exports approved minutes.

**Core promise:** AI writes the draft, a person approves it, and every item can be traced back to the words spoken.

**User:** one person, such as a project coordinator, committee secretary, or team lead. They run MeetMind on their own computer or use a small password-protected online copy. There are no accounts, teams, sharing permissions, or notifications.

**What the user needs, in order:**

1. Get a recording or transcript in with little effort.
2. Understand the outcome of the meeting in a few seconds.
3. Find the items that need attention and check them against the evidence.
4. Send clean minutes to other people.

**Tone:** calm, precise, trustworthy. The interface should make uncertainty visible. AI output must not look like established fact.

## 3. How it works

```mermaid
flowchart LR
  A[Recording] --> B[Transcription on this computer]
  B --> C[User checks transcript]
  T[Text file or pasted text] --> C
  C --> D[AI drafts minutes]
  D --> E[AI checks each item against the transcript]
  E --> F[Draft saved to library]
  F --> G[User edits, approves, rejects]
  G --> H[Export: Word, PDF, text, Markdown, JSON, clipboard]
```

| Step | Typical wait | Notes |
| --- | --- | --- |
| Transcribe a recording | About 40 seconds per 5 minutes of audio, so an hour takes about 8 minutes | A progress bar shows two stages: "Recognizing speech", then "Separating speakers". The very first run also downloads about 520 MB. The result is an editable transcript. |
| Generate a draft | 15–40 seconds | Finds decisions, then actions, then minutes, then checks each item and summary sentence. |

These are approximate. Both steps block the page while they run and show a spinner with an elapsed timer. Only transcription has a progress bar.

### Vocabulary

| Term | Meaning |
| --- | --- |
| Segment | One numbered line of the transcript, such as `S7`. It has text, and may have a speaker and a start time. |
| Item | One decision, action item, discussion point, or open question. Each has an ID: `D1`, `A1`, `P1`, `U1`. |
| Evidence | The segments an item is based on. |
| AI verdict | The AI's own check of an item or a summary sentence: supported, needs review, or unsupported. |
| Review decision | The person's choice: pending, approve, or reject. |
| Draft / Approved | The status of the whole meeting. It is approved once no item is pending. |

The AI verdict and the review decision are different things. The design must not let users confuse them.

## 4. Screens

The app has a sidebar and two main views: **New meeting** and **Meeting**. The Meeting view has four tabs.

```
Sidebar (always present; a drawer on mobile)
├── New meeting
└── Meeting library → opens a Meeting

New meeting                 Meeting
├── Recording input         ├── Minutes (opens first)
└── Transcript input        ├── Review
                            ├── Transcript
                            └── Export
```

### 4.0 Sign-in, online copy only

No screenshot. The page has the product name, one **Password** field, and a **Sign in** button.

| State | Current message |
| --- | --- |
| Wrong password | "That password is not correct." |
| Owner has not set a password | "This copy is locked. Its owner needs to set MEETMIND_PASSWORD." |

After sign-in, the sidebar adds: "This online copy can lose saved meetings when it restarts. Download what you want to keep."

### 4.1 Sidebar

Screenshots: `01-intake-recording.png`, `09-mobile-library.png`

- Product name **MeetMind** and the line "Meeting intelligence".
- Primary button: **New meeting**.
- **Meeting library**: saved meetings, newest first. Each row shows the title only. The save date appears on hover. The open meeting is highlighted.
- Empty state: "Saved meetings will appear here."

Available for each row: title and save date. Showing review status or item counts here would need a small backend change. Search, rename, and delete do not exist today.

### 4.2 New meeting: Recording

Screenshots: `01-intake-recording.png`, `02-intake-public-recordings.png`, `08-mobile-intake.png`, `12-transcribing.png`, `13-check-transcript.png`

The first visit shows a hero banner: "Good meetings. Better minutes." with the text "Drop in a recording or transcript. Walk away with decisions, next steps, and minutes you can actually send." The banner is hidden after the user selects **New meeting**.

Form, in order:

1. **Input type**: Recording or Transcript.
2. **Meeting title**: optional, up to 120 characters. Without a title, the app uses the file name.
3. **Upload audio or video**: MP4, MOV, WebM, MP3, WAV, M4A, up to 200 MB.
4. **Try a public meeting**: a collapsed list of up to 10 example recordings with title and length, such as "Wichita Falls special city council · 4:25". It is hidden when the example files are not on the computer, and disabled when the user has uploaded a file.
5. **Transcribe recording**: disabled until there is a file.
6. After transcription: an editable text box, **Check the generated transcript**.
7. Privacy note: "Gemini receives the transcript text, never the recording. MeetMind saves the meeting in its library."
8. **Generate draft**: disabled until there is transcript text.

Speakers appear as Speaker 1, Speaker 2, and so on. Encourage users to replace the labels with names here, because owners of action items depend on them.

A side panel, **How it works**, explains three steps (Add, Review, Share) and names the AI model.

### 4.3 New meeting: Transcript

Screenshot: `03-intake-transcript.png`

The same form, with these inputs in place of the recording inputs:

- **Upload a text file**: one UTF-8 `.txt` file.
- **Load sample transcript**: fills in a short example.
- **Meeting transcript**: a text box for pasting, with the placeholder "Sam: We agreed to ship the update on Friday."

An uploaded file takes priority, and the text box and sample button are then disabled.

### 4.4 States for New meeting

| State | Current message or behavior |
| --- | --- |
| Transcribing | "Transcribing the recording…" with elapsed time |
| Drafting | "Drafting minutes and checking each claim against the transcript…" with elapsed time |
| Transcript too long | "Use a transcript under 200,000 characters. Split longer meetings into agenda sections." |
| No dialogue found | "Enter at least one line of meeting dialogue." |
| Wrong text encoding | "Upload a UTF-8 text file." |
| Another transcription is running | "Another recording is being transcribed. Try again when it finishes." |
| No speech in recording | "No intelligible speech was transcribed." |
| File has no usable audio | "This file has no readable audio. Check that it plays." |
| Transcription failed | "Transcription failed. The first run downloads the speech models, so check your connection, then retry." |
| Drafting failed | "Could not create the draft. Check local storage and Gemini configuration or quota, then retry." |
| New meeting started | Short confirmation: "New meeting ready" |

The user's input stays in place after an error, so they can retry. After a draft succeeds, the meeting opens on the Minutes tab.

### 4.5 Meeting header

Shown above all four tabs:

- Status: **Pending review** or **Approved**.
- Meeting title. Allow for 120 characters.
- Counts: "1 decision · 2 action items · 0/7 items reviewed".

### 4.6 Minutes tab

Screenshots: `04-meeting-minutes.png`, `10-mobile-minutes.png`

A read-only document in this order:

1. **TL;DR**: one or two sentences.
2. **Detailed summary**: usually two to four short paragraphs.
3. **Decisions**: a list. Hidden when empty.
4. **Action items**: a table with Action, Owner, and Due. Missing values read "Unassigned" and "Unspecified". When empty: "No action items recorded."
5. **Discussion**: a list, each item as "Topic — summary". Hidden when empty.
6. **Open questions**: a list. Hidden when empty.

For drafts, a warning appears above the document when the AI could not confirm part of the text: "1 sentence in the TL;DR or summary could not be confirmed from the transcript. Check the Review tab."

A **Share minutes** panel offers:

- **File format**, a menu with Word, PDF, plain text, Markdown, and JSON, and a line on what each is best for.
- **Download**, the primary action, named after the format, such as "Download PDF".
- **Copy formatted minutes**, which confirms with "Copied". If the browser blocks copying, a text box appears with "Press Ctrl+C or ⌘C to copy".
- For drafts, the note "Draft exports are marked pending review."

### 4.7 Review tab

Screenshots: `05-meeting-review.png`, `11-mobile-review.png`

Five bordered sections with large headings hold collapsed rows. A row shows the review decision, an **AI: check this** badge when the AI did not confirm the item, and the start of the text. Selecting a row opens it. One button saves everything:

- **What do Pending, Approve, and Reject do?**, a collapsed explanation.
- **Summary** section: editable **TL;DR** and **Meeting summary**. Both are required. Under each field, the AI check shows one of these:
  - A "supported" badge when every sentence was confirmed.
  - A card for each questioned sentence, with its verdict, the sentence, and the reason, such as "The transcript names only Elena, not Elena Kagan." A card disappears after the user changes that sentence and saves.
  - "You changed the sentences the AI questioned."
  - For older meetings: "This draft was made before the AI checked summaries. Compare it with the transcript."
- Four item sections: Decisions, Action items, Discussion, Open questions. Each shows counts, such as "2 items · 1 pending · 1 approved". An empty section reads "No items in this section."
- Inside each item row:
  - Review decision: Pending, Approve, or Reject, with the item ID, such as `A1`. The row and counts update at once.
  - Topic, for discussion points only, shown in the row title. It is not editable.
  - Editable text.
  - Editable **Owner** and **Deadline**, for action items only. Both are free text, so a deadline can be "Thursday" or "end of Q3".
  - AI verdict badge: "supported", "needs review", or "unsupported".
  - Evidence: each cited segment with its ID, time, speaker, and text, followed by the AI's explanation.
- **Save review**, at the bottom, with a notice above it when there are unsaved changes.

| State | Current message or behavior |
| --- | --- |
| Saved | "Review saved. The minutes and downloads are up to date." |
| Unsaved changes | "You have unsaved changes. The minutes and downloads update after you save." |
| Empty TL;DR | "Enter a TL;DR before saving." |
| Empty summary | "Enter a meeting summary before saving." |
| Approved item with no text | "Enter text for approved item D1." |
| Changed in another browser tab | "A newer review exists. Reload it before saving your changes." with a **Reload saved review** button. Saving is disabled. |

A typical meeting has 4–15 items. Design for 30 as well.

### 4.8 Transcript tab

Screenshot: `06-meeting-transcript.png`

- Source file name.
- **Download transcript (.txt)** and **Copy transcript**.
- For recordings: a video or audio player, and **Jump to transcript evidence**, a menu of timed segments such as "S16 · 04:44 · Thank you, Dr. Shogan…". Choosing one moves the player to that time and shows its text. A note says "Cue times are approximate."
- The full transcript, read-only. It can run to 200,000 characters.

Meetings created from text have no player or menu.

### 4.9 Export tab

Screenshot: `07-meeting-export.png`

- The same **File format** menu and download button as Share minutes.
- For drafts, a notice that the download is marked as a draft, includes pending items, and leaves out rejected ones.
- For approved minutes: "These minutes are approved. The download includes approved items only."

## 5. Rules to keep

1. A draft must always look like a draft, on screen and in exports.
2. A meeting is approved only when every item is approved or rejected.
3. Approved minutes leave out rejected items.
4. Rejecting an item does not change the TL;DR or summary. The user edits those separately.
5. AI verdicts describe the original draft. They do not update when the user edits an item.
6. The user can approve an item the AI marked unsupported. The AI verdict is advice.
7. Evidence is always reachable from its item.
8. The app always states that Gemini receives the transcript text, never the recording.

## 6. Components

Buttons (primary, secondary, quiet, disabled), text input, text area, file upload, segmented choice, tabs, library row, status label, AI verdict badge, review decision control, item card, evidence quote with ID, time, and speaker, media player, segment menu, action table, document page, notice (info, warning, error, success), short confirmation message, progress state, and empty state.

## 7. Problems to solve

These come from looking at the running app.

1. **Long reviews need scrolling.** Rows are collapsed, but **Save review** is only at the bottom.
2. **Review cannot be filtered.** Flagged items carry a badge but stay in document order.
3. **Evidence and playback are separated.** Evidence is on Review and the player is on Transcript. To listen, the user must remember a segment ID and change tabs.
4. **The transcript is hard to read.** It appears as pale, disabled text in a scrolling box, without separation between speakers.
5. **Status is not distinct.** "Pending review" and "Approved" use the same lime label.
6. **The library gives little help.** Rows are centered titles without a visible date or status.
7. **The intake order is unclear.** Two disabled buttons, "Transcribe recording" and "Generate draft", appear together. The steps should read as a sequence.
8. **The hero pushes work down.** On desktop it takes about 380 px before the form starts.
9. **Mobile shows sharing first.** The Share panel appears above the minutes.

## 8. Current visual style

For reference only.

| Role | Value |
| --- | --- |
| Primary | `#6540BD` |
| Page background | `#f8f5fc` |
| Sidebar and inputs | `#efe9f8` |
| Text | `#271e3b` |
| Hero background | `#201648`, with `#6e5ac1` glow |
| Accent lime | `#dcf89b` |
| Document page | `#fffdf9`, border `#e8dfec` |
| TL;DR background | `#ede6fa` |
| Document headings | `#4b3683` |

- Type: Source Sans (the Streamlit default), with very heavy, tightly spaced large headings.
- Content width: up to 1240 px. Sidebar: 300 px.
- Corners: 8 px on controls, about 16 px on panels, about 21 px on the hero.
- Light theme only.

## 9. Technical limits

The app is built in Python with **Streamlit 1.68**. Streamlit supplies the page frame and the form controls, and custom CSS is applied on top.

| Straightforward | Possible with more work | Avoid |
| --- | --- | --- |
| Colors, type, spacing, borders, shadows | Sticky bars, such as a save bar | Dragging and reordering |
| Column layouts, cards, tabs, badges | Filtering the review list | Editing text directly on the document page |
| Custom HTML for read-only content: header, minutes, transcript, evidence | Evidence beside the player on one screen | Live multi-user features |
| Sidebar and mobile drawer | Clicking a transcript line to move the player | Exact progress while drafting |

Every action reloads the page content from the server, so avoid designs that depend on instant response to each keystroke. Elaborate page transitions are also difficult.

If a much better design needs a different front end, present it as a separate option and say which parts need it.

## 10. Accessibility

- Text contrast of at least 4.5:1, and 3:1 for large text and control outlines.
- Never use color alone for verdicts, decisions, or status. Add text or an icon.
- Visible keyboard focus and a logical tab order, particularly in Review.
- Touch targets of at least 44 px on mobile.
- No horizontal page scrolling at 390 px. The action table may scroll or become cards.

## 11. Sample content

Use this fictional meeting in the mockups.

**Title:** Project planning · **Source:** Pasted transcript · **Status:** Pending review · 1 decision · 2 action items · 0/7 items reviewed

**Transcript**

```
S1  Rahul: We need to finalize the database choice today.
S2  Priya: PostgreSQL is a good fit for our application.
S3  Rahul: Agreed. We will use PostgreSQL for the project.
S4  Rahul: Priya, please finish the authentication module by Thursday.
S5  Priya: Yes, I will finish it by Thursday.
S6  Amit: Should we build a mobile app as well?
S7  Rahul: We have not decided. Let's revisit that next week.
S8  Rahul: I will prepare the database schema by Friday.
```

**TL;DR:** The team selected PostgreSQL as the project database and set deadlines for the authentication module and database schema. The mobile app decision was deferred until next week.

**Summary:** The meeting was held to settle the project's database. The team agreed on PostgreSQL, then set two deadlines: the authentication module by Thursday and the database schema by Friday.

The team also raised the idea of a mobile app. No decision was made, and the topic returns next week.

**Items**

| ID | Content | Evidence | AI verdict to show |
| --- | --- | --- | --- |
| D1 | Use PostgreSQL for the project. | S2, S3 | Supported |
| A1 | Finish the authentication module. Owner: Priya. Due: Thursday. | S4, S5 | Supported |
| A2 | Prepare the database schema. Owner: Rahul. Due: Friday. | S8 | Needs review |
| P1 | Database selection — The team evaluated and chose PostgreSQL. | S1, S2, S3 | Unsupported |
| P2 | Project milestones — Deadlines were set for two pieces of work. | S4, S5, S8 | Supported |
| P3 | Mobile app — The team raised the idea and deferred it. | S6, S7 | Supported |
| U1 | Should the team build a mobile app? | S6, S7 | Supported |

The "needs review" and "unsupported" verdicts are invented so that every state can be shown. For a recording, add times to the segments, such as `S4 · 01:12`.

## 12. Where the interface lives in the code

For whoever implements the design.

| Part | File |
| --- | --- |
| All screens and interface text | `app.py` |
| Custom styles | `interface.css` |
| Theme colors and font | `.streamlit/config.toml` |
| Copy button behavior | `ui/clipboard.js` |
| Minutes content and Word styling | `core/minutes_document.py` |
| Review rules and Markdown/JSON exports | `core/review.py` |
| Transcript segments | `core/segmenter.py` |
| Recording transcription | `core/transcription.py` |
| Saved meetings | `core/library.py` |
| AI drafting and checking | `flows/meeting_flow.py`, `agents/crewai_*.py` |

`tests/browser_smoke.py` finds controls by their visible labels. Update it when labels change.

## 13. Screenshot index

Where a caption in a screenshot differs from this text, use this text.

| File | Shows |
| --- | --- |
| `01-intake-recording.png` | New meeting, recording input |
| `02-intake-public-recordings.png` | Example recordings expanded |
| `03-intake-transcript.png` | Transcript input with the sample loaded |
| `04-meeting-minutes.png` | Minutes tab |
| `05-meeting-review.png` | Review tab with one item open |
| `06-meeting-transcript.png` | Transcript tab with video |
| `07-meeting-export.png` | Export tab |
| `08-mobile-intake.png` | New meeting on mobile |
| `09-mobile-library.png` | Sidebar drawer on mobile |
| `10-mobile-minutes.png` | Minutes on mobile |
| `11-mobile-review.png` | Review on mobile |
| `12-transcribing.png` | Local transcription in progress |
| `13-check-transcript.png` | Generated transcript ready to check |
