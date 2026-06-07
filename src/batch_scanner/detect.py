"""Detekce jednotlivých fotek na tmavém pozadí, deskew a ořez."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .config import DetectConfig
from .naming import format_name


class DetectError(RuntimeError):
    """Chyba při zpracování skenu."""


def _estimate_bg(gray: np.ndarray, std: np.ndarray) -> float:
    """Odhadni úroveň jasu pozadí jako medián jasu hladkých (nízká std) pixelů."""
    smooth = std < 10.0
    if smooth.any():
        return float(np.median(gray[smooth]))
    return float(np.median(gray))


def _foreground_mask(gray: np.ndarray, cfg: DetectConfig) -> np.ndarray:
    """Boolean maska popředí (fotky) vs. tmavé hladké pozadí.

    Pozadí (tmavý papír) je **tmavé A hladké** zároveň. Cokoli jiného je fotka:
    - tmavé části fotky (voda, stín) mají texturu (vysoká lokální std),
    - světlé části (obloha) jsou jasově nad pozadím.
    Stačí tedy jediné pravidlo: pozadí = `jas < bg+dark_tol` AND `std < std_thresh`;
    popředí je jeho doplněk. Vyhne se to křehkému skládání masky morfologií.
    """
    g = gray.astype(np.float32)
    win = cfg.std_window
    mean = cv2.boxFilter(g, -1, (win, win))
    sqmean = cv2.boxFilter(g * g, -1, (win, win))
    std = cv2.sqrt(np.maximum(sqmean - mean * mean, 0.0))
    bg_level = _estimate_bg(gray, std)
    background = (g < bg_level + cfg.dark_tol) & (std < cfg.std_thresh)
    fg = (~background).astype(np.uint8)
    # Despeckle: odstraní izolované tečky pozadí (prach/odlesk), aby nerušily
    # projekční profily ani ořez okrajů.
    if cfg.open_kernel > 0:
        ok = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE, (cfg.open_kernel, cfg.open_kernel)
        )
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, ok)
    return fg


def _find_gap(sub: np.ndarray, axis: int, gap_thresh: float, min_gap: int):
    """Najdi střed nejširší vnitřní mezery (pruh téměř čistého pozadí).

    `sub` je boolean popředí (1=fotka). Podél osy spočítáme frakci pozadí na
    každém řádku/sloupci; skutečná mezera mezi fotkami má frakci ≈ 1.0 (celá
    linie je pozadí), kdežto tmavý pás *uvnitř* fotky vždy obsahuje kousek
    textury a prahu nedosáhne. Vrací None, pokud žádná mezera není.
    """
    bg_frac = 1.0 - (sub.mean(axis=1) if axis == 0 else sub.mean(axis=0))
    sep = bg_frac >= gap_thresh
    n = len(sep)
    best = None
    i = 0
    while i < n:
        if sep[i]:
            j = i
            while j < n and sep[j]:
                j += 1
            # jen vnitřní mezery (nedotýkají se kraje regionu)
            if j - i >= min_gap and i > 0 and j < n:
                if best is None or (j - i) > best[1]:
                    best = ((i + j) // 2, j - i)
            i = j
        else:
            i += 1
    return None if best is None else best[0]


def _xy_cut(fg, x0, y0, x1, y1, cfg: DetectConfig):
    """Rekurzivní XY-cut: dělí region v místech čistých mezer pozadí.

    Vrací seznam osově zarovnaných boxů (x0, y0, x1, y1), každý s jednou fotkou.
    """
    sub = fg[y0:y1, x0:x1]
    if min(sub.shape) < cfg.min_split_dim:
        return [(x0, y0, x1, y1)]
    for axis in (0, 1):  # nejdřív vodorovné mezery (řádky), pak svislé (sloupce)
        cut = _find_gap(sub, axis, cfg.gap_thresh, cfg.min_gap)
        if cut is not None:
            if axis == 0:
                return _xy_cut(fg, x0, y0, x1, y0 + cut, cfg) + _xy_cut(
                    fg, x0, y0 + cut, x1, y1, cfg
                )
            return _xy_cut(fg, x0, y0, x0 + cut, y1, cfg) + _xy_cut(
                fg, x0 + cut, y0, x1, y1, cfg
            )
    return [(x0, y0, x1, y1)]


def _trim_box(fg, box, edge_bg: float):
    """Smrskni box dovnitř, dokud jsou krajní řádky/sloupce převážně pozadí.

    Ignoruje ojedinělé tečky (na rozdíl od min/max libovolného popředí), takže
    výsledek je těsný obdélník fotky bez pozadí kolem.
    """
    x0, y0, x1, y1 = box
    while y1 - y0 > 1 and (1.0 - fg[y0, x0:x1].mean()) >= edge_bg:
        y0 += 1
    while y1 - y0 > 1 and (1.0 - fg[y1 - 1, x0:x1].mean()) >= edge_bg:
        y1 -= 1
    while x1 - x0 > 1 and (1.0 - fg[y0:y1, x0].mean()) >= edge_bg:
        x0 += 1
    while x1 - x0 > 1 and (1.0 - fg[y0:y1, x1 - 1].mean()) >= edge_bg:
        x1 -= 1
    return x0, y0, x1, y1


def _cell_rect(fg, box, cfg: DetectConfig):
    """Z osově zarovnaného boxu jedné fotky vyrob minAreaRect (kvůli deskew).

    XY-cut už buňku izoloval na jednu fotku, takže minAreaRect počítáme přes
    **všechny** popředí body v buňce. Tím se vejde i fotka, kterou vnitřní tmavý
    pás (klasifikovaný jako pozadí) rozdělil na víc kusů – bereme jejich
    souhrnný obal, ne jen největší část.
    """
    x0, y0, x1, y1 = box
    ys, xs = np.where(fg[y0:y1, x0:x1])
    if xs.size == 0:
        return None
    points = np.column_stack([xs + x0, ys + y0]).astype(np.int32)
    return cv2.minAreaRect(points)


def _crop_rect(img: np.ndarray, rect, deskew: bool) -> np.ndarray:
    """Ořízni (a volitelně srovnej) minAreaRect z obrázku."""
    (cx, cy), (w, h), angle = rect
    # minAreaRect vrací úhel v [-90,0); pro téměř osově zarovnané fotky může být
    # ~-90 a prohozené (w,h) → deskew by fotku otočil bokem. Normalizuj na
    # nejmenší rotaci v [-45,45] a podle toho prohoď strany.
    if angle < -45:
        angle += 90
        w, h = h, w
    w, h = int(round(w)), int(round(h))
    if w == 0 or h == 0:
        return np.empty((0, 0, 3), dtype=img.dtype)

    if not deskew:
        x, y, bw, bh = cv2.boundingRect(cv2.boxPoints(rect).astype(np.int32))
        x, y = max(x, 0), max(y, 0)
        return img[y : y + bh, x : x + bw].copy()

    # Srovnání: rotace celého obrázku kolem středu rectu a výřez subpixelu.
    matrix = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)
    rotated = cv2.warpAffine(
        img, matrix, (img.shape[1], img.shape[0]), flags=cv2.INTER_CUBIC
    )
    return cv2.getRectSubPix(rotated, (w, h), (cx, cy))


def _trim_borders(crop: np.ndarray, std_thresh: float, dark_max: float) -> np.ndarray:
    """Doořízni okraje tvořené pozadím.

    minAreaRect občas mírně přesáhne přes hranu fotky a zahrne tenký pruh
    tmavého papíru. Pozadí je hladké (nízká std v rámci sloupce/řádku) A tmavé.
    Krajní sloupec/řádek ořízneme jen když splňuje obojí – tím se nesmaže
    hladká světlá obloha (nízká std, ale vysoký jas = součást fotky).
    """
    if crop.size == 0:
        return crop
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.float32)
    col_keep = (gray.std(axis=0) >= std_thresh) | (gray.mean(axis=0) >= dark_max)
    row_keep = (gray.std(axis=1) >= std_thresh) | (gray.mean(axis=1) >= dark_max)
    col_ok = np.where(col_keep)[0]
    row_ok = np.where(row_keep)[0]
    if col_ok.size == 0 or row_ok.size == 0:
        return crop
    x0, x1 = col_ok[0], col_ok[-1] + 1
    y0, y1 = row_ok[0], row_ok[-1] + 1
    return crop[y0:y1, x0:x1]


def _orient_portrait_or_keep(crop: np.ndarray) -> np.ndarray:
    """Sjednoť orientaci na šířku, pokud je výřez na výšku jen kvůli rotaci.

    Fotky bývají na šířku; necháme delší stranu vodorovně.
    """
    h, w = crop.shape[:2]
    if h > w:
        return cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE)
    return crop


def detect_photos(tiff_path: str | Path, cfg: DetectConfig, resolution: int):
    """Najdi a vrať jednotlivé fotky jako seznam BGR výřezů (numpy).

    Postup: popředí = co není tmavé+hladké pozadí → rekurzivní XY-cut rozdělí
    plochu v místech čistých mezer na jednotlivé fotky → každá buňka se těsně
    ořízne, srovná (deskew) a doořeže.
    """
    tiff_path = Path(tiff_path)
    img = cv2.imread(str(tiff_path), cv2.IMREAD_COLOR)
    if img is None:
        raise DetectError(f"Nelze načíst obrázek: {tiff_path}")

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    fg = _foreground_mask(gray, cfg)
    h, w = fg.shape

    px_per_cm = resolution / 2.54
    min_area_px = cfg.min_area_cm2 * (px_per_cm**2)

    rects = []
    for box in _xy_cut(fg, 0, 0, w, h, cfg):
        box = _trim_box(fg, box, cfg.edge_bg)
        bx0, by0, bx1, by1 = box
        if (bx1 - bx0) * (by1 - by0) < min_area_px:
            continue
        rect = _cell_rect(fg, box, cfg)
        if rect is not None:
            rects.append(rect)

    # Stabilní pořadí: shora dolů, pak zleva doprava (tolerance řádku ~ výška/2).
    rects.sort(key=lambda r: (round(r[0][1] / max(r[1][1], 1)), r[0][0]))

    crops = []
    margin = cfg.margin_px
    for rect in rects:
        crop = _crop_rect(img, rect, cfg.deskew)
        if cfg.trim_border:
            crop = _trim_borders(crop, cfg.trim_std, cfg.trim_dark_max)
        if margin > 0 and crop.shape[0] > 2 * margin and crop.shape[1] > 2 * margin:
            crop = crop[margin:-margin, margin:-margin]
        if crop.size == 0:
            continue
        crops.append(_orient_portrait_or_keep(crop))
    return crops, rects


# Mapování formátu na příponu a parametry uložení (PIL odvozuje kodek z přípony).
_EXT = {"png": "png", "jpeg": "jpg", "tiff": "tif"}


def save_photos(
    crops,
    output_dir: str | Path,
    start_index: int,
    *,
    fmt: str = "png",
    quality: int = 98,
    png_compress: int = 6,
    prefix: str = "IMG_",
    digits: int = 4,
) -> list[Path]:
    """Ulož výřezy ve zvoleném formátu; vrať cesty uložených souborů.

    PNG a TIFF jsou bezztrátové (vhodné pro další zpracování), JPEG ztrátový.
    """
    ext = _EXT.get(fmt)
    if ext is None:
        raise DetectError(f"Neznámý výstupní formát: {fmt!r} (png|jpeg|tiff)")
    if fmt == "jpeg":
        params = {"quality": quality, "subsampling": 0}
    elif fmt == "png":
        params = {"compress_level": png_compress}
    else:  # tiff – bezztrátové, bez komprese
        params = {}

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    saved = []
    for offset, crop in enumerate(crops):
        rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        path = output_dir / format_name(start_index + offset, prefix, digits, ext)
        Image.fromarray(rgb).save(path, **params)
        saved.append(path)
    return saved


def save_debug_preview(
    tiff_path: str | Path, rects, output_dir: str | Path, scale: int = 8
) -> Path:
    """Ulož zmenšený náhled skenu s vykreslenými detekovanými boxy."""
    img = cv2.imread(str(tiff_path), cv2.IMREAD_COLOR)
    small = cv2.resize(img, (img.shape[1] // scale, img.shape[0] // scale))
    for rect in rects:
        box = (cv2.boxPoints(rect) / scale).astype(np.int32)
        cv2.drawContours(small, [box], 0, (0, 0, 255), 2)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"_debug_{Path(tiff_path).stem}.png"
    cv2.imwrite(str(path), small)
    return path
