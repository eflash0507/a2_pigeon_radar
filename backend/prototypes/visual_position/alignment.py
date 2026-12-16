"""Repères XY du prototype. Appeler geometry sous le verrou du lecteur."""
from math import dist

if __package__:
    from .tracking import calibrate, project
else:
    from tracking import calibrate, project


def xy(point):
    p = point["coordinates"]
    return p["x"], p["y"]


def geometry(model, view, active, observed):
    own = [p for p in view["own"] if p["coordinates"] is not None]
    if len(own) > 1:
        # Previous maps can still have a last point. Only a single fresh
        # source can take over. Between updates keep the selected flow.
        fresh = [p for p in own if 0 <= p["ageSeconds"] < .5]
        own = fresh or [p for p in own if active and active[1] == p["flowId"]]
    if not view["running"] or len(own) != 1:
        return None, None, {}
    point = own[0].copy()
    flow = point["flowId"]
    state = model._own[flow]
    context = (model, flow, model._context(state), point["mapId"])
    targets = {key: xy(pair["contactPosition"])
               for key, pair in model._rows.get(flow, {}).items()
               if pair["status"] == "observation_geometry"}
    # Match receipt and screen timestamps in the same time base.
    point["received"] = model.tracker.own_position(flow)["receivedAt"]
    point["at"] = observed - point["ageSeconds"]
    return context, point, targets


class Link:
    """Three distinct, time-matched anchors. A fourth measurement checks the fit."""
    def __init__(self):
        self.reset(None)

    def reset(self, context):
        self.context = context
        self.previous = self.used = self.matrix = self.error = None
        self.anchors = []

    def observe(self, sample, context, point):
        if self.context != context:
            self.reset(context)
        if not sample or not sample.fix:
            self.previous = None
            return
        frames = [self.previous, sample] if self.previous else [sample]
        self.previous = sample
        if not point or point["received"] == self.used or point["at"] > sample.at:
            return
        self.used = point["received"]
        match = min(frames, key=lambda s: abs(s.at - point["at"]))
        if not 0 <= point["ageSeconds"] < .5 or abs(match.at - point["at"]) > .25:
            return
        pixels, world = match.fix.xy, xy(point)
        if self.matrix is not None:
            self.error = dist(project(pixels, self.matrix), world) / 100
            return
        if any(dist(pixels, p) < 4 or world == w for p, w in self.anchors):
            return
        proposed = self.anchors + [(pixels, world)]
        if len(proposed) == 3:
            try:
                self.matrix = calibrate(proposed)
            except ValueError:
                return  # Keep the first two until a non-collinear point arrives.
        self.anchors = proposed
