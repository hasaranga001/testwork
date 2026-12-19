"""
VM Used Space Calculator - small Flask web app.

Run:
    pip install flask
    python app.py
Then open http://127.0.0.1:5000 in your browser.
"""
import csv
import io
import os
import re
import uuid

from flask import Flask, jsonify, render_template_string, request

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB upload limit

# Edit this list to change the preset buttons
PRESETS = ["ora", "pgsql", "mysql", "mongo", "ppmc"]

# Uploaded files are kept in memory, keyed by a token (fine for a personal tool)
DATASETS = {}

SIZE_RE = re.compile(r"^\s*([\d,]*\.?\d+)\s*(GB|TB)\s*$", re.IGNORECASE)


def parse_size_tb(text):
    """'512 GB' -> 0.512, '2.3 TB' -> 2.3, anything else -> None."""
    m = SIZE_RE.match(text or "")
    if not m:
        return None
    value = float(m.group(1).replace(",", ""))
    return value / 1000 if m.group(2).upper() == "GB" else value


def load_csv(raw_bytes):
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    # Skip the header row if the 3rd column of the first row is not a size value
    if rows and len(rows[0]) >= 3 and parse_size_tb(rows[0][2].strip()) is None:
        rows = rows[1:]
    out = []
    for r in rows:
        if len(r) < 3:
            continue
        out.append({"name": r[0].strip(), "state": r[1].strip(), "used": r[2].strip()})
    return out


@app.get("/")
def index():
    return render_template_string(PAGE, presets=PRESETS)


@app.post("/upload")
def upload():
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error="No file selected."), 400
    rows = load_csv(f.read())
    if not rows:
        return jsonify(error="The file has no usable rows. Expected 3 columns: Name, State, Used Space."), 400
    token = uuid.uuid4().hex
    DATASETS.clear()  # keep only the latest upload
    DATASETS[token] = rows
    powered_on = sum(1 for r in rows if r["state"].lower() == "powered on")
    return jsonify(token=token, filename=f.filename, rows=len(rows), powered_on=powered_on)


@app.post("/calc")
def calc():
    data = request.get_json(silent=True) or {}
    rows = DATASETS.get(data.get("token"))
    if rows is None:
        return jsonify(error="Upload a CSV file first."), 400
    term = (data.get("term") or "").strip().lower()

    matches, skipped, total = [], [], 0.0
    for r in rows:
        if r["state"].lower() != "powered on":
            continue
        if term not in r["name"].lower():
            continue
        tb = parse_size_tb(r["used"])
        if tb is None:
            skipped.append({"name": r["name"], "used": r["used"]})
            continue
        total += tb
        matches.append({"name": r["name"], "used": r["used"], "tb": round(tb, 4)})

    return jsonify(term=term, count=len(matches), total_tb=round(total, 4),
                   matches=matches, skipped=skipped)


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VM used space</title>
<style>
  :root {
    --bg: #f3f5f7; --panel: #ffffff; --ink: #1b2430; --muted: #5f6b7a;
    --line: #d9dfe6; --accent: #0b6e6e; --accent-ink: #ffffff; --accent-soft: #dff1f0;
    --warn: #8a5a00; --warn-bg: #fff4d9; --err: #a3262a;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #12171d; --panel: #1b222b; --ink: #e6ebf0; --muted: #96a2b0;
      --line: #2e3844; --accent: #3fb8b0; --accent-ink: #08201f; --accent-soft: #17302f;
      --warn: #f0c36a; --warn-bg: #3a2f14; --err: #ff8a8d;
    }
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--ink);
         font: 16px/1.5 "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif; }
  main { max-width: 860px; margin: 0 auto; padding: 32px 20px 64px; }
  h1 { font-size: 1.6rem; margin: 0 0 4px; letter-spacing: -0.01em; }
  .sub { color: var(--muted); margin: 0 0 24px; }
  section { background: var(--panel); border: 1px solid var(--line); border-radius: 8px;
            padding: 18px 20px; margin-bottom: 16px; }
  h2 { font-size: 1rem; margin: 0 0 12px; }
  button, .btn { font: inherit; cursor: pointer; border-radius: 6px; padding: 8px 16px;
                 border: 1px solid var(--line); background: var(--panel); color: var(--ink); }
  button:hover:not(:disabled), .btn:hover { border-color: var(--accent); }
  button:disabled { opacity: .45; cursor: not-allowed; }
  button:focus-visible, .btn:focus-within, input:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
  .primary { background: var(--accent); color: var(--accent-ink); border-color: var(--accent); }
  .preset.active { background: var(--accent); color: var(--accent-ink); border-color: var(--accent); }
  .row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  #drop { border: 2px dashed var(--line); border-radius: 8px; padding: 22px; text-align: center; }
  #drop.over { border-color: var(--accent); background: var(--accent-soft); }
  #fileinfo { margin-top: 10px; color: var(--muted); min-height: 1.5em; }
  input[type=text] { font: inherit; padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px;
                     background: var(--panel); color: var(--ink); min-width: 220px; }
  #total { font-size: 2.6rem; font-weight: 600; line-height: 1.1; font-variant-numeric: tabular-nums; }
  #total small { font-size: 1.1rem; font-weight: 400; color: var(--muted); }
  .meta { color: var(--muted); margin: 4px 0 14px; }
  .tablewrap { overflow-x: auto; max-height: 380px; overflow-y: auto; border: 1px solid var(--line); border-radius: 6px; }
  table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
  th, td { text-align: left; padding: 7px 12px; border-bottom: 1px solid var(--line); white-space: nowrap; }
  th { position: sticky; top: 0; background: var(--panel); font-weight: 600; }
  td.num, th.num { text-align: right; }
  tbody tr:last-child td { border-bottom: 0; }
  .warn { background: var(--warn-bg); color: var(--warn); padding: 10px 14px; border-radius: 6px; margin-top: 14px; }
  .error { color: var(--err); margin-top: 10px; }
  [hidden] { display: none !important; }
</style>
</head>
<body>
<main>
  <h1>VM used space</h1>
  <p class="sub">Totals the used space of powered-on VMs, in TB (GB values are divided by 1000).</p>

  <section>
    <h2>1. CSV file</h2>
    <div id="drop">
      <div class="row" style="justify-content:center">
        <label class="btn primary" for="file">Browse for CSV file</label>
        <input id="file" type="file" accept=".csv,text/csv" hidden>
        <span class="muted">or drop it here</span>
      </div>
      <div id="fileinfo">Columns expected: Name, State, Used Space</div>
    </div>
    <div id="uploaderror" class="error" hidden></div>
  </section>

  <section>
    <h2>2. VM name contains</h2>
    <div class="row" id="presets">
      {% for p in presets %}<button class="preset" data-term="{{ p }}" disabled>{{ p }}</button>{% endfor %}
    </div>
    <form id="custom" class="row" style="margin-top:12px">
      <input id="term" type="text" placeholder="Other part of a VM name" autocomplete="off" disabled>
      <button id="go" type="submit" disabled>Calculate</button>
      <button id="all" type="button" disabled>All powered-on VMs</button>
    </form>
  </section>

  <section id="result" hidden>
    <h2 id="rtitle">Result</h2>
    <div id="total"></div>
    <div class="meta" id="meta"></div>
    <div class="tablewrap">
      <table>
        <thead><tr><th>VM name</th><th class="num">Used space</th><th class="num">TB</th></tr></thead>
        <tbody id="rows"></tbody>
      </table>
    </div>
    <div id="skipped" class="warn" hidden></div>
  </section>
</main>

<script>
let token = null;
const $ = (id) => document.getElementById(id);
const fileInput = $("file");

function setEnabled(on) {
  document.querySelectorAll(".preset, #term, #go, #all").forEach(el => el.disabled = !on);
}

async function uploadFile(file) {
  $("uploaderror").hidden = true;
  $("result").hidden = true;
  setEnabled(false);
  const fd = new FormData();
  fd.append("file", file);
  try {
    const res = await fetch("upload", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Upload failed.");
    token = data.token;
    $("fileinfo").textContent = `${data.filename}: ${data.rows} VMs, ${data.powered_on} powered on`;
    setEnabled(true);
  } catch (e) {
    $("fileinfo").textContent = "No file loaded.";
    $("uploaderror").textContent = e.message;
    $("uploaderror").hidden = false;
  }
}

async function calculate(term) {
  const res = await fetch("calc", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, term }),
  });
  const data = await res.json();
  if (!res.ok) { alert(data.error || "Calculation failed."); return; }

  $("rtitle").textContent = term ? `Powered-on VMs containing "${term}"` : "All powered-on VMs";
  $("total").innerHTML = `${data.total_tb.toLocaleString(undefined, {minimumFractionDigits: 4, maximumFractionDigits: 4})} <small>TB</small>`;
  $("meta").textContent = `${data.count} VM${data.count === 1 ? "" : "s"} matched`;

  const tbody = $("rows");
  tbody.innerHTML = "";
  for (const m of data.matches) {
    const tr = document.createElement("tr");
    for (const [val, cls] of [[m.name, ""], [m.used, "num"], [m.tb.toFixed(4), "num"]]) {
      const td = document.createElement("td");
      td.textContent = val;
      if (cls) td.className = cls;
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
  if (!data.matches.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 3;
    td.textContent = "No powered-on VMs match this text.";
    tr.appendChild(td);
    tbody.appendChild(tr);
  }

  const sk = $("skipped");
  if (data.skipped.length) {
    sk.hidden = false;
    sk.textContent = "Used space could not be read (not GB or TB) for: " +
      data.skipped.map(s => `${s.name} ("${s.used}")`).join(", ");
  } else {
    sk.hidden = true;
  }
  $("result").hidden = false;
  $("result").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

fileInput.addEventListener("change", () => { if (fileInput.files[0]) uploadFile(fileInput.files[0]); });

const drop = $("drop");
["dragenter", "dragover"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", e => { if (e.dataTransfer.files[0]) uploadFile(e.dataTransfer.files[0]); });

document.querySelectorAll(".preset").forEach(btn => btn.addEventListener("click", () => {
  document.querySelectorAll(".preset").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  $("term").value = "";
  calculate(btn.dataset.term);
}));

$("custom").addEventListener("submit", e => {
  e.preventDefault();
  const t = $("term").value.trim();
  if (!t) return;
  document.querySelectorAll(".preset").forEach(b => b.classList.remove("active"));
  calculate(t);
});

$("all").addEventListener("click", () => {
  document.querySelectorAll(".preset").forEach(b => b.classList.remove("active"));
  $("term").value = "";
  calculate("");
});
</script>
</body>
</html>
"""

if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"),
            port=int(os.environ.get("PORT", "5000")), debug=False)
