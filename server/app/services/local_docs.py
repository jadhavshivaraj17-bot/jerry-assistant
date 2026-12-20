"""Turn a local document into Markdown. Bank and payment statements are refused."""

from __future__ import annotations

from pathlib import Path

from app.services.fraud import financial_refusal
from app.services.jobs import read_sample

_STATEMENT = ("bank statement", "payment statement", "card statement", "payroll")


def document_markdown(path: str) -> dict:
    file = Path(path)
    if not file.is_file():
        return {"ok": False, "speech": "That file is not on this machine.", "markdown": ""}
    text = read_sample(str(file))
    blob = f"{file.name}\n{text}".lower()
    if any(word in blob for word in _STATEMENT) or financial_refusal(text):
        return {"ok": False, "refused": True, "speech": "I will not open a bank or payment statement.", "markdown": ""}
    markdown = f"# {file.stem}\n\n{text.strip()}\n"
    return {"ok": True, "markdown": markdown, "speech": "Converted on this machine.", "cloud": False}
