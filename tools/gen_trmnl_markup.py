"""Generate the TRMNL Liquid markup files for the cribbage screen.

Usage: python tools/gen_trmnl_markup.py app/trmnl
"""
import sys

OUT = sys.argv[1]

STYLE = """<style>
  .crib { width: 100%; height: 100%; display: flex; flex-direction: column; color: #000; }
  .crib-top { display: flex; align-items: center; justify-content: space-between; }
  .crib-pl { width: 300px; }
  .crib-pl.r { text-align: right; }
  .crib-nm { font-size: 24px; font-weight: 700; line-height: 1.1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .crib-sc { font-size: 64px; font-weight: 800; line-height: 1; }
  .crib-sub { font-size: 15px; }
  .crib-mid { text-align: center; font-size: 15px; flex: 1; }
  .crib-mid b { display: block; font-size: 30px; line-height: 1.1; }
  .crib-board { margin: 10px 0 8px; }
  .crib-leg { display: flex; align-items: center; margin-bottom: 7px; }
  .crib-arrow { width: 26px; font-size: 16px; text-align: center; }
  .crib-lanes { border: 2px solid #000; border-radius: 9px; padding: 1px 6px; }
  .crib-row { display: flex; height: 18px; align-items: center; }
  .crib-row.nums { height: 14px; font-size: 11px; }
  .crib-row + .crib-row.p2 { border-top: 1px dashed #000; }
  .h { width: 16px; height: 18px; position: relative; flex: none; }
  .h::after { content: ""; position: absolute; left: 5px; top: 6px; width: 4px; height: 4px; border: 1px solid #000; border-radius: 50%; }
  .h.t::after { background: #000; }
  .h.bp::after { left: 2px; top: 3px; width: 8px; height: 8px; border: 2px solid #000; background: #fff; }
  .h.fp::after { left: 1px; top: 2px; width: 14px; height: 14px; border: 0; background: #000; }
  .n { width: 16px; flex: none; text-align: center; }
  .g { width: 11px; flex: none; }
  .crib-board.big .crib-row { height: 24px; }
  .crib-board.big .crib-row.nums { height: 16px; font-size: 13px; }
  .crib-board.big .h { width: 21px; height: 24px; }
  .crib-board.big .h::after { left: 7px; top: 9px; width: 5px; height: 5px; }
  .crib-board.big .h.bp::after { left: 4px; top: 6px; width: 10px; height: 10px; }
  .crib-board.big .h.fp::after { left: 1px; top: 3px; width: 18px; height: 18px; }
  .crib-board.big .n { width: 21px; }
  .crib-board.big .g { width: 10px; }
  .crib-recent { display: flex; flex-wrap: wrap; gap: 4px 18px; font-size: 15px; }
  .crib-recent .it { white-space: nowrap; }
  .crib-tag { border: 1.5px solid #000; border-radius: 4px; padding: 0 4px; font-size: 12px; font-weight: 700; }
  .crib-empty { margin: auto; text-align: center; font-size: 26px; }
</style>
"""


def lane(lo, hi, rev, player):
    rng = f"({lo}..{hi})" + (" reversed" if rev else "")
    last = lo if rev else hi
    gap_mod = 1 if rev else 0
    s, b = f"s{player}", f"b{player}"
    return (
        f'<div class="crib-row p{player}">'
        f"{{% for i in {rng} %}}"
        f'{{% assign c = "h" %}}'
        f'{{% if i <= {s} %}}{{% assign c = "h t" %}}{{% endif %}}'
        f'{{% if i == {b} %}}{{% assign c = "h bp" %}}{{% endif %}}'
        f'{{% if i == {s} %}}{{% assign c = "h fp" %}}{{% endif %}}'
        f'<i class="{{{{ c }}}}"></i>'
        f"{{% assign m = i | modulo: 5 %}}"
        f'{{% if m == {gap_mod} and i != {last} %}}<i class="g"></i>{{% endif %}}'
        f"{{% endfor %}}</div>\n"
    )


def nums(lo, hi, rev):
    rng = f"({lo}..{hi})" + (" reversed" if rev else "")
    last = lo if rev else hi
    gap_mod = 1 if rev else 0
    return (
        f'<div class="crib-row nums">'
        f"{{% for i in {rng} %}}{{% assign m = i | modulo: 5 %}}"
        f'<i class="n">{{% if m == 0 %}}{{{{ i }}}}{{% endif %}}</i>'
        f'{{% if m == {gap_mod} and i != {last} %}}<i class="g"></i>{{% endif %}}'
        f"{{% endfor %}}</div>\n"
    )


def board(legs, big=False):
    out = [f'<div class="crib-board{" big" if big else ""}">\n']
    for lo, hi, rev, arrow in legs:
        out.append(f'<div class="crib-leg"><div class="crib-arrow">{arrow}</div><div class="crib-lanes">\n')
        out.append(nums(lo, hi, rev))
        out.append(lane(lo, hi, rev, 1))
        out.append(lane(lo, hi, rev, 2))
        out.append("</div></div>\n")
    out.append("</div>\n")
    return "".join(out)


def boards():
    """One board per match length; the payload's `target` picks which."""
    # 121: snake 1-40 left->right, 41-80 right->left, 81-120 left->right.
    b121 = board([(1, 40, False, "&rarr;"), (41, 80, True, "&larr;"), (81, 120, False, "&rarr;")])
    # 61: two rows of 30 (the screen is too narrow for one row of 60).
    b61 = board([(1, 30, False, "&rarr;"), (31, 60, True, "&larr;")], big=True)
    # 31: a single straight row.
    b31 = board([(1, 30, False, "&rarr;")], big=True)
    return ("{% if target == 31 %}\n" + b31 + "{% elsif target == 61 %}\n" + b61
            + "{% else %}\n" + b121 + "{% endif %}\n")


TOP = """<div class="crib-top">
  <div class="crib-pl">
    <div class="crib-nm">{{ p1 }} &#9679;</div>
    <div class="crib-sc">{{ s1 }}</div>
    <div class="crib-sub">{% if winner == p1 %}Match winner{% else %}{{ togo1 }} to go{% endif %} &middot; {{ w1 }} wins</div>
  </div>
  <div class="crib-mid">
    {% if winner != "" %}<b>{{ winner }} wins!</b>{% if match_skunk == "double" %}Double skunk{% elsif match_skunk == "single" %}Skunked{% else %}{{ games }} games{% endif %}
    {% elsif lead > 0 %}<b>+{{ lead }}</b>{{ leader }} leads
    {% else %}<b>Even</b>all square{% endif %}
    {% if winner == "" %}<div>{{ games }} games played</div>{% endif %}
    {% if streak != "" %}<div>{{ streak }}</div>{% endif %}
  </div>
  <div class="crib-pl r">
    <div class="crib-nm">&#9675; {{ p2 }}</div>
    <div class="crib-sc">{{ s2 }}</div>
    <div class="crib-sub">{{ w2 }} wins &middot; {% if winner == p2 %}Match winner{% else %}{{ togo2 }} to go{% endif %}</div>
  </div>
</div>
"""

RECENT = """<div class="crib-recent">
  {% for g in recent %}<span class="it">#{{ g.n }} <b>{{ g.who }}</b> +{{ g.pts }}{% if g.tag != "" %} <span class="crib-tag">{{ g.tag }}</span>{% endif %} &middot; {{ g.date }} &middot; {{ g.run }}</span>{% endfor %}
</div>
"""

TITLE = """<div class="title_bar">
  <span class="title">{% if has_match %}{{ match }}{% else %}Cribbage{% endif %}</span>
  <span class="instance">{% if target and target != 121 %}First to {{ target }} &middot; {% endif %}A Cribbage Game of Cribbage Games{% if updated %} &middot; {{ updated }}{% endif %}</span>
</div>
"""

EMPTY = '<div class="crib-empty">No matches yet.<br>Start one in the web app.</div>\n'

full = (
    "{% comment %} TRMNL Full layout. Generated - see README. {% endcomment %}\n"
    + STYLE
    + '<div class="layout">\n<div class="crib">\n{% if has_match %}\n'
    + TOP + boards() + RECENT
    + "{% else %}\n" + EMPTY + "{% endif %}\n</div>\n</div>\n" + TITLE
)

HALF_TOP = TOP.replace("crib-sc", "crib-sc").replace('<div class="crib-top">', '<div class="crib-top" style="height:100%">')
half = (
    "{% comment %} TRMNL Half Horizontal layout (for mashups). {% endcomment %}\n"
    + STYLE
    + '<div class="layout">\n<div class="crib">\n{% if has_match %}\n'
    + HALF_TOP
    + "{% else %}\n" + EMPTY + "{% endif %}\n</div>\n</div>\n" + TITLE
)

with open(f"{OUT}/full.liquid", "w") as fh:
    fh.write(full)
with open(f"{OUT}/half_horizontal.liquid", "w") as fh:
    fh.write(half)
print(len(full), len(half))
