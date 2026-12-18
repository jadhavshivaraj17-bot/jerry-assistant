"""Update last week's PowerPoint instead of rebuilding it.

Only the report number, data date, progress figures, tables, look-ahead, and
photo placeholders change. Every other slide stays as it was.
"""

from __future__ import annotations

import re
import shutil
from datetime import datetime, timedelta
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
    confirmed: bool = False,
    preview: bool = False,
    programme: bool = False,
    max_unexpected: int = 3,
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
    before = _snapshot(deck)
    warnings: list[str] = []
    for slide_index, slide in enumerate(deck.slides):
        for shape in list(slide.shapes):
            try:
                _edit_shape(
                    shape,
                    activities,
                    prior,
                    lookahead,
                    when,
                    image,
                    slide,
                    logs or [],
                    on_cover=slide_index == 0,
                    programme=programme,
                )
            except Exception as exc:
                warnings.append(f"slide {slide_index + 1}: {exc.__class__.__name__}")
            if getattr(shape, "has_chart", False):
                warnings.extend(_edit_chart(shape.chart, activities, slide_index + 1))
        _bump_nearby_numbers(slide)
    after = _snapshot(deck)
    diff = _diff(before, after, activities)
    unexpected = [item for item in diff if not item["expected"] or item.get("from_tracker") is False]
    if preview or (len(unexpected) > max_unexpected and not confirmed):
        dest.unlink(missing_ok=True)
        preview = "; ".join(f"slide {item['slide']}: {item['old']} -> {item['new']}" for item in unexpected[:8])
        return {
            "saved": False,
            "needs_confirmation": True,
            "violations": [],
            "warnings": warnings,
            "diff": diff,
            "path": None,
            "speech": f"I will not save yet. {len(unexpected)} edits are outside the label rules. {preview}",
            "sent": False,
        }
    deck.save(str(dest))
    disagreed = _percentages_disagree(dest, activities, rules)
    if disagreed:
        dest.unlink(missing_ok=True)
        return {"saved": False, "violations": disagreed, "warnings": warnings, "diff": diff, "path": None, "sent": False}
    return {"saved": True, "violations": [], "warnings": warnings, "diff": diff, "path": str(dest), "sent": False}


def _edit_shape(shape, activities, prior, lookahead, when, image, slide, logs, *, on_cover: bool, programme: bool = False) -> None:
    if getattr(shape, "has_text_frame", False):
        _edit_frame(shape.text_frame, activities, prior, lookahead, when, logs, on_cover=on_cover, programme=programme)
        if image and re.search(r"\[photo\]|photo placeholder", shape.text_frame.text, re.I):
            _set_runs(shape.text_frame, "")
            slide.shapes.add_picture(image, shape.left, shape.top, shape.width, shape.height)
    if getattr(shape, "has_table", False):
        _edit_table(shape.table, activities, prior, when, on_cover=on_cover, programme=programme)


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


def _letter_spaced(text: str) -> bool:
    tokens = re.findall(r"\w", text)
    singles = re.findall(r"(?:^|\s)(\w)(?=\s|$)", text)
    return len(singles) >= 4 and len(singles) >= len(tokens) - 2


def _bump_report_text(text: str) -> str:
    """Bump a report number in the same text. A number followed by % is not a report number."""

    if re.search(r"(?i)last\s+week\s+report\s+\d+\s*%|(?:^|\s)report\s+\d+\s*%", text or ""):
        return text
    compact = re.sub(r"(?<=\w)\s+(?=\w)", "", text) if _letter_spaced(text) else text
    match = re.search(r"(?i)(weekly\s+report\s*|report\s*(?:no\.?|number|#|-)?\s*|week\s+no\.?\s*)(\d+)", compact)
    if not match or _monthly_report(compact, match.start()):
        return text
    if match.end() < len(compact) and compact[match.end() : match.end() + 1] == "%":
        return text
    number = str(int(match.group(2)) + 1)
    if _letter_spaced(text):
        return re.sub(r"\d(?:\s+\d)+", " ".join(number), text, count=1)
    found = re.search(r"(?i)((?:weekly\s+report|report|week\s+no\.?)\s*(?:no\.?|number|#|-)?\s*)(\d+)", text)
    if not found or (found.end() < len(text) and text[found.end() : found.end() + 1] == "%"):
        return text
    return text[: found.start(2)] + number + text[found.end(2) :]


_REPORT_LABEL = re.compile(r"(?i)^\s*(?:weekly\s+report\s+no\.?|week\s+no\.?|report\s*(?:no\.?|-)?)\s*$")


def _number_token(text: str) -> tuple[int, bool] | None:
    raw = (text or "").strip()
    if not raw or "%" in raw:
        return None
    if re.fullmatch(r"\d(?:\s+\d)+", raw):
        return int(re.sub(r"\s+", "", raw)), True
    if re.fullmatch(r"\d+", raw):
        return int(raw), False
    return None


def _write_number(value: int, spaced: bool) -> str:
    text = str(value)
    return " ".join(text) if spaced else text


def _set_shape_text(shape, new: str) -> None:
    frame = shape.text_frame
    paragraph = frame.paragraphs[0]
    runs = list(paragraph.runs)
    if runs:
        runs[0].text = new
        for run in runs[1:]:
            run.text = ""
    else:
        paragraph.text = new


def _bump_nearby_numbers(slide) -> None:
    """The number often sits in the next box to the right or just below the label."""

    shapes = [shape for shape in slide.shapes if getattr(shape, "has_text_frame", False)]
    limit = 914400
    for label in shapes:
        text = label.text_frame.text.strip()
        if not _REPORT_LABEL.match(text) or re.search(r"(?i)monthly\s+progress|last\s+week", text):
            continue
        best = None
        best_distance = None
        label_right = label.left + label.width
        label_bottom = label.top + label.height
        for other in shapes:
            if other is label or _number_token(other.text_frame.text) is None:
                continue
            to_the_right = other.left >= label_right - 80000 and abs(other.top - label.top) <= limit
            below = other.top >= label_bottom - 80000 and abs(other.left - label.left) <= limit
            if not to_the_right and not below:
                continue
            distance = abs(other.left - label_right) + abs(other.top - label.top)
            if best is None or distance < best_distance:
                best = other
                best_distance = distance
        if best is None or best_distance > limit * 2:
            continue
        value, spaced = _number_token(best.text_frame.text)
        _set_shape_text(best, _write_number(value + 1, spaced))


_DATE_LABEL = re.compile(r"(?i)(?:data\s+date|cut-?off\s+date|reporting\s+period|week\s+ending)\s*[:\-]?\s*$")


def _label_before(text: str, start: int, *, programme: bool = False) -> bool:
    window = text[max(0, start - 48) : start]
    if re.search(r"(?i)program(?:me)?\s+data\s+date\s*[:\-]?\s*$", window) and not programme:
        return False
    return bool(_DATE_LABEL.search(window))


def _replace_dates(text: str, when: datetime | None, *, on_cover: bool = False, programme: bool = False) -> str:
    if when is None:
        return text

    def dated(match: re.Match) -> str:
        if not _label_before(text, match.start(), programme=programme):
            return match.group(0)
        return _like(match.group(0), when)

    def ranged(match: re.Match) -> str:
        if not (on_cover or _label_before(text, match.start(), programme=programme)):
            return match.group(0)
        return _week_range(when)

    text = re.sub(
        r"(?i)\b\d{1,2}(?:st|nd|rd|th)\s+to\s+\d{1,2}(?:st|nd|rd|th)\s+[A-Za-z]+\s+\d{4}\b",
        ranged,
        text,
    )
    text = re.sub(r"\b\d{1,2}(?:st|nd|rd|th)\s+[A-Za-z]{3,9}\s+\d{4}\b", dated, text, flags=re.I)
    text = re.sub(r"\b\d{1,2}-[A-Za-z]{3,9}-\d{4}\b", dated, text)
    return re.sub(r"\b\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\b", dated, text)


def _week_range(when: datetime) -> str:
    start = when - timedelta(days=6)
    if start.month == when.month and start.year == when.year:
        return f"{start.day}{_ordinal(start.day)} to {when.day}{_ordinal(when.day)} {when.strftime('%B')} {when.year}"
    return (
        f"{start.day}{_ordinal(start.day)} {start.strftime('%B')} to "
        f"{when.day}{_ordinal(when.day)} {when.strftime('%B')} {when.year}"
    )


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


def _edit_frame(frame, activities, prior, lookahead, when, logs, *, on_cover: bool, programme: bool = False) -> None:
    for paragraph in list(frame.paragraphs):
        runs = list(paragraph.runs)
        original = "".join(run.text for run in runs) if runs else paragraph.text
        updated = _bump_text(original, activities, prior, lookahead, when, logs, on_cover=on_cover, programme=programme)
        if updated == original:
            continue
        if runs:
            runs[0].text = updated
            for run in runs[1:]:
                run.text = ""
        else:
            paragraph.text = updated


def _bump_text(text: str, activities, prior, lookahead: str, when: datetime | None, logs: list[str], *, on_cover: bool = False, programme: bool = False) -> str:
    updated = _replace_dates(_bump_report_text(text), when, on_cover=on_cover, programme=programme)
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


def _edit_table(table, activities, prior, when: datetime | None, *, on_cover: bool = False, programme: bool = False) -> None:
    rows = list(table.rows)
    for row_index, row in enumerate(rows):
        cells = list(row.cells)
        for index, cell in enumerate(cells):
            updated = _replace_dates(_bump_report_text(cell.text), when, on_cover=on_cover, programme=programme)
            if updated != cell.text:
                cell.text = updated
            label = cell.text.strip()
            if re.search(r"(?i)monthly\s+progress\s+report", label):
                continue
            if _REPORT_LABEL.match(label) and not re.search(r"(?i)monthly\s+progress|last\s+week", label):
                target = cells[index + 1] if index + 1 < len(cells) else None
                token = _number_token(target.text) if target is not None else None
                if token is not None:
                    value, spaced = token
                    target.text = _write_number(value + 1, spaced)
            if when is not None and _DATE_LABEL.search(label):
                target = cells[index + 1] if index + 1 < len(cells) else None
                if target is not None and target.text.strip():
                    target.text = _like(target.text, when)
                elif cell.text.strip():
                    cell.text = _replace_dates(cell.text, when, programme=programme)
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


def _edit_chart(chart, activities, slide_number: int) -> list[str]:
    warnings: list[str] = []
    try:
        from pptx.chart.data import CategoryChartData

        plot = chart.plots[0]
        categories = ["" if cat is None else str(cat) for cat in plot.categories]
        series_list = list(chart.series)
        if not categories or not series_list:
            return warnings
        by_name = {row["activity"].lower(): row for row in activities}
        data = CategoryChartData()
        data.categories = categories
        for series in series_list:
            name = str(getattr(series, "name", "") or "")
            points = list(series.values)
            values = []
            for index, category in enumerate(categories):
                raw = points[index] if index < len(points) else None
                if raw is None:
                    values.append(None)
                    continue
                current = float(raw)
                activity = by_name.get(category.strip().lower())
                updated = current
                if activity is not None and not re.search(r"planned|target|s-curve", name, re.I):
                    proposed = float(activity["actual"])
                    if proposed + 0.01 >= current:
                        updated = proposed
                values.append(updated)
            data.add_series(name, tuple(None if value is None else value for value in values))
        chart.replace_data(data)
    except Exception as exc:
        warnings.append(f"slide {slide_number} chart: {exc.__class__.__name__}")
    return warnings


def _snapshot(deck) -> list[list[str]]:
    pages = []
    for slide in deck.slides:
        lines = []
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                lines.append(shape.text_frame.text)
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    lines.append(" | ".join(cell.text for cell in row.cells))
        pages.append(lines)
    return pages


def _tracker_numbers(activities) -> set[str]:
    numbers = set()
    for row in activities or []:
        number = float(row.get("actual") or 0)
        numbers.add(str(int(number)) if number.is_integer() else str(number))
    return numbers


def _from_tracker(old: str, new: str, activities) -> bool:
    percents = re.findall(r"(\d+(?:\.\d+)?)\s*%", f"{new}")
    if not percents:
        return True
    allowed = _tracker_numbers(activities)
    return all(item in allowed for item in percents)


def _expected_change(old: str, new: str) -> bool:
    blob = f"{old}\n{new}".lower()
    if re.search(r"report|week\s+no", blob):
        return True
    if re.search(r"data\s+date|cut-?off\s+date|reporting\s+period|week\s+ending", blob):
        return True
    if "look-ahead" in blob or "lookahead" in blob or "look ahead" in blob:
        return True
    if "%" in old or "%" in new:
        return True
    if re.search(r"ncr|sor|submittal|long-lead|long lead|photo", blob):
        return True
    return False


def _diff(before: list[list[str]], after: list[list[str]], activities=None) -> list[dict]:
    changes = []
    for index, (old_lines, new_lines) in enumerate(zip(before, after), start=1):
        width = max(len(old_lines), len(new_lines))
        for line in range(width):
            old = old_lines[line] if line < len(old_lines) else ""
            new = new_lines[line] if line < len(new_lines) else ""
            if old == new:
                continue
            from_tracker = _from_tracker(old, new, activities)
            changes.append(
                {
                    "slide": index,
                    "old": old,
                    "new": new,
                    "expected": _expected_change(old, new) and from_tracker,
                    "from_tracker": from_tracker,
                }
            )
    return changes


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
