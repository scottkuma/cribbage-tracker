/* SVG cribbage board.
 *
 * 121 match: one continuous spiral track with two concentric lanes.
 *  Leg 1 (holes 1-35)    runs left -> right along the top
 *  Turn 1 (36-45)        sweeps around the right end
 *  Leg 2 (46-80)         runs right -> left along the bottom
 *  Turn 2 (81-85)        tucks around the left end
 *  Leg 3 (86-120)        runs left -> right down the middle to FINISH (121)
 *
 * 31 and 61 matches: a single straight track from START to FINISH.
 *
 * Player 1 always rides the outer (upper) lane, player 2 the inner (lower) lane.
 */
const CribBoard = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const W = 1200;
  const D = 11;                         // lane offset from centerline
  const GAP = 0.6;                      // gap between groups of five, in hole units

  const rad = (a) => (a * Math.PI) / 180;

  // Point + outward ("left of travel") normal along each section, u in [0, 1].
  function line(x0, y0, x1, y1) {
    const dx = x1 - x0, dy = y1 - y0, L = Math.hypot(dx, dy);
    return (u) => ({ x: x0 + dx * u, y: y0 + dy * u, nx: dy / L, ny: -dx / L });
  }
  function arc(cx, cy, r, a0, a1) {
    return (u) => {
      const a = rad(a0 + (a1 - a0) * u);
      const c = Math.cos(a), s = Math.sin(a);
      return { x: cx + r * c, y: cy + r * s, nx: c, ny: s };
    };
  }

  // Same proportions as the server: skunk short of 3/4, i.e. 91 on a 121 board.
  const skunkLine = (target) => 1 + Math.round(0.75 * (target - 1) - 1e-9);

  function spiral() {
    const X0 = 165, X1 = 1000;            // straight sections span X0..X1
    const YA = 75, YC = 175, YB = 275;    // top, middle, bottom legs (centerline)
    const R1 = (YB - YA) / 2;             // right-end turn radius (100)
    const R2 = (YB - YC) / 2;             // left-end turn radius (50)
    return {
      H: 330, X0, YS: YA, FINISH: { x: X1 + 42, y: YC },
      sections: [
        { n: 35, at: line(X0, YA, X1, YA) },
        { n: 10, at: arc(X1, YC, R1, -90, 90) },
        { n: 35, at: line(X1, YB, X0, YB) },
        { n: 5,  at: arc(X0, (YB + YC) / 2, R2, 90, 270) },
        { n: 35, at: line(X0, YC, X1, YC) },
      ],
      trackPath(o) {
        const r1 = R1 + o, r2 = R2 + o;
        return [
          `M ${X0} ${YA - o}`, `L ${X1} ${YA - o}`,
          `A ${r1} ${r1} 0 0 1 ${X1} ${YB + o}`,
          `L ${X0} ${YB + o}`,
          `A ${r2} ${r2} 0 0 1 ${X0} ${YC - o}`,
          `L ${X1} ${YC - o}`,
        ].join(" ");
      },
    };
  }

  function straight(holes) {
    const X0 = 120, X1 = 1065, Y = 70;
    return {
      H: 150, X0, YS: Y, FINISH: { x: X1 + 42, y: Y },
      sections: [{ n: holes, at: line(X0, Y, X1, Y) }],
      trackPath: (o) => `M ${X0} ${Y - o} L ${X1} ${Y - o}`,
    };
  }

  function geometry(target) {
    const geo = target === 121 ? spiral() : straight(target - 1);
    // Centerline position of every hole (index 1..target-1) and of the group dividers.
    const holes = [null];
    const dividers = [];
    let base = 0;
    for (const sec of geo.sections) {
      const groups = sec.n / 5;
      const units = sec.n + (groups - 1) * GAP;
      sec.units = units;
      dividers.push({ p: sec.at(0), h: base });
      for (let k = 1; k < groups; k++) {
        dividers.push({ p: sec.at((5 * k + (k - 1) * GAP + GAP / 2) / units), h: base + 5 * k });
      }
      for (let i = 0; i < sec.n; i++) {
        holes.push(sec.at((i + 0.5 + Math.floor(i / 5) * GAP) / units));
      }
      base += sec.n;
    }
    const last = geo.sections[geo.sections.length - 1];
    dividers.push({ p: last.at(1), h: target - 1 });
    // Skunk line sits between holes (line - 1) and (line).
    const sAfter = skunkLine(target) - 1;
    const p = holes[sAfter], q = holes[sAfter + 1];
    const skunk = { h: sAfter, p: { x: (p.x + q.x) / 2, y: (p.y + q.y) / 2, nx: (p.nx + q.nx) / 2, ny: (p.ny + q.ny) / 2 } };
    // Lots of holes in a short space? Shrink pegs a touch.
    const pitch = Math.hypot(holes[2].x - holes[1].x, holes[2].y - holes[1].y);
    return { ...geo, target, holes, dividers, skunk, pegR: pitch < 18 ? 6.5 : 7.5 };
  }

  const laneSign = (player) => (player === 1 ? 1 : -1);
  const off = (p, o) => ({ x: p.x + p.nx * o, y: p.y + p.ny * o });

  function el(tag, attrs = {}, parent) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (parent) parent.appendChild(e);
    return e;
  }

  function create(container, target = 121) {
    const G = geometry(target);
    const H = G.H;
    const START = {
      1: [{ x: G.X0 - 52, y: G.YS - D }, { x: G.X0 - 32, y: G.YS - D }],
      2: [{ x: G.X0 - 52, y: G.YS + D }, { x: G.X0 - 32, y: G.YS + D }],
    };
    const FINISH = G.FINISH;
    const holePos = (player, score, pegIdx) =>
      score <= 0 ? START[player][pegIdx]
        : score >= target ? FINISH
        : off(G.holes[score], laneSign(player) * D);

    const svg = el("svg", {
      viewBox: `0 0 ${W} ${H}`, class: `crib-board len-${target}`, role: "img",
      "aria-label": `Cribbage board showing the match score, first to ${target}`,
    });

    const defs = el("defs", {}, svg);
    defs.innerHTML = `
      <linearGradient id="wood" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#e9c48f"/><stop offset=".5" stop-color="#d9ac6e"/>
        <stop offset="1" stop-color="#c3904f"/>
      </linearGradient>
      <filter id="grain" x="0" y="0" width="100%" height="100%">
        <feTurbulence type="fractalNoise" baseFrequency="0.004 0.18" numOctaves="3" seed="7"/>
        <feColorMatrix values="0 0 0 0 0.35  0 0 0 0 0.2  0 0 0 0 0.08  0 0 0 .55 -.12"/>
        <feComposite in2="SourceGraphic" operator="in"/>
      </filter>
      <filter id="pegShadow" x="-50%" y="-50%" width="200%" height="200%">
        <feDropShadow dx="1.5" dy="2.5" stdDeviation="1.6" flood-color="#2a1608" flood-opacity=".55"/>
      </filter>
      <radialGradient id="peg1" cx=".35" cy=".3" r=".75">
        <stop offset="0" stop-color="#ff8a80"/><stop offset=".45" stop-color="#e53935"/><stop offset="1" stop-color="#8e1616"/>
      </radialGradient>
      <radialGradient id="peg2" cx=".35" cy=".3" r=".75">
        <stop offset="0" stop-color="#90c2ff"/><stop offset=".45" stop-color="#1e66d0"/><stop offset="1" stop-color="#0b2d63"/>
      </radialGradient>`;

    // Board
    el("rect", { x: 8, y: 8, width: W - 16, height: H - 16, rx: 22, fill: "url(#wood)" }, svg);
    el("rect", { x: 8, y: 8, width: W - 16, height: H - 16, rx: 22, fill: "#000", filter: "url(#grain)" }, svg);
    el("rect", { x: 8.5, y: 8.5, width: W - 17, height: H - 17, rx: 22, fill: "none",
      stroke: "#8a5a2b", "stroke-width": 1.5 }, svg);

    // Track: cream bed, then one colored band per lane
    el("path", { d: G.trackPath(0), fill: "none", stroke: "#f6efe1", "stroke-width": 4 * D + 4 }, svg);
    el("path", { d: G.trackPath(D), class: "lane lane-1", fill: "none", "stroke-width": 2 * D - 3 }, svg);
    el("path", { d: G.trackPath(-D), class: "lane lane-2", fill: "none", "stroke-width": 2 * D - 3 }, svg);

    // Group dividers and numbers
    for (const { p, h } of G.dividers) {
      if (h === G.skunk.h) continue;   // drawn as the skunk line below
      const a = off(p, -2 * D - 2), b = off(p, 2 * D + 2);
      el("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y,
        stroke: "#3b2412", "stroke-width": 1, "stroke-opacity": 0.55 }, svg);
      if (h > 0) {
        const t = off(p, 2 * D + 12);
        el("text", { x: t.x, y: t.y + 4, class: "board-num" }, svg).textContent = h;
      }
    }
    {
      const { p, h } = G.skunk;
      const a = off(p, -2 * D - 2), b = off(p, 2 * D + 2);
      el("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: "#b71c1c", "stroke-width": 2.5 }, svg);
      if (h % 5 === 0) {
        const t = off(p, 2 * D + 12);
        el("text", { x: t.x, y: t.y + 4, class: "board-num" }, svg).textContent = h;
      }
      const t = off(p, -2 * D - 12);
      const sk = el("text", { x: t.x, y: t.y + 5, class: "board-skunk" }, svg);
      sk.textContent = "S";
      el("title", {}, sk).textContent = `Skunk line: a match loser short of ${h + 1} is skunked`;
    }

    // Holes
    const holes = el("g", { class: "holes" }, svg);
    for (let h = 1; h < target; h++) {
      for (const player of [1, 2]) {
        const q = off(G.holes[h], laneSign(player) * D);
        el("circle", { cx: q.x, cy: q.y, r: 3.4 }, holes);
      }
    }
    for (const player of [1, 2]) for (const q of START[player]) {
      el("circle", { cx: q.x, cy: q.y, r: 3.4 }, holes);
    }
    el("circle", { cx: FINISH.x, cy: FINISH.y, r: 5, class: "finish-hole" }, holes);

    // Start / finish captions
    el("rect", { x: G.X0 - 64, y: G.YS - 2 * D - 2, width: 46, height: 4 * D + 4, rx: 5,
      fill: "none", stroke: "#3b2412", "stroke-opacity": .5 }, svg);
    el("text", { x: G.X0 - 41, y: G.YS + 2 * D + 18, class: "board-caption" }, svg).textContent = "START";
    el("text", { x: FINISH.x, y: FINISH.y - 14, class: "board-caption" }, svg).textContent = "FINISH";
    el("text", { x: FINISH.x, y: FINISH.y + 24, class: "board-caption small" }, svg).textContent = target;

    // Pegs: two per player, they leapfrog like the real thing
    const pegLayer = el("g", { class: "pegs no-anim" }, svg);
    const pegs = { 1: [], 2: [] };
    for (const player of [1, 2]) {
      for (const idx of [0, 1]) {
        const g = el("g", { class: `peg peg-${player}`, filter: "url(#pegShadow)" }, pegLayer);
        el("circle", { r: G.pegR, fill: `url(#peg${player})`, stroke: "#fff", "stroke-width": 1.6 }, g);
        el("circle", { cx: -2.2, cy: -2.6, r: 2, fill: "#fff", opacity: .7 }, g);
        el("title", {}, g);
        pegs[player].push(g);
      }
    }

    container.replaceChildren(svg);

    function setPeg(g, p, label, front) {
      g.style.transform = `translate(${p.x}px, ${p.y}px)`;
      g.classList.toggle("front", front);
      g.querySelector("title").textContent = label;
    }

    function update(state) {
      for (const player of [1, 2]) {
        const hist = state[`pegs${player}`] || [0];
        const name = state[`player${player}`] || `Player ${player}`;
        const front = hist[hist.length - 1];
        const back = hist.length > 1 ? hist[hist.length - 2] : 0;
        const fi = (hist.length - 1) % 2; // which physical peg is in front
        setPeg(pegs[player][fi], holePos(player, front, fi), `${name}: ${front}`, true);
        setPeg(pegs[player][1 - fi], holePos(player, back, 1 - fi),
          `${name} (back peg): ${back}`, false);
      }
      // enable the leapfrog animation only after the first placement
      requestAnimationFrame(() => requestAnimationFrame(() => pegLayer.classList.remove("no-anim")));
    }

    return { update, target };
  }

  return { create };
})();
