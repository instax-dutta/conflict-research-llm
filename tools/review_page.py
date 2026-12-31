"""Generate a self-contained dark review page for SFT pairs.

Reads a JSON array of rows and writes one HTML file with no external assets.
Verdicts are kept in localStorage and can be copied out as JSON.
"""
from __future__ import annotations

import json
import pathlib
import sys

TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SFT review</title>
<style>
  :root {
    --bg: #0d1117; --panel: #161b22; --panel-2: #1c2128; --line: #30363d;
    --text: #e6edf3; --muted: #8b949e; --pass: #3fb950; --fail: #f85149;
    --accent: #58a6ff;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--text);
    font: 15px/1.6 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    padding-bottom: 84px;
  }
  header {
    position: sticky; top: 0; z-index: 10; background: rgba(13,17,23,.96);
    border-bottom: 1px solid var(--line); padding: 14px 20px;
    display: flex; flex-wrap: wrap; gap: 12px; align-items: center;
    backdrop-filter: blur(6px);
  }
  header h1 { font-size: 15px; margin: 0 12px 0 0; font-weight: 600; letter-spacing: .2px; }
  .stat { color: var(--muted); font-size: 13px; font-variant-numeric: tabular-nums; }
  .stat b { color: var(--text); }
  .spacer { flex: 1; }
  button {
    background: var(--panel-2); color: var(--text); border: 1px solid var(--line);
    border-radius: 6px; padding: 6px 12px; font-size: 13px; cursor: pointer;
    font-family: inherit;
  }
  button:hover { border-color: var(--accent); }
  button.pass.active { background: rgba(63,185,80,.15); border-color: var(--pass); color: var(--pass); }
  button.fail.active { background: rgba(248,81,73,.15); border-color: var(--fail); color: var(--fail); }
  main { max-width: 980px; margin: 0 auto; padding: 20px; }
  .row {
    background: var(--panel); border: 1px solid var(--line); border-radius: 10px;
    padding: 16px 18px; margin-bottom: 14px;
  }
  .row.pass { border-left: 3px solid var(--pass); }
  .row.fail { border-left: 3px solid var(--fail); }
  .row.hidden { display: none; }
  .meta { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; }
  .badge {
    font-size: 11px; letter-spacing: .4px; text-transform: uppercase;
    padding: 2px 8px; border-radius: 999px; border: 1px solid var(--line); color: var(--muted);
  }
  .badge.task { color: var(--accent); border-color: rgba(88,166,255,.4); }
  .n { color: var(--muted); font-variant-numeric: tabular-nums; margin-right: 4px; }
  .q, .a { margin: 0 0 10px; white-space: pre-wrap; word-wrap: break-word; }
  .q { color: #ffd7a8; }
  .a { color: #cfe3ff; }
  .label { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .6px; display: block; margin-bottom: 2px; }
  .actions { display: flex; gap: 8px; align-items: center; margin-top: 6px; }
  textarea {
    width: 100%; min-height: 38px; resize: vertical; background: var(--panel-2);
    color: var(--text); border: 1px solid var(--line); border-radius: 6px;
    padding: 8px 10px; font: inherit; font-size: 13px; margin-top: 8px;
  }
  footer {
    position: fixed; bottom: 0; left: 0; right: 0; background: rgba(13,17,23,.97);
    border-top: 1px solid var(--line); padding: 12px 20px; display: flex; gap: 10px;
    align-items: center; flex-wrap: wrap;
  }
  footer .hint { color: var(--muted); font-size: 12px; }
  .toast {
    position: fixed; bottom: 74px; left: 50%; transform: translateX(-50%);
    background: var(--panel-2); border: 1px solid var(--line); padding: 8px 14px;
    border-radius: 8px; font-size: 13px; opacity: 0; transition: opacity .2s;
    pointer-events: none;
  }
  .toast.show { opacity: 1; }
</style>
</head>
<body>
<header>
  <h1>SFT review</h1>
  <span class="stat">passed <b id="c-pass">0</b></span>
  <span class="stat">failed <b id="c-fail">0</b></span>
  <span class="stat">unreviewed <b id="c-open">0</b></span>
  <div class="spacer"></div>
  <button id="filter-all">All</button>
  <button id="filter-fail">Failed only</button>
  <button id="filter-open">Unreviewed</button>
</header>

<main id="rows"></main>

<footer>
  <button id="copy">Copy verdicts as JSON</button>
  <button id="download">Download JSON</button>
  <button id="reset">Reset all</button>
  <span class="hint">keys: y pass · n fail · j/k next/prev</span>
</footer>
<div class="toast" id="toast"></div>

<script>
const ROWS = __DATA__;
const KEY = "sft-review-v1";
const state = JSON.parse(localStorage.getItem(KEY) || "{}");

function save() { localStorage.setItem(KEY, JSON.stringify(state)); }
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
}

const container = document.getElementById("rows");
ROWS.forEach((row) => {
  const card = el("div", "row");
  card.dataset.id = row.id;

  const meta = el("div", "meta");
  meta.append(el("span", "n", "#" + row.n));
  meta.append(el("span", "badge task", row.task));
  meta.append(el("span", "badge", row.source));
  meta.append(el("span", "badge", row.split));
  card.append(meta);

  const q = el("div", "q");
  q.append(el("span", "label", "question"));
  q.append(document.createTextNode(row.q));
  card.append(q);

  const a = el("div", "a");
  a.append(el("span", "label", "answer"));
  a.append(document.createTextNode(row.a));
  card.append(a);

  const actions = el("div", "actions");
  const pass = el("button", "pass", "Pass");
  const fail = el("button", "fail", "Fail");
  pass.onclick = () => { state[row.id] = { verdict: "pass", note: note.value.trim() }; save(); paint(); };
  fail.onclick = () => { state[row.id] = { verdict: "fail", note: note.value.trim() }; save(); paint(); };
  actions.append(pass, fail);
  card.append(actions);

  const note = el("textarea");
  note.placeholder = "optional note (why it fails, or what to change)";
  note.value = (state[row.id] && state[row.id].note) || "";
  note.oninput = () => {
    if (state[row.id]) { state[row.id].note = note.value.trim(); save(); }
  };
  card.append(note);

  container.append(card);

  card._paint = () => {
    const v = state[row.id] && state[row.id].verdict;
    card.classList.toggle("pass", v === "pass");
    card.classList.toggle("fail", v === "fail");
    pass.classList.toggle("active", v === "pass");
    fail.classList.toggle("active", v === "fail");
  };
});

function paint() {
  let p = 0, f = 0, o = 0;
  document.querySelectorAll(".row").forEach((card) => {
    card._paint();
    const v = state[card.dataset.id] && state[card.dataset.id].verdict;
    if (v === "pass") p++; else if (v === "fail") f++; else o++;
  });
  document.getElementById("c-pass").textContent = p;
  document.getElementById("c-fail").textContent = f;
  document.getElementById("c-open").textContent = o;
  applyFilter();
}

let mode = "all";
function applyFilter() {
  document.querySelectorAll(".row").forEach((card) => {
    const v = state[card.dataset.id] && state[card.dataset.id].verdict;
    let show = true;
    if (mode === "fail") show = v === "fail";
    if (mode === "open") show = !v;
    card.classList.toggle("hidden", !show);
  });
}

document.getElementById("filter-all").onclick = () => { mode = "all"; applyFilter(); };
document.getElementById("filter-fail").onclick = () => { mode = "fail"; applyFilter(); };
document.getElementById("filter-open").onclick = () => { mode = "open"; applyFilter(); };

function payload() {
  return {
    reviewed: ROWS.filter((r) => state[r.id] && state[r.id].verdict).length,
    total: ROWS.length,
    rows: ROWS.map((r) => ({
      n: r.n, id: r.id, task: r.task, source: r.source,
      verdict: (state[r.id] && state[r.id].verdict) || null,
      note: (state[r.id] && state[r.id].note) || ""
    }))
  };
}

function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 1400);
}

document.getElementById("copy").onclick = async () => {
  const text = JSON.stringify(payload(), null, 2);
  try {
    await navigator.clipboard.writeText(text);
    toast("verdicts copied to clipboard");
  } catch (e) {
    const area = document.createElement("textarea");
    area.value = text; document.body.append(area); area.select();
    document.execCommand("copy"); area.remove();
    toast("verdicts copied");
  }
};

document.getElementById("download").onclick = () => {
  const blob = new Blob([JSON.stringify(payload(), null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "sft-verdicts.json";
  a.click();
  URL.revokeObjectURL(a.href);
};

document.getElementById("reset").onclick = () => {
  if (!confirm("Clear all verdicts?")) return;
  Object.keys(state).forEach((k) => delete state[k]);
  save();
  document.querySelectorAll("textarea").forEach((t) => (t.value = ""));
  paint();
};

let cursor = 0;
document.addEventListener("keydown", (e) => {
  const cards = [...document.querySelectorAll(".row")].filter((c) => !c.classList.contains("hidden"));
  if (!cards.length) return;
  if (e.key === "j" || e.key === "k") {
    cursor = Math.max(0, Math.min(cards.length - 1, cursor + (e.key === "j" ? 1 : -1)));
    cards[cursor].scrollIntoView({ behavior: "smooth", block: "center" });
    return;
  }
  if (e.target.tagName === "TEXTAREA") return;
  const card = cards[Math.min(cursor, cards.length - 1)];
  const id = card.dataset.id;
  if (e.key === "y") { state[id] = { verdict: "pass", note: (state[id] && state[id].note) || "" }; save(); paint(); }
  if (e.key === "n") { state[id] = { verdict: "fail", note: (state[id] && state[id].note) || "" }; save(); paint(); }
});

paint();
</script>
</body>
</html>
"""


def build(rows_path: str, out_path: str) -> None:
    rows = json.loads(pathlib.Path(rows_path).read_text())
    html = TEMPLATE.replace("__DATA__", json.dumps(rows, ensure_ascii=False))
    pathlib.Path(out_path).write_text(html, encoding="utf-8")
    print(f"wrote {out_path}: {len(rows)} rows, {len(html)} bytes")


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
