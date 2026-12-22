"""Foto finte per le prove di «Con te presente»: una figura disegnata, mai una persona vera.

    uv run python tests/foto_di_prova.py <cartella>

Fa tre foto con le misure di un telefono (12 megapixel): un ritratto verticale, un dettaglio dall'alto con due mani
e una foto orizzontale con la figura accanto a una lavagna. Le usa la prova dal vivo (`dal_vivo_presenza_foto.py`),
e servono a guardare le impaginazioni senza mettere in giro la faccia di nessuno.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

PELLE, MAGLIA, CAPELLI, COLLO = (218, 178, 150), (58, 78, 122), (62, 46, 38), (200, 160, 134)


def _muro(larg: int, alt: int, alto=(214, 205, 192), basso=(188, 178, 166)) -> Image.Image:
    im = Image.new("RGB", (larg, alt))
    d = ImageDraw.Draw(im)
    for y in range(0, alt, 8):
        t = y / alt
        d.rectangle([0, y, larg, y + 8], fill=tuple(round(alto[k] + (basso[k] - alto[k]) * t) for k in range(3)))
    return im


def _finita(im: Image.Image) -> Image.Image:
    """Un po' sfocata e con la grana, come una foto: i bordi netti di un disegno non mettono alla prova niente."""
    im = im.filter(ImageFilter.GaussianBlur(3))
    grana = Image.effect_noise((im.width // 4, im.height // 4), 14).resize(im.size)
    return Image.blend(im, Image.merge("RGB", [grana] * 3), .09)


def _figura(d: ImageDraw.ImageDraw, cx: float, cy: float, s: float, braccio: tuple[float, float] | None = None) -> None:
    """Mezzo busto. `cx`, `cy`: il centro del viso; `s`: quanto è largo."""
    d.ellipse([cx - s * 2.1, cy + s * 1.15, cx + s * 2.1, cy + s * 6], fill=MAGLIA)
    d.rectangle([cx - s * .28, cy + s * .7, cx + s * .28, cy + s * 1.45], fill=COLLO)
    d.ellipse([cx - s * .64, cy - s * .86, cx + s * .64, cy + s * .2], fill=CAPELLI)
    d.ellipse([cx - s * .56, cy - s * .66, cx + s * .56, cy + s * .82], fill=PELLE)
    for dx in (-.22, .22):
        d.ellipse([cx + s * dx - s * .055, cy - s * .05, cx + s * dx + s * .055, cy + s * .06], fill=(40, 32, 28))
    d.arc([cx - s * .2, cy + s * .22, cx + s * .2, cy + s * .5], 20, 160, fill=(130, 70, 62), width=max(3, int(s * .035)))
    if braccio:
        x, y = braccio
        d.line([cx + s * 1.5, cy + s * 2.6, x, y], fill=MAGLIA, width=int(s * .62))
        d.ellipse([x - s * .36, y - s * .36, x + s * .36, y + s * .36], fill=PELLE)


def ritratto() -> Image.Image:
    """Verticale: il viso nella metà alta, una mano che tiene una cintura."""
    im = _muro(3000, 4000)
    d = ImageDraw.Draw(im)
    _figura(d, 1450, 1380, 620, braccio=(2330, 2620))
    d.line([2330, 2300, 2330, 3350], fill=(34, 34, 40), width=120)
    d.rectangle([2240, 3300, 2420, 3520], fill=(150, 152, 160))
    return _finita(im)


def mani() -> Image.Image:
    """Verticale, dall'alto: due mani e una fibbia su un piano di legno."""
    im = _muro(3000, 4000, (176, 138, 102), (150, 112, 80))
    d = ImageDraw.Draw(im)
    d.line([0, 2050, 3000, 1900], fill=(34, 34, 40), width=260)
    d.rounded_rectangle([1280, 1740, 1760, 2200], 50, fill=(156, 158, 166))
    d.rounded_rectangle([1400, 1850, 1640, 2090], 30, fill=(96, 98, 106))
    for x, verso in ((760, 1), (2240, -1)):
        d.ellipse([x - 430, 1560, x + 430, 2400], fill=PELLE)
        for k in range(4):
            da, a = sorted((x + verso * 260, x + verso * 620))
            d.rounded_rectangle([da, 1620 + k * 190, a, 1780 + k * 190], 80, fill=PELLE)
    return _finita(im)


def lavagna() -> Image.Image:
    """Orizzontale: la figura a sinistra indica una lavagna."""
    im = _muro(4000, 3000, (206, 210, 206), (182, 188, 186))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([1900, 420, 3760, 2200], 30, fill=(250, 250, 246), outline=(120, 120, 124), width=24)
    for k, y in enumerate((760, 1080, 1400, 1720)):
        d.line([2100, y, 3300 - k * 180, y], fill=(40, 44, 60), width=26)
    _figura(d, 1050, 1150, 470, braccio=(1980, 1500))
    return _finita(im)


def crea(cartella) -> list[Path]:
    """Le tre foto, in JPEG: ritratto, mani, lavagna (in quest'ordine)."""
    cartella = Path(cartella)
    cartella.mkdir(parents=True, exist_ok=True)
    fatte = []
    for nome, disegna in (("ritratto", ritratto), ("mani", mani), ("lavagna", lavagna)):
        dove = cartella / f"{nome}.jpg"
        disegna().save(dove, "JPEG", quality=92)
        fatte.append(dove)
    return fatte


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(2)
    for f in crea(sys.argv[1]):
        print(f)
