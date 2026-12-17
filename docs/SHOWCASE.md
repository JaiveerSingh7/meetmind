# Showcase MeetMind

## Five-minute walkthrough

1. Start Streamlit and open [MeetMind](http://127.0.0.1:8501). Select **Transcript → Load sample transcript → Generate draft**.
2. Open on **Minutes**. Read the TL;DR and detailed summary, then show the PostgreSQL decision, Priya's authentication task due Thursday, Rahul's database schema task due Friday, and the open mobile-app question. In **Review**, expand Priya’s task evidence.
3. Correct an item or edit the summary, then approve or reject each item. Save the review and return to **Minutes**. Download a Word document or PDF and paste the formatted clipboard version into a document or email. The **Transcript** tab offers the complete text as a separate download.
4. Open one of the public meeting drafts from the library or upload an excerpt and generate a fresh draft. Expand a flagged claim, then use its segment ID in **Transcript** to listen to the supporting dialogue. Explain why a previously completed decision or a standing responsibility may need to be rejected.
5. Close and reopen the workspace. Open the draft from **Meeting library** to show that the report and latest saved review persist.

## Get the meeting recordings

Install `curl` and FFmpeg, then run:

```sh
bash scripts/download-example-meetings.sh 01 02 03
```

The numbers choose recordings from [the catalog](../meeting-recordings/README.md). Without numbers, the script prepares all ten, about 454 MiB. It saves them in `meeting-recordings/`, where the app lists them under **Try a public meeting**. Git ignores the files, and the script keeps any that already exist.

| File in `meeting-recordings/` | Source and coverage | What to demonstrate |
| --- | --- | --- |
| `02-foia-advisory-committee-2024-09-09-excerpt.mp4` | 07:50–14:50 of the U.S. National Archives FOIA Advisory Committee meeting, September 9, 2024 | Opening remarks and the charter renewal as historical context. |
| `03-national-space-council-2020-05-19-excerpt.mp4` | 56:00–1:03:00 of NASA's Seventh Meeting of the National Space Council, May 19, 2020 | Multiple speakers, discussion of space policy, and the distinction between ongoing responsibility and a new assignment. |
| `01-wichita-falls-special-council-2024-12-23.mp4` | Complete 4:25 recording of the Wichita Falls special meeting, December 23, 2024 | A full meeting with a formal ordinance and vote. |

The FOIA excerpt is trimmed and re-encoded from the U.S. National Archives recording. Wikimedia Commons lists the recording under CC BY 3.0 and marks its license review pending. The official archives page provides independent meeting materials and certified minutes. [Wikimedia source](https://commons.wikimedia.org/wiki/File:FOIA_Advisory_Committee_Meeting.webm) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) · [National Archives meeting materials](https://www.archives.gov/ogis/foia-advisory-committee/2024-2026-term/meetings/foiaac-9-9-2024)

The NASA excerpt is trimmed and re-encoded from the recording attributed to NASA and marked as U.S. public-domain on Wikimedia Commons. [Wikimedia source](https://commons.wikimedia.org/wiki/File:Seventh_Meeting_of_the_National_Space_Council.webm)

The Wichita Falls MP4 is the complete publicly archived city meeting recording. [Internet Archive recording](https://archive.org/details/cowftx-Special_City_Council_Meeting_December_23_2024) · [Official meeting agenda](https://www.wichitafallstx.gov/DocumentCenter/View/44340/CC-AGN-Pkt-2024-12-23-Special-Meeting#page=1)

Gemini output can vary between runs. For a predictable demonstration, keep a previously generated draft in the library and use the built-in transcript to show a fresh run.
