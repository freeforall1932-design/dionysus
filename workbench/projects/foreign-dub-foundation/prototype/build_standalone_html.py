#!/usr/bin/env python3
"""Build a single-file offline HTML demo (mock translator in pure JS).

No server, no Qt, no API key. Double-click the file in a browser.
Full Gemini path still needs run_web.py / the exe.
"""
from __future__ import annotations

import html as html_mod
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "DIST" / "subtitle-studio-offline.html"

# Minimal SRT embedded as default sample
SAMPLE_SRT = """1
00:00:00,000 --> 00:00:02,000
Bonjour tout le monde

2
00:00:02,100 --> 00:00:04,000
Comment ça va aujourd'hui ?

3
00:00:04,100 --> 00:00:07,500
Je suis ravi de vous rencontrer enfin.
"""

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Subtitle Studio Offline (mock)</title>
<style>
:root{--bg:#0f141a;--panel:#1a222c;--border:#2c3947;--text:#e7eef5;--muted:#9aabbc;--accent:#3d8bfd;--ok:#2f9e6e;--warn:#e6b84d;--mono:ui-monospace,Menlo,Consolas,monospace}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;background:var(--bg);color:var(--text)}
header{padding:.75rem 1rem;background:var(--panel);border-bottom:1px solid var(--border);display:flex;gap:.75rem;align-items:center;flex-wrap:wrap}
h1{font-size:1rem;margin:0}
main{padding:1rem;max-width:1100px;margin:0 auto}
button{background:var(--accent);border:0;color:#fff;padding:.5rem .9rem;border-radius:6px;cursor:pointer;font-weight:600}
button.sec{background:#334155}button.ok{background:var(--ok)}
textarea{width:100%;min-height:120px;background:var(--panel);border:1px solid var(--border);color:var(--text);font-family:var(--mono);border-radius:6px;padding:.5rem}
table{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--border);border-radius:8px;overflow:hidden;margin-top:.75rem}
th,td{border-bottom:1px solid var(--border);padding:.45rem .55rem;text-align:left;font-size:.88rem;vertical-align:top}
th{color:var(--muted);background:#141b23}
td.num{font-family:var(--mono);color:var(--muted);white-space:nowrap}
td textarea{min-height:3rem;border-color:transparent;background:transparent}
#status{margin:.75rem 0;color:var(--muted);white-space:pre-wrap}
.banner{background:#243041;border:1px solid var(--border);border-radius:8px;padding:.75rem;margin-bottom:.75rem;color:var(--muted);font-size:.9rem}
.hidden{display:none!important}
.row{display:flex;gap:.5rem;flex-wrap:wrap;align-items:end;margin:.5rem 0}
label{display:flex;flex-direction:column;gap:.2rem;font-size:.75rem;color:var(--muted)}
select{background:var(--panel);border:1px solid var(--border);color:var(--text);border-radius:6px;padding:.4rem}
</style>
</head>
<body>
<header>
  <h1>Subtitle Studio <span style="color:var(--muted);font-weight:400">offline HTML · mock only</span></h1>
</header>
<main>
  <div class="banner">
    <strong>Single-file artifact</strong> — no install, no Qt, no server, no API key.
    Translate is a local <em>mock</em> (<code>[EN] …</code>) so you can test load → edit → export.
    For real Gemini / file upload / desktop packaging use
    <code>SubtitleStudioWeb.exe</code> or <code>python3 run_web.py</code>.
  </div>
  <div class="row">
    <button type="button" class="sec" id="btn-sample">Load embedded sample</button>
    <label>Open .srt / .vtt
      <input type="file" id="file" accept=".srt,.vtt"/>
    </label>
    <label>Export mode
      <select id="mode">
        <option value="target_only">English only</option>
        <option value="bilingual">Bilingual</option>
        <option value="source_only">Source only</option>
      </select>
    </label>
    <button type="button" id="btn-tr">Translate (mock)</button>
    <button type="button" class="ok" id="btn-exp">Download .srt</button>
  </div>
  <div id="status">Load a sample or open a subtitle file.</div>
  <table class="hidden" id="tbl">
    <thead><tr><th>ID</th><th>Start</th><th>End</th><th>Source</th><th>English</th></tr></thead>
    <tbody id="body"></tbody>
  </table>
</main>
<script>
const SAMPLE = %SAMPLE%;
let cues = [];

function parseSrt(text) {
  text = text.replace(/\\r\\n/g, "\\n").replace(/\\r/g, "\\n").trim();
  if (text.startsWith("WEBVTT")) {
    const i = text.indexOf("\\n\\n");
    text = i >= 0 ? text.slice(i + 2) : text;
  }
  const out = [];
  const blocks = text.split(/\\n\\s*\\n/);
  let auto = 0;
  for (const block of blocks) {
    const lines = block.split("\\n").filter((l) => l.length || true);
    while (lines.length && !lines[0].trim()) lines.shift();
    if (!lines.length) continue;
    let idx = 0, id = "";
    if (!lines[0].includes("-->")) { id = lines[0].trim(); idx = 1; }
    if (idx >= lines.length || !lines[idx].includes("-->")) continue;
    const m = lines[idx].match(/(\\d{1,2}):(\\d{2}):(\\d{2})[,.](\\d{1,3})\\s*-->\\s*(\\d{1,2}):(\\d{2}):(\\d{2})[,.](\\d{1,3})/);
    if (!m) continue;
    const toS = (h, mi, s, ms) => +h*3600 + +mi*60 + +s + (ms||"0").padEnd(3,"0")/1000;
    const start = toS(m[1],m[2],m[3],m[4]);
    const end = toS(m[5],m[6],m[7],m[8]);
    const body = lines.slice(idx+1).join("\\n").trim();
    auto += 1;
    out.push({ id: id || String(auto), start, end, source: body, target: "" });
  }
  return out;
}

function fmt(t, sep) {
  t = Math.max(0, t);
  const ms = Math.round(t * 1000);
  const h = Math.floor(ms/3600000), m = Math.floor((ms%3600000)/60000),
        s = Math.floor((ms%60000)/1000), x = ms%1000;
  const p = (n,w=2)=>String(n).padStart(w,"0");
  return p(h)+":"+p(m)+":"+p(s)+sep+p(x,3);
}

function render(msg) {
  document.getElementById("status").textContent = msg || "";
  const tbl = document.getElementById("tbl");
  const body = document.getElementById("body");
  if (!cues.length) { tbl.classList.add("hidden"); body.innerHTML=""; return; }
  tbl.classList.remove("hidden");
  body.innerHTML = "";
  cues.forEach((c, i) => {
    const tr = document.createElement("tr");
    tr.innerHTML = "<td class='num'>"+c.id+"</td><td class='num'>"+fmt(c.start,",")+
      "</td><td class='num'>"+fmt(c.end,",")+"</td><td></td><td></td>";
    const src = document.createElement("div");
    src.textContent = c.source;
    tr.children[3].appendChild(src);
    const ta = document.createElement("textarea");
    ta.value = c.target || "";
    ta.addEventListener("change", () => { cues[i].target = ta.value; });
    tr.children[4].appendChild(ta);
    body.appendChild(tr);
  });
}

document.getElementById("btn-sample").onclick = () => {
  cues = parseSrt(SAMPLE);
  render("Loaded embedded sample (" + cues.length + " cues).");
};

document.getElementById("file").onchange = async (ev) => {
  const f = ev.target.files && ev.target.files[0];
  if (!f) return;
  const text = await f.text();
  cues = parseSrt(text);
  render("Loaded " + f.name + " (" + cues.length + " cues).");
};

document.getElementById("btn-tr").onclick = () => {
  if (!cues.length) return render("Nothing to translate.");
  cues.forEach(c => { c.target = "[EN] " + c.source; });
  render("Mock-translated " + cues.length + " cues (offline, no API).");
};

document.getElementById("btn-exp").onclick = () => {
  if (!cues.length) return render("Nothing to export.");
  const mode = document.getElementById("mode").value;
  let out = "WEBVTT\\n\\n";
  for (const c of cues) {
    let text = mode === "source_only" ? c.source
      : mode === "bilingual" ? (c.source + (c.target ? "\\n" + c.target : ""))
      : (c.target || c.source);
    out += fmt(c.start,".") + " --> " + fmt(c.end,".") + "\\n" + text.trim() + "\\n\\n";
  }
  const blob = new Blob(["\\ufeff" + out], {type:"text/vtt;charset=utf-8"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "translated_en.vtt";
  a.click();
  URL.revokeObjectURL(a.href);
  render("Downloaded translated_en.vtt (ids/times from app, not model).");
};

render("Load a sample or open a subtitle file.");
</script>
</body>
</html>
"""


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    page = PAGE.replace("%SAMPLE%", json_dumps(SAMPLE_SRT))
    OUT.write_text(page, encoding="utf-8")
    size = OUT.stat().st_size
    print(f"wrote {OUT} ({size} bytes)")
    return 0


def json_dumps(s: str) -> str:
    import json
    return json.dumps(s)


if __name__ == "__main__":
    raise SystemExit(main())
