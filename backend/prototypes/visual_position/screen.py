"""Windows. Only the rectangles selected by the user, in physical pixels."""
from dataclasses import dataclass
from time import monotonic

import cv2 as cv
import mss
import numpy as np

if __package__:
    from .flight import read_gauge
    from .tracking import Tracker
    from .selection_ui import enable_dpi, owner
else:
    from flight import read_gauge
    from tracking import Tracker
    from selection_ui import enable_dpi, owner

SAMPLE_PERIOD = 1 / 5  # seconds


@dataclass(frozen=True)
class Region:
    rect: tuple
    window: int

    def read(self, source):
        if not self.window or owner(self.rect) != self.window:
            return None
        x, y, w, h = self.rect
        return cv.cvtColor(np.asarray(source.grab((x, y, x+w, y+h))), cv.COLOR_BGRA2BGR)


@dataclass
class Sample:
    at: float
    fix: object = None
    gauge: tuple = (None, None)
    map_image: object = None
    hud_image: object = None
    error: str = ""


def acquire(stop, send, mini, hud, reference):
    """Worker with no backlog. Target 5 Hz independently of UI refresh."""
    try:
        tracker = Tracker(reference) if mini else None
        previous = Sample(0)
        with mss.mss() as screen:
            deadline = monotonic()
            while not stop.is_set():
                s = Sample(monotonic())
                if mini:
                    s.map_image = mini.read(screen)
                    if s.map_image is not None:
                        # Confirm the initial anchor once. Never infer a stationary
                        # position from a similar, hidden or previously lost frame.
                        if (previous.fix and not previous.fix.origin
                                and np.array_equal(s.map_image, previous.map_image)):
                            s.map_image, s.fix = previous.map_image, previous.fix
                        else:
                            s.fix = tracker.observe(s.map_image)
                if hud:
                    s.hud_image = hud.read(screen)
                    if s.hud_image is not None:
                        if previous.hud_image is not None and np.array_equal(s.hud_image, previous.hud_image):
                            s.hud_image, s.gauge = previous.hud_image, previous.gauge
                        else:
                            s.gauge = read_gauge(s.hud_image)
                previous = s
                send(s)
                # Count from the scheduled start, not the last wake-up. Windows
                # may round each wait up. Drop missed slots instead of queuing.
                deadline += SAMPLE_PERIOD
                now = monotonic()
                if deadline < now:
                    deadline = now
                stop.wait(deadline - now)
    except Exception as exc:
        send(Sample(monotonic(), error=str(exc) or type(exc).__name__))
