"""Live browser acceptance for a running MeetMind with an isolated database."""
import argparse
import json
import re

from docx import Document
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def intake_smoke(browser, url):
    for width, height in [(1440, 1000), (390, 844)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(url)
        expect(page.get_by_role("heading", name="Add a meeting")).to_be_visible(timeout=30_000)
        assert page.locator(".meeting-hero").evaluate(
            "(element) => getComputedStyle(element, '::before').backgroundImage.startsWith('radial-gradient')"
        )
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        title = page.get_by_role("textbox", name="Meeting title")
        title.fill("Temporary input")
        title.press("Tab")
        if width < 600:
            page.get_by_role("button", name="Expand sidebar").click()
        page.get_by_role("button", name="New meeting").click()
        if width < 600:
            collapse = page.get_by_role("button", name="Collapse sidebar")
            if collapse.is_visible():
                collapse.click()
        expect(page.get_by_role("heading", name="New meeting", exact=True)).to_be_in_viewport()
        expect(title).to_have_value("")
        page.close()


def live_workflow(browser, url, recording):
    page = browser.new_page(accept_downloads=True, permissions=["clipboard-read", "clipboard-write"])
    page.goto(url)
    title = "Acceptance recording" if recording else "Project planning sample"
    if recording:
        page.get_by_role("textbox", name="Meeting title").fill(title)
        page.locator('input[type="file"]').set_input_files(recording)
        page.get_by_role("button", name="Transcribe recording").click()
        transcript = page.get_by_role("textbox", name="Check the generated transcript")
        expect(transcript).to_be_visible(timeout=200_000)
        assert len(transcript.input_value()) > 30
    else:
        page.get_by_text("Transcript", exact=True).click()
        page.get_by_role("button", name="Load sample transcript").click()
        expect(page.get_by_role("textbox", name="Meeting transcript")).to_have_value(re.compile("PostgreSQL"))

    page.get_by_role("button", name="Generate draft").click()
    expect(page.get_by_role("heading", name=title)).to_be_visible(timeout=220_000)
    expect(page.get_by_text("Pending review", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="TL;DR", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Detailed summary", exact=True)).to_be_visible()
    expect(page.locator(".minutes-section").nth(1).locator("p").nth(1)).to_be_visible()
    page.get_by_role("button", name="Copy formatted minutes").click()
    expect(page.get_by_role("status").get_by_text("Copied", exact=True)).to_be_visible()
    clipboard = page.evaluate("""async () => {
        const [item] = await navigator.clipboard.read();
        return await (await item.getType("text/html")).text();
    }""")
    assert "Detailed summary" in clipboard
    with page.expect_download() as result:
        page.get_by_role("button", name="Download Word").click()
    doc = Document(result.value.path())
    assert any("Draft minutes" in paragraph.text for paragraph in doc.paragraphs)
    assert any(paragraph.text == "Detailed summary" for paragraph in doc.paragraphs)
    page.get_by_role("tab", name="Transcript").click()
    with page.expect_download() as result:
        page.get_by_role("button", name="Download transcript (.txt)").click()
    transcript_text = result.value.path().read_text()
    assert transcript_text.strip()
    page.get_by_role("button", name="Copy transcript").click()
    expect(page.get_by_role("status").get_by_text("Copied", exact=True)).to_be_visible()
    assert page.evaluate("navigator.clipboard.readText()") == transcript_text
    if recording:
        video = page.locator("video")
        expect(video).to_be_visible()
        page.get_by_role("combobox", name="Jump to transcript evidence").click()
        cues = page.get_by_role("option")
        expect(cues.nth(2)).to_be_visible()
        cues.nth(2).click()
        page.wait_for_function(
            "() => document.querySelector('video')?.currentTime > 0", timeout=30_000
        )

    page.get_by_role("tab", name="Review", exact=True).click()
    page.get_by_role("textbox", name="Meeting summary").fill("Reviewed in the browser acceptance test.")
    approvers = page.get_by_text("Approve", exact=True)
    assert approvers.count() > 1
    for index in range(approvers.count() - 1):
        approvers.nth(index).click()
    page.get_by_text("Reject", exact=True).last.click()
    page.get_by_role("button", name="Save review").click()
    expect(page.get_by_text("Review saved.", exact=True)).to_be_visible(timeout=15_000)
    page.get_by_role("tab", name="Export").click()
    with page.expect_download() as result:
        page.get_by_role("button", name="Download JSON").click()
    export = json.loads(result.value.path().read_text())
    assert export["title"] == title
    assert export["summary"] == "Reviewed in the browser acceptance test."
    approved = [
        item for field in ("action_items", "decisions", "discussion_points", "unresolved_items")
        for item in export[field]
    ]
    assert len(approved) == approvers.count() - 1
    assert all(item["human_review"] == "approve" for item in approved)
    if not recording:
        assert len(export["decisions"]) == 1
        assert {item["owner"] for item in export["action_items"]} == {"Priya", "Rahul"}
    with page.expect_download() as result:
        page.get_by_role("button", name="Download Markdown").click()
    assert "Reviewed in the browser acceptance test." in result.value.path().read_text()
    page.close()

    reopened = browser.new_page()
    reopened.goto(url)
    reopened.get_by_role("button", name=title).first.click(timeout=25_000)
    reopened.get_by_role("tab", name="Review", exact=True).click()
    expect(reopened.get_by_role("textbox", name="Meeting summary")).to_have_value(
        "Reviewed in the browser acceptance test."
    )
    reopened.get_by_role("tab", name="Export").click()
    expect(reopened.get_by_role("button", name="Download JSON")).to_be_visible()
    reopened.close()
    print(f"Passed browser workflow and reopen: {title}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8502")
    parser.add_argument("--recording", type=Path)
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        intake_smoke(browser, args.url)
        live_workflow(browser, args.url, args.recording)
