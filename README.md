# batch_scanner

Batch photo scanning on Linux with the **Epson V330 Photo** scanner.
A **dark sheet** is placed on the scanner bed instead of a white background; a
single scan can hold several photos, which are automatically detected,
straightened (deskew) and cropped.

## Workflow

1. Checks the connected scanner (`scanimage -L`) and stores its device.
2. On pressing Enter, scans the whole bed in color at 600 DPI.
3. Saves the raw scan as a TIFF into `raw/`.
4. Detects the individual photos, straightens and crops them.
5. Saves them as `IMG_XXXX.png` (lossless) into `output/` with continuous numbering.
6. Continues with the next batch from step 2.

The default format is **PNG** (lossless – suitable for further processing). It
can be switched to `tiff` (lossless, larger) or `jpeg` (lossy, smaller) in
`config.toml` or via `--format`.

## Installation

```bash
uv sync
```

## Usage

```bash
# full mode with the scanner (loop)
uv run batch-scanner

# a single batch only
uv run batch-scanner --once

# process an existing TIFF without the scanner (detection test) + preview
uv run batch-scanner --process sample/sample.tiff --debug
```

### Common options

| arg | meaning |
|-----|---------|
| `--device` | SANE device (otherwise autodetected) |
| `--resolution` | scan DPI |
| `--output-dir` / `--raw-dir` | target folders |
| `--format` | output format: `png` (default) / `jpeg` / `tiff` |
| `--quality` | JPEG quality 0–100 (only with `--format jpeg`) |
| `--margin` | crop an extra N px inward (damaged edges/shadows) |
| `--no-deskew` | disable straightening of skewed photos |
| `--process TIFF` | only process the given TIFF |
| `--debug` | save a downscaled preview with detected boxes |

Everything else is configured in `config.toml`.
