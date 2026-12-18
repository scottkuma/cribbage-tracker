const matchId = Number(location.pathname.split("/").pop());
const SKUNK_LINE = 91;
const DOUBLE_SKUNK_LINE = 61;
const setSkunk = (lvl) => { $(`sk${lvl}`).checked = true; };
const $ = (id) => document.getElementById(id);

let board = null;   // built once we know the match length
let state = null;
let skunkTouched = false;   // user manually toggled skunk -> stop auto-setting it
let lastAddedId = null;

$("date").value = todayISO();

// ---------------------------------------------------------------- PIN lock

const pinKey = `pin:${matchId}`;
const getPin = () => sessionStorage.getItem(pinKey) || localStorage.getItem(pinKey);
function savePin(pin, remember) {
  sessionStorage.setItem(pinKey, pin);
  if (remember) localStorage.setItem(pinKey, pin);
  else localStorage.removeItem(pinKey);
}
function forgetPin() { sessionStorage.removeItem(pinKey); localStorage.removeItem(pinKey); }

let pinResolve = null;

// Show the PIN dialog; resolves with the checked PIN, or null if cancelled.
function askPin(why) {
  $("pin-why").textContent = why || "This match is locked. Enter its 4-digit PIN to record or change games.";
  $("pin-entry").value = "";
  $("pin-error").textContent = "";
  $("pin-remember").checked = Boolean(localStorage.getItem(pinKey));
  $("pin-dialog").showModal();
  $("pin-entry").focus();
  return new Promise((resolve) => { pinResolve = resolve; });
}

$("pin-ok").addEventListener("click", async (e) => {
  e.preventDefault();
  const pin = $("pin-entry").value.trim();
  if (!/^\d{4}$/.test(pin)) { $("pin-error").textContent = "Enter the 4 digits."; return; }
  try {
    await api(`/api/matches/${matchId}/unlock`, { method: "POST", body: { pin } });
  } catch (ex) {
    $("pin-error").textContent = ex.message;
    $("pin-entry").select();
    return;
  }
  savePin(pin, $("pin-remember").checked);
  const done = pinResolve; pinResolve = null;
  $("pin-dialog").close();
  renderLock();
  if (done) done(pin);
});

$("pin-dialog").addEventListener("close", () => {
  const done = pinResolve; pinResolve = null;
  if (done) done(null);
});

class Cancelled extends Error {}

// Run a write with the PIN header, asking for the PIN first (or again) when needed.
async function withPin(fn) {
  if (state && state.locked && !getPin() && !(await askPin())) throw new Cancelled();
  try {
    return await fn({ "X-Match-PIN": getPin() || "" });
  } catch (ex) {
    if (!(ex.status === 403 && ex.data && ex.data.pin_required)) throw ex;
    forgetPin();
    if (state) state.locked = true;
    renderLock();
    if (!(await askPin("That PIN didn't work, or the match was locked since you opened it. Enter its 4-digit PIN."))) throw new Cancelled();
    return fn({ "X-Match-PIN": getPin() });
  }
}

function renderLock() {
  const btn = $("lock-btn");
  btn.hidden = !(state && state.locked);
  const open = Boolean(getPin());
  btn.classList.toggle("unlocked", open);
  btn.textContent = open ? "🔓 Unlocked" : "🔒 Locked";
  btn.title = open ? "You can record games here. Click to lock it again on this device."
    : "A PIN is needed to record or change games. Click to enter it.";
}

$("lock-btn").addEventListener("click", () => {
  if (getPin()) { forgetPin(); renderLock(); } else askPin();
});

// ---------------------------------------------------------------- render

function renderCards(m) {
  for (const n of [1, 2]) {
    const other = 3 - n;
    const score = m[`score${n}`];
    const toGo = m.target - score;
    const leader = m[`score${n}`] > m[`score${other}`];
    const card = $(`card${n}`);
    card.classList.toggle("leader", leader);
    card.replaceChildren(
      h("div", { class: "score" }, score),
      h("div", {},
        h("div", { class: "who" }, m[`player${n}`]),
        h("div", { class: "meta" },
          m.winner === n ? "Match winner!" : `${toGo} to go`,
          ` · ${m[`wins${n}`]} win${m[`wins${n}`] === 1 ? "" : "s"}`,
          m[`skunks${n}`] ? ` · ${m[`skunks${n}`]} skunk${m[`skunks${n}`] === 1 ? "" : "s"}` : "",
          m[`doubles${n}`] ? ` · ${m[`doubles${n}`]} double${m[`doubles${n}`] === 1 ? "" : "s"}` : ""),
        statLine(m, n)));
  }
  const diff = Math.abs(m.score1 - m.score2);
  $("versus").replaceChildren(
    h("strong", {}, diff === 0 ? "Even" : `+${diff}`),
    diff === 0 ? "all square" : `${m[`player${m.score1 > m.score2 ? 1 : 2}`]} leads`);
}

// "Spread +142 · avg win by 25 · best run 6", leaving out what there isn't data for.
function statLine(m, n) {
  const st = m.stats || {};
  const parts = [];
  const sp = st[`spread${n}`];
  if (sp != null) parts.push(`spread ${sp > 0 ? "+" : sp < 0 ? "\u2212" : ""}${Math.abs(sp)}`);
  if (st[`margin${n}`] != null) parts.push(`avg win by ${Math.round(st[`margin${n}`])}`);
  if (st[`best${n}`] > 1) parts.push(`best run ${st[`best${n}`]}`);
  if (!parts.length) return null;
  const line = parts.join(" · ");
  return h("div", { class: "meta stat-line",
    title: `Spread: 121 minus the loser's score, plus when you win and minus when you lose (tournament scorecard style). Uses games with a loser's score: ${st.scored_games} so far.` },
    line[0].toUpperCase() + line.slice(1));
}

function renderBanner(m) {
  if (!m.winner) return $("banner").replaceChildren();
  const loser = 3 - m.winner;
  const extra = m.match_skunk === "double" ? `Double skunk — ${m[`player${loser}`]} never made it past ${m.double_line - 1}.`
    : m.match_skunk ? `Skunked — ${m[`player${loser}`]} finished under ${m.skunk_line}.`
    : `Final: ${m[`score${m.winner}`]} – ${m[`score${loser}`]} over ${m.games_played} games.`;
  $("banner").replaceChildren(h("div", { class: "banner" },
    `🏆 ${m[`player${m.winner}`]} wins the match!`, h("small", {}, extra)));
}

function renderEntry(m) {
  $("w1-label").textContent = m.player1;
  $("w2-label").textContent = m.player2;
  const over = Boolean(m.winner);
  for (const el of $("entry").elements) el.disabled = over;
  $("entry-panel").style.opacity = over ? 0.55 : 1;
  $("entry-error").textContent = over ? "This match is over. Start a new match from the All matches page." : "";
}

function renderStats(m) {
  const items = [];
  items.push(h("div", { class: "stat" }, h("strong", {}, m.games_played), "games played"));
  if (m.streak && m.streak.count > 1) {
    items.push(h("div", { class: "stat" }, h("span", { class: `dot p${m.streak.player}` }),
      h("strong", {}, m.streak.count), `in a row for ${m[`player${m.streak.player}`]}`));
  }
  const totalSkunks = m.skunks1 + m.skunks2;
  if (totalSkunks) items.push(h("div", { class: "stat" }, h("strong", {}, totalSkunks), `skunk${totalSkunks === 1 ? "" : "s"}`));
  const totalDoubles = m.doubles1 + m.doubles2;
  if (totalDoubles) items.push(h("div", { class: "stat" }, h("strong", {}, totalDoubles), `double skunk${totalDoubles === 1 ? "" : "s"}`));
  if (m.stats && m.stats.margin != null) {
    items.push(h("div", { class: "stat", title: `Average of 121 minus the loser's score, over ${m.stats.scored_games} games` },
      h("strong", {}, Math.round(m.stats.margin)), "avg margin of victory"));
  }
  $("stats").replaceChildren(...items);
}

function renderHistory(m) {
  $("history-count").textContent = m.games_played ? `newest first` : "";
  if (!m.games.length) {
    $("history").replaceChildren(h("div", { class: "empty" }, "No games recorded yet. Peg the first one above."));
    return;
  }
  const rows = [...m.games].reverse().map((g) => h("tr", { class: g.id === lastAddedId ? "new" : "" },
    h("td", { class: "num" }, `#${g.number}`),
    h("td", {}, fmtDate(g.played_on)),
    h("td", {},
      h("span", { class: `dot p${g.winner}` }), m[`player${g.winner}`],
      g.skunk === 2 ? h("span", { class: "tag skunk double" }, "DOUBLE SKUNK")
        : g.skunk ? h("span", { class: "tag skunk" }, "SKUNK") : null),
    h("td", {}, `+${g.points}`),
    h("td", {}, g.loser_score == null ? "—" : g.loser_score),
    h("td", { class: "running" }, `${g.score1} – ${g.score2}`),
    h("td", { class: "notes" }, g.notes || ""),
    h("td", { class: "del" }, h("button", {
      type: "button", title: `Delete game #${g.number}`, "aria-label": `Delete game #${g.number}`,
      onclick: () => deleteGame(g),
    }, "✕"))));
  $("history").replaceChildren(h("table", {},
    h("thead", {}, h("tr", {},
      h("th", {}, "#"), h("th", {}, "Date"), h("th", {}, "Winner"), h("th", {}, "Pts"),
      h("th", {}, "Loser's score"), h("th", {}, `${m.player1} – ${m.player2}`), h("th", {}, "Notes"), h("th", {}, ""))),
    h("tbody", {}, rows)));
}

function render(m) {
  state = m;
  document.title = `${m.name} · A Cribbage Game of Cribbage Games`;
  $("match-name").textContent = m.name;
  if (!board || board.target !== m.target) board = CribBoard.create($("board"), m.target);
  board.update(m);
  $("tagline").textContent = `Games to 121 · win pegs 1 · skunk 2 · double skunk 3 · first to ${m.target} wins the match`;
  renderCards(m);
  renderBanner(m);
  renderEntry(m);
  renderStats(m);
  renderHistory(m);
  renderLock();
}

async function loadSwitcher() {
  const matches = await api("/api/matches");
  const sel = $("switch");
  sel.replaceChildren(...matches.map((m) =>
    h("option", { value: m.id, selected: m.id === matchId },
      `${m.name} (${m.score1}–${m.score2})${m.winner ? " ✓" : ""}`)));
}

// ---------------------------------------------------------------- actions

$("switch").addEventListener("change", (e) => { location.href = `/match/${e.target.value}`; });

$("loser").addEventListener("input", () => {
  if (skunkTouched) return;
  const v = $("loser").value;
  const n = Number(v);
  setSkunk(v === "" ? 0 : n < DOUBLE_SKUNK_LINE ? 2 : n < SKUNK_LINE ? 1 : 0);
});
for (const r of document.querySelectorAll('input[name="skunk"]')) {
  r.addEventListener("change", () => { skunkTouched = true; });
}

$("entry").addEventListener("submit", async (e) => {
  e.preventDefault();
  const err = $("entry-error");
  err.textContent = "";
  const winner = Number(new FormData($("entry")).get("winner"));
  if (!winner) { err.textContent = "Pick who won the game."; return; }
  $("submit").disabled = true;
  try {
    const before = new Set(state.games.map((g) => g.id));
    const body = {
      winner,
      skunk: Number(new FormData($("entry")).get("skunk")),
      loser_score: $("loser").value === "" ? null : Number($("loser").value),
      played_on: $("date").value || todayISO(),
      notes: $("notes").value,
    };
    const m = await withPin((headers) =>
      api(`/api/matches/${matchId}/games`, { method: "POST", headers, body }));
    lastAddedId = (m.games.find((g) => !before.has(g.id)) || {}).id;
    $("entry").reset();
    $("date").value = todayISO();
    skunkTouched = false;
    render(m);
    loadSwitcher();
    loadTrmnl();
  } catch (ex) {
    if (!(ex instanceof Cancelled)) err.textContent = ex.message;
  } finally {
    if (!state.winner) $("submit").disabled = false;
  }
});

async function deleteGame(g) {
  if (!confirm(`Delete game #${g.number} (${state[`player${g.winner}`]} +${g.points})? This can't be undone.`)) return;
  try {
    const m = await withPin((headers) =>
      api(`/api/matches/${matchId}/games/${g.id}`, { method: "DELETE", headers }));
    lastAddedId = null;
    render(m);
    loadSwitcher();
  } catch (ex) { if (!(ex instanceof Cancelled)) alert(ex.message); }
}

$("edit-btn").addEventListener("click", () => {
  $("e-name").value = state.name;
  $("e-p1").value = state.player1;
  $("e-p2").value = state.player2;
  $("e-pin").value = "";
  $("e-pin").disabled = false;
  $("e-pin-remove").checked = false;
  $("e-pin-label").textContent = state.locked ? "New PIN (leave blank to keep the current one)" : "PIN (optional, 4 digits)";
  $("e-pin").placeholder = state.locked ? "••••" : "none";
  $("e-pin-remove-row").hidden = !state.locked;
  $("edit-error").textContent = "";
  $("edit-dialog").showModal();
});

$("edit-save").addEventListener("click", async (e) => {
  e.preventDefault();
  const body = { name: $("e-name").value, player1: $("e-p1").value, player2: $("e-p2").value };
  const newPin = $("e-pin").value.trim();
  if ($("e-pin-remove").checked) body.pin = "";
  else if (newPin) {
    if (!/^\d{4}$/.test(newPin)) { $("edit-error").textContent = "The PIN must be exactly 4 digits."; return; }
    body.pin = newPin;
  }
  try {
    const m = await withPin((headers) => api(`/api/matches/${matchId}`, { method: "PATCH", headers, body }));
    if (body.pin === "") forgetPin();
    else if (body.pin) savePin(body.pin, Boolean(localStorage.getItem(pinKey)));
    render(m);
    $("edit-dialog").close();
    loadSwitcher();
  } catch (ex) { if (!(ex instanceof Cancelled)) $("edit-error").textContent = ex.message; }
});

$("e-pin-remove").addEventListener("change", () => {
  $("e-pin").disabled = $("e-pin-remove").checked;
  if ($("e-pin-remove").checked) $("e-pin").value = "";
});

$("delete-match").addEventListener("click", async () => {
  if (!state) return;
  if (!confirm(`Delete the match "${state.name}" and all ${state.games_played} of its games? This can't be undone.`)) return;
  try {
    await withPin((headers) => api(`/api/matches/${matchId}`, { method: "DELETE", headers }));
  } catch (ex) { if (!(ex instanceof Cancelled)) alert(ex.message); return; }
  forgetPin();
  location.href = "/";
});

// ---------------------------------------------------------------- TRMNL

let trmnl = null;

function renderTrmnl() {
  const btn = $("trmnl-btn");
  if (!trmnl || !trmnl.configured) { btn.hidden = true; return; }
  btn.hidden = false;
  const pinned = trmnl.pinned_match_id === matchId;
  const showing = trmnl.showing_match_id === matchId;
  btn.classList.toggle("on", showing);
  btn.textContent = pinned ? "📟 Pinned to TRMNL" : showing ? "📟 On TRMNL (auto)" : "📟 Show on TRMNL";
  const parts = [pinned ? "Click to go back to automatic (the most recently played match)."
    : "Click to pin this match to your TRMNL display."];
  if (trmnl.last_success_at) parts.push(`Last sent ${new Date(trmnl.last_success_at).toLocaleString()}.`);
  if (trmnl.pending && trmnl.next_push_in) parts.push(`Next update in about ${Math.ceil(trmnl.next_push_in / 60)} min.`);
  if (trmnl.last_error) parts.push(`Last error: ${trmnl.last_error}`);
  btn.title = parts.join(" ");
}

async function loadTrmnl() {
  try { trmnl = await api("/api/trmnl"); } catch { trmnl = null; }
  renderTrmnl();
}

$("trmnl-btn").addEventListener("click", async () => {
  const pinned = trmnl && trmnl.pinned_match_id === matchId;
  try {
    trmnl = await api("/api/trmnl", { method: "PUT", body: { match_id: pinned ? null : matchId } });
    renderTrmnl();
  } catch (ex) { alert(ex.message); }
});

// ---------------------------------------------------------------- boot

api(`/api/matches/${matchId}`)
  .then((m) => { render(m); loadTrmnl(); return loadSwitcher(); })
  .catch((ex) => {
    $("match-name").textContent = ex.message;
    $("entry-panel").hidden = true;
  });
