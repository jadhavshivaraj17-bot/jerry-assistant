import json
import socket
from datetime import datetime
from pathlib import Path

from app.services.jobs import JobStore, diff_progress, import_pack, learn_template, parse_tracker, parse_xer, validate_pack


def _tracker(path: Path, rows: list[tuple]) -> None:
    lines = ["activity,planned,actual,start,finish"]
    lines.extend(",".join(map(str, row)) for row in rows)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _xer(path: Path, percent: str, finish: str) -> None:
    path.write_text(
        "\n".join(
            [
                "%T\tTASK",
                "%F\ttask_id\ttask_code\ttask_name\tphys_complete_pct\ttarget_end_date\ttotal_float_hr_cnt",
                f"%R\t1\tS1\tStructure\t{percent}\t{finish}\t16",
                "%T\tTASKPRED",
                "%F\ttask_id\tpred_task_id\tpred_type",
                "%R\t1\t\tPR_FS",
                "%T\tPROJWBS",
                "%F\twbs_id\twbs_name\tparent_wbs_id",
                "%R\t10\tStructure\t",
            ]
        ),
        encoding="utf-8",
    )


def test_week_two_carries_forward_and_never_sends(tmp_path, monkeypatch):
    def blocked(*_args, **_kwargs):
        raise AssertionError("network send")

    monkeypatch.setattr(socket, "create_connection", blocked)
    week1 = tmp_path / "week1.csv"
    week2 = tmp_path / "week2.csv"
    _tracker(week1, [("Structure", 40, 35, "2026-01-01", "2026-01-20"), ("Services", 20, 10, "2026-01-05", "2026-02-01")])
    _tracker(week2, [("Structure", 60, 55, "2026-01-01", "2026-01-20"), ("Services", 40, 15, "2026-01-05", "2026-02-10")])
    sample = tmp_path / "sample.md"
    sample.write_text("# Summary\n# Progress\n# Delays and risks\n# Look-ahead\n", encoding="utf-8")
    template = learn_template(sample.read_text(encoding="utf-8"))
    store = JobStore(tmp_path / "jobs.sqlite")
    taught = store.teach(
        name="weekly progress",
        instruction="Every Friday prepare the weekly progress report like the sample.",
        template=template,
        schedule="weekly friday",
        output_format="docx",
        output_folder=str(tmp_path / "out"),
        input_types=["csv", "xer"],
    )
    assert taught["sent"] is False
    first = store.update("weekly progress", files=[str(week1)], notes="Structure level done.", private=True)
    second = store.update("weekly progress", files=[str(week2)], notes="Services slipped three days.", private=True)
    store.close()
    assert first["sent"] is False and second["sent"] is False
    body = Path(second["path"]).read_text(encoding="utf-8", errors="replace")
    if body.startswith("PK"):
        import zipfile

        body = zipfile.ZipFile(second["path"]).read("word/document.xml").decode()
    assert "Structure" in body and "55" in body and "35" in body
    assert "Services" in body and "2026-02-10" in body
    parsed = parse_xer(str(tmp_path / "plan.xer")) if False else None
    _xer(tmp_path / "plan.xer", "55", "2026-02-10")
    xer = parse_xer(str(tmp_path / "plan.xer"))
    assert xer["tasks"][0]["actual"] == 55
    assert xer["tasks"][0]["float"] == 16
    assert xer["wbs"][0]["name"] == "Structure"
    diff = diff_progress(parse_tracker(str(week1)), parse_tracker(str(week2)))
    assert diff["activities"][0]["previous"] == 35
    assert diff["slipped"][0]["activity"] == "Services"
    assert parsed is None


def test_import_job_pack_validates_and_stays_local(tmp_path):
    pack = tmp_path / "incoming"
    samples = pack / "samples"
    samples.mkdir(parents=True)
    (samples / "sample.md").write_text("# Summary\n# Progress\n# Delays and risks\n", encoding="utf-8")
    payload = {
        "version": 1,
        "jobs": [
            {
                "name": "weekly progress",
                "instruction": "Every Friday prepare the weekly progress report from the tracker.",
                "template_sections": ["Summary", "Progress", "Delays and risks", "Look-ahead"],
                "inputs": ["xlsx", "xer", "csv", "pdf", "docx", "image"],
                "outputs": {"format": "docx", "naming": "{name}-v{version}"},
                "schedule": "weekly friday",
                "update_procedure": "Diff the new tracker against the previous run and carry the prior actuals forward.",
                "corrections": ["make delays section shorter"],
                "review_rules": ["Mark uncertain dates with a check note."],
                "sample_files": ["samples/sample.md"],
            }
        ],
    }
    (pack / "jobs-pack.json").write_text(json.dumps(payload), encoding="utf-8")
    store = JobStore(tmp_path / "data" / "jobs.sqlite")
    imported = import_pack(store, str(pack / "jobs-pack.json"), data_dir=str(tmp_path / "data"))
    jobs = store.list_jobs()
    store.close()
    assert imported["ok"] is True and imported["sent"] is False
    assert jobs[0]["name"] == "weekly progress"
    assert jobs[0]["corrections"] == ["make delays section shorter"]
    assert jobs[0]["review_rules"] == ["Mark uncertain dates with a check note."]
    assert str(tmp_path / "data") in jobs[0]["output_folder"]
    assert jobs[0]["output_folder"].endswith("weekly-progress")
    bad = dict(payload)
    bad["jobs"] = [{**payload["jobs"][0], "outputs": {"format": "email", "naming": "x"}}]
    assert validate_pack(bad)
    payroll = dict(payload)
    payroll["jobs"] = [{**payload["jobs"][0], "instruction": "Include the payroll summary."}]
    assert any("financial" in item for item in validate_pack(payroll))


def test_reminder_names_the_job_on_its_weekday():
    from app.services.jobs import reminder

    job = {"name": "weekly progress", "schedule": "weekly friday"}
    assert reminder(job, datetime(2026, 12, 18, 9)) == "weekly progress is due. Any updates?"
    assert reminder(job, datetime(2026, 12, 17, 9)) is None
