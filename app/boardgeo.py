"""Cribbage board geometry, shared by the TRMNL markup generator and payload.

A Python port of the geometry in static/board.js, so the e-ink board has the
same shape as the one on the match page: a spiral for 121, straight for 31/61.
Coordinates are in the same 1200-wide viewBox.
"""
import math

W = 1200
D = 11          # lane offset from the centerline
GAP = 0.6       # gap between groups of five, in hole units


def _line(x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    return lambda u: (x0 + dx * u, y0 + dy * u, dy / L, -dx / L)


def _arc(cx, cy, r, a0, a1):
    def at(u):
        a = math.radians(a0 + (a1 - a0) * u)
        c, s = math.cos(a), math.sin(a)
        return (cx + r * c, cy + r * s, c, s)
    return at


def skunk_line(target):
    return 1 + round(0.75 * (target - 1) - 1e-9)


def _spiral():
    X0, X1 = 165, 1000
    YA, YC, YB = 75, 175, 275
    R1, R2 = (YB - YA) / 2, (YB - YC) / 2

    def track(o):
        r1, r2 = R1 + o, R2 + o
        return (f"M{X0} {YA - o:g}L{X1} {YA - o:g}A{r1:g} {r1:g} 0 0 1 {X1} {YB + o:g}"
                f"L{X0} {YB + o:g}A{r2:g} {r2:g} 0 0 1 {X0} {YC - o:g}L{X1} {YC - o:g}")
    return {
        "H": 330, "X0": X0, "YS": YA, "FINISH": (X1 + 42, YC),
        "sections": [
            (35, _line(X0, YA, X1, YA)),
            (10, _arc(X1, YC, R1, -90, 90)),
            (35, _line(X1, YB, X0, YB)),
            (5, _arc(X0, (YB + YC) / 2, R2, 90, 270)),
            (35, _line(X0, YC, X1, YC)),
        ],
        "track": track,
    }


def _straight(holes):
    X0, X1, Y = 120, 1065, 70
    return {
        "H": 150, "X0": X0, "YS": Y, "FINISH": (X1 + 42, Y),
        "sections": [(holes, _line(X0, Y, X1, Y))],
        "track": lambda o: f"M{X0} {Y - o:g}L{X1} {Y - o:g}",
    }


def geometry(target):
    g = _spiral() if target == 121 else _straight(target - 1)
    holes = [None]
    dividers = []
    base = 0
    for n, at in g["sections"]:
        groups = n // 5
        units = n + (groups - 1) * GAP
        dividers.append((at(0), base))
        for k in range(1, groups):
            dividers.append((at((5 * k + (k - 1) * GAP + GAP / 2) / units), base + 5 * k))
        for i in range(n):
            holes.append(at((i + 0.5 + (i // 5) * GAP) / units))
        base += n
    dividers.append((g["sections"][-1][1](1), target - 1))
    s_after = skunk_line(target) - 1
    p, q = holes[s_after], holes[s_after + 1]
    skunk = (tuple((a + b) / 2 for a, b in zip(p, q)), s_after)
    g.update(target=target, holes=holes, dividers=dividers, skunk=skunk)
    return g


def off(p, o):
    return (p[0] + p[2] * o, p[1] + p[3] * o)


def lane_sign(player):
    return 1 if player == 1 else -1


def start_holes(g, player):
    y = g["YS"] - D if player == 1 else g["YS"] + D
    return [(g["X0"] - 52, y), (g["X0"] - 32, y)]


def peg_position(g, player, score, peg_index):
    """Where a peg sits for a score; 0 = start hole, target = finish hole."""
    if score <= 0:
        return start_holes(g, player)[peg_index]
    if score >= g["target"]:
        return g["FINISH"]
    return off(g["holes"][score], lane_sign(player) * D)


def peg_positions(target, pegs1, pegs2):
    """Front and back peg positions for both players, as 'x y' strings.

    Mirrors board.js: the two physical pegs leapfrog, so which start hole an
    unmoved peg sits in depends on how many times the player has pegged.
    """
    g = geometry(target)
    out = {}
    for player, hist in ((1, pegs1), (2, pegs2)):
        front = hist[-1]
        back = hist[-2] if len(hist) > 1 else 0
        fi = (len(hist) - 1) % 2
        for key, score, idx in (("f", front, fi), ("k", back, 1 - fi)):
            x, y = peg_position(g, player, score, idx)
            out[f"{key}{player}"] = f"{x:.0f} {y:.0f}"
    return out
