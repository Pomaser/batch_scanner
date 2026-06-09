"""Načtení konfigurace z TOML a aplikace CLI override."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path


@dataclass
class ScannerConfig:
    device: str = ""
    mode: str = "Color"
    resolution: int = 600
    source: str = "Flatbed"


@dataclass
class PathsConfig:
    raw_dir: str = "raw"
    output_dir: str = "output"


@dataclass
class OutputConfig:
    format: str = "png"  # "png" | "jpeg" | "tiff"
    jpeg_quality: int = 98  # jen pro format="jpeg"
    png_compress: int = 6  # úroveň komprese PNG 0–9 (vždy bezztrátové)
    prefix: str = "IMG_"
    digits: int = 4


@dataclass
class DetectConfig:
    std_window: int = 25
    std_thresh: float = 15.0
    dark_tol: float = 40.0
    open_kernel: int = 15
    gap_thresh: float = 0.997
    min_gap: int = 40
    min_split_dim: int = 500
    edge_bg: float = 0.9
    min_area_cm2: float = 9.0
    trim_border: bool = True
    trim_std: float = 20.0
    trim_dark_max: float = 110.0
    margin_px: int = 10
    deskew: bool = True


@dataclass
class Config:
    scanner: ScannerConfig
    paths: PathsConfig
    output: OutputConfig
    detect: DetectConfig


def _section(cls, data: dict):
    """Vytvoř dataclass sekci jen ze známých klíčů (neznámé ignoruj)."""
    known = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in known})


def load_config(path: str | Path) -> Config:
    """Načti config.toml; chybějící sekce/klíče doplní výchozími hodnotami."""
    path = Path(path)
    data: dict = {}
    if path.exists():
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    return Config(
        scanner=_section(ScannerConfig, data.get("scanner", {})),
        paths=_section(PathsConfig, data.get("paths", {})),
        output=_section(OutputConfig, data.get("output", {})),
        detect=_section(DetectConfig, data.get("detect", {})),
    )


def apply_overrides(config: Config, args) -> Config:
    """Přepiš hodnoty z CLI argumentů (jen pokud byly zadané)."""
    if args.device is not None:
        config.scanner.device = args.device
    if args.resolution is not None:
        config.scanner.resolution = args.resolution
    if args.raw_dir is not None:
        config.paths.raw_dir = args.raw_dir
    if args.output_dir is not None:
        config.paths.output_dir = args.output_dir
    if args.format is not None:
        config.output.format = args.format
    if args.quality is not None:
        config.output.jpeg_quality = args.quality
    if args.margin is not None:
        config.detect.margin_px = args.margin
    if args.no_deskew:
        config.detect.deskew = False
    return config
