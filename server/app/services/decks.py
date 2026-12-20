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
    status_date: str | datetime | None = None,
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
    status_when = _as_date(status_date)
    anchor = None
    for slide in deck.slides:
        if _programme_slide(slide) and not programme:
            continue
        found = _anchor_date(slide, programme=programme)
        if found is not None:
            anchor = found
            break
    delta_days = (when.date() - anchor.date()).days if when is not None and anchor is not None else 0
    image = next((path for path in images or [] if Path(path).is_file()), None)
    before = _snapshot(deck)
    warnings: list[str] = []
    level_flags: list[dict] = []
    for slide_index, slide in enumerate(deck.slides):
        for shape in list(slide.shapes):
            try:
                _edit_shape(
                    shape,
                    activities,
                    prior,
                    lookahead,
                    None if (_programme_slide(slide) and not programme) else when,
                    image,
                    slide,
                    logs or [],
                    on_cover=slide_index == 0,
                    programme=programme,
                    status_date=None if (_programme_slide(slide) and not programme) else status_when,
                    slide_number=slide_index + 1,
                    level_flags=level_flags,
                    freeze_dates=_programme_slide(slide) and not programme,
                    lookahead_slide=_lookahead_slide(slide),
                )
            except Exception as exc:
                warnings.append(f"slide {slide_index + 1}: {exc.__class__.__name__}")
            if getattr(shape, "has_chart", False) and not _lookahead_slide(slide):
                warnings.extend(_edit_chart(shape.chart, activities, slide_index + 1))
        programme_slide = _programme_slide(slide) and not programme
        _bump_nearby_numbers(slide)
        if not programme_slide:
            _update_nearby_dates(slide, when, programme=programme, status_date=status_when)
        if delta_days:
            _adjust_durations(slide, delta_days)
            _adjust_duration_charts(slide)
    after = _snapshot(deck)
    diff = _diff(before, after, activities)
    diff.extend(level_flags)
    unexpected = [item for item in diff if not item["expected"]]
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


def _slide_blob(slide) -> str:
    parts = []
    for shape in slide.shapes:
        if getattr(shape, "has_text_frame", False):
            parts.append(shape.text_frame.text)
        if getattr(shape, "has_table", False):
            for row in shape.table.rows:
                parts.append(" ".join(cell.text for cell in row.cells))
    return "\n".join(parts)


def _programme_slide(slide) -> bool:
    blob = _slide_blob(slide)
    if re.search(r"(?i)critical\s+path", blob):
        return True
    for line in blob.splitlines():
        if re.fullmatch(r"(?i)\s*program(?:me)?(?:\s+schedule)?\s*", line.strip()):
            return True
    return False


def _lookahead_slide(slide) -> bool:
    for shape in slide.shapes:
        if getattr(shape, "has_text_frame", False):
            head = shape.text_frame.text.strip().splitlines()[0] if shape.text_frame.text.strip() else ""
            if re.match(r"(?i)look[\s-]?ahead\b", head):
                return True
    return False


def _edit_shape(shape, activities, prior, lookahead, when, image, slide, logs, *, on_cover: bool, programme: bool = False, status_date=None, slide_number: int = 0, level_flags=None, freeze_dates: bool = False, lookahead_slide: bool = False) -> None:
    if getattr(shape, "has_text_frame", False):
        _edit_frame(shape.text_frame, activities, prior, lookahead, when, logs, on_cover=on_cover, programme=programme, status_date=status_date, freeze_dates=freeze_dates, lookahead_slide=lookahead_slide)
        if image and re.search(r"\[photo\]|photo placeholder", shape.text_frame.text, re.I):
            _set_runs(shape.text_frame, "")
            slide.shapes.add_picture(image, shape.left, shape.top, shape.width, shape.height)
    if getattr(shape, "has_table", False):
        _edit_table(shape.table, activities, prior, when, on_cover=on_cover, programme=programme, status_date=status_date, slide_number=slide_number, level_flags=level_flags, freeze_dates=freeze_dates, lookahead_slide=lookahead_slide)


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


_LONG_MONTH = re.compile(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\b")


def _like(old: str, when: datetime) -> str:
    """Keep the source style: a long month stays long, a short month stays short."""

    month = when.strftime("%B" if _LONG_MONTH.search(old or "") else "%b")
    if re.search(r"\d(?:st|nd|rd|th)\b", old, re.I):
        return f"{when.day}{_ordinal(when.day)} {month} {when.year}"
    if re.search(r"\d-[A-Za-z]{3,9}-\d{4}", old):
        return f"{when.day}-{month}-{when.year}"
    return f"{when.day} {month} {when.year}"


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


def _clean_label(text: str) -> str:
    cleaned = (text or "").replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    return re.sub(r"\s+", " ", cleaned).strip()


def _same_row(label, other) -> bool:
    """Side by side means the tops line up. A box on the next line is not the same row."""

    return abs(label.top - other.top) <= 320000


def _right_of(label, other, reach: int = 8 * 914400) -> bool:
    """Same row, to the right of the label, including a gap of several inches."""

    label_right = label.left + label.width
    if other.left < label_right - 120000:
        return False
    if other.left - label_right > reach:
        return False
    return _same_row(label, other)


def _nearest_right(label, shapes, predicate):
    best = None
    best_gap = None
    for other in shapes:
        if other is label or not predicate(other):
            continue
        if not _right_of(label, other):
            continue
        gap = other.left - (label.left + label.width)
        if best is None or gap < best_gap:
            best = other
            best_gap = gap
    return best


def _report_label_text(text: str) -> str:
    cleaned = _clean_label(text)
    if _letter_spaced(cleaned):
        cleaned = re.sub(r"\s+", "", cleaned)
    return cleaned


def _bump_nearby_numbers(slide) -> None:
    """The number often sits in its own box on the same row, to the right of the label."""

    shapes = [shape for shape in slide.shapes if getattr(shape, "has_text_frame", False)]
    limit = 914400
    for label in shapes:
        text = _report_label_text(label.text_frame.text)
        if not _REPORT_LABEL.match(text) or re.search(r"(?i)monthly\s+progress|last\s+week", text):
            continue
        best = _nearest_right(label, shapes, lambda other: _number_token(other.text_frame.text) is not None)
        if best is None:
            label_right = label.left + label.width
            label_bottom = label.top + label.height
            best_distance = None
            for other in shapes:
                if other is label or _number_token(other.text_frame.text) is None:
                    continue
                below = other.top >= label_bottom - 80000 and other.top - label_bottom <= limit * 1.5 and abs(other.left - label.left) <= limit
                if not below:
                    continue
                distance = abs(other.left - label_right) + abs(other.top - label.top)
                if best is None or distance < best_distance:
                    best = other
                    best_distance = distance
        if best is None:
            continue
        value, spaced = _number_token(best.text_frame.text)
        _set_shape_text(best, _write_number(value + 1, spaced))


_DATE_LABEL = re.compile(r"(?i)(?:data\s+date|cut-?off\s+date|reporting\s+period|week\s+ending)\s*[:\-]?\s*$")
_DATE_BOX_LABEL = re.compile(r"(?i)^\s*(?:data\s+date|cut-?off\s+date|reporting\s+period|week\s+ending)\s*[:\-]?\s*$")
_PROGRAMME_LABEL = re.compile(r"(?i)program(?:me)?\s+data\s+date")
_STATUS_CAPTION = re.compile(r"(?i)taken\s+as\s+the\s+status|status\s+at\s+the\s+data\s+date")
_ELAPSED_LABEL = re.compile(r"(?i)\belapsed\b.*\bduration\b|\b(?:time\s+)?elapsed(?:\s+duration)?\b")
_REMAINING_LABEL = re.compile(r"(?i)\bremaining\b.*\bduration\b|\b(?:time\s+)?remaining(?:\s+duration)?\b")


def _duration_kind(text: str) -> str:
    cleaned = _clean_label(text)
    if _ELAPSED_LABEL.search(cleaned) and "remaining" not in cleaned.lower():
        return "elapsed"
    if _REMAINING_LABEL.search(cleaned):
        return "remaining"
    return ""


def _date_box_label(text: str, *, programme: bool = False) -> bool:
    cleaned = _clean_label(text)
    if not cleaned or _STATUS_CAPTION.search(cleaned):
        return False
    if _PROGRAMME_LABEL.search(cleaned) and not programme:
        return False
    return bool(_DATE_BOX_LABEL.match(cleaned))


def _next_filled(cells, index):
    for cell in cells[index + 1 :]:
        if str(cell.text or "").strip():
            return cell
    return None


def _anchor_date(slide, *, programme: bool = False):
    shapes = [shape for shape in slide.shapes if getattr(shape, "has_text_frame", False)]
    for shape in shapes:
        text = shape.text_frame.text
        if _STATUS_CAPTION.search(text) or (_PROGRAMME_LABEL.search(text) and not programme):
            continue
        labeled = _DATE_LABEL.search(text) or _date_box_label(text, programme=programme) or re.search(r"(?i)week\s+ending|data\s+date|cut-?off\s+date|reporting\s+period", text)
        if labeled and not (_PROGRAMME_LABEL.search(text) and not programme):
            found = _as_date(text)
            if found is not None:
                return found
            other = _nearest_right(shape, shapes, lambda item: _as_date(item.text_frame.text) is not None)
            if other is not None:
                return _as_date(other.text_frame.text)
    for shape in slide.shapes:
        if not getattr(shape, "has_table", False):
            continue
        for row in shape.table.rows:
            cells = list(row.cells)
            for index, cell in enumerate(cells):
                if _STATUS_CAPTION.search(cell.text) or (_PROGRAMME_LABEL.search(cell.text) and not programme):
                    continue
                if not (_DATE_LABEL.search(cell.text) or _date_box_label(cell.text, programme=programme)):
                    continue
                found = _as_date(cell.text)
                if found is not None:
                    return found
                nxt = _next_filled(cells, index)
                if nxt is not None and _as_date(nxt.text) is not None:
                    return _as_date(nxt.text)
    return None


def _update_nearby_dates(slide, when, *, programme: bool = False, status_date=None) -> None:
    if when is None and status_date is None:
        return
    shapes = [shape for shape in slide.shapes if getattr(shape, "has_text_frame", False)]
    for label in shapes:
        text = label.text_frame.text
        if _STATUS_CAPTION.search(text):
            if status_date is None:
                continue
            _set_shape_text(label, _replace_dates(text, when, programme=programme, status_date=status_date))
            continue
        if when is None or not _date_box_label(text, programme=programme):
            continue
        other = _nearest_right(label, shapes, lambda item: _as_date(item.text_frame.text) is not None and not _STATUS_CAPTION.search(item.text_frame.text))
        if other is None:
            continue
        _set_shape_text(other, _like(other.text_frame.text, when))


def _shift_count(text: str, delta: int, kind: str) -> str:
    match = re.search(r"\d+", text or "")
    if not match:
        return text
    value = int(match.group(0))
    value = max(0, value + delta) if kind == "elapsed" else max(0, value - delta)
    return text[: match.start()] + str(value) + text[match.end() :]


def _adjust_duration_text(text: str, delta: int) -> str:
    def repl(match: re.Match) -> str:
        kind = "elapsed" if "elapsed" in match.group(1).lower() else "remaining"
        number = match.group(2)
        shifted = _shift_count(number, delta, kind)
        return match.group(0).replace(number, shifted, 1)

    return re.sub(r"(?i)\b(elapsed|remaining)(?:\s+\w+){0,3}\s*[:\-]?\s*(\d+)", repl, text or "")


def _adjust_durations(slide, delta: int) -> None:
    shapes = [shape for shape in slide.shapes if getattr(shape, "has_text_frame", False)]
    for shape in shapes:
        updated = _adjust_duration_text(shape.text_frame.text, delta)
        if updated != shape.text_frame.text:
            _set_shape_text(shape, updated)
    for label in shapes:
        kind = _duration_kind(label.text_frame.text)
        if not kind:
            continue
        other = _nearest_right(label, shapes, lambda item: re.search(r"\d", item.text_frame.text or "") and _as_date(item.text_frame.text) is None)
        if other is None:
            continue
        _set_shape_text(other, _shift_count(other.text_frame.text, delta, kind))
    for shape in slide.shapes:
        if not getattr(shape, "has_table", False):
            continue
        for row in shape.table.rows:
            cells = list(row.cells)
            for index, cell in enumerate(cells):
                updated = _adjust_duration_text(cell.text, delta)
                if updated != cell.text:
                    cell.text = updated
                kind = _duration_kind(cell.text)
                if not kind:
                    continue
                for nxt in cells[index + 1 :]:
                    if not str(nxt.text or "").strip() or _as_date(nxt.text) is not None:
                        continue
                    if "%" in nxt.text:
                        continue
                    if re.search(r"\d", nxt.text):
                        nxt.text = _shift_count(nxt.text, delta, kind)
                        break
    _refresh_duration_percents(slide)


def _duration_days(slide) -> dict[str, int]:
    found: dict[str, int] = {}
    for shape in slide.shapes:
        if getattr(shape, "has_table", False):
            for row in shape.table.rows:
                cells = list(row.cells)
                for index, cell in enumerate(cells):
                    kind = _duration_kind(cell.text)
                    if not kind:
                        continue
                    for nxt in cells[index + 1 :]:
                        if "%" in (nxt.text or "") or not re.search(r"\d", nxt.text or ""):
                            continue
                        match = re.search(r"\d+", nxt.text)
                        if match:
                            found[kind] = int(match.group(0))
                            break
        elif getattr(shape, "has_text_frame", False):
            kind = _duration_kind(shape.text_frame.text)
            if kind and kind not in found:
                match = re.search(r"\d+", shape.text_frame.text or "")
                if match and "%" not in shape.text_frame.text:
                    found[kind] = int(match.group(0))
    return found


def _percent_text(days: int, total: int, old: str) -> str:
    value = round(days / total * 100, 2)
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    if "." not in (old or "") and value == int(value):
        text = str(int(value))
    return f"{text}%"


def _refresh_duration_percents(slide) -> None:
    days = _duration_days(slide)
    if "elapsed" not in days or "remaining" not in days:
        return
    total = days["elapsed"] + days["remaining"]
    if total <= 0:
        return
    for shape in slide.shapes:
        if not getattr(shape, "has_table", False):
            continue
        for row in shape.table.rows:
            cells = list(row.cells)
            for index, cell in enumerate(cells):
                kind = _duration_kind(cell.text)
                if not kind or kind not in days:
                    continue
                for nxt in cells[index + 1 :]:
                    if "%" in (nxt.text or ""):
                        nxt.text = _percent_text(days[kind], total, nxt.text)
                        break


def _adjust_duration_charts(slide) -> None:
    days = _duration_days(slide)
    if "elapsed" not in days or "remaining" not in days:
        return
    total = days["elapsed"] + days["remaining"]
    if total <= 0:
        return
    for shape in slide.shapes:
        if not getattr(shape, "has_chart", False):
            continue
        chart = shape.chart
        try:
            from pptx.chart.data import CategoryChartData

            plot = chart.plots[0]
            categories = ["" if cat is None else str(cat) for cat in plot.categories]
            if not any(_duration_kind(cat) for cat in categories):
                continue
            data = CategoryChartData()
            data.categories = categories
            for series in chart.series:
                points = list(series.values)
                values = []
                for index, category in enumerate(categories):
                    raw = points[index] if index < len(points) else None
                    kind = _duration_kind(category)
                    if raw is None or not kind:
                        values.append(None if raw is None else float(raw))
                        continue
                    current = float(raw)
                    if current <= 100:
                        values.append(round(days[kind] / total * 100, 2))
                    else:
                        values.append(float(days[kind]))
                data.add_series(str(getattr(series, "name", "") or "Duration"), tuple(values))
            chart.replace_data(data)
        except Exception:
            continue


def _label_before(text: str, start: int, *, programme: bool = False) -> bool:
    window = text[max(0, start - 64) : start]
    if _STATUS_CAPTION.search(window) or _STATUS_CAPTION.search(text[max(0, start - 80) : start + 12]):
        return False
    if re.search(r"(?i)program(?:me)?\s+data\s+date\s*[:\-]?\s*$", window) and not programme:
        return False
    return bool(_DATE_LABEL.search(window))


def _replace_dates(text: str, when: datetime | None, *, on_cover: bool = False, programme: bool = False, status_date=None) -> str:
    if _STATUS_CAPTION.search(text or ""):
        if status_date is None:
            return text
        when = status_date
    elif when is None:
        return text

    def dated(match: re.Match) -> str:
        if _STATUS_CAPTION.search(text or ""):
            return _like(match.group(0), when)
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


def _loose_name(name: str) -> str:
    words = []
    for word in re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).split():
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        words.append(word)
    return " ".join(words)


def _names_match(cell: str, activity: str) -> bool:
    left = _loose_name(cell)
    right = _loose_name(activity)
    return bool(left and right and (left == right or right in left))


def _prior_row(prior: dict, activity: str):
    if activity in prior:
        return prior[activity]
    for name, row in prior.items():
        if _names_match(name, activity) or _names_match(activity, name):
            return row
    return None


def _edit_frame(frame, activities, prior, lookahead, when, logs, *, on_cover: bool, programme: bool = False, status_date=None, freeze_dates: bool = False, lookahead_slide: bool = False) -> None:
    for paragraph in list(frame.paragraphs):
        runs = list(paragraph.runs)
        original = "".join(run.text for run in runs) if runs else paragraph.text
        updated = _bump_text(original, activities, prior, lookahead, when, logs, on_cover=on_cover, programme=programme, status_date=status_date, lookahead_slide=lookahead_slide)
        if updated == original:
            continue
        if runs:
            runs[0].text = updated
            for run in runs[1:]:
                run.text = ""
        else:
            paragraph.text = updated


def _bump_text(text: str, activities, prior, lookahead: str, when: datetime | None, logs: list[str], *, on_cover: bool = False, programme: bool = False, status_date=None, lookahead_slide: bool = False) -> str:
    updated = _replace_dates(_bump_report_text(text), when, on_cover=on_cover, programme=programme, status_date=status_date)
    updated = _replace_lookahead(updated, lookahead)
    updated = _replace_logs(updated, logs)
    if lookahead_slide:
        return updated
    for row in activities:
        if not _names_match(updated, row["activity"]):
            continue
        if re.search(r"planned|target|s-curve", updated, re.I):
            continue
        new = _pct(row["actual"])
        before = _prior_row(prior, row["activity"])
        if before is not None:
            old = _pct(before["actual"])
            if old and old in updated and float(row["actual"]) + 0.01 >= float(before["actual"]):
                updated = updated.replace(old, new, 1)
        elif re.search(r"\d+(?:\.\d+)?\s*%", updated):
            current = _percent_value(updated)
            if current is None or float(row["actual"]) + 0.01 >= current:
                updated = re.sub(r"\d+(?:\.\d+)?(?=\s*%)", new.rstrip("%"), updated, count=1)
    return updated


def _is_level_status(text: str) -> bool:
    blob = text or ""
    return bool(re.search(r"(?i)(?:\blevel\s*-?\d+|\bL\d+\b|\b\d+(?:st|nd|rd|th)\b)", blob))


def _update_level_cell(text: str, levels: list[dict]) -> str | None:
    if not levels:
        return None
    updated = text
    changed = False
    for entry in levels:
        level = int(entry["level"])
        percent = float(entry["percent"])
        patterns = [
            rf"(?i)((?:level\s+|L){level}\b(?:\s*[-:]\s*|\s+))(\d+(?:\.\d+)?)(\s*%)",
            rf"(?i)(\b{level}(?:st|nd|rd|th)\s+)(\d+(?:\.\d+)?)(\s*%)",
        ]
        for pattern in patterns:
            match = re.search(pattern, updated)
            if not match:
                continue
            current = float(match.group(2))
            if percent + 0.01 < current:
                continue
            shown = str(int(percent)) if percent == int(percent) else str(percent)
            updated = updated[: match.start(2)] + shown + updated[match.end(2) :]
            changed = True
            break
    return updated if changed else None


def _edit_table(table, activities, prior, when: datetime | None, *, on_cover: bool = False, programme: bool = False, status_date=None, slide_number: int = 0, level_flags=None, freeze_dates: bool = False, lookahead_slide: bool = False) -> None:
    rows = list(table.rows)
    for row_index, row in enumerate(rows):
        cells = list(row.cells)
        for index, cell in enumerate(cells):
            updated = _replace_dates(_bump_report_text(cell.text), when, on_cover=on_cover, programme=programme, status_date=status_date)
            if updated != cell.text:
                cell.text = updated
            label = _report_label_text(cell.text)
            if re.search(r"(?i)monthly\s+progress\s+report", label):
                continue
            if _REPORT_LABEL.match(label) and not re.search(r"(?i)monthly\s+progress|last\s+week", label):
                target = _next_filled(cells, index)
                token = _number_token(target.text) if target is not None else None
                if token is not None:
                    value, spaced = token
                    target.text = _write_number(value + 1, spaced)
            if when is not None and (_DATE_LABEL.search(label) or _date_box_label(label, programme=programme)) and not _STATUS_CAPTION.search(label):
                target = _next_filled(cells, index)
                if target is not None and _as_date(target.text) is not None:
                    target.text = _like(target.text, when)
                elif cell.text.strip():
                    cell.text = _replace_dates(cell.text, when, programme=programme, status_date=status_date)
    headers = [cell.text.strip().lower() for cell in rows[0].cells]
    actual_at = next(
        (
            index
            for index, header in enumerate(headers)
            if "target" not in header and "planned" not in header and any(word in header for word in ("status", "actual", "progress", "complete"))
        ),
        None,
    )
    name_at = next((index for index, header in enumerate(headers) if any(word in header for word in ("activity", "description", "task"))), 0)
    if actual_at is None:
        return
    for row in rows[1:]:
        cells = list(row.cells)
        if name_at >= len(cells) or actual_at >= len(cells):
            continue
        activity = next((item for item in activities if _names_match(cells[name_at].text, item["activity"])), None)
        if activity is None:
            continue
        status = cells[actual_at].text
        row_text = " ".join(cell.text for cell in cells)
        if lookahead_slide or re.search(r"(?i)not\s+started", row_text):
            continue
        if _is_level_status(status):
            updated = _update_level_cell(status, list(activity.get("levels") or []))
            if updated is None:
                if level_flags is not None:
                    level_flags.append(
                        {
                            "slide": slide_number,
                            "old": status,
                            "new": status,
                            "expected": False,
                            "from_tracker": False,
                            "flagged": True,
                            "note": "level status left unchanged",
                        }
                    )
                continue
            cells[actual_at].text = updated
            continue
        proposed = float(activity["actual"])
        current = _percent_value(status) if status.strip() else None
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
                activity = next((item for item in activities if _names_match(category, item["activity"])), None)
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


def _is_report_bump(old: str, new: str) -> bool:
    before = _number_token(old.strip())
    after = _number_token(new.strip())
    if before and after and after[0] == before[0] + 1:
        return True
    blob = f"{old}\n{new}"
    if re.search(r"\d+(?:\.\d+)?\s*%", blob):
        return False
    def joined(text: str):
        match = re.search(r"(?i)(?:weekly\s*)?report\s*(\d+)", text or "")
        return int(match.group(1)) if match else None

    before_joined = joined(old)
    after_joined = joined(new)
    if before_joined is not None and after_joined == before_joined + 1:
        return True
    return bool(re.search(r"(?i)(?:weekly\s*report|report|week\s*no)", blob) and re.search(r"\d", old) and re.search(r"\d", new))


def _is_date_bump(old: str, new: str) -> bool:
    if _STATUS_CAPTION.search(old) or _STATUS_CAPTION.search(new):
        return _as_date(old) is not None and _as_date(new) is not None
    if _as_date(old.strip()) is not None and _as_date(new.strip()) is not None:
        return True
    blob = f"{old}\n{new}"
    if _STATUS_CAPTION.search(blob):
        return False
    return bool(re.search(r"(?i)data\s+date|cut-?off\s+date|reporting\s+period|week\s+ending", blob) and _as_date(old) and _as_date(new))


def _from_tracker(old: str, new: str, activities) -> bool:
    """True only when a percent written into the deck came from the tracker."""

    allowed = _tracker_numbers(activities)
    if not allowed:
        return False
    old_percents = re.findall(r"(\d+(?:\.\d+)?)\s*%", old or "")
    new_percents = re.findall(r"(\d+(?:\.\d+)?)\s*%", new or "")
    changed = [item for item in new_percents if item not in old_percents]
    if changed:
        return all(item in allowed for item in changed)
    if "%" not in (old or ""):
        return False
    old_numbers = re.findall(r"\b(\d+(?:\.\d+)?)\b", old or "")
    introduced = [item for item in re.findall(r"\b(\d+(?:\.\d+)?)\b", new or "") if item not in old_numbers]
    return bool(introduced) and all(item in allowed for item in introduced)


def _expected_change(old: str, new: str, from_tracker: bool) -> bool:
    if _is_report_bump(old, new) or _is_date_bump(old, new):
        return True
    blob = f"{old}\n{new}".lower()
    if re.search(r"elapsed|remaining|\bdays?\b", blob) and re.search(r"\d", old) and re.search(r"\d", new):
        return True
    if "look-ahead" in blob or "lookahead" in blob or "look ahead" in blob:
        return True
    if re.search(r"ncr|sor|submittal|long-lead|long lead|engineering log|photo", blob):
        return True
    return from_tracker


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
                    "expected": _expected_change(old, new, from_tracker),
                    "from_tracker": from_tracker,
                }
            )
    return changes


def _percent_value(text: str) -> float | None:
    found = re.findall(r"(\d+(?:\.\d+)?)\s*%", text or "")
    if found:
        return max(float(item) for item in found)
    raw = (text or "").strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", raw):
        return float(raw)
    return None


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
