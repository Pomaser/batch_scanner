"""Detekce skeneru a skenování přes `scanimage` (SANE)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

# Řádky z `scanimage -L` vypadají takto:
#   device `epson2:libusb:001:004' is a Epson PID 0x0143 flatbed scanner
_DEVICE_RE = re.compile(r"device `([^']+)'")


class ScannerError(RuntimeError):
    """Chyba při komunikaci se skenerem."""


def list_devices() -> list[str]:
    """Vrať seznam device stringů z `scanimage -L`."""
    try:
        proc = subprocess.run(
            ["scanimage", "-L"],
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError as exc:
        raise ScannerError("`scanimage` nenalezen – nainstaluj balík SANE.") from exc
    except subprocess.CalledProcessError as exc:
        raise ScannerError(f"`scanimage -L` selhalo: {exc.stderr.strip()}") from exc
    return _DEVICE_RE.findall(proc.stdout)


def detect_device(preferred: str = "") -> str:
    """Ověř připojený skener a vrať device string.

    Pokud je `preferred` zadané, použije se; jinak první nalezené zařízení.
    """
    if preferred:
        return preferred
    devices = list_devices()
    if not devices:
        raise ScannerError(
            "Nenalezen žádný skener. Zkontroluj připojení a `scanimage -L`."
        )
    return devices[0]


def scan(
    device: str,
    dest_path: str | Path,
    *,
    mode: str = "Color",
    resolution: int = 600,
    source: str = "Flatbed",
) -> Path:
    """Naskenuj celou plochu a ulož TIFF do `dest_path`."""
    dest_path = Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "scanimage",
        "-d", device,
        "--mode", mode,
        "--resolution", str(resolution),
        "--source", source,
        "--format=tiff",
    ]
    with dest_path.open("wb") as out:
        proc = subprocess.run(cmd, stdout=out, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        dest_path.unlink(missing_ok=True)
        raise ScannerError(f"Skenování selhalo: {proc.stderr.strip()}")
    return dest_path
