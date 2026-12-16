"""One local, in-memory selection for this run. No image or player data."""
import mmap
import struct
from uuid import uuid4


_RECT = struct.Struct('<iiiiQ')


class MinimapControl:
    def __init__(self, channel=None):
        self.channel = channel or uuid4().hex
        if len(self.channel) != 32 or any(c not in '0123456789abcdef' for c in self.channel):
            raise ValueError('Canal XY invalide')
        self.data = mmap.mmap(-1, 1 + _RECT.size, tagname='Local\\A2XY-' + self.channel)

    def send(self, rect=None, window=0):
        if self.data[0]:
            raise ValueError('Sélection déjà en cours')
        if rect:
            self.data[1:] = _RECT.pack(*rect, window)
        self.data[0] = 1 if rect else 2

    def take(self):
        action = self.data[0]
        if not action:
            return None
        x, y, w, h, window = _RECT.unpack(self.data[1:])
        self.data[0] = 0
        if action == 1 and window and 100 <= w == h <= 640:
            return (x, y, w, h), window
        return ()  # Stop, including on an invalid rectangle.

    def close(self):
        self.data.close()
