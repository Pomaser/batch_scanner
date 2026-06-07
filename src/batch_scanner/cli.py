"""CLI a hlavní dávková smyčka."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import detect, scanner
from .config import apply_overrides, load_config
from .naming import next_index


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="batch-scanner",
        description="Dávkové skenování fotek (Epson V330) s detekcí a ořezem.",
    )
    p.add_argument("--config", default="config.toml", help="cesta ke config.toml")
    p.add_argument("--device", default=None, help="SANE device (jinak autodetekce)")
    p.add_argument("--resolution", type=int, default=None, help="DPI skenování")
    p.add_argument("--raw-dir", default=None, help="složka pro syrové TIFF")
    p.add_argument("--output-dir", default=None, help="složka pro výsledné fotky")
    p.add_argument(
        "--format", choices=["png", "jpeg", "tiff"], default=None,
        help="výstupní formát (výchozí png, bezztrátový)",
    )
    p.add_argument(
        "--quality", type=int, default=None, help="JPEG kvalita 0-100 (jen --format jpeg)"
    )
    p.add_argument(
        "--margin", type=int, default=None,
        help="ořezat navíc N px dovnitř (poškozené okraje/stíny)",
    )
    p.add_argument("--no-deskew", action="store_true", help="vypnout srovnání fotek")
    p.add_argument("--once", action="store_true", help="jen jedna dávka, bez smyčky")
    p.add_argument(
        "--process", metavar="TIFF", default=None,
        help="jen zpracuj existující TIFF (bez skenování)",
    )
    p.add_argument("--debug", action="store_true", help="uložit náhled detekce")
    return p


def _process_tiff(tiff_path, config, debug: bool) -> int:
    """Detekuj, ořízni a ulož fotky z jednoho TIFF. Vrať počet uložených."""
    crops, rects = detect.detect_photos(
        tiff_path, config.detect, config.scanner.resolution
    )
    if debug:
        preview = detect.save_debug_preview(tiff_path, rects, config.paths.output_dir)
        print(f"  náhled detekce: {preview}")
    start = next_index(
        config.paths.output_dir, config.output.prefix, config.output.digits
    )
    saved = detect.save_photos(
        crops,
        config.paths.output_dir,
        start,
        fmt=config.output.format,
        quality=config.output.jpeg_quality,
        png_compress=config.output.png_compress,
        prefix=config.output.prefix,
        digits=config.output.digits,
    )
    for path in saved:
        print(f"  → {path}")
    return len(saved)


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    config = apply_overrides(load_config(args.config), args)

    # Režim "jen zpracuj existující TIFF" – bez hardware.
    if args.process:
        count = _process_tiff(args.process, config, args.debug)
        print(f"Uloženo {count} fotek.")
        return 0

    # Krok 1: ověř připojený skener.
    try:
        device = scanner.detect_device(config.scanner.device)
    except scanner.ScannerError as exc:
        print(f"Chyba: {exc}", file=sys.stderr)
        return 1
    print(f"Skener: {device}")

    batch = 0
    while True:
        try:
            input("\nVlož fotky a stiskni Enter pro sken (Ctrl+C pro konec)... ")
        except (EOFError, KeyboardInterrupt):
            print("\nKonec.")
            return 0

        batch += 1
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        raw_path = Path(config.paths.raw_dir) / f"scan_{timestamp}.tiff"
        print(f"Skenuji ({config.scanner.resolution} DPI) → {raw_path} ...")
        try:
            scanner.scan(
                device,
                raw_path,
                mode=config.scanner.mode,
                resolution=config.scanner.resolution,
                source=config.scanner.source,
            )
        except scanner.ScannerError as exc:
            print(f"Chyba: {exc}", file=sys.stderr)
            continue

        count = _process_tiff(raw_path, config, args.debug)
        print(f"Dávka {batch}: uloženo {count} fotek.")

        if args.once:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
