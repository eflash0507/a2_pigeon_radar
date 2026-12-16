"""Optional minimap projection over a copy of the autonomous distance view."""
from collections import deque
from math import dist, isfinite
import threading

from prototypes.visual_position.alignment import Link, geometry
from prototypes.visual_position.screen import Region, acquire, cv
from prototypes.visual_position.tracking import project
from .minimap_control import MinimapControl


class VisualXY:
    def __init__(self):
        self.control = MinimapControl()
        self.link = Link()
        self.stop = None
        self.frames = deque(maxlen=2)
        self.message = 'Encadre la minicarte pour activer le suivi XY.'

    def _stop(self):
        if self.stop is not None:
            self.stop.set()
            self.stop = None
        self.frames = deque(maxlen=2)
        self.link.reset(None)
        self.message = 'XY désactivé · distance 3D'

    def close(self):
        self._stop()
        self.control.close()

    def snapshot(self, model, view, now):
        # Only the matching cached geometry is copied under the reader lock.
        if self.stop is not None:
            return geometry(model, view, self.link.context, now)
        return None, None, {}

    def update(self, view, inputs, now):
        if not view['running']:
            self._stop()
            return
        selection = self.control.take()
        if selection is not None:
            self._stop()
            if selection:
                cv.setNumThreads(2)
                self.stop = threading.Event()
                threading.Thread(target=acquire, name='minicarte-xy', daemon=True,
                                 args=(self.stop, self.frames.append, Region(*selection),
                                       None, None)).start()
                inputs = None, None, {}
        if self.stop is not None:
            self._project(view, inputs, now)
        view['visual'] = dict(channel=self.control.channel, active=self.stop is not None,
                              message=self.message)

    def _project(self, view, inputs, now):
        context, point, targets = inputs
        frames = self.frames.copy()
        sample = frames[-1] if frames else None
        if sample and sample.error:
            self._stop()
            self.message = 'Lecture interrompue · resélectionne la minicarte.'
            return
        if sample is not None and not 0 <= now - sample.at < .5:
            sample = None
        # The 5 Hz tracker can have seen two images between 4 Hz publications.
        if len(frames) == 2 and frames[0].fix and self.link.context == context:
            self.link.previous = frames[0]
        self.link.observe(sample, context, point)
        count = len(self.link.anchors)
        if not sample or not sample.fix:
            self.message = f'XY {count}/3 · minicarte illisible ou masquée · repli 3D'
            return
        if not point or self.link.matrix is None:
            hint = ('En attente du personnage' if not point else
                    'Change de direction' if count == 2 else 'Déplace-toi entre les repères')
            self.message = f'XY {count}/3 · {hint} · distance 3D'
            return
        x, y = project(sample.fix.xy, self.link.matrix)
        if not isfinite(x) or not isfinite(y):
            raise ValueError('Coordonnées XY invalides')
        self.message = f'XY 3/3 · X {x:.1f}   Y {y:.1f} · distance horizontale'
        age = now - sample.at
        rows = list(view['contacts'])
        for i, row in enumerate(rows):
            target = targets.get(row['key'])
            if target is None or row['state'] not in ('old', 'recent'):
                continue
            units = dist((x, y), target)
            if isfinite(units):
                rows[i] = dict(row, distanceGameUnits=units, approximateMeters=units / 100,
                               ownSource='XY minicarte', ownAgeSeconds=age,
                               state='old' if row['contactAgeSeconds'] >= 2 else 'recent')
        view['contacts'] = rows
