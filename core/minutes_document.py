"""Shareable minutes for the preview, clipboard, and Word."""
from html import escape
from io import BytesIO
import re

from docx import Document
from docx.shared import Inches, Pt, RGBColor

from core.review import SECTIONS


# Word files are XML, which cannot store these. Pasted text can contain them.
CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def word_text(text):
    return CONTROL_CHARACTERS.sub("", text)


def summary_paragraphs(summary):
    return [text.strip() for text in re.split(r"\n\s*\n", summary) if text.strip()]


def brief(report):
    if report.get("tldr", "").strip():
        return report["tldr"].strip()
    if decision := next(iter(report["decisions"]), None):
        return decision["description"]
    return re.split(r"(?<=[.!?])\s+(?=[A-Z])", report["summary"].strip(), maxsplit=1)[0]


def action_rows(report):
    return [
        (item["task"], item.get("owner") or "Unassigned", item.get("deadline") or "Unspecified")
        for item in report["action_items"]
    ]


def item_text(item, section, field):
    if section == "discussion_points":
        return f"{item['topic']} — {item[field]}"
    return item[field]


def minutes_content(report):
    """Yield the sections in the order someone reading the minutes needs them."""
    yield "TL;DR", "paragraphs", [brief(report)]
    yield "Detailed summary", "paragraphs", summary_paragraphs(report["summary"])
    for section in ("decisions", "action_items", "discussion_points", "unresolved_items"):
        label, _, field = SECTIONS[section]
        if section == "action_items":
            yield label, "table", action_rows(report)
        elif report[section]:
            yield label, "list", [item_text(item, section, field) for item in report[section]]


def minutes_html(report, *, include_title=True):
    parts = []
    if include_title:
        parts.append(f"<h1>{escape(report['title'])}</h1>")
        parts.append(f"<p>{review_label(report)}</p>")
    for heading, kind, items in minutes_content(report):
        parts.append(f'<section class="minutes-section"><h2>{heading}</h2>')
        if kind == "paragraphs":
            parts.extend(f"<p>{escape(text)}</p>" for text in items)
        elif kind == "table" and items:
            parts.append('<div class="minutes-table"><table><thead><tr>'
                         '<th scope="col">Action</th><th scope="col">Owner</th>'
                         '<th scope="col">Due</th></tr></thead><tbody>')
            for row in items:
                parts.append("<tr>" + "".join(f"<td>{escape(value)}</td>" for value in row) + "</tr>")
            parts.append("</tbody></table></div>")
        elif kind == "table":
            parts.append("<p>No action items recorded.</p>")
        else:
            parts.append("<ul>" + "".join(f"<li>{escape(item)}</li>" for item in items) + "</ul>")
        parts.append("</section>")
    return "".join(parts)


def review_label(report):
    return ("Approved minutes" if report["review_status"] == "approved"
            else "Draft minutes · pending human review")


def minutes_text(report):
    lines = [report["title"], review_label(report)]
    for heading, kind, items in minutes_content(report):
        lines.extend(["", heading])
        if kind == "table":
            lines.extend(f"• {task}\n  Owner: {owner} · Due: {deadline}"
                         for task, owner, deadline in items)
            if not items:
                lines.append("No action items recorded.")
        elif kind == "list":
            lines.extend(f"• {item}" for item in items)
        else:
            lines.append("\n\n".join(items))
    return "\n".join(lines) + "\n"


def minutes_docx(report):
    document = Document()
    title = word_text(report["title"])
    document.core_properties.title = title
    document.core_properties.subject = review_label(report)
    section = document.sections[0]
    section.top_margin = section.bottom_margin = Inches(0.76)
    section.left_margin = section.right_margin = Inches(0.82)
    for name, font_size, color in [
        ("Normal", 11, "24233F"), ("Title", 30, "211848"), ("Heading 1", 15, "5241A3")
    ]:
        font = document.styles[name].font
        font.name = "Calibri"
        font.size = Pt(font_size)
        font.color.rgb = RGBColor.from_string(color)
    document.add_paragraph(review_label(report), style="Subtitle")
    document.add_heading(title, level=0)
    for heading, kind, items in minutes_content(report):
        document.add_heading(heading, level=1)
        if kind == "table" and items:
            table = document.add_table(rows=1, cols=3)
            table.style = "Light Shading Accent 1"
            table.autofit = False
            widths = (Inches(3.55), Inches(1.55), Inches(1.55))
            for column, width in zip(table.columns, widths):
                column.width = width
            for cell, text in zip(table.rows[0].cells, ("Action", "Owner", "Due")):
                cell.text = text
            for values in items:
                cells = table.add_row().cells
                for cell, value, width in zip(cells, values, widths):
                    cell.text = word_text(value)
                    cell.width = width
        elif kind == "table":
            document.add_paragraph("No action items recorded.")
        else:
            for item in items:
                document.add_paragraph(word_text(item), style="List Bullet" if kind == "list" else "Normal")
    output = BytesIO()
    document.save(output)
    return output.getvalue()
