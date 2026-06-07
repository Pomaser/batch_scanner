"""Průběžné globální číslování výstupních souborů."""

from __future__ import annotations

import re
from pathlib import Path


def next_index(output_dir: str | Path, prefix: str = "IMG_", digits: int = 4) -> int:
    """Vrať další volné číslo navazující na nejvyšší existující v `output_dir`.

    Projde soubory `<prefix>NNNN.<ext>` přes obvyklé obrazové přípony, vytáhne
    čísla a vrátí max+1 (nebo 1). Díky tomu zůstane číslování spojité i když se
    mezi běhy změní výstupní formát.
    """
    output_dir = Path(output_dir)
    if not output_dir.exists():
        return 1
    pattern = re.compile(
        rf"^{re.escape(prefix)}(\d+)\.(?:jpe?g|png|tiff?)$", re.IGNORECASE
    )
    highest = 0
    for entry in output_dir.iterdir():
        match = pattern.match(entry.name)
        if match:
            highest = max(highest, int(match.group(1)))
    return highest + 1


def format_name(
    index: int, prefix: str = "IMG_", digits: int = 4, ext: str = "png"
) -> str:
    """Sestav jméno souboru, např. IMG_0007.png."""
    return f"{prefix}{index:0{digits}d}.{ext}"
