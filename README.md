# batch_scanner

Dávkové skenování fotografií na Linuxu se skenerem **Epson V330 Photo**.
Na scanner bed se vkládá **tmavý papír** místo bílého pozadí; na jeden sken se
vejde více fotek, které se automaticky detekují, srovnají (deskew) a ořežou.

## Workflow

1. Ověří připojený skener (`scanimage -L`) a uloží jeho device.
2. Po stisku Enter naskenuje celou plochu barevně na 600 DPI.
3. Syrový sken uloží jako TIFF do `raw/`.
4. Detekuje jednotlivé fotky, srovná a ořízne je.
5. Uloží jako `IMG_XXXX.png` (bezztrátově) do `output/` s průběžným číslováním.
6. Pokračuje další dávkou od kroku 2.

Výchozí formát je **PNG** (bezztrátový – vhodný pro další zpracování). Lze
přepnout na `tiff` (bezztrátový, větší) nebo `jpeg` (ztrátový, menší) v
`config.toml` nebo přes `--format`.

## Instalace

```bash
uv sync
```

## Použití

```bash
# plný režim se skenerem (smyčka)
uv run batch-scanner

# jen jedna dávka
uv run batch-scanner --once

# zpracovat existující TIFF bez skeneru (test detekce) + náhled
uv run batch-scanner --process sample/sample.tiff --debug
```

### Časté přepínače

| arg | význam |
|-----|--------|
| `--device` | SANE device (jinak autodetekce) |
| `--resolution` | DPI skenování |
| `--output-dir` / `--raw-dir` | cílové složky |
| `--format` | výstupní formát: `png` (výchozí) / `jpeg` / `tiff` |
| `--quality` | JPEG kvalita 0–100 (jen `--format jpeg`) |
| `--margin` | ořezat navíc N px dovnitř (poškozené okraje/stíny) |
| `--no-deskew` | vypnout srovnání nakřivo vložených fotek |
| `--process TIFF` | jen zpracovat zadaný TIFF |
| `--debug` | uložit zmenšený náhled s detekovanými boxy |

Vše ostatní se nastavuje v `config.toml`.
