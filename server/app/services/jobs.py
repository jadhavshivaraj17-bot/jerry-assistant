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


def _refused(text: str) -> str | None:
    return financial_refusal(text) or (FINANCIAL_REFUSAL if secret_kind(text) else None)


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
    if "xlsx" in lower or "spreadsheet" in lower or "excel" in lower:
        return "xlsx"
    if "pdf" in lower:
        return "pdf"
    return "docx"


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
    refused = _refused(sample_text)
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
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        xml = package.read("word/document.xml").decode("utf-8", errors="replace")
    text = re.sub(r"</w:p>", "\n", xml)
    text = re.sub(r"<[^>]+>", "", text)
    return text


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
    file = Path(path)
    data = file.read_bytes()
    suffix = file.suffix.lower()
    if suffix == ".docx":
        return _read_docx_text(data)
    if suffix == ".pdf":
        return _read_pdf_text(data)
    if suffix in {".xlsx", ".xlsm"}:
        rows = _read_xlsx_rows(data)
        return "\n".join(", ".join(f"{key}: {value}" for key, value in row.items()) for row in rows)
    return data.decode("utf-8", errors="replace")


def parse_tracker(path: str) -> list[dict]:
    file = Path(path)
    if file.suffix.lower() in {".xlsx", ".xlsm"}:
        rows = _read_xlsx_rows(file.read_bytes())
    else:
        with file.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
    activities = []
    for row in rows:
        lowered = {str(key).strip().lower(): value for key, value in row.items() if key}
        name = str(lowered.get("activity") or lowered.get("task") or lowered.get("name") or "").strip()
        if not name:
            continue
        activities.append(
            {
                "activity": name,
                "planned": _num(lowered.get("planned") or lowered.get("planned_pct")),
                "actual": _num(lowered.get("actual") or lowered.get("actual_pct") or lowered.get("percent")),
                "start": str(lowered.get("start") or lowered.get("start_date") or ""),
                "finish": str(lowered.get("finish") or lowered.get("finish_date") or ""),
            }
        )
    return activities


def _num(value) -> float:
    try:
        return float(str(value).replace("%", "").strip() or 0)
    except ValueError:
        return 0.0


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
    path = folder / f"{_slug(job['name'])}-v{version}.{ext}"
    if path.exists() and not job.get("confirmed"):
        return {"needs_confirmation": True, "path": str(path), "speech": f"{path.name} already exists. I will not overwrite it until you confirm.", "sent": False}
    if ext == "pdf":
        path.write_bytes(_pdf(title, blocks))
    elif ext == "xlsx":
        _write_xlsx(path, diff["activities"])
    else:
        path.write_bytes(_docx(title, blocks, diff["activities"]))
    summary = narrative["Summary"][:240]
    return {"needs_confirmation": False, "path": str(path), "summary": summary, "speech": summary, "sent": False, "sections": blocks}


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


_INPUTS = {"xlsx", "xer", "csv", "pdf", "docx", "image"}
_FORMATS = {"docx", "xlsx", "pdf"}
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


def validate_pack(payload: dict) -> list[str]:
    errors = []
    if not isinstance(payload, dict):
        return ["pack must be an object"]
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
    for job in payload["jobs"]:
        sample_text = []
        for relative in job["sample_files"]:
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
        saved.append(result["id"])
    return {"ok": True, "ids": saved, "count": len(saved), "speech": f"I learned {len(saved)} jobs. Nothing was sent.", "sent": False}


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
        refused = _refused(instruction) or _refused(json.dumps(template)) or _refused(update_procedure)
        if refused:
            return {"ok": False, "refused": True, "speech": refused, "sent": False}
        row_id = uuid.uuid4().hex[:12]
        self._db.execute(
            """insert into jobs
               (id, name, instruction, template, input_types, schedule, output_format, output_folder, corrections, created, update_procedure, review_rules, naming)
               values (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                row_id,
                name,
                instruction,
                json.dumps(template),
                json.dumps(input_types),
                schedule,
                output_format,
                output_folder,
                json.dumps(corrections or []),
                datetime.utcnow().isoformat(),
                update_procedure,
                json.dumps(review_rules or []),
                naming,
            ),
        )
        self._db.commit()
        speech = template.get("speech") or "I learned that report. I will not send it."
        return {"ok": True, "id": row_id, "speech": speech, "sent": False}

    def list_jobs(self) -> list[dict]:
        return [self._view(row) for row in self._db.execute("select * from jobs order by created")]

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

    def update(self, name: str, *, files: list[str], notes: str = "", confirmed: bool = False, private: bool = True, narrator=None) -> dict:
        job = self.find(name)
        if job is None:
            return {"ok": False, "speech": "I do not have that job yet.", "sent": False}
        refused = _refused(notes)
        if refused:
            return {"ok": False, "refused": True, "speech": refused, "sent": False}
        current: list[dict] = []
        for path in files:
            suffix = Path(path).suffix.lower()
            if suffix == ".xer":
                current.extend(parse_xer(path)["tasks"])
            else:
                current.extend(parse_tracker(path))
        history = self.runs(job["id"])
        previous = history[-1]["snapshot"] if history else []
        diff = diff_progress(previous, current, notes)
        version = len(history) + 1
        written = render_report({**job, "confirmed": confirmed, "private": private, "narrator": narrator}, diff, version=version)
        if written.get("needs_confirmation"):
            return {"ok": True, "needs_confirmation": True, "speech": written["speech"], "path": written["path"], "sent": False}
        self._db.execute(
            "insert into job_runs values (?,?,?,?,?,?,?)",
            (uuid.uuid4().hex[:12], job["id"], datetime.utcnow().isoformat(), json.dumps(files), written["path"], written["summary"], json.dumps(current)),
        )
        self._db.commit()
        return {"ok": True, "needs_confirmation": False, "speech": written["speech"], "path": written["path"], "summary": written["summary"], "sent": False, "version": version}

    def _view(self, row: sqlite3.Row) -> dict:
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
        }
