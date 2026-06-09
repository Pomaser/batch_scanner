# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Co to je

Dávkové skenování fotografií na Linuxu (skener **Epson V330 Photo** přes SANE).
Na scanner bed se vkládá **tmavý papír** místo bílého pozadí; jeden sken
obsahuje více fotek, které se automaticky detekují, srovnají (deskew) a ořežou.
Výstup je bezztrátový **PNG** (konfigurovatelné: `png`/`jpeg`/`tiff`).

## Příkazy

```bash
uv sync                                              # instalace závislostí
uv run batch-scanner                                 # plný režim se skenerem (smyčka)
uv run batch-scanner --once                          # jedna dávka
uv run batch-scanner --process sample/sample.tiff --debug   # test detekce bez HW
```

Není zde žádný test runner ani linter – ověření se dělá přes `--process` na
`sample/sample.tiff` (musí vzniknout 3× `IMG_XXXX.png`) a vizuální kontrolou
výstupů v `output/` (volitelně `--debug` uloží zmenšený náhled s boxy).

## Architektura

Tok dat (`src/batch_scanner/`):

- `cli.py` – argparse + hlavní smyčka: detekce zařízení → Enter → sken →
  zpracování → uložení → opakování. Override configu z CLI.
- `config.py` – `load_config()` čte `config.toml` (`tomllib`), `apply_overrides()`
  aplikuje CLI argumenty. Vše drženo v dataclass `Config`.
- `scanner.py` – tenký wrapper kolem `scanimage` (SANE): `list_devices()`,
  `detect_device()`, `scan()` → TIFF do `raw/`. Backend skeneru je `epsonscan2`.
- `detect.py` – **jádro**: detekce fotek, deskew, ořez, ukládání (`save_photos`
  podporuje png/jpeg/tiff).
- `naming.py` – průběžné globální číslování `IMG_XXXX` (navazuje na nejvyšší
  existující soubor v `output/`).

### Klíčové rozhodnutí v `detect.py`

Úloha = N obdélníkových fotek na tmavém podkladu. Místo pixelově přesné masky
(křehké – tmavé části fotky splývají s pozadím a morfologie buď fotku rozsekne,
nebo slije s pozadím) se využívá **struktura**: fotky jsou obdélníky oddělené
čistými mezerami pozadí.

1. **Popředí jediným pravidlem** (`_foreground_mask`): pozadí = `jas <
   bg+dark_tol` **A** `std < std_thresh` (tmavé A hladké zároveň). Popředí je
   doplněk – pokryje tmavou texturovanou vodu i světlou hladkou oblohu. Úroveň
   pozadí se odhaduje z hladkých pixelů (`_estimate_bg`). Malý open despeckluje.
2. **XY-cut** (`_xy_cut`, `_find_gap`): rekurzivně dělí plochu v místech, kde je
   celý řádek/sloupec téměř výhradně pozadí (`gap_thresh`, výchozí **0.997**).
   Klíčový poznatek: **skutečná mezera mezi fotkami je RYZÍ papír — bg-frakce
   dosáhne 1.0** souvisle přes stovky řádků, kdežto tmavý hladký pruh *uvnitř*
   fotky (stěna, horizont, strop) vrcholí kolem ~0.996 a 0.997 nikdy nepřekročí
   → fotka se nerozřízne. Mezi 0.996 a 1.0 je široké prázdné pásmo, takže práh
   není křehký. (Měřeno: vnitřní pruh max 0.9959, mezery 1.0000.) Každá výsledná
   buňka = jedna fotka.
3. Buňka se těsně ořízne (`_trim_box` – krajní linie z ≥`edge_bg` pozadí pryč,
   ignoruje ojedinělé tečky), pak `minAreaRect` přes **všechny** popředí body
   buňky (`_cell_rect` – ne po konturách, aby fotku rozdělenou vnitřním pásem
   vzal vcelku) → `_crop_rect` (deskew) → `_trim_borders` → `margin_px`.

Dvě pasti, které jsou ošetřené:
1. **Trim vs. obloha**: `_trim_borders` ořízne okraj jen když je hladký **A**
   tmavý – hladká světlá obloha (nízká std, vysoký jas) zůstane.
2. **Úhel `minAreaRect`**: vrací [-90,0); pro osově zarovnané fotky je ~-90 a
   prohozené (w,h) → deskew by fotku otočil bokem. Normalizuje se na [-45,45].

## Konfigurace

Vše v `config.toml` (sekce `scanner`, `paths`, `output`, `detect`). Časté
hodnoty jdou přepsat přes CLI (`--device`, `--resolution`, `--format`, `--quality`,
`--margin`, `--output-dir`, `--raw-dir`, `--no-deskew`). `margin_px` ořezává
navíc dovnitř kvůli poškozeným okrajům/stínům.

## Konvence složek

- `raw/` – syrové TIFF skeny (gitignored, necommitovat).
- `output/` – výsledné fotky, výchozí PNG (gitignored).
- `sample/sample.tiff` – jediný verzovaný vzorek (3 fotky), slouží jako fixture.
