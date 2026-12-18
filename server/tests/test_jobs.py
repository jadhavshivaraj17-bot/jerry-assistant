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


def test_real_pack_shapes_deck_update_and_tracker_headers(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from openpyxl import Workbook
    from pptx import Presentation
    from pptx.util import Inches

    from app.api import jobs_api
    from app.main import create_app
    from app.services.decks import update_deck
    from app.settings import Settings

    pack = tmp_path / "incoming"
    samples = pack / "samples"
    samples.mkdir(parents=True)
    (samples / "deck-notes.md").write_text("# Summary\n# Progress\n", encoding="utf-8")
    (samples / "comments.md").write_text("Please change the photo on slide 4.\nThe crane looks old.\n", encoding="utf-8")
    payload = {
        "version": 1,
        "jobs": [
            {
                "name": "weekly deck",
                "instruction": ["Update the weekly deck.", "Keep the narrative short."],
                "template_sections": [{"title": "Summary"}, {"title": "Progress", "notes": "bars"}],
                "inputs": [{"name": "tracker", "format": "xlsx"}, {"name": "photos", "format": "image"}],
                "outputs": {"format": ["pptx", "pdf"], "naming": ["{name}-week-{version}", "spare"]},
                "schedule": "weekly friday",
                "update_procedure": ["Copy last week's deck.", "Replace the percentages."],
                "corrections": ["progress never reduced from last week"],
                "review_rules": ["planned % and S-curve plan line unchanged", "percentages must agree across slides"],
                "sample_files": ["samples/deck-notes.md", "samples/comments.md"],
            }
        ],
    }
    assert validate_pack(payload) == []
    job = payload["jobs"][0]
    assert job["outputs"]["format"] == "pptx"
    assert job["template_sections"] == ["Summary", "Progress"]
    assert job["inputs"] == ["xlsx", "image"]
    assert job["instruction"].startswith("Update the weekly deck.")
    (pack / "jobs-pack.json").write_text(json.dumps(payload), encoding="utf-8")
    store = JobStore(tmp_path / "data" / "jobs.sqlite")
    imported = import_pack(store, str(pack / "jobs-pack.json"), data_dir=str(tmp_path / "data"))
    taught = store.list_jobs()[0]
    assert imported["ok"] is True
    assert taught["output_format"] == "pptx"
    assert "Please change" not in taught["template"]["sections"]
    assert "crane" not in " ".join(taught["template"]["sections"]).lower()

    book = Workbook()
    comments = book.active
    comments.title = "Comments"
    comments.append(["Comment", "Author"])
    comments.append(["Please change the photo", "site"])
    sheet = book.create_sheet("Progress")
    sheet.append(["Weekly progress"])
    sheet.append(["Description", "Target %", "Progress %", "Zone", "Status"])
    sheet.append(["Structure", 40, 35, "Level 2", "Open"])
    tracker = tmp_path / "tracker.xlsx"
    book.save(tracker)
    parsed = parse_tracker(str(tracker))
    assert parsed[0]["activity"] == "Structure"
    assert parsed[0]["planned"] == 40 and parsed[0]["actual"] == 35
    assert parsed[0]["floor"] == "Level 2" and parsed[0]["status"] == "Open"
    assert parse_tracker(str(samples / "comments.md")) == []

    source = tmp_path / "week12.pptx"
    deck = Presentation()
    blank = deck.slide_layouts[6]
    first = deck.slides.add_slide(blank)
    first.shapes.add_textbox(Inches(0.5), Inches(0.4), Inches(8), Inches(1.5)).text_frame.text = "Report No. 12\nData date: 11 Dec 2026\nStructure actual 35%"
    first.shapes.add_textbox(Inches(0.5), Inches(2), Inches(4), Inches(0.5)).text_frame.text = "Planned 40%"
    second = deck.slides.add_slide(blank)
    table = second.shapes.add_table(2, 3, Inches(0.5), Inches(0.5), Inches(8), Inches(1)).table
    table.cell(0, 0).text = "Activity"
    table.cell(0, 1).text = "Planned"
    table.cell(0, 2).text = "Actual"
    table.cell(1, 0).text = "Structure"
    table.cell(1, 1).text = "40"
    table.cell(1, 2).text = "35"
    second.shapes.add_textbox(Inches(0.5), Inches(2), Inches(8), Inches(0.6)).text_frame.text = "Look-ahead: Services"
    second.shapes.add_textbox(Inches(0.5), Inches(3), Inches(2), Inches(0.4)).text_frame.text = "[photo]"
    third = deck.slides.add_slide(blank)
    third.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(6), Inches(0.5)).text_frame.text = "Safety moment stays"
    deck.save(source)
    photo = tmp_path / "site.png"
    photo.write_bytes(
        bytes.fromhex(
            "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c4944415408d763f8ffff3f0005fe02fe0dc9a2a40000000049454e44ae426082"
        )
    )
    rules = ["progress never reduced from last week", "planned % and S-curve plan line unchanged", "percentages must agree across slides"]
    previous = [{"activity": "Structure", "planned": 40, "actual": 35}]
    current = [{"activity": "Structure", "planned": 40, "actual": 55, "previous": 35, "delta": 20}]
    dest = tmp_path / "out" / "weekly-deck-v13.pptx"
    saved = update_deck(str(source), dest, activities=current, previous=previous, lookahead="Finishes", rules=rules, images=[str(photo)], data_date="18 Dec 2026")
    assert saved["saved"] is True and saved["violations"] == []
    opened = Presentation(str(dest))
    texts = []
    for slide in opened.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                texts.append(shape.text_frame.text)
    joined = "\n".join(texts)
    assert "Report No. 13" in joined
    assert "18 Dec 2026" in joined
    assert "55%" in joined and "35%" not in joined
    assert "Planned 40%" in joined
    assert "Look-ahead: Finishes" in joined
    assert "Safety moment stays" in joined
    assert "[photo]" not in joined
    assert any(shape.shape_type is not None and shape.shape_type == 13 for slide in opened.slides for shape in slide.shapes)
    dropped = update_deck(
        str(source),
        tmp_path / "out" / "dropped.pptx",
        activities=[{"activity": "Structure", "planned": 40, "actual": 10}],
        previous=previous,
        lookahead="none",
        rules=rules,
    )
    assert dropped["saved"] is False
    assert any("reduced" in item for item in dropped["violations"])
    assert not (tmp_path / "out" / "dropped.pptx").exists()

    monkeypatch.setenv("JERRY_JOBS_PATH", str(tmp_path / "api" / "jobs.sqlite"))
    monkeypatch.setenv("JERRY_DATA_DIR", str(tmp_path / "api"))
    jobs_api._store = None
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'api.db'}"))
    with TestClient(app) as client:
        missing = client.post("/api/assistant/jobs/import", json={"path": str(tmp_path / "missing.json")})
    assert missing.status_code == 400
    assert missing.json()["ok"] is False
    assert missing.json()["sent"] is False
    jobs_api._store = None
    store.close()


def test_reminder_names_the_job_on_its_weekday():
    from app.services.jobs import reminder

    job = {"name": "weekly progress", "schedule": "weekly friday"}
    assert reminder(job, datetime(2026, 12, 18, 9)) == "weekly progress is due. Any updates?"
    assert reminder(job, datetime(2026, 12, 17, 9)) is None
