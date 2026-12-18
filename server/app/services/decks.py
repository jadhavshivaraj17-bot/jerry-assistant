"""Update last week's PowerPoint instead of rebuilding it.

Only the report number, data date, progress figures, tables, look-ahead, and
photo placeholders change. Every other slide stays as it was.
"""

from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path


def review_progress(previous: list[dict], current: list[dict], rules: list[str]) -> list[str]:
    """Apply pack corrections before a deck is saved."""

    text = " ".join(rules).lower()
    prior = {row["activity"]: row for row in previous}
    violations = []
    for row in current:
        before = prior.get(row["activity"])
        if before is None:
            continue
        if "progress never reduced" in text and float(row["actual"]) + 0.01 < float(before["actual"]):
            violations.append(f"{row['activity']} progress reduced from {before['actual']} to {row['actual']}")
        if "planned" in text and "unchanged" in text and abs(float(row["planned"]) - float(before["planned"])) > 0.01:
            violations.append(f"{row['activity']} planned percent changed from {before['planned']} to {row['planned']}")
    return violations


def update_deck(
    source: str | None,
    dest: Path,
    *,
    activities: list[dict],
    previous: list[dict],
    lookahead: str,
    rules: list[str],
    images: list[str] | None = None,
    data_date: str | datetime | None = None,
    logs: list[str] | None = None,
) -> dict:
    violations = review_progress(previous, activities, rules)
    if violations:
        return {"saved": False, "violations": violations, "path": None, "sent": False}
    try:
        from pptx import Presentation
        from pptx.util import Inches
    except Exception as exc:
        return {"saved": False, "violations": [f"python-pptx is not available ({exc.__class__.__name__})"], "path": None, "sent": False}
    dest.parent.mkdir(parents=True, exist_ok=True)
    if source and Path(source).is_file():
        shutil.copyfile(source, dest)
        deck = Presentation(str(dest))
    else:
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[5] if len(deck.slide_layouts) > 5 else deck.slide_layouts[0])
        slide.shapes.add_textbox(Inches(0.5), Inches(0.4), Inches(9), Inches(1.2)).text_frame.text = "Report No. 0\nData date: 01 Jan 2026"
        table_shape = slide.shapes.add_table(1, 3, Inches(0.5), Inches(1.8), Inches(8), Inches(1))
        headers = table_shape.table.rows[0].cells
        headers[0].text = "Activity"
        headers[1].text = "Planned"
        headers[2].text = "Actual"
        slide.shapes.add_textbox(Inches(0.5), Inches(4), Inches(9), Inches(1)).text_frame.text = "Look-ahead: none"
        slide.shapes.add_textbox(Inches(0.5), Inches(5), Inches(3), Inches(0.5)).text_frame.text = "[photo]"
    prior = {row["activity"]: row for row in previous}
    when = _as_date(data_date)
    image = next((path for path in images or [] if Path(path).is_file()), None)
    for slide in deck.slides:
        for shape in list(slide.shapes):
            _edit_shape(shape, activities, prior, lookahead, when, image, slide, logs or [])
            if getattr(shape, "has_chart", False):
                _edit_chart(shape.chart, activities)
    deck.save(str(dest))
    disagreed = _percentages_disagree(dest, activities, rules)
    if disagreed:
        dest.unlink(missing_ok=True)
        return {"saved": False, "violations": disagreed, "path": None, "sent": False}
    return {"saved": True, "violations": [], "path": str(dest), "sent": False}


def _edit_shape(shape, activities, prior, lookahead, when, image, slide, logs) -> None:
    if getattr(shape, "has_text_frame", False):
        original = shape.text_frame.text
        updated = _bump_text(original, activities, prior, lookahead, when, logs)
        if updated != original:
            _set_runs(shape.text_frame, updated)
        if image and re.search(r"\[photo\]|photo placeholder", original, re.I):
            _set_runs(shape.text_frame, "")
            slide.shapes.add_picture(image, shape.left, shape.top, shape.width, shape.height)
    if getattr(shape, "has_table", False):
        _edit_table(shape.table, activities, prior, when)


def _set_runs(frame, text: str) -> None:
    paragraphs = list(frame.paragraphs)
    if not paragraphs:
        return
    chunks = text.split("\n") if "\n" in text and len(paragraphs) > 1 else [text]
    for index, paragraph in enumerate(paragraphs):
        piece = chunks[index] if index < len(chunks) else ""
        if index == 0 and len(chunks) > len(paragraphs):
            piece = "\n".join(chunks[: len(chunks) - len(paragraphs) + 1])
        if paragraph.runs:
            paragraph.runs[0].text = piece
            for run in paragraph.runs[1:]:
                run.text = ""
        else:
            paragraph.text = piece


def _as_date(value) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%d %b %Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    match = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\s+(\d{4})", text, re.I)
    if not match:
        return None
    try:
        return datetime.strptime(f"{int(match.group(1))} {match.group(2)[:3]} {match.group(3)}", "%d %b %Y")
    except ValueError:
        return None


def _ordinal(day: int) -> str:
    if 10 <= day % 100 <= 20:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")


def _like(old: str, when: datetime) -> str:
    if re.search(r"\d(?:st|nd|rd|th)\b", old, re.I):
        return f"{when.day}{_ordinal(when.day)} {when.strftime('%b')} {when.year}"
    if re.search(r"\d-[A-Za-z]{3}-\d{4}", old):
        return f"{when.day}-{when.strftime('%b')}-{when.year}"
    return f"{when.day} {when.strftime('%b')} {when.year}"


def _monthly_report(text: str, start: int) -> bool:
    return bool(re.search(r"monthly\s+progress\s+$", text[max(0, start - 32) : start], re.I))


def _bump_report_text(text: str) -> str:
    def repl(match: re.Match) -> str:
        if _monthly_report(text, match.start()):
            return match.group(0)
        return f"{match.group(1)}{int(match.group(2)) + 1}"

    text = re.sub(r"(?i)(weekly\s+report\s*)(\d+)", repl, text)
    return re.sub(r"(?i)(report\s+(?:no\.?|number|#)\s*)(\d+)", repl, text)


def _replace_dates(text: str, when: datetime | None) -> str:
    if when is None:
        return text

    def ordinal(match: re.Match) -> str:
        if not re.search(r"data\s+date", text[max(0, match.start() - 24) : match.start()], re.I):
            return match.group(0)
        return _like(match.group(0), when)

    def dashed(match: re.Match) -> str:
        window = text[max(0, match.start() - 24) : match.start()]
        if text.strip() == match.group(0) or re.search(r"data\s+date", window, re.I):
            return _like(match.group(0), when)
        return match.group(0)

    def plain(match: re.Match) -> str:
        if not re.search(r"data\s+date", text[max(0, match.start() - 24) : match.start()], re.I):
            return match.group(0)
        return _like(match.group(0), when)

    text = re.sub(r"\b\d{1,2}(?:st|nd|rd|th)\s+[A-Za-z]{3,9}\s+\d{4}\b", ordinal, text, flags=re.I)
    text = re.sub(r"\b\d{1,2}-[A-Za-z]{3,9}-\d{4}\b", dashed, text)
    return re.sub(r"\b\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\b", plain, text)


def _replace_lookahead(text: str, lookahead: str) -> str:
    if re.search(r"(?i)\bcontents\b", text):
        return text
    if re.fullmatch(r"(?i)\s*look[- ]?ahead\s*:?\s*", text):
        return text
    match = re.search(r"(?i)(look[- ]?ahead\s*[:\-]\s+)(\S.*)$", text.strip())
    if not match:
        return text
    body_at = text.lower().rfind(match.group(2).lower())
    if body_at < 0:
        return text
    return text[:body_at] + lookahead


def _replace_logs(text: str, logs: list[str]) -> str:
    if not logs or re.fullmatch(r"(?i)\s*(ncr|sor|submittals?)(\s+log)?\s*:?\s*", text):
        return text
    match = re.search(r"(?i)((?:ncr|sor|submittals?)(?:\s+log)?\s*[:\-]\s+)(\S.*)$", text.strip())
    if not match:
        return text
    body_at = text.lower().rfind(match.group(2).lower())
    if body_at < 0:
        return text
    return text[:body_at] + "; ".join(logs)


def _bump_text(text: str, activities, prior, lookahead: str, when: datetime | None, logs: list[str]) -> str:
    updated = _replace_dates(_bump_report_text(text), when)
    updated = _replace_lookahead(updated, lookahead)
    updated = _replace_logs(updated, logs)
    for row in activities:
        before = prior.get(row["activity"])
        if before is None or row["activity"].lower() not in updated.lower():
            continue
        if re.search(r"planned|target|s-curve", updated, re.I):
            continue
        old = _pct(before["actual"])
        new = _pct(row["actual"])
        if old and old in updated and float(row["actual"]) + 0.01 >= float(before["actual"]):
            updated = updated.replace(old, new, 1)
    return updated


def _edit_table(table, activities, prior, when: datetime | None) -> None:
    rows = list(table.rows)
    for row_index, row in enumerate(rows):
        cells = list(row.cells)
        for index, cell in enumerate(cells):
            updated = _replace_dates(_bump_report_text(cell.text), when)
            if updated != cell.text:
                cell.text = updated
            label = cell.text.strip()
            if re.search(r"(?i)monthly\s+progress\s+report", label):
                continue
            if re.fullmatch(r"(?i)(?:weekly\s+)?report\s+no\.?", label):
                target = cells[index + 1] if index + 1 < len(cells) else None
                if target is not None and re.fullmatch(r"\d+", target.text.strip()):
                    target.text = str(int(target.text.strip()) + 1)
            if when is not None and re.search(r"(?i)data\s+date", label):
                target = cells[index + 1] if index + 1 < len(cells) else None
                if target is not None and target.text.strip():
                    target.text = _like(target.text, when)
                elif cell.text.strip():
                    cell.text = _replace_dates(cell.text, when)
    headers = [cell.text.strip().lower() for cell in rows[0].cells]
    actual_at = next((index for index, header in enumerate(headers) if any(word in header for word in ("actual", "progress", "complete"))), None)
    name_at = next((index for index, header in enumerate(headers) if any(word in header for word in ("activity", "description", "task"))), 0)
    if actual_at is None:
        return
    by_name = {row["activity"].lower(): row for row in activities}
    for row in rows[1:]:
        cells = list(row.cells)
        if name_at >= len(cells) or actual_at >= len(cells):
            continue
        activity = by_name.get(cells[name_at].text.strip().lower())
        if activity is None:
            continue
        current = _percent_value(cells[actual_at].text)
        proposed = float(activity["actual"])
        if current is not None and proposed + 0.01 < current:
            continue
        cells[actual_at].text = _pct(proposed).rstrip("%")


def _edit_chart(chart, activities) -> None:
    try:
        from pptx.chart.data import CategoryChartData

        plot = chart.plots[0]
        categories = [str(cat) for cat in plot.categories]
        series_list = list(chart.series)
    except Exception:
        return
    if not categories or not series_list:
        return
    by_name = {row["activity"].lower(): row for row in activities}
    data = CategoryChartData()
    data.categories = categories
    for series in series_list:
        name = str(getattr(series, "name", "") or "")
        values = []
        points = list(series.values)
        for index, category in enumerate(categories):
            current = float(points[index])
            activity = by_name.get(category.strip().lower())
            updated = current
            if activity is not None and not re.search(r"planned|target|s-curve", name, re.I):
                proposed = float(activity["actual"])
                if proposed + 0.01 >= current:
                    updated = proposed
            values.append(updated)
        data.add_series(name, tuple(values))
    chart.replace_data(data)


def _percent_value(text: str) -> float | None:
    match = re.search(r"\d+(?:\.\d+)?", text or "")
    if not match:
        return None
    return float(match.group(0))


def _percentages_disagree(path: Path, activities: list[dict], rules: list[str]) -> list[str]:
    if not any("agree" in rule.lower() for rule in rules):
        return []
    from pptx import Presentation

    deck = Presentation(str(path))
    blob = []
    for slide in deck.slides:
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                blob.append(shape.text_frame.text)
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    blob.append(" ".join(cell.text for cell in row.cells))
    text = "\n".join(blob)
    violations = []
    for row in activities:
        window = []
        for line in text.splitlines():
            if row["activity"].lower() in line.lower() and not re.search(r"planned|target|s-curve", line, re.I):
                window.extend(re.findall(r"\d+(?:\.\d+)?\s*%", line))
        expected = _pct(row["actual"])
        extras = {item.replace(" ", "") for item in window if item.replace(" ", "") != expected}
        if extras:
            violations.append(f"{row['activity']} percentages disagree across slides: {', '.join(sorted(extras))} and {expected}")
    return violations


def _pct(value) -> str:
    number = float(value)
    if number.is_integer():
        return f"{int(number)}%"
    return f"{number}%"
