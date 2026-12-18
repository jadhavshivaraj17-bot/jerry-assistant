"""Split a Windows zip into parts small enough for the artifact store."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

PART = 90 * 1024 * 1024


def main() -> None:
    source = Path(sys.argv[1] if len(sys.argv) > 1 else "jerry-windows.zip")
    data = source.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    names: list[str] = []
    for index, start in enumerate(range(0, len(data), PART)):
        name = f"{source.name}.part-{index:02d}"
        source.with_name(name).write_bytes(data[start : start + PART])
        names.append(name)
    source.with_name(source.name + ".sha256").write_text(f"{digest}  {source.name}\n", encoding="ascii")
    source.with_name("JOIN.txt").write_text(
        "Join with: copy /b " + "+".join(names) + f" {source.name}\nSHA-256 {digest}\n",
        encoding="ascii",
    )


if __name__ == "__main__":
    main()
