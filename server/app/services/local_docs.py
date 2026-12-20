"""Turn a local document into Markdown. Bank and payment statements are refused."""

from __future__ import annotations

from pathlib import Path

from app.services.fraud import financial_refusal
from app.services.jobs import read_sample

_STATEMENT = ("bank statement", "payment statement", "card statement", "payroll")


def _convert(file: Path) -> str:
    """markitdown is MIT. The existing local readers stay as the fallback."""

    try:
        from markitdown import MarkItDown

        converted = MarkItDown().convert(str(file))
        text = str(getattr(converted, "text_content", "") or "").strip()
        if text:
            return text
    except Exception:
        pass
    return read_sample(str(file))


def document_markdown(path: str) -> dict:
    file = Path(path)
    if not file.is_file():
        return {"ok": False, "speech": "That file is not on this machine.", "markdown": ""}
    text = _convert(file)
    blob = f"{file.name}\n{text}".lower()
    if any(word in blob for word in _STATEMENT) or financial_refusal(text):
        return {"ok": False, "refused": True, "speech": "I will not open a bank or payment statement.", "markdown": ""}
    markdown = f"# {file.stem}\n\n{text.strip()}\n"
    return {"ok": True, "markdown": markdown, "speech": "Converted on this machine.", "cloud": False}
