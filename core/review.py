import re
from copy import deepcopy

from core.segmenter import segment_transcript


SECTIONS = {
    "decisions": ("Decisions", "D", "description"),
    "action_items": ("Action items", "A", "task"),
    "discussion_points": ("Discussion", "P", "summary"),
    "unresolved_items": ("Open questions", "U", "description"),
}

# Split after a sentence, but not after an initial or a title such as "Dr."
SENTENCE_END = re.compile(
    r"(?<=[.!?])(?<!\b[A-Z]\.)(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)(?<!\bSt\.)\s+|\n+"
)


def summary_statements(report):
    """Yield (ID, field, sentence) for the parts of the draft that cite no evidence."""
    for field, prefix in (("tldr", "T"), ("summary", "M")):
        sentences = filter(None, map(str.strip, SENTENCE_END.split(report.get(field, ""))))
        for number, sentence in enumerate(sentences, start=1):
            yield f"{prefix}{number}", field, sentence


def claims(report):
    for section, (_, prefix, field) in SECTIONS.items():
        for number, item in enumerate(report[section], start=1):
            yield f"{prefix}{number}", section, field, item


def apply_review(draft, summary, edits, *, tldr=None):
    report = deepcopy(draft)
    if not summary.strip():
        raise ValueError("Enter a meeting summary before saving.")

    report["summary"] = summary.strip()
    if tldr is not None:
        if not tldr.strip():
            raise ValueError("Enter a TL;DR before saving.")
        report["tldr"] = tldr.strip()
    for claim_id, section, field, item in claims(report):
        edit = edits[claim_id]
        status = edit["human_review"]
        content = edit[field].strip()
        if status not in {"pending", "approve", "reject"}:
            raise ValueError("Choose a valid review status.")
        if status == "approve" and not content:
            raise ValueError(f"Enter text for approved item {claim_id}.")
        item.update({field: content, "human_review": status})
        if section == "action_items":
            item.update(
                owner=edit["owner"].strip() or None,
                deadline=edit["deadline"].strip() or None,
            )

    report["review_status"] = (
        "pending" if any(item["human_review"] == "pending"
                         for _, _, _, item in claims(report))
        else "approved"
    )
    return report


def approved_export(title, transcript, draft, reviewed):
    if reviewed["review_status"] != "approved":
        raise ValueError("Finish reviewing every item before exporting.")

    return minutes_export(title, transcript, draft, reviewed)


def minutes_export(title, transcript, draft, reviewed):
    approved = reviewed["review_status"] == "approved"
    visible = [
        (claim_id, section, item)
        for claim_id, section, _, item in claims(reviewed)
        if item.get("human_review") != "reject"
        and (not approved or item.get("human_review") == "approve")
    ]
    original = {claim_id: item for claim_id, _, _, item in claims(draft)}
    verdicts = {v["claim_id"]: v for v in draft["verification"]}
    segments = {segment.id: segment for segment in segment_transcript(transcript)}
    export = {
        "title": title,
        "tldr": reviewed.get("tldr", ""),
        "summary": reviewed["summary"],
        "review_status": "approved" if approved else "draft",
        **{section: [] for section in SECTIONS},
    }
    export["summary_checks"] = [
        {"field": field, "statement": sentence, "status": verdicts[sid]["status"],
         "explanation": verdicts[sid]["explanation"]}
        for sid, field, sentence in summary_statements(draft)
        if sid in verdicts and verdicts[sid]["status"] != "supported" and sentence in export[field]
    ]
    used_ids = set()
    for claim_id, section, item in visible:
        edited = any(value != item.get(key) for key, value in original[claim_id].items())
        result = {"claim_id": claim_id, **item, "edited_by_reviewer": edited}
        if not edited and claim_id in verdicts:
            result["draft_verification"] = verdicts[claim_id]
        export[section].append(result)
        used_ids.update(item["evidence_segment_ids"])

    export["evidence"] = [
        segment.model_dump() for sid, segment in segments.items() if sid in used_ids
    ]
    return export


def markdown_minutes(export):
    lines = [f"# {export['title']}", ""]
    if export["review_status"] != "approved":
        lines.extend(["Draft minutes · pending human review", ""])
    if export.get("tldr"):
        lines.extend(["## TL;DR", "", export["tldr"], ""])
    lines.extend(["## Detailed summary", "", export["summary"]])
    for section, (label, _, field) in SECTIONS.items():
        lines.extend(["", f"## {label}", ""])
        for item in export[section]:
            text = item[field]
            if section == "discussion_points":
                text = f"**{item['topic']}** — {text}"
            if section == "action_items":
                text += f" — Owner: {item['owner'] or 'Unassigned'} · Due: {item['deadline'] or 'Unspecified'}"
            citations = ", ".join(item["evidence_segment_ids"])
            lines.append(f"- {text} ({citations})" if citations else f"- {text}")
        if not export[section]:
            lines.append("No approved items.")

    if export["evidence"]:
        lines.extend(["", "## Transcript evidence", ""])
        for segment in export["evidence"]:
            speaker = f"{segment['speaker']}: " if segment["speaker"] else ""
            lines.append(f"- **{segment['id']}** {speaker}{segment['text']}")
    return "\n".join(lines) + "\n"
