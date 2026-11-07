import math

def body_tracks(tracks, t, bx, by):
    # ponytail: existing Tracker retention only; no new hold or extrapolation.
    # Fixed padded footprint plus raster half diagonal; derive if geometry changes.
    radius = .4 + math.hypot(.27, .26) + .5 * math.hypot(.05, .05)
    latched = [q for q in tracks if q.get('was_moving', False)]
    early = [q for q in tracks if not q.get('was_moving', False)
             and 0. <= t - q.get('last_center', float('nan')) < .4
             and len(q.get('points', ())) >= 3
             and math.isfinite(q.get('x', float('nan'))) and math.isfinite(q.get('y', float('nan')))
             and math.hypot(q['x'] - bx, q['y'] - by) > radius]
    return latched + early
