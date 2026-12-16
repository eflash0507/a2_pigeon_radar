"""Lecture locale des deux libellés de la jauge de vol, sans interpréter leur sens."""

from collections import Counter
from functools import lru_cache
import os
from pathlib import Path
from typing import NamedTuple

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont


_ALPHABET = "0123456789MNHW"  # N/H/W servent uniquement à rejeter les faux M.


class _Reading(NamedTuple):
    value: float
    left: int
    top: int
    right: int
    bottom: int


def _shape(mask):
    # Corrélation des silhouettes, indépendante de la taille et de la luminosité.
    x, y, w, h = cv.boundingRect(mask)
    sample = cv.resize(mask[y:y+h, x:x+w].astype(np.float32), (18, 24)).ravel()
    sample -= sample.mean()
    return sample / max(1e-6, np.linalg.norm(sample))


@lru_cache(maxsize=1)
def _templates():
    folder = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    sets = []
    for face in ("segoeuib.ttf", "arialbd.ttf", "tahomabd.ttf"):
        for size in (15, 18, 36):
            try:
                font = ImageFont.truetype(str(folder / face), size)
            except OSError:
                continue
            row = []
            for char in _ALPHABET:
                tile = Image.new("L", (64, 64))
                ImageDraw.Draw(tile).text((4, 4), char, font=font, fill=255)
                row.append(_shape((np.asarray(tile) > 127).astype(np.uint8)))
            sets.append(row)
    return np.asarray(sets) if sets else None


def _identify(mask, templates):
    scores = (templates @ _shape(mask)).max(axis=0)
    second, best = np.argsort(scores)[-2:]
    if scores[best] < 0.62 or scores[best] - scores[second] < 0.09:
        return "?"
    return _ALPHABET[best]


def _candidates(mask, templates):
    _, labels, stats, _ = cv.connectedComponentsWithStats(mask)
    # Le M est une ancre de ligne. N'accepter que les libellés complets N.NM.
    parts = sorted((int(x), int(y), int(w), int(h), i)
                   for i, (x, y, w, h, area) in enumerate(stats[1:], 1) if area >= 2)
    for end, (x, y, w, h, label) in enumerate(parts):
        if not (6 <= h <= 48 and 0.72*h <= w <= 1.4*h and x+w < mask.shape[1]):
            continue
        if _identify((labels[y:y+h, x:x+w] == label).astype(np.uint8), templates) != "M":
            continue
        left, chars = x, ""
        for a, b, cw, ch, idx in reversed(parts[:end]):
            if left-a > 1.6*h:
                break
            if (0 <= left-a-cw <= 0.4*h and 0.3*h <= cw <= 0.8*h
                    and ch <= 0.3*h and 0.2*h <= b-y <= 0.65*h):
                chars = "?"  # signe ou trait devant un chiffre
                break
            if abs((b+ch)-(y+h)) > 0.20*h or a+cw > left:
                continue
            if left-(a+cw) > 0.57*h:
                break
            if max(cw, ch) <= 0.43*h:
                char = "."
            elif 0.75*h <= ch <= 1.25*h and 0.24*h <= cw <= 1.05*h:
                char = _identify((labels[b:b+ch, a:a+cw] == idx).astype(np.uint8), templates)
            else:
                char = "?"
            chars = char + chars
            left = a
        if left <= 0 or not 3 <= len(chars) <= 6 or chars[-2] != ".":
            continue
        if chars[:-2].isdigit() and chars[-1].isdigit():
            yield _Reading(float(chars), left, y, x + w, y + h)


def _confirmed(votes):
    if len(votes) == 1 and max(votes.values()) >= 2:
        return next(iter(votes))
    return None


def read_gauge(bgr: np.ndarray) -> tuple[float | None, float | None]:
    """Lit le rectangle de la jauge en BGR. Toute lecture douteuse reste absente."""
    templates = _templates()
    if templates is None or bgr.ndim != 3 or bgr.shape[2] != 3 or min(bgr.shape[:2]) < 12:
        return None, None
    gray = bgr.min(axis=2)
    high, low = Counter(), Counter()
    for threshold in (145, 172, 196):
        # L'arc peut être décentré. Ne jamais couper une ligne à mi-hauteur.
        rows = sorted(_candidates((gray >= threshold).astype(np.uint8), templates),
                      key=lambda row: row.top)
        if len(rows) == 2:
            a, b = rows
            if a.bottom <= b.top and a.right <= b.left:
                high[a.value] += 1
                low[b.value] += 1
        elif len(rows) == 1:
            # Lecture partielle seulement si la valeur est clairement d'un côté.
            row = rows[0]
            if row.right <= gray.shape[1] / 2:
                high[row.value] += 1
            elif row.left >= gray.shape[1] / 2:
                low[row.value] += 1
    return _confirmed(high), _confirmed(low)
