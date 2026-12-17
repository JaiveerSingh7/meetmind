"""Shareable minutes for the preview, clipboard, and downloads."""
from functools import cache
from html import escape
from io import BytesIO
import json
from pathlib import Path
import re
from typing import Callable, NamedTuple

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from fontTools.ttLib import TTFont
from fpdf import FPDF

from core.review import SECTIONS, markdown_minutes


# Bundled because a hosted copy may have no fonts. Covers Latin, Greek, and Cyrillic.
FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"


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


class MinutesPDF(FPDF):
    def footer(self):
        self.set_y(-14)
        self.set_font("NotoSans", size=8)
        self.set_text_color(110, 105, 130)
        self.cell(0, 8, f"Page {self.page_no()} of {{nb}}", align="C")


def pdf_text(text):
    return word_text(text).replace("\t", " ").replace("\r", "")


def minutes_pdf(report):
    pdf = MinutesPDF(format="A4")
    pdf.set_margins(20, 18)
    pdf.set_auto_page_break(True, margin=20)
    pdf.add_font("NotoSans", "", FONTS / "NotoSans-Regular.ttf")
    pdf.add_font("NotoSans", "B", FONTS / "NotoSans-Bold.ttf")
    pdf.set_title(pdf_text(report["title"]))
    pdf.set_subject(review_label(report))
    pdf.add_page()

    def write(text, size=10.5, *, bold=False, color=(36, 35, 63), indent=0, after=2):
        pdf.set_font("NotoSans", "B" if bold else "", size)
        pdf.set_text_color(*color)
        pdf.set_x(pdf.l_margin + indent)
        pdf.multi_cell(0, size * 0.52, pdf_text(text), align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(after)

    write(review_label(report), 9.5, color=(110, 105, 130))
    write(report["title"], 22, bold=True, color=(33, 24, 72), after=4)
    for heading, kind, items in minutes_content(report):
        pdf.ln(2)
        # Keep a heading with the first lines below it.
        if pdf.will_page_break(22):
            pdf.add_page()
        write(heading, 13.5, bold=True, color=(82, 65, 163))
        if kind == "table":
            # A table row cannot span pages, so a long task would fail there.
            for task, owner, deadline in items:
                write(f"• {task}", after=0.5)
                write(f"Owner: {owner}  ·  Due: {deadline}", 9.5, color=(110, 105, 130), indent=4)
            if not items:
                write("No action items recorded.")
        else:
            for item in items:
                write(f"• {item}" if kind == "list" else item)
    return bytes(pdf.output())


@cache
def pdf_characters():
    with TTFont(FONTS / "NotoSans-Regular.ttf") as font:
        return frozenset(font.getBestCmap())


def pdf_missing_characters(report):
    """Return the characters in the minutes that the PDF font cannot draw."""
    text = pdf_text(minutes_text(report))
    return sorted({char for char in text if char != "\n" and ord(char) not in pdf_characters()})


def minutes_json(report):
    return json.dumps(report, indent=2, ensure_ascii=False)


class ExportFormat(NamedTuple):
    name: str
    extension: str
    mime: str
    render: Callable
    description: str


EXPORT_FORMATS = {
    file_format.extension: file_format for file_format in (
        ExportFormat("Word", "docx",
                     "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                     minutes_docx, "Best for editing or adding your own template."),
        ExportFormat("PDF", "pdf", "application/pdf", minutes_pdf,
                     "Best for sending or printing a fixed copy."),
        ExportFormat("Plain text", "txt", "text/plain", minutes_text,
                     "Best for chat or a simple email."),
        ExportFormat("Markdown", "md", "text/markdown", markdown_minutes,
                     "Best for wikis and repositories. Includes the cited transcript lines."),
        ExportFormat("JSON", "json", "application/json", minutes_json,
                     "Best for other software. Includes evidence, AI verdicts, and edit markers."),
    )
}
