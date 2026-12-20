"""Recurring work reports. Jerry learns a format once and repeats it.

No message is sent. A run only writes a file, and only after confirmation when
that path already exists. Financial text is refused.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import uuid
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from app.services.fraud import FINANCIAL_REFUSAL, financial_refusal, secret_kind

_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def _refused(text: str, *, cards: bool = True) -> str | None:
    """Card numbers are checked on instructions and updates, not on sample-file text."""

    if financial_refusal(text, cards=cards):
        return FINANCIAL_REFUSAL
    kind = secret_kind(text, cards=cards)
    if kind and kind != "card number":
        return FINANCIAL_REFUSAL
    return None


def parse_schedule(text: str) -> str:
    lower = (text or "").lower()
    for name in _WEEKDAYS:
        if name in lower:
            period = "monthly" if "month" in lower else "weekly"
            return f"{period} {name}"
    if "daily" in lower:
        return "daily"
    return "weekly friday"


def output_format_of(text: str) -> str:
    lower = (text or "").lower()
    if "pptx" in lower or "powerpoint" in lower or "power point" in lower:
        return "pptx"
    if "xlsx" in lower or "spreadsheet" in lower or "excel" in lower:
        return "xlsx"
    if "pdf" in lower:
        return "pdf"
    return "docx"


def week_data_date(schedule: str, today: datetime | None = None, notes: str = "") -> datetime:
    """The report's data date is the schedule weekday, or a date the owner typed."""

    today = today or datetime.now()
    if re.search(r"data\s+date", notes or "", re.I):
        match = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\s+(\d{4})", notes, re.I)
        dashed = re.search(r"(\d{1,2})-([A-Za-z]{3,9})-(\d{4})", notes or "")
        token = None
        if match:
            token = f"{int(match.group(1))} {match.group(2)[:3]} {match.group(3)}"
        elif dashed:
            token = f"{int(dashed.group(1))} {dashed.group(2)[:3]} {dashed.group(3)}"
        if token:
            try:
                return datetime.strptime(token, "%d %b %Y")
            except ValueError:
                pass
    lower = (schedule or "").lower()
    weekday = next((index for name, index in _WEEKDAYS.items() if name in lower), today.weekday())
    start = today - timedelta(days=today.weekday())
    return start + timedelta(days=weekday)


def job_name_from(text: str) -> str:
    match = re.search(r"\bfor\s+([a-z0-9][a-z0-9 \-]{1,40}?)(?:\s+like|\s+every|\s+from|$)", text or "", re.I)
    if match:
        return re.sub(r"\s+", " ", match.group(1)).strip(" -")
    return "weekly report"


def parse_job_command(text: str) -> dict | None:
    lower = (text or "").lower().strip()
    if not lower:
        return None
    if "list my jobs" in lower or lower in {"list jobs", "my jobs"}:
        return {"action": "list"}
    if "show last report" in lower or "last report" in lower:
        name = job_name_from(text) if " for " in lower else ""
        return {"action": "show", "name": name}
    if lower.startswith("new job") or "every " in lower and "report" in lower:
        return {
            "action": "teach",
            "name": job_name_from(text),
            "instruction": text.strip(),
            "schedule": parse_schedule(text),
            "output_format": output_format_of(text),
        }
    if "update" in lower and "report" in lower:
        return {"action": "update", "name": job_name_from(text), "notes": text.strip()}
    if "shorter" in lower or "longer" in lower or lower.startswith("make "):
        return {"action": "correct", "note": text.strip()}
    return None


def learn_template(sample_text: str) -> dict:
    refused = _refused(sample_text, cards=False)
    if refused:
        return {"refused": True, "speech": refused}
    headings = []
    for line in (sample_text or "").splitlines():
        stripped = line.strip().lstrip("#").strip()
        if not stripped:
            continue
        if line.strip().startswith("#") or stripped.endswith(":") or stripped[:1].isupper() and len(stripped) < 60 and " " in stripped:
            headings.append(stripped.rstrip(":"))
    if not headings:
        headings = ["Summary", "Progress", "Delays and risks", "Look-ahead"]
    # Keep the order, drop duplicates.
    seen = []
    for heading in headings:
        if heading not in seen:
            seen.append(heading)
    return {
        "refused": False,
        "sections": seen,
        "headings": seen,
        "tables": ["activity", "planned", "actual", "previous"],
        "tone": "plain and short",
        "speech": "I will use these sections: " + ", ".join(seen) + ". I will not send the file.",
    }


def _read_docx_text(data: bytes) -> str:
    try:
        import docx

        document = docx.Document(io.BytesIO(data))
        lines = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
        for table in document.tables:
            for row in table.rows:
                lines.append(" ".join(cell.text.strip() for cell in row.cells if cell.text.strip()))
        return "\n".join(lines)
    except Exception:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as package:
                xml = package.read("word/document.xml").decode("utf-8", errors="replace")
        except Exception:
            return ""
        text = re.sub(r"</w:p>", "\n", xml)
        return re.sub(r"<[^>]+>", "", text)


def _read_pptx_text(data: bytes) -> str:
    try:
        from pptx import Presentation

        deck = Presentation(io.BytesIO(data))
    except Exception:
        return ""
    lines = []
    for slide in deck.slides:
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False) and shape.text_frame.text.strip():
                lines.append(shape.text_frame.text.strip())
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    lines.append(" ".join(cell.text.strip() for cell in row.cells if cell.text.strip()))
    return "\n".join(lines)


def _read_pdf_text(data: bytes) -> str:
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception:
        return ""


def _read_xlsx_rows(data: bytes) -> list[dict]:
    try:
        import openpyxl

        book = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
        sheet = book.active
        rows = list(sheet.iter_rows(values_only=True))
    except Exception:
        rows = _inline_xlsx_rows(data)
    if not rows:
        return []
    header = [str(cell or "").strip().lower() for cell in rows[0]]
    found = []
    for row in rows[1:]:
        item = {header[index]: row[index] for index in range(min(len(header), len(row))) if header[index]}
        if any(str(value or "").strip() for value in item.values()):
            found.append(item)
    return found


def _inline_xlsx_rows(data: bytes) -> list[tuple]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            xml = package.read("xl/worksheets/sheet1.xml").decode("utf-8", errors="replace")
    except Exception:
        return []
    rows = []
    for row in re.findall(r"<row[^>]*>(.*?)</row>", xml):
        cells = re.findall(r"<c[^>]*>(?:<is><t>(.*?)</t></is>|<v>(.*?)</v>)?", row)
        values = []
        for inline, value in cells:
            values.append(inline or value)
        if any(values):
            rows.append(tuple(values))
    return rows


def read_sample(path: str) -> str:
    """Visible text only. Zip bytes are not scanned, so compression noise cannot look like a secret."""

    file = Path(path)
    data = file.read_bytes()
    suffix = file.suffix.lower()
    if suffix == ".docx":
        return _read_docx_text(data)
    if suffix == ".pptx":
        return _read_pptx_text(data)
    if suffix == ".pdf":
        return _read_pdf_text(data)
    if suffix in {".xlsx", ".xlsm"}:
        return _read_xlsx_text(data)
    return data.decode("utf-8", errors="replace")


def _read_xlsx_text(data: bytes) -> str:
    try:
        import openpyxl

        book = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
        lines = []
        for sheet in book.worksheets:
            for row in sheet.iter_rows(values_only=True):
                cells = [str(cell).strip() for cell in row if cell is not None and str(cell).strip()]
                if cells:
                    lines.append(" ".join(cells))
        return "\n".join(lines)
    except Exception:
        rows = _read_xlsx_rows(data)
        return "\n".join(", ".join(f"{key}: {value}" for key, value in row.items()) for row in rows)


_PROGRESS_FIELDS = {
    "activity": ("activity", "description", "task name", "task", "item", "work"),
    "planned": ("planned", "target", "plan"),
    "actual": ("actual", "progress", "complete", "achieved"),
    "floor": ("floor", "zone", "area", "level"),
    "status": ("status",),
    "start": ("start",),
    "finish": ("finish", "end date", "end"),
}


def _comments_path(path: str) -> bool:
    return "comment" in Path(path).name.lower()


def _header_field(cell: str) -> str | None:
    text = re.sub(r"[^a-z% ]+", " ", str(cell or "").lower())
    text = re.sub(r"\s+", " ", text).strip()
    if not text or "comment" in text:
        return None
    for field, needles in _PROGRESS_FIELDS.items():
        if any(needle in text for needle in needles):
            return field
    return None


def _header_score(cells: list) -> int:
    fields = {_header_field(cell) for cell in cells}
    fields.discard(None)
    score = 0
    if "activity" in fields:
        score += 2
    if "planned" in fields or "actual" in fields:
        score += 2
    return score


def _level_percent(value) -> tuple[str, int, float] | None:
    match = _LEVEL_PERCENT.match(str(value or "").strip())
    if not match:
        return None
    label = match.group(1).strip()
    percent = float(match.group(2))
    if re.search(r"-\s*\d+", label):
        return None
    number = re.search(r"(\d+)", label)
    level = int(number.group(1)) if number else 0
    if level < 0:
        return None
    return label, level, percent


def level_policy(rules: list[str]) -> tuple[int | None, float]:
    total = None
    done_at = 70.0
    for rule in rules or []:
        count = re.search(r"(\d+)\s+levels", rule, re.I)
        if count:
            total = int(count.group(1))
        threshold = re.search(r">=\s*(\d+(?:\.\d+)?)\s*%", rule)
        if threshold and re.search(r"floor|level", rule, re.I):
            done_at = float(threshold.group(1))
    return total, done_at


def rollup_levels(text: str, *, total: int | None = None, done_at: float = 100, completed: bool = False) -> dict | None:
    """(completed levels + partial %) / total levels. A bare 'Level N' is 100% only in a completed column."""

    parsed = []
    chunks = []
    for line in str(text or "").splitlines():
        chunks.extend(part.strip() for part in re.split(r"[;,]", line) if part.strip())
    for line in chunks:
        if re.search(r"(?i)(?:level\s+|l\s*)-\s*\d+", line):
            continue
        match = re.match(r"(?i)^\s*(?:level\s+|l\s*)(\d+)\s*(?:[-:]\s*|\s+)?(?:(\d+(?:\.\d+)?)\s*%)?\s*$", line)
        ordinal = None if match else re.match(r"(?i)^\s*(\d+)(?:st|nd|rd|th)\s+(\d+(?:\.\d+)?)\s*%\s*$", line)
        if match:
            if match.group(2) is None and not completed:
                continue
            parsed.append((int(match.group(1)), 100.0 if match.group(2) is None else float(match.group(2))))
        elif ordinal:
            parsed.append((int(ordinal.group(1)), float(ordinal.group(2))))
    if not parsed:
        return None
    complete = [level for level, percent in parsed if percent + 0.01 >= done_at]
    partials = [(level, percent) for level, percent in parsed if percent + 0.01 < done_at]
    completed_count = max(complete) if complete else 0
    partial = 0.0
    if partials:
        level, percent = max(partials, key=lambda item: item[0])
        if level > completed_count:
            completed_count = max(level - 1, 0)
            partial = percent / 100
    if not total or int(total) <= 0:
        return None
    total_levels = int(total)
    actual = round((completed_count + partial) / total_levels * 100, 2)
    explanation = f"{completed_count} levels complete"
    if partial:
        explanation += f" plus {round(partial * 100):g}% of the next level"
    explanation += f", out of {total_levels}."
    if done_at < 100:
        explanation += f" A floor counts done at {done_at:g}% or more."
    return {
        "actual": actual,
        "floor": f"Level {max(level for level, _percent in parsed)}",
        "explanation": explanation,
        "levels": [{"level": level, "percent": percent} for level, percent in parsed],
    }


def _column_kind(header: str) -> str:
    text = str(header or "").lower()
    if "target" in text or re.search(r"\bplan(?:ned)?\b", text):
        return "target"
    if "completed" in text or "current status" in text or re.search(r"\bcurrent\b", text):
        return "completed"
    if "building" in text:
        return "description"
    return ""


def _level_total(value) -> int | None:
    text = str(value or "")
    if "%" in text:
        return None
    match = re.search(r"(?i)\blevel\s+(\d+)\b", text)
    if match:
        return int(match.group(1))
    match = re.search(r"(?i)\b(\d+)\s+levels\b", text)
    if match:
        return int(match.group(1))
    match = re.search(r"(?i)\b(\d+)\s+floors?\b", text)
    if match:
        return int(match.group(1))
    return None


def _progress_from_dicts(rows: list[dict], *, total: int | None = None, done_at: float = 70, completed: bool = False) -> list[dict]:
    grouped: dict[str, dict] = {}
    order: list[str] = []
    for row in rows:
        mapped: dict[str, object] = {}
        levels: list[tuple[str, int, float]] = []
        completed_lines: list[str] = []
        plain_lines: list[str] = []
        row_total = None
        from_completed = False
        for key, value in row.items():
            field = _header_field(str(key))
            kind = _column_kind(str(key))
            level_count = _level_total(value) if kind in {"target", "description"} else None
            if field and field not in mapped and not (kind == "target" and level_count):
                mapped[field] = value
            if kind in {"target", "description"} and level_count and (kind == "target" or row_total is None):
                row_total = level_count
            if level_count:
                continue
            if kind == "completed":
                text = str(value or "").strip()
                if re.search(r"(?i)(?:level\s+|l\s*)\d+|\d+(?:st|nd|rd|th)\s+\d+(?:\.\d+)?\s*%", text):
                    completed_lines.append(text)
                    from_completed = True
                continue
            found = _level_percent(value)
            if found:
                levels.append(found)
                plain_lines.append(str(value).strip())
        if any(re.search(r"(?i)(?:level\s+|l\s*)-\s*\d+", str(value or "")) for value in row.values()):
            continue
        name = str(mapped.get("activity") or "").strip()
        if not name or name.lower() in {"activity", "description", "task"}:
            if len(levels) == 1:
                name = levels[0][0]
            else:
                continue
        if name not in grouped:
            order.append(name)
            grouped[name] = {
                "activity": name,
                "planned": _num(mapped.get("planned")),
                "actual": _num(mapped.get("actual")),
                "start": str(mapped.get("start") or ""),
                "finish": str(mapped.get("finish") or ""),
                "floor": str(mapped.get("floor") or ""),
                "status": str(mapped.get("status") or ""),
                "_level": -1,
                "_lines": [],
                "_plain": [],
                "_row_total": None,
                "_completed_source": False,
            }
        item = grouped[name]
        item["_lines"].extend(completed_lines)
        item["_plain"].extend(plain_lines)
        if from_completed:
            item["_completed_source"] = True
        if row_total:
            item["_row_total"] = row_total
        if levels and not completed_lines:
            label, level, percent = max(levels, key=lambda item: item[1])
            if level >= int(item["_level"]):
                item["_level"] = level
                item["actual"] = percent
                item["floor"] = label
        elif mapped.get("actual") not in (None, "") and not completed_lines:
            item["actual"] = _num(mapped.get("actual"))
            if mapped.get("planned") not in (None, ""):
                item["planned"] = _num(mapped.get("planned"))
    activities = []
    for name in order:
        item = grouped[name]
        lines = item.pop("_lines", [])
        plain = item.pop("_plain", [])
        row_total = item.pop("_row_total", None) or total
        from_completed = item.pop("_completed_source", False)
        item.pop("_level", None)
        source = lines or plain
        if source and row_total:
            rolled = rollup_levels("\n".join(source), total=row_total, done_at=done_at, completed=from_completed or completed)
            if rolled:
                item["actual"] = rolled["actual"]
                item["floor"] = rolled["floor"]
                item["explanation"] = rolled["explanation"]
                item["levels"] = rolled.get("levels") or []
        elif source:
            best = None
            for line in "\n".join(source).splitlines():
                found = _level_percent(line)
                if found and (best is None or found[1] > best[1]):
                    best = found
            if best:
                item["actual"] = best[2]
                item["floor"] = best[0]
        activities.append(item)
    return activities


def _dicts_from_matrix(matrix: list[tuple]) -> list[dict]:
    header_at = None
    best = 1
    for index, row in enumerate(matrix[:25]):
        score = _header_score(list(row))
        if score > best:
            header_at = index
            best = score
    if header_at is None:
        return []
    header = [str(cell or "").strip() for cell in matrix[header_at]]
    found = []
    for row in matrix[header_at + 1 :]:
        item = {header[index]: row[index] if index < len(row) else "" for index in range(len(header)) if header[index]}
        if any(str(value or "").strip() for value in item.values()):
            found.append(item)
    return found


def _xlsx_matrix(data: bytes) -> list[tuple]:
    try:
        import openpyxl

        book = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
        for sheet in book.worksheets:
            if "comment" in sheet.title.lower() or _log_sheet(sheet.title):
                continue
            rows = [tuple(row) for row in sheet.iter_rows(values_only=True)]
            if rows and any(_header_score(list(row)) > 1 for row in rows[:25]):
                return rows
        return []
    except Exception:
        return _inline_xlsx_rows(data)


def parse_logs(path: str) -> list[str]:
    """NCR, SOR and submittal sheets are logs, not progress."""

    file = Path(path)
    if file.suffix.lower() not in {".xlsx", ".xlsm"}:
        return []
    try:
        import openpyxl

        book = openpyxl.load_workbook(file, data_only=True)
    except Exception:
        return []
    file_log = _log_sheet(file.name)
    lines = []
    for sheet in book.worksheets:
        if not file_log and not _log_sheet(sheet.title):
            continue
        for row in sheet.iter_rows(values_only=True):
            cells = [str(cell).strip() for cell in row if cell is not None and str(cell).strip()]
            if cells and not _header_score(cells):
                lines.append(f"{sheet.title}: {' '.join(cells)}")
    return lines


def _sheet_has_percent(matrix: list[tuple]) -> bool:
    for row in matrix:
        for cell in row:
            text = str(cell or "")
            if "%" in text or _level_percent(text):
                return True
            try:
                number = float(text)
            except ValueError:
                continue
            if 0 < number <= 1:
                return True
    return False


def _matrix_is_progress(matrix: list[tuple]) -> bool:
    if _sheet_has_percent(matrix):
        return True
    for row in _dicts_from_matrix(matrix)[:8]:
        if any(_header_field(str(key)) in {"planned", "actual"} for key in row):
            return True
    return False


def _header_levels(matrix: list[tuple]) -> tuple[int | None, bool]:
    total = None
    completed = False
    for row in matrix[:8]:
        text = " ".join(str(cell or "") for cell in row)
        count = re.search(r"(?i)(\d+)\s+levels\b|\blevels\s+\d+\s*[-–]\s*(\d+)\b(?!\s*%)", text)
        if count:
            total = int(count.group(1) or count.group(2))
        if re.search(r"(?i)completed", text):
            completed = True
    return total, completed


def parse_tracker(path: str, *, total_levels: int | None = None, done_at: float = 70) -> list[dict]:
    """Read a progress sheet. Counts without a percent source are not progress."""

    if _comments_path(path) or _log_sheet(Path(path).name):
        return []
    file = Path(path)
    if file.suffix.lower() in {".xlsx", ".xlsm"}:
        matrix = _xlsx_matrix(file.read_bytes())
    else:
        lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
        matrix = [tuple(next(csv.reader([line]))) for line in lines if line.strip()]
    if not _matrix_is_progress(matrix):
        return []
    header_total, completed = _header_levels(matrix)
    total = total_levels or header_total
    return _progress_from_dicts(_dicts_from_matrix(matrix), total=total, done_at=done_at, completed=completed)


def _num(value) -> float:
    text = str(value if value is not None else "").strip()
    percent = "%" in text
    try:
        number = float(text.replace("%", "").replace(",", "") or 0)
    except ValueError:
        return 0.0
    if not percent and 0 < number <= 1:
        return round(number * 100, 4)
    return number


def _log_sheet(name: str) -> bool:
    return bool(re.search(r"(?i)\b(ncr|sor|submittals?|long[-\s]?lead|engineering\s+log|\blog\b)", name or ""))


def _file_is_log(path: str) -> bool:
    if _log_sheet(Path(path).name):
        return True
    file = Path(path)
    if file.suffix.lower() not in {".xlsx", ".xlsm"}:
        return False
    try:
        import openpyxl

        book = openpyxl.load_workbook(file, read_only=True)
        titles = [sheet.title for sheet in book.worksheets]
        book.close()
    except Exception:
        return False
    return bool(titles) and all(_log_sheet(title) or "comment" in title.lower() for title in titles)


def read_status_date(path: str):
    """A tracker can name its own status date. A caption is not a data date."""

    file = Path(path)
    if file.suffix.lower() not in {".xlsx", ".xlsm"}:
        return None
    try:
        import openpyxl

        book = openpyxl.load_workbook(file, data_only=True, read_only=True)
    except Exception:
        return None
    from app.services.decks import _as_date

    found = None
    for sheet in book.worksheets:
        for row in sheet.iter_rows(max_row=40, values_only=True):
            cells = list(row)
            for index, cell in enumerate(cells):
                text = str(cell or "")
                if not re.search(r"(?i)status\s+date", text):
                    continue
                found = _as_date(text)
                if found is None and index + 1 < len(cells):
                    found = _as_date(str(cells[index + 1] or ""))
                if found is not None:
                    book.close()
                    return found
    book.close()
    return found


_LEVEL_PERCENT = re.compile(r"(?i)^(.+?)\s*-\s*(\d+(?:\.\d+)?)\s*%$")


def parse_xer(path: str) -> dict:
    """Read TASK, TASKPRED and PROJWBS. Percent complete, dates and float only."""

    tasks = []
    preds = []
    wbs = []
    table = ""
    fields: list[str] = []
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        parts = raw.split("\t")
        if not parts:
            continue
        kind = parts[0]
        if kind == "%T" and len(parts) > 1:
            table = parts[1].strip()
            fields = []
        elif kind == "%F":
            fields = [item.strip() for item in parts[1:]]
        elif kind == "%R" and fields:
            row = {fields[index]: parts[index + 1] if index + 1 < len(parts) else "" for index in range(len(fields))}
            if table == "TASK":
                tasks.append(
                    {
                        "activity": row.get("task_name") or row.get("task_code") or "task",
                        "planned": _num(row.get("target_drtn_hr_cnt")),
                        "actual": _num(row.get("phys_complete_pct")),
                        "start": row.get("target_start_date") or row.get("act_start_date") or "",
                        "finish": row.get("act_end_date") or row.get("target_end_date") or "",
                        "float": _num(row.get("total_float_hr_cnt")),
                    }
                )
            elif table == "TASKPRED":
                preds.append({"task": row.get("task_id") or "", "pred": row.get("pred_task_id") or "", "type": row.get("pred_type") or ""})
            elif table == "PROJWBS":
                wbs.append({"id": row.get("wbs_id") or "", "name": row.get("wbs_name") or "", "parent": row.get("parent_wbs_id") or ""})
    return {"tasks": tasks, "preds": preds, "wbs": wbs}


def diff_progress(previous: list[dict], current: list[dict], notes: str = "") -> dict:
    prior = {row["activity"]: row for row in previous}
    changes = []
    slipped = []
    delays = []
    for row in current:
        before = prior.get(row["activity"])
        delta = None if before is None else round(row["actual"] - before["actual"], 2)
        changes.append({**row, "previous": None if before is None else before["actual"], "delta": delta})
        if before and row["finish"] and before.get("finish") and row["finish"] > before["finish"]:
            slipped.append({"activity": row["activity"], "from": before["finish"], "to": row["finish"]})
        if row["planned"] - row["actual"] >= 5:
            delays.append({"activity": row["activity"], "gap": round(row["planned"] - row["actual"], 2)})
    lookahead = [row["activity"] for row in current if row["actual"] < 100]
    return {"activities": changes, "slipped": slipped, "delays": delays, "lookahead": lookahead, "notes": notes}


def _local_narrative(diff: dict, corrections: list[str]) -> dict:
    lines = []
    for row in diff["activities"]:
        previous = "new" if row["previous"] is None else f"{row['previous']} before"
        lines.append(f"{row['activity']}: planned {row['planned']}, actual {row['actual']} ({previous}).")
    delay_lines = [f"{row['activity']} is {row['gap']} behind planned." for row in diff["delays"]]
    if any("shorter" in note.lower() for note in corrections):
        delay_lines = delay_lines[:1]
    if any("longer" in note.lower() for note in corrections):
        delay_lines.append("The owner asked for more detail on delays.")
    slipped = [f"{row['activity']} moved from {row['from']} to {row['to']}." for row in diff["slipped"]]
    look = ", ".join(diff["lookahead"]) or "none"
    notes = diff.get("notes") or ""
    return {
        "Summary": " ".join(lines) or "No activity rows this week.",
        "Progress": " ".join(lines),
        "Delays and risks": " ".join(delay_lines + slipped) or "No delay is recorded.",
        "Look-ahead": f"Still open: {look}. {notes}".strip(),
    }


def render_report(job: dict, diff: dict, *, version: int) -> dict:
    sections = (job.get("template") or {}).get("sections") or ["Summary", "Progress", "Delays and risks", "Look-ahead"]
    narrative = _local_narrative(diff, job.get("corrections") or [])
    if not job.get("private", True):
        narrator = job.get("narrator")
        if narrator:
            narrative["Summary"] = narrator(narrative["Summary"])
    blocks = [(name, narrative.get(name) or narrative["Summary"]) for name in sections]
    title = f"{job['name']} version {version}"
    folder = Path(job["output_folder"])
    folder.mkdir(parents=True, exist_ok=True)
    ext = job.get("output_format") or "docx"
    deck_diff: list = []
    path = folder / f"{_slug(job['name'])}-v{version}.{ext}"
    if path.exists() and not job.get("confirmed"):
        return {"needs_confirmation": True, "path": str(path), "speech": f"{path.name} already exists. I will not overwrite it until you confirm.", "sent": False}
    if ext == "pptx":
        from app.services.decks import update_deck

        outcome = update_deck(
            job.get("previous_deck"),
            path,
            activities=diff["activities"],
            previous=job.get("previous_rows") or [],
            lookahead=", ".join(diff.get("lookahead") or []) or "none",
            rules=list(job.get("corrections") or []) + list(job.get("review_rules") or []),
            images=job.get("images") or [],
            data_date=job.get("data_date"),
            logs=job.get("logs") or [],
            status_date=job.get("status_date"),
            confirmed=bool(job.get("confirmed")),
            preview=bool(job.get("preview")),
            programme=bool(job.get("programme")),
        )
        if outcome.get("needs_confirmation"):
            return {
                "needs_confirmation": True,
                "diff": outcome.get("diff") or [],
                "warnings": outcome.get("warnings") or [],
                "speech": outcome.get("speech") or "Confirm these deck edits before I save.",
                "path": str(path),
                "sent": False,
                "summary": "",
            }
        if outcome.get("violations") or not outcome.get("saved", True):
            return {
                "needs_confirmation": False,
                "violations": outcome.get("violations") or [],
                "warnings": outcome.get("warnings") or [],
                "diff": outcome.get("diff") or [],
                "speech": "I did not save the deck. " + "; ".join(outcome.get("violations") or outcome.get("warnings") or ["the deck was not saved"]),
                "sent": False,
                "summary": "",
            }
        deck_diff = outcome.get("diff") or []
    elif ext == "pdf":
        path.write_bytes(_pdf(title, blocks))
    elif ext == "xlsx":
        _write_xlsx(path, diff["activities"])
    else:
        path.write_bytes(_docx(title, blocks, diff["activities"]))
    summary = narrative["Summary"][:240]
    return {
        "needs_confirmation": False,
        "path": str(path),
        "summary": summary,
        "speech": summary,
        "diff": deck_diff,
        "sent": False,
        "sections": blocks,
    }


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "report"


def _docx(title: str, blocks: list[tuple[str, str]], activities: list[dict]) -> bytes:
    if _have("docx"):
        import docx

        document = docx.Document()
        document.add_heading(title, 0)
        for heading, body in blocks:
            document.add_heading(heading, level=1)
            document.add_paragraph(body)
        table = document.add_table(rows=1, cols=4)
        for index, label in enumerate(("Activity", "Planned", "Actual", "Previous")):
            table.rows[0].cells[index].text = label
        for row in activities:
            cells = table.add_row().cells
            cells[0].text = str(row["activity"])
            cells[1].text = str(row["planned"])
            cells[2].text = str(row["actual"])
            cells[3].text = "" if row["previous"] is None else str(row["previous"])
        buf = io.BytesIO()
        document.save(buf)
        return buf.getvalue()
    paragraphs = [f"<w:p><w:r><w:t>{escape(title)}</w:t></w:r></w:p>"]
    for heading, body in blocks:
        paragraphs.append(f"<w:p><w:r><w:t>{escape(heading)}: {escape(body)}</w:t></w:r></w:p>")
    for row in activities:
        line = f"{row['activity']} planned {row['planned']} actual {row['actual']} previous {row['previous']}"
        paragraphs.append(f"<w:p><w:r><w:t>{escape(line)}</w:t></w:r></w:p>")
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        + "".join(paragraphs)
        + "</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as package:
        package.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>",
        )
        package.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>')
        package.writestr("word/document.xml", document)
    return buf.getvalue()


def _write_xlsx(path: Path, activities: list[dict]) -> None:
    if _have("openpyxl"):
        import openpyxl

        book = openpyxl.Workbook()
        sheet = book.active
        sheet.append(["Activity", "Planned", "Actual", "Previous"])
        for row in activities:
            sheet.append([row["activity"], row["planned"], row["actual"], row["previous"]])
        book.save(path)
        return
    header = "activity,planned,actual,previous\n"
    body = "".join(f"{row['activity']},{row['planned']},{row['actual']},{'' if row['previous'] is None else row['previous']}\n" for row in activities)
    path.write_text(header + body, encoding="utf-8")


def _pdf(title: str, blocks: list[tuple[str, str]]) -> bytes:
    text = title + "\n" + "\n".join(f"{heading}\n{body}" for heading, body in blocks)
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 50 750 Td ({safe[:1200]}) Tj ET"
    content = stream.encode("latin-1", errors="replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{index} 0 obj\n".encode())
        out.write(obj)
        out.write(b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode())
    out.write(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return out.getvalue()


def _have(module: str) -> bool:
    try:
        __import__(module)
        return True
    except Exception:
        return False


def next_due(job: dict, now: datetime) -> datetime:
    schedule = (job.get("schedule") or "weekly friday").lower()
    weekday = next((index for name, index in _WEEKDAYS.items() if name in schedule), 4)
    days = (weekday - now.weekday()) % 7
    if days == 0 and now.hour >= 18:
        days = 7
    due = datetime(now.year, now.month, now.day) + timedelta(days=days)
    return due.replace(hour=9)


def reminder(job: dict, now: datetime) -> str | None:
    schedule = (job.get("schedule") or "").lower()
    if schedule.startswith("daily"):
        due = True
    else:
        weekday = next((index for name, index in _WEEKDAYS.items() if name in schedule), 4)
        due = now.weekday() == weekday
    if not due:
        return None
    return f"{job['name']} is due. Any updates?"


_INPUTS = {"xlsx", "xer", "csv", "pdf", "docx", "pptx", "image"}
_FORMATS = {"docx", "xlsx", "pdf", "pptx"}
_JOB_FIELDS = (
    "name",
    "instruction",
    "template_sections",
    "inputs",
    "outputs",
    "schedule",
    "update_procedure",
    "corrections",
    "review_rules",
    "sample_files",
)


def _as_text(value) -> str:
    if isinstance(value, list):
        parts = [_as_text(item) for item in value]
        return "\n".join(part for part in parts if part.strip())
    if isinstance(value, dict):
        return str(value.get("text") or value.get("title") or value.get("name") or value.get("rule") or "").strip()
    return str(value or "").strip()


def _as_strings(value) -> list[str]:
    if isinstance(value, str):
        return [value] if value.strip() else []
    if not isinstance(value, list):
        return []
    found = []
    for item in value:
        text = _as_text(item)
        if text:
            found.append(text)
    return found


_TYPE_WORDS = (
    ("powerpoint", "pptx"),
    ("pptx", "pptx"),
    ("ppt", "pptx"),
    ("spreadsheet", "xlsx"),
    ("excel", "xlsx"),
    ("xlsm", "xlsx"),
    ("xlsx", "xlsx"),
    ("xls", "xlsx"),
    ("docx", "docx"),
    ("pdf", "pdf"),
    ("xer", "xer"),
    ("csv", "csv"),
    ("jpeg", "image"),
    ("jpg", "image"),
    ("png", "image"),
    ("photo", "image"),
    ("image", "image"),
)


def _types_in(value) -> list[str]:
    if isinstance(value, dict):
        value = value.get("format") or value.get("type") or value.get("name") or ""
    pieces = re.split(r"[+,/()]+", str(value or ""))
    found = []
    for piece in pieces:
        lower = piece.lower()
        for needle, kind in _TYPE_WORDS:
            if re.search(rf"\b{needle}\b", lower) and kind not in found and kind in _INPUTS:
                found.append(kind)
    return found


def _output_format(value) -> str:
    if isinstance(value, list):
        for item in value:
            mapped = _output_format(item)
            if mapped in _FORMATS:
                return mapped
        return ""
    text = _as_text(value).lower()
    hits = []
    for needle, kind in (("pptx", "pptx"), ("powerpoint", "pptx"), ("xlsx", "xlsx"), ("excel", "xlsx"), ("docx", "docx"), ("pdf", "pdf")):
        index = text.find(needle)
        if index >= 0 and kind in _FORMATS:
            hits.append((index, kind))
    if not hits:
        return ""
    hits.sort()
    return hits[0][1]


def _schedule_text(value) -> str:
    if isinstance(value, dict):
        cycle = str(value.get("cycle") or value.get("frequency") or "weekly").strip().lower()
        day = str(value.get("due_day") or value.get("weekday") or value.get("day") or "").strip().lower()
        return " ".join(part for part in (cycle, day) if part)
    return _as_text(value)


def normalize_job(job: dict) -> dict:
    """Accept the object and list shapes real packs use."""

    job["instruction"] = _as_text(job.get("instruction"))
    job["update_procedure"] = _as_text(job.get("update_procedure"))
    job["template_sections"] = _as_strings(job.get("template_sections"))
    job["schedule"] = _schedule_text(job.get("schedule"))
    inputs = job.get("inputs")
    collected = []
    source = inputs if isinstance(inputs, list) else [inputs]
    for item in source:
        for kind in _types_in(item):
            if kind not in collected:
                collected.append(kind)
    job["inputs"] = collected
    outputs = job.get("outputs") if isinstance(job.get("outputs"), dict) else {}
    naming = outputs.get("naming")
    if isinstance(naming, list):
        naming = next((item for item in naming if str(item).strip()), "")
    outputs["format"] = _output_format(outputs.get("format"))
    outputs["naming"] = str(naming or "").strip()
    job["outputs"] = outputs
    for field in ("corrections", "review_rules", "sample_files"):
        job[field] = _as_strings(job.get(field))
    return job


def normalize_pack(payload: dict) -> dict:
    if isinstance(payload, dict) and isinstance(payload.get("jobs"), list):
        payload["jobs"] = [normalize_job(job) if isinstance(job, dict) else job for job in payload["jobs"]]
    return payload


def validate_pack(payload: dict) -> list[str]:
    errors = []
    if not isinstance(payload, dict):
        return ["pack must be an object"]
    normalize_pack(payload)
    if payload.get("version") != 1:
        errors.append("version must be 1")
    jobs = payload.get("jobs")
    if not isinstance(jobs, list) or not jobs:
        errors.append("jobs must be a non-empty list")
        return errors
    for index, job in enumerate(jobs):
        where = f"jobs[{index}]"
        if not isinstance(job, dict):
            errors.append(f"{where} must be an object")
            continue
        for field in _JOB_FIELDS:
            if field not in job:
                errors.append(f"{where}.{field} is required")
        name = str(job.get("name") or "")
        if not name.strip():
            errors.append(f"{where}.name is empty")
        if _refused(name) or _refused(str(job.get("instruction") or "")):
            errors.append(f"{where} contains financial text")
        sections = job.get("template_sections")
        if not isinstance(sections, list) or not sections or not all(isinstance(item, str) and item.strip() for item in sections):
            errors.append(f"{where}.template_sections must be a list of headings")
        inputs = job.get("inputs")
        if not isinstance(inputs, list) or any(item not in _INPUTS for item in inputs):
            errors.append(f"{where}.inputs must use {', '.join(sorted(_INPUTS))}")
        outputs = job.get("outputs")
        if not isinstance(outputs, dict) or outputs.get("format") not in _FORMATS or not str(outputs.get("naming") or "").strip():
            errors.append(f"{where}.outputs needs format and naming")
        if not isinstance(job.get("schedule"), str) or not str(job.get("schedule")).strip():
            errors.append(f"{where}.schedule is required")
        if not isinstance(job.get("update_procedure"), str):
            errors.append(f"{where}.update_procedure must be text")
        for field in ("corrections", "review_rules", "sample_files"):
            value = job.get(field)
            if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                errors.append(f"{where}.{field} must be a list of strings")
    return errors


def import_pack(store: JobStore, pack_path: str, *, data_dir: str) -> dict:
    """Copy a pack into the local data directory. The pack is never written into the repo."""

    source = Path(pack_path)
    root = Path(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    if source.suffix.lower() == ".zip":
        dest = root / "packs" / source.stem
        dest.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(source) as package:
            for name in package.namelist():
                target = (dest / name).resolve()
                if not str(target).startswith(str(dest.resolve())):
                    return {"ok": False, "errors": ["pack path escapes the data directory"], "sent": False}
            package.extractall(dest)
        pack_file = next(dest.rglob("jobs-pack.json"), None)
        if pack_file is None:
            return {"ok": False, "errors": ["jobs-pack.json is missing"], "sent": False}
    else:
        pack_file = source
        dest = source.parent
    try:
        payload = json.loads(pack_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"ok": False, "errors": ["jobs-pack.json is not valid JSON"], "sent": False}
    errors = validate_pack(payload)
    if errors:
        return {"ok": False, "errors": errors, "sent": False}
    saved = []
    updated = []
    for job in payload["jobs"]:
        sample_text = []
        for relative in job["sample_files"]:
            if _comments_path(relative):
                continue
            sample = (pack_file.parent / relative).resolve()
            if not str(sample).startswith(str(pack_file.parent.resolve())):
                return {"ok": False, "errors": [f"{relative} escapes the pack"], "sent": False}
            if sample.is_file():
                sample_text.append(read_sample(str(sample)))
        template = learn_template("\n".join(sample_text) if sample_text else "\n".join(f"# {item}" for item in job["template_sections"]))
        template["sections"] = list(job["template_sections"])
        template["headings"] = list(job["template_sections"])
        folder = root / "reports" / _slug(job["name"])
        result = store.teach(
            name=job["name"].strip(),
            instruction=job["instruction"].strip(),
            template=template,
            schedule=job["schedule"].strip(),
            output_format=job["outputs"]["format"],
            output_folder=str(folder),
            input_types=list(job["inputs"]),
            corrections=list(job["corrections"]),
            update_procedure=job["update_procedure"].strip(),
            review_rules=list(job["review_rules"]),
            naming=job["outputs"]["naming"].strip(),
        )
        if not result.get("ok"):
            return {**result, "errors": [result.get("speech") or "refused"]}
        if result.get("updated"):
            updated.append(result["id"])
        else:
            saved.append(result["id"])
    return {
        "ok": True,
        "ids": saved + updated,
        "updated": updated,
        "count": len(saved) + len(updated),
        "speech": f"I learned {len(saved)} jobs and updated {len(updated)}. Nothing was sent.",
        "sent": False,
    }


class JobStore:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(
            """
            create table if not exists jobs (
              id text primary key,
              name text,
              instruction text,
              template text,
              input_types text,
              schedule text,
              output_format text,
              output_folder text,
              corrections text,
              created text,
              update_procedure text default '',
              review_rules text default '[]',
              naming text default '{name}-v{version}'
            );
            create table if not exists job_runs (
              id text primary key,
              job_id text,
              created text,
              inputs text,
              output_path text,
              summary text,
              snapshot text
            );
            """
        )
        self._ensure_columns()

    def _ensure_columns(self) -> None:
        have = {row[1] for row in self._db.execute("pragma table_info(jobs)")}
        for name, ddl in (
            ("update_procedure", "alter table jobs add column update_procedure text default ''"),
            ("review_rules", "alter table jobs add column review_rules text default '[]'"),
            ("naming", "alter table jobs add column naming text default '{name}-v{version}'"),
        ):
            if name not in have:
                self._db.execute(ddl)
        self._db.commit()

    def close(self) -> None:
        self._db.close()

    def teach(
        self,
        *,
        name: str,
        instruction: str,
        template: dict,
        schedule: str,
        output_format: str,
        output_folder: str,
        input_types: list[str],
        corrections: list[str] | None = None,
        update_procedure: str = "",
        review_rules: list[str] | None = None,
        naming: str = "{name}-v{version}",
    ) -> dict:
        refused = _refused(instruction) or _refused(json.dumps(template), cards=False) or _refused(update_procedure)
        if refused:
            return {"ok": False, "refused": True, "speech": refused, "sent": False}
        existing = self._db.execute("select id from jobs where lower(name) = lower(?)", (name.strip(),)).fetchone()
        payload = (
            instruction,
            json.dumps(template),
            json.dumps(input_types),
            schedule,
            output_format,
            output_folder,
            json.dumps(corrections or []),
            update_procedure,
            json.dumps(review_rules or []),
            naming,
        )
        if existing:
            self._db.execute(
                """update jobs set instruction=?, template=?, input_types=?, schedule=?, output_format=?, output_folder=?,
                   corrections=?, update_procedure=?, review_rules=?, naming=? where id=?""",
                (*payload, existing[0]),
            )
            self._db.commit()
            speech = template.get("speech") or "I updated that job. I will not send it."
            return {"ok": True, "id": existing[0], "updated": True, "speech": speech, "sent": False}
        row_id = uuid.uuid4().hex[:12]
        self._db.execute(
            """insert into jobs
               (id, name, instruction, template, input_types, schedule, output_format, output_folder, corrections, created, update_procedure, review_rules, naming)
               values (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                row_id,
                name,
                *payload[:7],
                datetime.utcnow().isoformat(),
                *payload[7:],
            ),
        )
        self._db.commit()
        speech = template.get("speech") or "I learned that report. I will not send it."
        return {"ok": True, "id": row_id, "updated": False, "speech": speech, "sent": False}

    def list_jobs(self) -> list[dict]:
        rows = list(self._db.execute("select * from jobs order by created"))
        return [self._view(row) for row in rows]

    def find(self, name: str) -> dict | None:
        needle = (name or "").strip().lower()
        for job in self.list_jobs():
            if not needle or needle in job["name"].lower() or job["name"].lower() in needle:
                return job
        return None

    def correct(self, name: str, note: str) -> dict:
        refused = _refused(note)
        if refused:
            return {"ok": False, "refused": True, "speech": refused, "sent": False}
        job = self.find(name)
        if job is None:
            return {"ok": False, "speech": "I do not have that job yet.", "sent": False}
        corrections = job["corrections"] + [note.strip()]
        self._db.execute("update jobs set corrections = ? where id = ?", (json.dumps(corrections), job["id"]))
        self._db.commit()
        return {"ok": True, "speech": "I will apply that on the next run. Nothing was sent.", "sent": False}

    def runs(self, job_id: str) -> list[dict]:
        found = []
        for row in self._db.execute("select * from job_runs where job_id = ? order by created", (job_id,)):
            found.append(
                {
                    "id": row["id"],
                    "created": row["created"],
                    "inputs": json.loads(row["inputs"]),
                    "output_path": row["output_path"],
                    "summary": row["summary"],
                    "snapshot": json.loads(row["snapshot"]),
                }
            )
        return found

    def update(self, name: str, *, files: list[str], notes: str = "", confirmed: bool = False, preview: bool = False, private: bool = True, narrator=None) -> dict:
        job = self.find(name)
        if job is None:
            return {"ok": False, "speech": "I do not have that job yet.", "sent": False}
        refused = _refused(notes)
        if refused:
            return {"ok": False, "refused": True, "speech": refused, "sent": False}
        current: list[dict] = []
        images = []
        logs: list[str] = []
        bare_tracker = False
        programme = False
        previous_deck = None
        status_date = None
        for path in files:
            suffix = Path(path).suffix.lower()
            if _comments_path(path):
                continue
            if suffix in {".png", ".jpg", ".jpeg"}:
                images.append(path)
                continue
            if suffix == ".pptx":
                previous_deck = path
                continue
            if suffix == ".xer" or "program" in Path(path).name.lower():
                programme = True
            if suffix == ".xer":
                current.extend(parse_xer(path)["tasks"])
            elif suffix in {".xlsx", ".xlsm", ".csv"}:
                if status_date is None:
                    status_date = read_status_date(path)
                if _file_is_log(path):
                    logs.extend(parse_logs(path))
                    continue
                total_levels, done_at = level_policy(list(job.get("review_rules") or []) + list(job.get("corrections") or []))
                found = parse_tracker(path, total_levels=total_levels, done_at=done_at)
                if found:
                    current.extend(found)
                elif not _comments_path(path):
                    bare_tracker = True
                logs.extend(parse_logs(path))
            else:
                current.extend(parse_tracker(path))
                logs.extend(parse_logs(path))
        history = self.runs(job["id"])
        previous = history[-1]["snapshot"] if history else []
        if previous_deck is None:
            for run in reversed(history):
                if str(run["output_path"]).lower().endswith(".pptx"):
                    previous_deck = run["output_path"]
                    break
        if bare_tracker and not current and previous_deck is None and not logs:
            return {
                "ok": False,
                "needs_input": True,
                "speech": "No progress data found. Which sheet has the percents?",
                "sent": False,
            }
        diff = diff_progress(previous, current, notes)
        version = len(history) + 1
        written = render_report(
            {
                **job,
                "confirmed": confirmed,
                "private": private,
                "narrator": narrator,
                "previous_deck": previous_deck,
                "previous_rows": previous,
                "images": images,
                "logs": logs,
                "data_date": week_data_date(job.get("schedule") or "", notes=notes),
                "status_date": status_date,
                "confirmed": confirmed,
                "preview": preview,
                "programme": programme,
            },
            diff,
            version=version,
        )
        if written.get("violations"):
            return {"ok": False, "saved": False, "violations": written["violations"], "speech": written["speech"], "sent": False}
        if written.get("needs_confirmation"):
            return {
                "ok": True,
                "needs_confirmation": True,
                "speech": written["speech"],
                "path": written.get("path"),
                "diff": written.get("diff") or [],
                "sent": False,
            }
        self._db.execute(
            "insert into job_runs values (?,?,?,?,?,?,?)",
            (uuid.uuid4().hex[:12], job["id"], datetime.utcnow().isoformat(), json.dumps(files), written["path"], written["summary"], json.dumps(current)),
        )
        self._db.commit()
        return {
            "ok": True,
            "needs_confirmation": False,
            "speech": written["speech"],
            "path": written["path"],
            "summary": written["summary"],
            "diff": written.get("diff") or [],
            "sent": False,
            "version": version,
        }

    def _view(self, row: sqlite3.Row) -> dict:
        runs = self.runs(row["id"])
        return {
            "id": row["id"],
            "name": row["name"],
            "instruction": row["instruction"],
            "template": json.loads(row["template"]),
            "input_types": json.loads(row["input_types"]),
            "schedule": row["schedule"],
            "output_format": row["output_format"],
            "output_folder": row["output_folder"],
            "corrections": json.loads(row["corrections"]),
            "created": row["created"],
            "update_procedure": row["update_procedure"] or "",
            "review_rules": json.loads(row["review_rules"] or "[]"),
            "naming": row["naming"] or "{name}-v{version}",
            "next_due": next_due({"schedule": row["schedule"]}, datetime.utcnow()).date().isoformat(),
            "history": [item["output_path"] for item in runs],
            "last_summary": runs[-1]["summary"] if runs else "",
        }
