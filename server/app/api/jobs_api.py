"""Weekly report jobs. Files stay on this machine. Nothing is sent."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.services.jobs import JobStore, import_pack, learn_template, output_format_of, parse_job_command, read_sample, reminder
from datetime import datetime

router = APIRouter(prefix="/api/assistant/jobs")
_store: JobStore | None = None


def store() -> JobStore:
    global _store
    if _store is None:
        path = os.environ.get("JERRY_JOBS_PATH") or str(Path(os.environ.get("JERRY_DATA_DIR") or ".jerry") / "jobs.sqlite")
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        _store = JobStore(path)
    return _store


class TeachIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    instruction: str
    sample_path: str = ""
    output_folder: str = ""


class UpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    files: list[str] = Field(default_factory=list)
    notes: str = ""
    confirmed: bool = False
    preview: bool = False
    private: bool = True


class CorrectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = ""
    note: str


class PackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str


@router.get("")
def list_jobs() -> dict:
    jobs = store().list_jobs()
    return {"jobs": jobs, "sent": False}


@router.post("/teach")
def teach(body: TeachIn) -> dict:
    sample = read_sample(body.sample_path) if body.sample_path else body.instruction
    template = learn_template(sample)
    if template.get("refused"):
        return {"ok": False, "refused": True, "speech": template["speech"], "sent": False}
    folder = body.output_folder or str(Path(store().path).parent / "reports" / body.name)
    command = parse_job_command(body.instruction) or {}
    return store().teach(
        name=body.name.strip() or command.get("name") or "weekly report",
        instruction=body.instruction,
        template=template,
        schedule=command.get("schedule") or "weekly friday",
        output_format=output_format_of(f"{body.instruction}\n{sample}"),
        output_folder=folder,
        input_types=["xlsx", "xer", "csv", "pdf", "docx", "pptx", "image"],
    )


@router.post("/update")
def update(body: UpdateIn) -> dict:
    return store().update(
        body.name,
        files=body.files,
        notes=body.notes,
        confirmed=body.confirmed,
        preview=body.preview,
        private=body.private,
    )


@router.post("/correct")
def correct(body: CorrectIn) -> dict:
    return store().correct(body.name, body.note)


@router.post("/import")
def import_jobs(body: PackIn):
    data = os.environ.get("JERRY_DATA_DIR") or str(Path(store().path).parent)
    try:
        result = import_pack(store(), body.path, data_dir=data)
    except Exception as exc:
        result = {"ok": False, "errors": [exc.__class__.__name__], "sent": False}
    if not result.get("ok"):
        return JSONResponse(result, status_code=400)
    return result


@router.get("/due")
def due() -> dict:
    now = datetime.utcnow()
    lines = [line for job in store().list_jobs() if (line := reminder(job, now))]
    return {"reminders": lines, "sent": False}
