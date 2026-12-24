#!/usr/bin/env python3
"""Render a standalone interactive .wjhrouting/graph.html network visualizer (zero external CDNs)."""

import argparse
import json
import sys
from pathlib import Path

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>wjhrouting — Physarum Network Map</title>
<style>
  :root {
    --bg: #0c1017;
    --panel: #151b26;
    --border: #263042;
    --text: #e6edf3;
    --muted: #8b949e;
    --entry: #38bdf8;
    --router: #a78bfa;
    --core: #34d399;
    --leaf: #94a3b8;
    --test: #fb923c;
    --dormant: #f87171;
    --shortcut: #facc15;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    display: flex;
    flex-direction: column;
    height: 100vh;
    overflow: hidden;
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 12px 18px;
    background: var(--panel);
    border-bottom: 1px solid var(--border);
    gap: 12px;
    flex-wrap: wrap;
  }
  header h1 { font-size: 16px; font-weight: 600; letter-spacing: 0.3px; }
  .stats { display: flex; gap: 14px; font-size: 12px; color: var(--muted); }
  .stats strong { color: var(--text); }
  .controls { display: flex; gap: 8px; align-items: center; }
  input[type="search"] {
    background: var(--bg);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 5px 10px;
    font-size: 12px;
    width: 210px;
  }
  label.toggle { font-size: 12px; color: var(--muted); display: flex; align-items: center; gap: 4px; cursor: pointer; }
  main { position: relative; flex: 1; overflow: hidden; }
  svg { width: 100%; height: 100%; display: block; cursor: grab; }
  svg:active { cursor: grabbing; }
  .legend {
    position: absolute;
    bottom: 14px;
    left: 14px;
    background: rgba(21, 27, 38, 0.92);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 11px;
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
  }
  .legend span { display: inline-flex; align-items: center; gap: 5px; }
  .dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
  .tooltip {
    position: absolute;
    pointer-events: none;
    background: rgba(12, 16, 23, 0.96);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 12px;
    line-height: 1.5;
    max-width: 320px;
    display: none;
    box-shadow: 0 8px 24px rgba(0,0,0,0.45);
  }
  .tooltip code { color: #38bdf8; font-size: 11px; word-break: break-all; }
</style>
</head>
<body>
<header>
  <h1><a href="https://github.com/wasimjh/wjhrouting" target="_blank" rel="noopener" style="color:inherit;text-decoration:none;">wjhrouting</a> &middot; Physarum Network Map</h1>
  <div class="stats" id="stats"></div>
  <div class="controls">
    <input type="search" id="search" placeholder="Filter nodes by path...">
    <label class="toggle"><input type="checkbox" id="onlyShortcuts"> Shortcuts only</label>
  </div>
</header>
<main>
  <svg id="canvas"></svg>
  <div class="legend">
    <span><i class="dot" style="background:var(--entry)"></i>Entry</span>
    <span><i class="dot" style="background:var(--router)"></i>Router</span>
    <span><i class="dot" style="background:var(--core)"></i>Core</span>
    <span><i class="dot" style="background:var(--leaf)"></i>Leaf</span>
    <span><i class="dot" style="background:var(--test)"></i>Test</span>
    <span><i class="dot" style="background:var(--dormant)"></i>Dormant/Atrophy</span>
    <span><i class="dot" style="background:var(--shortcut)"></i>Direct-Hop Shortcut</span>
  </div>
  <div class="tooltip" id="tooltip"></div>
</main>
<script>
const DATA = __PAYLOAD__;
const ROLE_COLORS = {
  entry: "#38bdf8",
  router: "#a78bfa",
  core: "#34d399",
  leaf: "#94a3b8",
  test: "#fb923c",
  dormant: "#f87171"
};

const svg = document.getElementById("canvas");
const tooltip = document.getElementById("tooltip");
const searchInput = document.getElementById("search");
const onlyShortcuts = document.getElementById("onlyShortcuts");

const nodeEntries = Object.entries(DATA.network.nodes || {});
const edges = DATA.network.edges || [];
const cfg = DATA.config || {};
const totalRuns = DATA.network.total_runs || 0;
const atrophyThreshold = cfg.atrophy_threshold || 0.25;
const minRuns = cfg.min_runs_before_prune || 5;

const shortcutCount = edges.filter(e => e.direct_hop).length;
document.getElementById("stats").innerHTML =
  `<span>Archetype: <strong>${cfg.archetype || "hybrid"}</strong></span>` +
  `<span>Runs: <strong>${totalRuns}</strong></span>` +
  `<span>Nodes: <strong>${nodeEntries.length}</strong></span>` +
  `<span>Veins: <strong>${edges.length}</strong></span>` +
  `<span>Direct Hops: <strong>${shortcutCount}</strong></span>`;

const W = window.innerWidth || 1200;
const H = (window.innerHeight || 760) - 56;
svg.setAttribute("viewBox", `0 0 ${W} ${H}`);

// Deterministic radial-ring layout grouped by role + conductivity
const ringOrder = { entry: 0, router: 1, core: 2, test: 3, leaf: 4, dormant: 5 };
const groups = {};
nodeEntries.forEach(([id, meta]) => {
  const r = ringOrder[meta.role] ?? 4;
  (groups[r] = groups[r] || []).push({ id, ...meta });
});

const pos = {};
const cx = W / 2, cy = H / 2;
const maxRadius = Math.min(W, H) * 0.42;

Object.entries(groups).forEach(([ringIdx, items]) => {
  const rIdx = Number(ringIdx);
  items.sort((a, b) => (b.conductivity || 0) - (a.conductivity || 0));
  const radius = items.length === 1 && rIdx === 0 ? 0 : Math.max(65, (rIdx + 0.7) / 5.7 * maxRadius);
  items.forEach((item, i) => {
    const angle = (2 * Math.PI * i) / items.length + rIdx * 0.45;
    pos[item.id] = {
      x: cx + radius * Math.cos(angle),
      y: cy + radius * Math.sin(angle),
      ...item
    };
  });
});

function render() {
  const q = searchInput.value.trim().toLowerCase();
  const shortcutsOnly = onlyShortcuts.checked;
  svg.innerHTML = "";

  const edgeGroup = document.createElementNS("http://www.w3.org/2000/svg", "g");
  edges.forEach(e => {
    if (shortcutsOnly && !e.direct_hop) return;
    const a = pos[e.source], b = pos[e.target];
    if (!a || !b) return;
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    line.setAttribute("x1", a.x);
    line.setAttribute("y1", a.y);
    line.setAttribute("x2", b.x);
    line.setAttribute("y2", b.y);
    const width = Math.max(1, Math.min(6, (e.conductivity || 0.5) * 2.2));
    line.setAttribute("stroke-width", width);
    if (e.direct_hop) {
      line.setAttribute("stroke", "#facc15");
      line.setAttribute("stroke-dasharray", "6 4");
      line.setAttribute("opacity", "0.92");
    } else if (e.kind === "traversal") {
      line.setAttribute("stroke", "#38bdf8");
      line.setAttribute("opacity", "0.55");
    } else {
      line.setAttribute("stroke", "#475569");
      line.setAttribute("opacity", "0.35");
    }
    edgeGroup.appendChild(line);
  });
  svg.appendChild(edgeGroup);

  const nodeGroup = document.createElementNS("http://www.w3.org/2000/svg", "g");
  Object.values(pos).forEach(n => {
    const matches = !q || n.id.toLowerCase().includes(q);
    const isAtrophy = totalRuns >= minRuns && (n.conductivity || 1) < atrophyThreshold && (n.visits || 0) === 0;
    const radius = Math.max(6, Math.min(20, 6 + (n.conductivity || 0.5) * 4.5));

    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.setAttribute("opacity", matches ? (isAtrophy ? "0.45" : "0.95") : "0.12");

    const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    circle.setAttribute("cx", n.x);
    circle.setAttribute("cy", n.y);
    circle.setAttribute("r", radius);
    circle.setAttribute("fill", ROLE_COLORS[n.role] || "#94a3b8");
    circle.setAttribute("stroke", isAtrophy ? "#f87171" : "#0c1017");
    circle.setAttribute("stroke-width", isAtrophy ? "2.5" : "1.5");

    const label = document.createElementNS("http://www.w3.org/2000/svg", "text");
    label.setAttribute("x", n.x + radius + 5);
    label.setAttribute("y", n.y + 4);
    label.setAttribute("fill", "#cbd5e1");
    label.setAttribute("font-size", "10.5");
    label.textContent = n.id.split("/").pop();

    g.addEventListener("mousemove", ev => {
      tooltip.style.display = "block";
      tooltip.style.left = (ev.clientX + 14) + "px";
      tooltip.style.top = (ev.clientY - 12) + "px";
      tooltip.innerHTML =
        `<code>${n.id}</code><br>` +
        `Role: <strong>${n.role}</strong> | Depth: ${n.depth}<br>` +
        `Conductivity (D): <strong>${Number(n.conductivity).toFixed(2)}</strong><br>` +
        `Est. Tokens: ~${n.est_tokens} | Visits: ${n.visits} | Dead-ends: ${n.dead_end_hits}` +
        (isAtrophy ? `<br><span style="color:#f87171">Atrophy candidate (awaiting approval)</span>` : "");
    });
    g.addEventListener("mouseleave", () => { tooltip.style.display = "none"; });

    g.appendChild(circle);
    g.appendChild(label);
    nodeGroup.appendChild(g);
  });
  svg.appendChild(nodeGroup);
}

searchInput.addEventListener("input", render);
onlyShortcuts.addEventListener("change", render);
render();
</script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Render standalone .wjhrouting/graph.html from network.json.")
    parser.add_argument("target", help="Target repository directory containing .wjhrouting/")
    args = parser.parse_args()

    root = Path(args.target).resolve()
    wjh_dir = root / ".wjhrouting"
    net_path = wjh_dir / "network.json"
    cfg_path = wjh_dir / "config.json"

    if not net_path.exists() or not cfg_path.exists():
        print(f"Error: .wjhrouting/ not initialized in {root}. Run init_map.py first.", file=sys.stderr)
        sys.exit(1)

    payload = {
        "config": json.loads(cfg_path.read_text(encoding="utf-8")),
        "network": json.loads(net_path.read_text(encoding="utf-8")),
    }
    html = HTML_TEMPLATE.replace("__PAYLOAD__", json.dumps(payload))
    out_path = wjh_dir / "graph.html"
    out_path.write_text(html, encoding="utf-8")
    print(json.dumps({"status": "ok", "graph_html": str(out_path)}, indent=2))


if __name__ == "__main__":
    main()
