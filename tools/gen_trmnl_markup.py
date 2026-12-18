"""Generate the TRMNL Liquid markup files for the cribbage screen.

Usage: python tools/gen_trmnl_markup.py app/trmnl

The screen copies the match page: the board on top (same shape as the web
board, drawn for 1-bit e-ink), the two score cards with their stat lines, then
an outlined game history. Red is shown with a checkerboard dither, blue is white.
The board is static SVG; the payload only carries the four peg positions.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import boardgeo as bg  # noqa: E402

OUT = sys.argv[1]
D = bg.D
PX = bg.W / 760   # one screen pixel in board units

STYLE = """<style>
  .crib { width: 100%; height: 100%; display: flex; flex-direction: column; color: #000; gap: 6px; }
  .crib-svg { display: block; width: 100%; height: auto; flex: none; }
  .crib-svg text { font-family: inherit; fill: #000; }
  /* 50% checkerboard dither, one screen pixel per dot. */
  .crib-dither { background: #fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='2' height='2'%3E%3Crect width='1' height='1'/%3E%3Crect x='1' y='1' width='1' height='1'/%3E%3C/svg%3E") 0 0 / 2px 2px repeat; image-rendering: pixelated; }
  .crib-cards { display: flex; align-items: stretch; gap: 8px; flex: none; }
  .crib-card { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px; border: 2px solid #000; border-radius: 10px; padding: 5px 8px; }
  .crib-card.r { flex-direction: row-reverse; text-align: right; }
  .crib-card.lead { border-width: 4px; padding: 3px 6px; }
  .crib-sc { font-size: 44px; font-weight: 800; line-height: 1; background: #fff; border-radius: 8px; padding: 2px 6px; flex: none; }
  .crib-info { min-width: 0; display: flex; flex-direction: column; align-items: flex-start; gap: 2px; }
  .crib-card.r .crib-info { align-items: flex-end; }
  .crib-info span { background: #fff; border-radius: 4px; padding: 0 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
  .crib-nm { font-size: 19px; font-weight: 700; line-height: 1.15; }
  .crib-nm small { font-size: 13px; font-weight: 400; }
  .crib-ln { font-size: 12.5px; line-height: 1.25; }
  .crib-vs { width: 92px; flex: none; text-align: center; font-size: 13px; line-height: 1.2; display: flex; flex-direction: column; justify-content: center; }
  .crib-vs b { font-size: 26px; line-height: 1.1; }
  .crib-hist { flex: 1; min-height: 0; overflow: hidden; border: 2px solid #000; border-radius: 10px; padding: 5px 10px; }
  .crib-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 3px; font-size: 13px; }
  .crib-chip { border: 1.5px solid #000; border-radius: 6px; padding: 0 6px; white-space: nowrap; }
  .crib-chip b { font-size: 15px; }
  .crib-chip.inv { background: #000; color: #fff; }
  .crib-hist table { width: 100%; border-collapse: collapse; font-size: 14px; }
  .crib-hist td { padding: 0 4px; border-top: 1px solid #000; white-space: nowrap; height: 19px; }
  .crib-hist td.w { width: 40%; overflow: hidden; text-overflow: ellipsis; max-width: 0; }
  .crib-hist .num { width: 40px; }
  .crib-hist .rt { text-align: right; }
  .crib-dot { display: inline-block; width: 10px; height: 10px; border: 2px solid #000; border-radius: 50%; margin-right: 5px; vertical-align: -1px; }
  .crib-dot.p1 { background: #000; }
  .crib-tag { border: 1.5px solid #000; border-radius: 4px; padding: 0 4px; font-size: 11px; font-weight: 700; margin-left: 5px; }
  .crib-tag.dbl { background: #000; color: #fff; }
  .crib-none { font-size: 15px; padding: 6px 0; }
  .crib-empty { margin: auto; text-align: center; font-size: 26px; }
</style>
"""


def _n(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def board_svg(target):
    """Static SVG for one board size; pegs come from the payload (f1, k1, f2, k2)."""
    g = bg.geometry(target)
    H = g["H"]
    pid = f"crh{target}"
    out = [f'<svg class="crib-svg" viewBox="0 0 {bg.W} {H}" xmlns="http://www.w3.org/2000/svg">',
           # Checkerboard dither sized to one screen pixel when the board is ~760px wide
           # (the full layout); crispEdges keeps the dots solid black and white.
           f'<defs><pattern id="{pid}" width="{PX * 2:.4f}" height="{PX * 2:.4f}" patternUnits="userSpaceOnUse">'
           f'<rect width="{PX * 2:.4f}" height="{PX * 2:.4f}" fill="#fff"/>'
           f'<rect width="{PX:.4f}" height="{PX:.4f}" fill="#000" shape-rendering="crispEdges"/>'
           f'<rect x="{PX:.4f}" y="{PX:.4f}" width="{PX:.4f}" height="{PX:.4f}" fill="#000" shape-rendering="crispEdges"/></pattern></defs>',
           f'<rect x="4" y="4" width="{bg.W - 8}" height="{H - 8}" rx="20" fill="#fff" stroke="#000" stroke-width="3"/>']
    # Track bed with an outline, then red's lane dithered; blue's lane stays white.
    bed = g["track"](0)
    out.append(f'<path d="{bed}" fill="none" stroke="#000" stroke-width="{4 * D + 8}"/>')
    out.append(f'<path d="{bed}" fill="none" stroke="#fff" stroke-width="{4 * D + 3}"/>')
    out.append(f'<path d="{g["track"](D)}" fill="none" stroke="url(#{pid})" stroke-width="{2 * D - 1}"/>')
    # Group dividers and numbers.
    s_p, s_h = g["skunk"]
    lines, nums = [], []
    for p, h in g["dividers"]:
        if h == s_h:
            continue
        a, b = bg.off(p, -2 * D - 3), bg.off(p, 2 * D + 3)
        lines.append(f"M{_n(a[0])} {_n(a[1])}L{_n(b[0])} {_n(b[1])}")
        if h > 0:
            t = bg.off(p, 2 * D + 17)
            nums.append(f'<text x="{_n(t[0])}" y="{_n(t[1] + 7)}">{h}</text>')
    out.append(f'<path d="{"".join(lines)}" stroke="#000" stroke-width="1.6"/>')
    out.append(f'<g font-size="21" font-weight="700" text-anchor="middle">{"".join(nums)}</g>')
    # Skunk line.
    a, b = bg.off(s_p, -2 * D - 6), bg.off(s_p, 2 * D + 6)
    out.append(f'<path d="M{_n(a[0])} {_n(a[1])}L{_n(b[0])} {_n(b[1])}" stroke="#000" stroke-width="5"/>')
    t = bg.off(s_p, -2 * D - 19)
    out.append(f'<text x="{_n(t[0])}" y="{_n(t[1] + 8)}" font-size="24" font-weight="800" text-anchor="middle">S</text>')
    if s_h % 5 == 0:
        t = bg.off(s_p, 2 * D + 17)
        out.append(f'<text x="{_n(t[0])}" y="{_n(t[1] + 7)}" font-size="21" font-weight="700" text-anchor="middle">{s_h}</text>')
    # Holes: a white halo so they show on the dither, then a black dot.
    pts = []
    for h in range(1, target):
        for player in (1, 2):
            q = bg.off(g["holes"][h], bg.lane_sign(player) * D)
            pts.append(f"M{_n(q[0])} {_n(q[1])}h0")
    for player in (1, 2):
        for q in bg.start_holes(g, player):
            pts.append(f"M{_n(q[0])} {_n(q[1])}h0")
    d = "".join(pts)
    out.append(f'<path d="{d}" stroke="#fff" stroke-width="8.5" stroke-linecap="round"/>')
    out.append(f'<path d="{d}" stroke="#000" stroke-width="4.6" stroke-linecap="round"/>')
    # Start box and finish hole.
    X0, YS = g["X0"], g["YS"]
    fx, fy = g["FINISH"]
    out.append(f'<rect x="{X0 - 64}" y="{YS - 2 * D - 3}" width="46" height="{4 * D + 6}" rx="5" fill="none" stroke="#000" stroke-width="1.6"/>')
    out.append(f'<text x="{X0 - 41}" y="{YS + 2 * D + 24}" font-size="17" font-weight="700" text-anchor="middle">START</text>')
    out.append(f'<circle cx="{fx}" cy="{fy}" r="7" fill="#fff" stroke="#000" stroke-width="2.5"/>')
    out.append(f'<text x="{fx}" y="{fy - 16}" font-size="17" font-weight="700" text-anchor="middle">FINISH</text>')
    out.append(f'<text x="{fx}" y="{fy + 31}" font-size="19" font-weight="700" text-anchor="middle">{target}</text>')
    # Pegs: back pegs a bit smaller. Red solid black, blue white with a black ring.
    out.append('<g transform="translate({{ k2 }})"><circle r="7.5" fill="#fff" stroke="#000" stroke-width="3.5"/></g>')
    out.append('<g transform="translate({{ k1 }})"><circle r="7.5" fill="#000" stroke="#fff" stroke-width="2.5"/></g>')
    out.append('<g transform="translate({{ f2 }})"><circle r="10" fill="#fff" stroke="#000" stroke-width="4"/></g>')
    out.append('<g transform="translate({{ f1 }})"><circle r="10" fill="#000" stroke="#fff" stroke-width="2.5"/></g>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def boards():
    return ("{% if target == 31 %}\n" + board_svg(31) + "{% elsif target == 61 %}\n" + board_svg(61)
            + "{% else %}\n" + board_svg(121) + "{% endif %}\n")


CARDS = """<div class="crib-cards">
  <div class="crib-card crib-dither{% if s1 > s2 %} lead{% endif %}">
    <div class="crib-sc">{{ s1 }}</div>
    <div class="crib-info"><span class="crib-nm">{{ p1 }} <small>&middot; {{ go1 }}</small></span><span class="crib-ln">{{ l1a }}</span>{% if l1b != "" %}<span class="crib-ln">{{ l1b }}</span>{% endif %}</div>
  </div>
  <div class="crib-vs">
    {% if winner != "" %}<b>{{ winner }}</b>wins the match{% if match_skunk == "double" %}<br>double skunk{% elsif match_skunk == "single" %}<br>skunked{% endif %}
    {% elsif lead > 0 %}<b>+{{ lead }}</b>{{ leader }} leads
    {% else %}<b>Even</b>all square{% endif %}
  </div>
  <div class="crib-card r{% if s2 > s1 %} lead{% endif %}">
    <div class="crib-sc">{{ s2 }}</div>
    <div class="crib-info"><span class="crib-nm"><small>{{ go2 }} &middot;</small> {{ p2 }}</span><span class="crib-ln">{{ l2a }}</span>{% if l2b != "" %}<span class="crib-ln">{{ l2b }}</span>{% endif %}</div>
  </div>
</div>
"""

CHIPS = """<div class="crib-chips">
    <span class="crib-chip"><b>{{ games }}</b> games played</span>
    {% if streak != "" %}<span class="crib-chip inv">{{ streak }}</span>{% endif %}
    {% if skunks > 0 %}<span class="crib-chip"><b>{{ skunks }}</b> skunk{% if skunks != 1 %}s{% endif %}</span>{% endif %}
    {% if doubles > 0 %}<span class="crib-chip"><b>{{ doubles }}</b> double skunk{% if doubles != 1 %}s{% endif %}</span>{% endif %}
    {% if margin != "" %}<span class="crib-chip"><b>{{ margin }}</b> avg margin of victory</span>{% endif %}
  </div>
"""


def history():
    return ("""<div class="crib-hist">
  """ + CHIPS + """  {% if target == 121 %}{% assign rows = 4 %}{% else %}{% assign rows = 10 %}{% endif %}
  {% if recent.size > 0 %}<table>
  {% for g in recent limit: rows %}<tr><td class="num">#{{ g.n }}</td><td>{{ g.date }}</td><td class="w"><span class="crib-dot p{{ g.p }}"></span>{{ g.who }}{% if g.tag == "Double skunk" %}<span class="crib-tag dbl">DOUBLE SKUNK</span>{% elsif g.tag != "" %}<span class="crib-tag">SKUNK</span>{% endif %}</td><td>+{{ g.pts }}</td><td class="rt">{% if g.ls != "" %}lost at {{ g.ls }}{% endif %}</td><td class="rt">{{ g.run }}</td></tr>
  {% endfor %}</table>
  {% else %}<div class="crib-none">No games yet. The history shows up here.</div>{% endif %}
</div>
""")


TITLE = """<div class="title_bar">
  <span class="title">{% if has_match %}{{ match }}{% else %}Cribbage{% endif %}</span>
  <span class="instance">{% if target and target != 121 %}First to {{ target }} &middot; {% endif %}A Cribbage Game of Cribbage Games{% if updated %} &middot; {{ updated }}{% endif %}</span>
</div>
"""

EMPTY = '<div class="crib-empty">No matches yet.<br>Start one in the web app.</div>\n'

full = (
    "{% comment %} TRMNL Full layout. Generated by tools/gen_trmnl_markup.py - see README. {% endcomment %}\n"
    + STYLE
    + '<div class="layout">\n<div class="crib">\n{% if has_match %}\n'
    + boards() + CARDS + history()
    + "{% else %}\n" + EMPTY + "{% endif %}\n</div>\n</div>\n" + TITLE
)

half = (
    "{% comment %} TRMNL Half Horizontal layout (for mashups). Generated. {% endcomment %}\n"
    + STYLE
    + '<div class="layout">\n<div class="crib" style="justify-content:center">\n{% if has_match %}\n'
    + CARDS + '<div style="margin-top:4px">' + CHIPS + "</div>\n"
    + "{% else %}\n" + EMPTY + "{% endif %}\n</div>\n</div>\n" + TITLE
)

with open(f"{OUT}/full.liquid", "w") as fh:
    fh.write(full)
with open(f"{OUT}/half_horizontal.liquid", "w") as fh:
    fh.write(half)
print(len(full), len(half))
