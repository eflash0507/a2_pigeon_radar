"""Recalage visuel local de la minicarte. Aucune source réseau ou mémoire du jeu."""
from dataclasses import dataclass
from math import hypot

import cv2 as cv
import numpy as np


@dataclass(frozen=True)
class Fix:
    xy: tuple[float, float]
    inliers: int
    matches: int
    error_px: float
    origin: bool = False


@dataclass
class _View:
    points: np.ndarray
    desc: np.ndarray
    to_map: np.ndarray


class Tracker:
    """Map the centre into the first image, or into an optional reference raster."""

    def __init__(self, reference=None):
        self.detector = cv.SIFT_create(nfeatures=500, contrastThreshold=.022)
        self.matcher = cv.BFMatcher(cv.NORM_L2)
        self.views = []
        self.external = reference is not None
        self.side = None
        if self.external:
            data = self._features(reference, True)
            if data is None:
                raise ValueError("Carte sans relief visuel exploitable")
            self.views.append(_View(*data, np.eye(3)))

    def _features(self, bgr, full=False):
        gray = cv.cvtColor(bgr, cv.COLOR_BGR2GRAY)
        h, w = gray.shape
        # Coordinates and thresholds are expressed in the original image's pixels.
        scale = min(1., (2200 if full else 320) / max(h, w))
        if scale < 1:
            gray = cv.resize(gray, None, fx=scale, fy=scale, interpolation=cv.INTER_AREA)
        sy, sx = gray.shape
        mask = None
        detector = self.detector
        if full:
            detector = cv.SIFT_create(nfeatures=9000, contrastThreshold=.022)
        else:
            mask = np.zeros_like(gray)
            centre = (sx // 2, sy // 2)
            cv.circle(mask, centre, int(sx * .435), 255, -1)
            cv.circle(mask, centre, int(sx * .115), 0, -1)
        kp, desc = detector.detectAndCompute(gray, mask)
        if desc is None or len(kp) < 12:
            return None
        points = np.float32([p.pt for p in kp]) * np.float32([w / sx, h / sy])
        return points, desc

    def _match(self, points, desc, anchor, full):
        pairs = self.matcher.knnMatch(desc, anchor.desc, k=2)
        good = [a for a, b in pairs if a.distance < .74 * b.distance]
        # Deduplicate multiple orientations of the same feature.
        unique = {tuple(points[m.queryIdx].round()): m for m in good}
        if len(unique) < 8:
            return None
        src = np.float32([points[m.queryIdx] for m in unique.values()])
        dst = np.float32([anchor.points[m.trainIdx] for m in unique.values()])
        # Normalize the error in current minimap pixels, even for a large atlas.
        mat, valid = cv.estimateAffinePartial2D(
            dst, src, method=cv.RANSAC, ransacReprojThreshold=max(2., self.side * .008),
            maxIters=600, confidence=.995)
        if mat is None or not np.isfinite(mat).all():
            return None
        scale = hypot(*mat[0, :2])
        if not ((.08 <= scale <= 12) if full else (.65 <= scale <= 1.55)):
            return None
        keep = valid.ravel().astype(bool)
        n = int(keep.sum())
        if n < 8 or n < len(unique) * .55:
            return None
        hull = cv.convexHull(src[keep])
        if cv.contourArea(hull) < .045 * self.side**2:
            return None
        residuals = src[keep] - (dst[keep] @ mat[:, :2].T + mat[:, 2])
        error = float(np.median(np.linalg.norm(residuals, axis=1)))
        transform = anchor.to_map @ np.vstack((cv.invertAffineTransform(mat), [0, 0, 1]))
        x, y = transform[:2] @ self.centre
        return Fix((float(x), float(y)), n, len(unique), error), transform

    def observe(self, bgr):
        """One BGR frame. A missing match never becomes an extrapolated position."""
        h, w = bgr.shape[:2]
        if w != h or w < 100 or self.side not in (None, w):
            raise ValueError("Resélectionner une minicarte carrée de 100 px minimum")
        self.side = w
        self.centre = np.array([w / 2, h / 2, 1.])
        data = self._features(bgr)
        if data is None:
            return None
        points, desc = data
        if not self.views:
            transform = np.eye(3)
            transform[:2, 2] = -self.centre[:2]
            self.views.append(_View(points, desc, transform))
            return Fix((0., 0.), 0, 0, 0., True)
        # Retain the origin for the return trip, plus at most six local anchors.
        # A supplied map is always the absolute reference, never invented locally.
        for i in [0, *range(len(self.views) - 1, 0, -1)]:
            view = self.views[i]
            pair = self._match(points, desc, view, self.external)
            if pair is None:
                continue
            fix, transform = pair
            if not self.external:
                offsets = [np.linalg.norm((v.to_map @ self.centre)[:2] - fix.xy)
                           for v in self.views]
                if min(offsets) > w * .18:
                    self.views.append(_View(points, desc, transform))
                    if len(self.views) > 7:
                        self.views.pop(1)
            return fix
        return None


def calibrate(samples):
    """Three independent point pairs, specified in the same zone and session."""
    data = np.asarray(samples, dtype=float)
    if data.shape != (3, 2, 2) or not np.isfinite(data).all():
        raise ValueError("Il faut trois couples de positions finies")
    for triangle in data.transpose(1, 0, 2):
        edges = triangle[1:] - triangle[0]
        if np.linalg.cond(edges) > 25:
            raise ValueError("Choisir trois repères espacés et non alignés")
    src = np.column_stack((data[:, 0], np.ones(3)))
    return np.linalg.solve(src, data[:, 1])


def project(xy, calibration):
    if xy is None:
        return None
    if calibration is None:
        return xy
    return tuple(np.array([*xy, 1.]) @ calibration)
