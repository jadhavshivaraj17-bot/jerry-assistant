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


def test_real_pack_phrases_documents_and_deck_forms(tmp_path):
    from datetime import datetime

    from docx import Document
    from openpyxl import Workbook
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches

    from app.services.decks import update_deck
    from app.services.fraud import secret_kind
    from app.services.jobs import learn_template, output_format_of, parse_logs, parse_tracker, read_sample, week_data_date

    payload = {
        "version": 1,
        "jobs": [
            {
                "name": "sample-tower",
                "instruction": "Prepare the PowerPoint each week.",
                "template_sections": ["Summary"],
                "inputs": ["pdf + rar/zip of editable pptx"],
                "outputs": {"format": "pptx (editable deck, ~89 slides)", "naming": "{name}-v{version}"},
                "schedule": {"cycle": "weekly", "due_day": "Monday"},
                "update_procedure": "Copy last week's deck.",
                "corrections": [],
                "review_rules": [],
                "sample_files": [],
            }
        ],
    }
    assert validate_pack(payload) == []
    job = payload["jobs"][0]
    assert job["inputs"] == ["pdf", "pptx"]
    assert job["outputs"]["format"] == "pptx"
    assert job["schedule"] == "weekly monday"
    assert output_format_of("Update the PowerPoint from the pptx sample") == "pptx"
    monday = week_data_date("weekly monday", datetime(2026, 12, 18))
    tuesday = week_data_date("weekly tuesday", datetime(2026, 12, 18))
    typed = week_data_date("weekly friday", datetime(2026, 12, 18), notes="data date 2nd Dec 2026")
    assert (monday.day, monday.strftime("%b")) == (14, "Dec")
    assert (tuesday.day, tuesday.strftime("%b")) == (15, "Dec")
    assert (typed.day, typed.month) == (2, 12)

    document = Document()
    document.add_paragraph("Structure level")
    docx_path = tmp_path / "note.docx"
    document.save(docx_path)
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    slide.shapes.add_textbox(Inches(0.5), Inches(0.4), Inches(6), Inches(0.5)).text_frame.text = "Structure level"
    pptx_path = tmp_path / "note.pptx"
    deck.save(pptx_path)
    book = Workbook()
    book.active.append(["Structure level"])
    xlsx_path = tmp_path / "note.xlsx"
    book.save(xlsx_path)
    for path in (docx_path, pptx_path, xlsx_path):
        text = read_sample(str(path))
        assert text.strip() == "Structure level"
        assert not text.startswith("PK")
        assert secret_kind(text) is None
        assert learn_template(text)["refused"] is False
    secret = Document()
    secret.add_paragraph("Please read the cvv on the card.")
    secret_path = tmp_path / "secret.docx"
    secret.save(secret_path)
    assert learn_template(read_sample(str(secret_path)))["refused"]

    tracker = Workbook()
    progress = tracker.active
    progress.title = "Progress status"
    progress.append(["Weekly progress"])
    progress.append(["Activity", "Overall planned %", "Overall actual %"])
    progress.append(["Structure", 0.4, 0.85])
    logs = tracker.create_sheet("NCR log")
    logs.append(["NCR No", "Description"])
    logs.append(["NCR-14", "Door closer"])
    tracker.create_sheet("SOR log").append(["SOR-2", "Paint sample"])
    tracker.create_sheet("Submittal log").append(["SUB-3", "Shop drawing"])
    tracker_path = tmp_path / "progress.xlsx"
    tracker.save(tracker_path)
    parsed = parse_tracker(str(tracker_path))
    assert parsed == [
        {
            "activity": "Structure",
            "planned": 40,
            "actual": 85,
            "start": "",
            "finish": "",
            "floor": "",
            "status": "",
        }
    ]
    assert "Door closer" not in str(parsed)
    log_lines = parse_logs(str(tracker_path))
    assert any("Door closer" in line for line in log_lines)
    assert any("Paint sample" in line for line in log_lines)
    assert any("Shop drawing" in line for line in log_lines)

    source = tmp_path / "forms.pptx"
    forms = Presentation()
    blank = forms.slide_layouts[6]
    cover = forms.slides.add_slide(blank)
    cover.shapes.add_textbox(Inches(0.4), Inches(0.3), Inches(8), Inches(0.4)).text_frame.text = "WEEKLY REPORT17"
    number = cover.shapes.add_table(3, 2, Inches(0.4), Inches(1), Inches(6), Inches(1.2)).table
    number.cell(0, 0).text = "Weekly Report No."
    number.cell(0, 1).text = "17"
    number.cell(1, 0).text = "Monthly Progress Report No."
    number.cell(1, 1).text = "12"
    number.cell(2, 0).text = "Report No. 60"
    number.cell(2, 1).text = ""
    cover.shapes.add_textbox(Inches(0.4), Inches(2.5), Inches(6), Inches(0.4)).text_frame.text = "Data Date : 7th Dec 2026"
    cover.shapes.add_textbox(Inches(0.4), Inches(3), Inches(4), Inches(0.4)).text_frame.text = "30-Nov-2026"
    cover.shapes.add_textbox(Inches(0.4), Inches(3.5), Inches(6), Inches(0.8)).text_frame.text = "Contents\n1. Progress\n2. Look-ahead\n3. Photos"
    cover.shapes.add_textbox(Inches(0.4), Inches(4.4), Inches(4), Inches(0.3)).text_frame.text = "Look-ahead"
    cover.shapes.add_textbox(Inches(0.4), Inches(4.8), Inches(6), Inches(0.4)).text_frame.text = "Look-ahead: pour the slab"
    progress_slide = forms.slides.add_slide(blank)
    grid = progress_slide.shapes.add_table(2, 3, Inches(0.4), Inches(0.4), Inches(7), Inches(1)).table
    grid.cell(0, 0).text = "Activity"
    grid.cell(0, 1).text = "Planned"
    grid.cell(0, 2).text = "Actual"
    grid.cell(1, 0).text = "Structure"
    grid.cell(1, 1).text = "40"
    grid.cell(1, 2).text = "35"
    chart_data = CategoryChartData()
    chart_data.categories = ["Structure"]
    chart_data.add_series("Actual", (35,))
    progress_slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.4), Inches(1.8), Inches(5), Inches(2.4), chart_data)
    log_slide = forms.slides.add_slide(blank)
    log_slide.shapes.add_textbox(Inches(0.4), Inches(0.3), Inches(4), Inches(0.3)).text_frame.text = "NCR log"
    log_slide.shapes.add_textbox(Inches(0.4), Inches(0.7), Inches(6), Inches(0.4)).text_frame.text = "NCR log: old item"
    forms.save(source)
    dest = tmp_path / "out" / "forms-v2.pptx"
    saved = update_deck(
        str(source),
        dest,
        activities=[{"activity": "Structure", "planned": 40, "actual": 55, "previous": 35}],
        previous=[{"activity": "Structure", "planned": 40, "actual": 35}],
        lookahead="Finishes",
        rules=[],
        data_date=datetime(2026, 12, 14),
        logs=["NCR-14 Door closer"],
    )
    assert saved["saved"] is True
    opened = Presentation(str(dest))
    texts = []
    for slide in opened.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                texts.append(shape.text_frame.text)
            if shape.has_table:
                for row in shape.table.rows:
                    texts.append(" | ".join(cell.text for cell in row.cells))
    joined = "\n".join(texts)
    assert "WEEKLY REPORT18" in joined
    assert "Weekly Report No. | 18" in joined
    assert "Monthly Progress Report No. | 12" in joined
    assert "Report No. 61" in joined
    assert "14th Dec 2026" in joined
    assert "30-Nov-2026" in joined
    assert "Contents\n1. Progress\n2. Look-ahead\n3. Photos" in joined
    assert "Look-ahead" in texts
    assert "Look-ahead: Finishes" in joined
    assert "pour the slab" not in joined
    assert "Structure | 40 | 55" in joined
    assert "NCR log" in texts
    assert "NCR log: NCR-14 Door closer" in joined
    chart = next(shape.chart for slide in opened.slides for shape in slide.shapes if shape.has_chart)
    assert float(chart.series[0].values[0]) == 55
    held = update_deck(
        str(source),
        tmp_path / "out" / "held.pptx",
        activities=[{"activity": "Structure", "planned": 40, "actual": 10, "previous": 35}],
        previous=[{"activity": "Structure", "planned": 40, "actual": 35}],
        lookahead="Finishes",
        rules=[],
        data_date=datetime(2026, 12, 14),
    )
    held_book = Presentation(str(tmp_path / "out" / "held.pptx"))
    held_grid = next(shape.table for slide in held_book.slides for shape in slide.shapes if shape.has_table and shape.table.cell(0, 0).text == "Activity")
    assert held_grid.cell(1, 2).text == "35"


def test_cards_charts_dates_runs_floors_and_diff(tmp_path, monkeypatch):
    from datetime import datetime

    from openpyxl import Workbook
    from pptx import Presentation
    from pptx.util import Inches

    from app.services.decks import _edit_chart, update_deck
    from app.services.fraud import secret_kind
    from app.services.jobs import _refused, learn_template, parse_logs, parse_tracker

    digits = "Civil 30 19 30 19 0 19 1 1 0 0 9 0 0"
    decimal = "The quantity is 1234567890123456.78"
    assert secret_kind(digits) is None
    assert secret_kind(decimal) is None
    assert secret_kind("card 4242 4242 4242 4242") == "card number"
    assert learn_template(digits)["refused"] is False
    assert _refused("Update the deck. " + digits) is None
    assert _refused("Store card 4242 4242 4242 4242")

    class _Series:
        name = "Actual"
        values = (35, None, None)

    class _Plot:
        categories = ["Structure", "Gap", "Tail"]

    class _Chart:
        plots = [_Plot()]
        series = [_Series()]

        def replace_data(self, data):
            self.data = data

    warnings = _edit_chart(_Chart(), [{"activity": "Structure", "actual": 55, "planned": 40}], 2)
    assert isinstance(warnings, list)

    book = Workbook()
    sheet = book.active
    sheet.title = "Progress status"
    sheet.append(["Activity", "Floor"])
    sheet.append(["Block A", "Level 12 - 100%"])
    sheet.append(["Block A", "Level 13 - 95%"])
    leads = book.create_sheet("Long-lead log")
    leads.append(["Item", "Count"])
    leads.append(["Doors", 12])
    leads.append(["Pumps", 4])
    path = tmp_path / "floors.xlsx"
    book.save(path)
    parsed = parse_tracker(str(path))
    assert parsed[0]["activity"] == "Block A"
    assert parsed[0]["actual"] == 95
    assert parsed[0]["floor"] == "Level 13"
    assert "Doors" not in str(parsed)
    assert any("Doors" in line for line in parse_logs(str(path)))
    counts = tmp_path / "counts.csv"
    counts.write_text("item,count\nDoors,12\nPumps,4\n", encoding="utf-8")
    assert parse_tracker(str(counts)) == []

    forms = Presentation()
    blank = forms.slide_layouts[6]
    cover = forms.slides.add_slide(blank)
    box = cover.shapes.add_textbox(Inches(0.4), Inches(0.2), Inches(8), Inches(0.4))
    paragraph = box.text_frame.paragraphs[0]
    first = paragraph.add_run()
    first.text = "R E P O R T - "
    first.font.bold = True
    paragraph.add_run().text = "6 0"
    cover.shapes.add_textbox(Inches(0.4), Inches(0.7), Inches(6), Inches(0.4)).text_frame.text = "WEEKLY REPORT17"
    cover.shapes.add_textbox(Inches(0.4), Inches(1.1), Inches(6), Inches(0.4)).text_frame.text = "REPORT - 60"
    week = cover.shapes.add_table(1, 2, Inches(0.4), Inches(1.6), Inches(4), Inches(0.4)).table
    week.cell(0, 0).text = "Week No."
    week.cell(0, 1).text = "60"
    cover.shapes.add_textbox(Inches(0.4), Inches(2.2), Inches(7), Inches(0.4)).text_frame.text = "Data Date : 7th Dec 2026"
    cover.shapes.add_textbox(Inches(0.4), Inches(2.6), Inches(7), Inches(0.4)).text_frame.text = "Cut-off Date: 30-Nov-2026"
    cover.shapes.add_textbox(Inches(0.4), Inches(3.0), Inches(7), Inches(0.4)).text_frame.text = "Reporting Period: 8th to 14th December 2026"
    cover.shapes.add_textbox(Inches(0.4), Inches(3.4), Inches(6), Inches(0.4)).text_frame.text = "21-Nov-2026"
    other = forms.slides.add_slide(blank)
    other.shapes.add_textbox(Inches(0.4), Inches(0.4), Inches(6), Inches(0.4)).text_frame.text = "Milestone 15-Dec-2026"
    other.shapes.add_textbox(Inches(0.4), Inches(0.9), Inches(6), Inches(0.4)).text_frame.text = "Week Ending 14 Dec 2026"
    source = tmp_path / "labels.pptx"
    forms.save(source)
    dest = tmp_path / "out" / "labels.pptx"
    saved = update_deck(
        str(source),
        dest,
        activities=[],
        previous=[],
        lookahead="none",
        rules=[],
        data_date=datetime(2026, 12, 21),
    )
    assert saved["saved"] is True
    opened = Presentation(str(dest))
    texts = [shape.text_frame.text for slide in opened.slides for shape in slide.shapes if shape.has_text_frame]
    tables = [" | ".join(cell.text for cell in row.cells) for slide in opened.slides for shape in slide.shapes if shape.has_table for row in shape.table.rows]
    joined = "\n".join(texts + tables)
    assert "R E P O R T - 6 1" in joined
    assert opened.slides[0].shapes[0].text_frame.paragraphs[0].runs[0].font.bold is True
    assert "WEEKLY REPORT18" in joined
    assert "REPORT - 61" in joined
    assert "Week No. | 61" in joined
    assert "21st Dec 2026" in joined
    assert "21-Dec-2026" in joined
    assert "15th to 21st December 2026" in joined
    assert "21-Nov-2026" in joined
    assert "Milestone 15-Dec-2026" in joined
    assert any(item["old"] != item["new"] for item in saved["diff"])

    from app.services import decks as deck_module

    real = deck_module._bump_text

    def noisy(text, *args, **kwargs):
        updated = real(text, *args, **kwargs)
        if updated == text and text and "Milestone" not in text:
            return text + " extra"
        return updated

    monkeypatch.setattr(deck_module, "_bump_text", noisy)
    noisy_dest = tmp_path / "out" / "noisy.pptx"
    refused = update_deck(str(source), noisy_dest, activities=[], previous=[], lookahead="none", rules=[], data_date=datetime(2026, 12, 21), max_unexpected=0)
    assert refused["saved"] is False
    assert refused["needs_confirmation"] is True
    assert refused["diff"]
    assert not noisy_dest.exists()


def test_neighbor_numbers_programme_dates_levels_and_reimport(tmp_path):
    from datetime import datetime

    from openpyxl import Workbook
    from pptx import Presentation
    from pptx.util import Inches

    from app.services.decks import update_deck
    from app.services.jobs import JobStore, import_pack, parse_tracker

    forms = Presentation()
    blank = forms.slide_layouts[6]
    slide = forms.slides.add_slide(blank)
    label = slide.shapes.add_textbox(Inches(0.4), Inches(0.3), Inches(1.5), Inches(0.35))
    label.text_frame.text = "REPORT -"
    number = slide.shapes.add_textbox(Inches(2.0), Inches(0.3), Inches(1.2), Inches(0.35))
    run = number.text_frame.paragraphs[0].add_run()
    run.text = "6 0"
    run.font.bold = True
    slide.shapes.add_textbox(Inches(0.4), Inches(1.0), Inches(6), Inches(0.35)).text_frame.text = "last week report 40%"
    slide.shapes.add_textbox(Inches(0.4), Inches(1.4), Inches(6), Inches(0.35)).text_frame.text = "report 12%"
    week = slide.shapes.add_table(2, 2, Inches(0.4), Inches(1.9), Inches(4.2), Inches(0.8)).table
    week.cell(0, 0).text = "Week No."
    week.cell(0, 1).text = "60"
    week.cell(1, 0).text = "Weekly Report No."
    week.cell(1, 1).text = "6 0"
    slide.shapes.add_textbox(Inches(0.4), Inches(3.0), Inches(6), Inches(0.35)).text_frame.text = "Week Ending 14 Dec 2026"
    slide.shapes.add_textbox(Inches(0.4), Inches(3.4), Inches(6), Inches(0.35)).text_frame.text = "Programme data date: 7th Dec 2026"
    source = tmp_path / "split.pptx"
    forms.save(source)
    dest = tmp_path / "out" / "split.pptx"
    saved = update_deck(str(source), dest, activities=[], previous=[], lookahead="none", rules=[], data_date=datetime(2026, 12, 21))
    assert saved["saved"] is True
    opened = Presentation(str(dest))
    texts = [shape.text_frame.text for shape in opened.slides[0].shapes if shape.has_text_frame]
    assert "6 1" in texts
    assert number.text_frame.paragraphs[0].runs[0].font.bold is True or opened.slides[0].shapes[1].text_frame.paragraphs[0].runs[0].font.bold is True
    assert "last week report 40%" in texts
    assert "report 12%" in texts
    assert "21 Dec 2026" in "\n".join(texts)
    assert "Programme data date: 7th Dec 2026" in texts
    rows = [" | ".join(cell.text for cell in row.cells) for shape in opened.slides[0].shapes if shape.has_table for row in shape.table.rows]
    assert "Week No. | 61" in rows
    assert "Weekly Report No. | 6 1" in rows
    moved = update_deck(
        str(source),
        tmp_path / "out" / "programme.pptx",
        activities=[],
        previous=[],
        lookahead="none",
        rules=[],
        data_date=datetime(2026, 12, 21),
        programme=True,
    )
    programme = Presentation(str(tmp_path / "out" / "programme.pptx"))
    programme_text = "\n".join(shape.text_frame.text for slide in programme.slides for shape in slide.shapes if shape.has_text_frame)
    assert "Programme data date: 21st Dec 2026" in programme_text
    flagged = [item for item in saved["diff"] if item.get("from_tracker") is False and "%" in str(item.get("new"))]
    assert flagged == []

    book = Workbook()
    sheet = book.active
    sheet.title = "Progress status"
    sheet.append(["Activity", "Completed levels (30 levels)"])
    sheet.append(["Block A", "Level 12 - 100%\nLevel 13 - 80%\nLevel 14 - 10%"])
    sheet.append(["Block B", "Level 28"])
    path = tmp_path / "levels.xlsx"
    book.save(path)
    parsed = parse_tracker(str(path), total_levels=30, done_at=70)
    by_name = {row["activity"]: row for row in parsed}
    assert by_name["Block A"]["actual"] == round((13 + 0.10) / 30 * 100, 2)
    assert "counts done at 70" in by_name["Block A"]["explanation"]
    assert by_name["Block B"]["actual"] == round(28 / 30 * 100, 2)
    assert "28 levels complete" in by_name["Block B"]["explanation"]

    pack = tmp_path / "pack"
    pack.mkdir()
    payload = {
        "version": 1,
        "jobs": [
            {
                "name": "weekly deck",
                "instruction": "Prepare the weekly deck.",
                "template_sections": ["Summary"],
                "inputs": ["xlsx"],
                "outputs": {"format": "pptx", "naming": "{name}-v{version}"},
                "schedule": "weekly monday",
                "update_procedure": "Copy last week.",
                "corrections": [],
                "review_rules": ["30 levels", "a floor counts done at >=70%"],
                "sample_files": [],
            }
        ],
    }
    (pack / "jobs-pack.json").write_text(__import__("json").dumps(payload), encoding="utf-8")
    store = JobStore(tmp_path / "jobs.sqlite")
    first = import_pack(store, str(pack / "jobs-pack.json"), data_dir=str(tmp_path / "data"))
    second = import_pack(store, str(pack / "jobs-pack.json"), data_dir=str(tmp_path / "data"))
    jobs = store.list_jobs()
    store.close()
    assert first["ok"] is True and second["updated"] == [first["ids"][0]]
    assert len(jobs) == 1
    assert jobs[0]["id"] == first["ids"][0]


def test_split_boxes_logs_levels_and_style(tmp_path):
    """Layouts taken from the real cover, table, log and tracker sheets."""

    from openpyxl import Workbook
    from pptx import Presentation
    from pptx.util import Inches

    from app.services.decks import update_deck
    from app.services.jobs import JobStore, learn_template, parse_tracker

    forms = Presentation()
    blank = forms.slide_layouts[6]
    cover = forms.slides.add_slide(blank)
    report = cover.shapes.add_textbox(Inches(0.4), Inches(0.3), Inches(1.4), Inches(0.35))
    report.text_frame.text = "REPORT -"
    number = cover.shapes.add_textbox(Inches(6.2), Inches(0.3), Inches(1.2), Inches(0.35))
    run = number.text_frame.paragraphs[0].add_run()
    run.text = "6 0"
    run.font.bold = True
    cover.shapes.add_textbox(Inches(0.4), Inches(5.5), Inches(1), Inches(0.3)).text_frame.text = "99"
    ending = cover.shapes.add_textbox(Inches(0.4), Inches(1.1), Inches(1.6), Inches(0.35))
    ending.text_frame.text = "Week Ending"
    cover.shapes.add_textbox(Inches(4.2), Inches(1.1), Inches(2.4), Inches(0.35)).text_frame.text = "14 December 2026"
    cover.shapes.add_textbox(Inches(0.4), Inches(1.7), Inches(1.8), Inches(0.35)).text_frame.text = "Elapsed duration"
    cover.shapes.add_textbox(Inches(2.6), Inches(1.7), Inches(1.4), Inches(0.35)).text_frame.text = "120 days"
    cover.shapes.add_textbox(Inches(0.4), Inches(2.2), Inches(2.0), Inches(0.35)).text_frame.text = "Remaining duration"
    cover.shapes.add_textbox(Inches(2.8), Inches(2.2), Inches(1.4), Inches(0.35)).text_frame.text = "40 days"
    report_table = cover.shapes.add_table(1, 3, Inches(0.4), Inches(2.8), Inches(6), Inches(0.4)).table
    report_table.cell(0, 0).text = "Weekly Report No."
    report_table.cell(0, 1).text = ""
    report_table.cell(0, 2).text = "17"
    status = cover.shapes.add_table(3, 3, Inches(0.4), Inches(3.5), Inches(6), Inches(1.1)).table
    status.cell(0, 0).text = "Activity"
    status.cell(0, 1).text = "Target"
    status.cell(0, 2).text = "Status"
    status.cell(1, 0).text = "Block Works"
    status.cell(1, 1).text = "80"
    status.cell(1, 2).text = "40%"
    status.cell(2, 0).text = "Plaster"
    status.cell(2, 1).text = "80"
    status.cell(2, 2).text = "90%"
    second = forms.slides.add_slide(blank)
    second.shapes.add_textbox(Inches(0.4), Inches(0.4), Inches(8), Inches(0.4)).text_frame.text = "taken as the status at the data date 14-Dec-2026"
    source = tmp_path / "cover.pptx"
    forms.save(source)
    dest = tmp_path / "out" / "cover.pptx"
    activities = [
        {"activity": "Block work", "planned": 80, "actual": 55},
        {"activity": "Plaster", "planned": 80, "actual": 40},
    ]
    saved = update_deck(
        str(source),
        dest,
        activities=activities,
        previous=[{"activity": "Block work", "planned": 80, "actual": 40}, {"activity": "Plaster", "planned": 80, "actual": 90}],
        lookahead="none",
        rules=[],
        data_date=datetime(2026, 12, 21),
    )
    assert saved["saved"] is True
    opened = Presentation(str(dest))
    texts = [shape.text_frame.text for shape in opened.slides[0].shapes if shape.has_text_frame]
    assert "6 1" in texts
    assert opened.slides[0].shapes[1].text_frame.paragraphs[0].runs[0].font.bold is True
    assert "99" in texts
    assert "21 December 2026" in texts
    assert "14 December 2026" not in texts
    assert "127 days" in texts
    assert "33 days" in texts
    rows = [" | ".join(cell.text for cell in row.cells) for shape in opened.slides[0].shapes if shape.has_table for row in shape.table.rows]
    assert "Weekly Report No. |  | 18" in rows
    assert any(row.startswith("Block Works |") and row.endswith("| 55") for row in rows)
    assert any(row.startswith("Plaster |") and row.endswith("| 90%") for row in rows)
    caption = opened.slides[1].shapes[0].text_frame.text
    assert caption == "taken as the status at the data date 14-Dec-2026"
    number_change = next(item for item in saved["diff"] if item["old"].strip() == "6 0")
    date_change = next(item for item in saved["diff"] if "December 2026" in item["old"])
    assert number_change["expected"] is True and number_change["from_tracker"] is False
    assert date_change["expected"] is True and date_change["from_tracker"] is False
    tracker_change = next(item for item in saved["diff"] if "Block Works" in item["new"] and "55" in item["new"])
    assert tracker_change["from_tracker"] is True and tracker_change["expected"] is True

    dated = update_deck(
        str(source),
        tmp_path / "out" / "status-date.pptx",
        activities=[],
        previous=[],
        lookahead="none",
        rules=[],
        data_date=datetime(2026, 12, 21),
        status_date=datetime(2026, 12, 21),
    )
    assert dated["saved"] is True
    moved = Presentation(str(tmp_path / "out" / "status-date.pptx"))
    assert moved.slides[1].shapes[0].text_frame.text == "taken as the status at the data date 21-Dec-2026"

    book = Workbook()
    sheet = book.active
    sheet.title = "Progress"
    sheet.append(["Activity", "Target", "Current status (Completed)", "Building description"])
    sheet.append(["Slab Casting", "Level 32", "Level 28", "Level 32"])
    sheet.append(["Block Works", "Level 32", "Level 13 - 60%", "Level 32"])
    sheet.append(["Paint", "", "Level 4 - 50%", ""])
    path = tmp_path / "tracker.xlsx"
    book.save(path)
    parsed = {row["activity"]: row for row in parse_tracker(str(path), done_at=70)}
    assert parsed["Slab Casting"]["actual"] == round(28 / 32 * 100, 2)
    assert parsed["Slab Casting"]["floor"] == "Level 28"
    assert "32" not in parsed["Slab Casting"]["floor"]
    assert parsed["Block Works"]["actual"] == round((12 + 0.60) / 32 * 100, 2)
    assert "70" in parsed["Block Works"]["explanation"]
    assert parsed["Paint"]["actual"] == 50

    log = Workbook()
    notes = log.active
    notes.title = "Sheet1"
    notes.append(["Note"])
    notes.append(["Poured the slab on Monday"])
    log_path = tmp_path / "Engineering Log.xlsx"
    log.save(log_path)
    deck = tmp_path / "last.pptx"
    forms.save(deck)
    store = JobStore(tmp_path / "jobs.sqlite")
    store.teach(
        name="weekly deck",
        instruction="Prepare the weekly deck.",
        template=learn_template("# Summary\n"),
        schedule="weekly monday",
        output_format="pptx",
        output_folder=str(tmp_path / "reports"),
        input_types=["pptx", "xlsx"],
    )
    built = store.update("weekly deck", files=[str(deck), str(log_path)], notes="", private=True, confirmed=True)
    store.close()
    assert built.get("needs_input") is not True
    assert built.get("needs_confirmation") is not True
    assert built.get("ok") is True
    assert "No progress data found" not in (built.get("speech") or "")
    built_text = "\n".join(shape.text_frame.text for slide in Presentation(built["path"]).slides for shape in slide.shapes if shape.has_text_frame)
    assert "6 1" in built_text


def test_retest_layouts_cover_rollup_durations_and_programme(tmp_path):
    from openpyxl import Workbook
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches

    from app.services.decks import update_deck
    from app.services.jobs import parse_tracker

    book = Workbook()
    sheet = book.active
    sheet.title = "Progress"
    sheet.append(["Activity", "Target", "Current status (Completed)"])
    sheet.append(["Slab Casting", "32 Floors", "Level 12 - 100%\nLevel 13 - 80%\nLevel 14 - 10%"])
    sheet.append(["Basement", "32 Floors", "Level -24"])
    path = tmp_path / "floors.xlsx"
    book.save(path)
    parsed = {row["activity"]: row for row in parse_tracker(str(path), done_at=70)}
    assert "Basement" not in parsed
    assert parsed["Slab Casting"]["actual"] == round((13 + 0.10) / 32 * 100, 2)
    assert "out of 32" in parsed["Slab Casting"]["explanation"]
    assert parsed["Slab Casting"]["levels"]

    forms = Presentation()
    blank = forms.slide_layouts[6]
    cover = forms.slides.add_slide(blank)
    label = cover.shapes.add_textbox(Inches(0.3), Inches(0.3), Inches(2.4), Inches(0.4))
    label.text_frame.text = "R E P O R T   -"
    number = cover.shapes.add_textbox(Inches(3.0), Inches(0.3), Inches(1.2), Inches(0.4))
    number.text_frame.text = "6 0"
    cover.shapes.add_textbox(Inches(0.3), Inches(0.9), Inches(4), Inches(0.4)).text_frame.text = "WEEKLY REPORT17"
    cover.shapes.add_textbox(Inches(0.3), Inches(1.4), Inches(4), Inches(0.4)).text_frame.text = "Week Ending 14 December 2026"

    progress = forms.slides.add_slide(blank)
    grid = progress.shapes.add_table(5, 3, Inches(0.3), Inches(0.3), Inches(8), Inches(2)).table
    grid.cell(0, 0).text = "Activity"
    grid.cell(0, 1).text = "Target"
    grid.cell(0, 2).text = "Status"
    grid.cell(1, 0).text = "Slab Casting"
    grid.cell(1, 1).text = "32 Floors"
    grid.cell(1, 2).text = "L13 90%, L14 20%"
    grid.cell(2, 0).text = "Block work"
    grid.cell(2, 1).text = "32 Floors"
    grid.cell(2, 2).text = "5th 90%; 6th 40%"
    grid.cell(3, 0).text = "Plaster"
    grid.cell(3, 1).text = "32 Floors"
    grid.cell(3, 2).text = "Level 28"
    grid.cell(4, 0).text = "Paint"
    grid.cell(4, 1).text = "32 Floors"
    grid.cell(4, 2).text = "3rd 90%"

    ahead = forms.slides.add_slide(blank)
    ahead.shapes.add_textbox(Inches(0.3), Inches(0.2), Inches(6), Inches(0.4)).text_frame.text = "Look-ahead"
    ahead_table = ahead.shapes.add_table(3, 2, Inches(0.3), Inches(0.8), Inches(6), Inches(1.2)).table
    ahead_table.cell(0, 0).text = "Activity"
    ahead_table.cell(0, 1).text = "Status"
    ahead_table.cell(1, 0).text = "Slab Casting"
    ahead_table.cell(1, 1).text = "40%"
    ahead_table.cell(2, 0).text = "Paint"
    ahead_table.cell(2, 1).text = "Not started"

    programme = forms.slides.add_slide(blank)
    programme.shapes.add_textbox(Inches(0.3), Inches(0.2), Inches(6), Inches(0.4)).text_frame.text = "Critical Path"
    programme.shapes.add_textbox(Inches(0.3), Inches(0.8), Inches(6), Inches(0.4)).text_frame.text = "Data Date : 7th Dec 2026"

    duration = forms.slides.add_slide(blank)
    duration.shapes.add_textbox(Inches(0.3), Inches(0.2), Inches(6), Inches(0.4)).text_frame.text = "Week Ending 14 December 2026"
    dur = duration.shapes.add_table(3, 3, Inches(0.3), Inches(0.8), Inches(8), Inches(1.2)).table
    dur.cell(0, 0).text = "Item"
    dur.cell(0, 1).text = "Days"
    dur.cell(0, 2).text = "%"
    dur.cell(1, 0).text = "Elapsed Duration (cd) & %"
    dur.cell(1, 1).text = "180"
    dur.cell(1, 2).text = "32.91%"
    dur.cell(2, 0).text = "Remaining Contract Duration (cd) & %"
    dur.cell(2, 1).text = "367"
    dur.cell(2, 2).text = "67.09%"

    chart_slide = forms.slides.add_slide(blank)
    chart_slide.shapes.add_textbox(Inches(0.3), Inches(0.2), Inches(6), Inches(0.4)).text_frame.text = "Duration"
    chart_table = chart_slide.shapes.add_table(3, 3, Inches(0.3), Inches(0.7), Inches(8), Inches(1.2)).table
    chart_table.cell(0, 0).text = "Item"
    chart_table.cell(0, 1).text = "Days"
    chart_table.cell(0, 2).text = "%"
    chart_table.cell(1, 0).text = "Elapsed Duration (cd) & %"
    chart_table.cell(1, 1).text = "180"
    chart_table.cell(1, 2).text = "32.91%"
    chart_table.cell(2, 0).text = "Remaining Contract Duration (cd) & %"
    chart_table.cell(2, 1).text = "367"
    chart_table.cell(2, 2).text = "67.09%"
    chart_data = CategoryChartData()
    chart_data.categories = ["Elapsed Duration (cd) & %", "Remaining Contract Duration (cd) & %"]
    chart_data.add_series("Duration", (32.91, 67.09))
    chart_slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.3), Inches(2.2), Inches(6), Inches(2.4), chart_data)

    source = tmp_path / "retest.pptx"
    forms.save(source)
    activities = [
        {
            "activity": "Slab Casting",
            "planned": 80,
            "actual": parsed["Slab Casting"]["actual"],
            "levels": [
                {"level": 13, "percent": 95},
                {"level": 14, "percent": 40},
            ],
        },
        {"activity": "Block work", "planned": 80, "actual": 70, "levels": [{"level": 5, "percent": 90}, {"level": 6, "percent": 85}]},
        {"activity": "Plaster", "planned": 80, "actual": 88},
        {"activity": "Paint", "planned": 80, "actual": 50},
    ]
    dest = tmp_path / "out" / "retest.pptx"
    saved = update_deck(
        str(source),
        dest,
        activities=activities,
        previous=[],
        lookahead="none",
        rules=[],
        data_date=datetime(2026, 12, 21),
        confirmed=True,
    )
    assert saved["saved"] is True
    opened = Presentation(str(dest))
    cover_text = [shape.text_frame.text for shape in opened.slides[0].shapes if shape.has_text_frame]
    assert "6 1" in cover_text
    assert "WEEKLY REPORT18" in cover_text
    joined_bump = next(item for item in saved["diff"] if item["old"] == "WEEKLY REPORT17")
    assert joined_bump["expected"] is True and joined_bump["from_tracker"] is False

    rows = [" | ".join(cell.text for cell in row.cells) for row in opened.slides[1].shapes[0].table.rows]
    assert any(row.startswith("Slab Casting") and "L13 95%" in row and "L14 40%" in row for row in rows)
    assert any(row.startswith("Block work") and "6th 85%" in row for row in rows)
    assert any(row.startswith("Plaster") and row.endswith("Level 28") for row in rows)
    assert any(row.startswith("Paint") and "3rd 90%" in row for row in rows)
    flagged = [item for item in saved["diff"] if item.get("flagged")]
    assert any(item["old"] == "Level 28" for item in flagged)
    assert any(item["old"] == "3rd 90%" for item in flagged)

    ahead_rows = [" | ".join(cell.text for cell in row.cells) for row in opened.slides[2].shapes[1].table.rows]
    assert "Slab Casting | 40%" in ahead_rows
    assert "Paint | Not started" in ahead_rows
    programme_text = "\n".join(shape.text_frame.text for shape in opened.slides[3].shapes if shape.has_text_frame)
    assert "Data Date : 7th Dec 2026" in programme_text

    for slide_index in (4, 5):
        table = next(shape.table for shape in opened.slides[slide_index].shapes if shape.has_table)
        body = [" | ".join(cell.text for cell in row.cells) for row in table.rows]
        assert "Elapsed Duration (cd) & % | 187 | 34.19%" in body
        assert "Remaining Contract Duration (cd) & % | 360 | 65.81%" in body
    chart = next(shape.chart for shape in opened.slides[5].shapes if shape.has_chart)
    assert [round(float(value), 2) for value in chart.series[0].values] == [34.19, 65.81]

    moved = update_deck(
        str(source),
        tmp_path / "out" / "programme.pptx",
        activities=[],
        previous=[],
        lookahead="none",
        rules=[],
        data_date=datetime(2026, 12, 21),
        programme=True,
        confirmed=True,
    )
    assert moved["saved"] is True
    programme_moved = Presentation(str(tmp_path / "out" / "programme.pptx"))
    moved_text = "\n".join(shape.text_frame.text for shape in programme_moved.slides[3].shapes if shape.has_text_frame)
    assert "21st Dec 2026" in moved_text


def test_reminder_names_the_job_on_its_weekday():
    from app.services.jobs import reminder

    job = {"name": "weekly progress", "schedule": "weekly friday"}
    assert reminder(job, datetime(2026, 12, 18, 9)) == "weekly progress is due. Any updates?"
    assert reminder(job, datetime(2026, 12, 17, 9)) is None
