#!/usr/bin/env python3
"""Validate .wjhrouting/ overlay health, load_policy, anchor bounds, link integrity, and blind-agent hop reachability."""

import argparse
import json
import os
import re
import sys
from collections import deque
from pathlib import Path

MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)#\s]+)")
AT_PTR_RE = re.compile(r"^\s*@([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)\s*$", re.MULTILINE)
HOOK_START = "<!-- wjhrouting:start -->"
VALID_LOAD_POLICIES = {"always", "on_demand", "disk_only", "never_fetch"}


def strip_fenced_code(text: str) -> str:
    out_lines: list[str] = []
    in_fence = False
    fence_char = ""
    for line in text.splitlines():
        stripped = line.lstrip()
        if not in_fence:
            if stripped.startswith(("```", "~~~")):
                in_fence = True
                fence_char = stripped[:3]
                continue
            out_lines.append(line)
        else:
            if stripped.startswith(fence_char):
                in_fence = False
    return "\n".join(out_lines)


def _version_tuple(ver: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", str(ver))
    return tuple(int(p) for p in parts) if parts else (0,)


def run_walk_test(nodes: dict, edges: list[dict], max_hops: int = 3) -> dict:
    adj: dict[str, set[str]] = {p: set() for p in nodes}
    for e in edges:
        s, t = e.get("source"), e.get("target")
        if s in adj and t in adj:
            adj[s].add(t)

    starts = [p for p, m in nodes.items() if m.get("role") in {"entry", "router"}]
    dist: dict[str, int] = {}
    q: deque[str] = deque()
    for s in starts:
        dist[s] = 0
        q.append(s)

    while q:
        cur = q.popleft()
        for nxt in adj.get(cur, ()):
            if nxt not in dist:
                dist[nxt] = dist[cur] + 1
                q.append(nxt)

    core_nodes = [
        p
        for p, m in nodes.items()
        if m.get("role") == "core" and m.get("load_policy", "on_demand") != "never_fetch"
    ]
    reachable_fast = [p for p in core_nodes if p in dist and dist[p] <= max_hops]
    too_deep = [p for p in core_nodes if p in dist and dist[p] > max_hops]
    islands = [p for p in core_nodes if p not in dist]

    return {
        "entry_router_starts": len(starts),
        "core_total": len(core_nodes),
        "reachable_within_3_hops": len(reachable_fast),
        "deep_core_nodes": sorted(too_deep),
        "unreachable_core_islands": sorted(islands),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate .wjhrouting/ overlay, link integrity, and hop reachability.")
    parser.add_argument("target", help="Target repository directory containing .wjhrouting/")
    parser.add_argument("--walk-test", action="store_true", help="Run blind-agent BFS hop reachability audit")
    parser.add_argument("--strict", action="store_true", help="Exit with code 1 if any warnings or broken links exist")
    args = parser.parse_args()

    root = Path(args.target).resolve()
    wjh_dir = root / ".wjhrouting"
    net_path = wjh_dir / "network.json"
    cfg_path = wjh_dir / "config.json"
    routes_path = wjh_dir / "routes.md"

    errors: list[str] = []
    warnings: list[str] = []

    if not net_path.exists():
        print(json.dumps({"status": "fail", "errors": [".wjhrouting/network.json missing"]}, indent=2))
        sys.exit(1)

    network = json.loads(net_path.read_text(encoding="utf-8"))
    config = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    nodes: dict = network.get("nodes", {})
    edges: list[dict] = network.get("edges", [])

    if _version_tuple(config.get("version", "1.0.0")) >= (2, 0, 0):
        if not (wjh_dir / "tools" / "route.py").exists():
            errors.append(".wjhrouting/tools/route.py is missing for v2.0+ overlay (run init_map.py --refresh)")
    if _version_tuple(config.get("version", "1.0.0")) >= (2, 1, 0):
        if not (wjh_dir / "tools" / "calibrate.py").exists():
            errors.append(".wjhrouting/tools/calibrate.py is missing for v2.1+ overlay (run init_map.py --refresh)")

    for p, meta in nodes.items():
        full = root / p
        if not full.exists():
            errors.append(f"Mapped node missing on disk: {p} (run init_map.py --refresh)")
            continue

        pol = meta.get("load_policy")
        if pol is not None and pol not in VALID_LOAD_POLICIES:
            errors.append(f"Invalid load_policy '{pol}' on {p} (expected one of {sorted(VALID_LOAD_POLICIES)})")

        anchors = meta.get("anchors") or []
        if anchors:
            try:
                line_count = len(full.read_text(encoding="utf-8", errors="ignore").splitlines())
            except OSError:
                line_count = 0
            for anc in anchors:
                bounds = anc.get("lines")
                if not isinstance(bounds, list) or len(bounds) != 2:
                    warnings.append(f"Malformed anchor bounds in {p}#{anc.get('slug', '?')}")
                    continue
                start, end = bounds
                if start < 1 or end < start or (line_count > 0 and end > line_count):
                    warnings.append(
                        f"Stale anchor bounds in {p}#{anc.get('slug', '?')} ({start}-{end} vs {line_count} lines; run init_map.py --refresh)"
                    )

    for e in edges:
        if e.get("source") not in nodes or e.get("target") not in nodes:
            errors.append(f"Dangling vein endpoint: {e.get('source')} -> {e.get('target')}")

    if not routes_path.exists():
        errors.append(".wjhrouting/routes.md is missing")
    else:
        route_lines = routes_path.read_text(encoding="utf-8").splitlines()
        if len(route_lines) > 50:
            warnings.append(f".wjhrouting/routes.md has {len(route_lines)} lines (recommended <= 50)")

    agents_path = root / "AGENTS.md"
    if agents_path.exists():
        hook_count = agents_path.read_text(encoding="utf-8", errors="ignore").count(HOOK_START)
        if hook_count > 1:
            warnings.append(f"AGENTS.md contains {hook_count} wjhrouting hook blocks (expected 1)")

    # Check relative markdown links and @pointer lines (ignoring fenced code blocks)
    for rel_path in nodes:
        if not rel_path.lower().endswith(".md"):
            continue
        full = root / rel_path
        if not full.exists():
            continue
        parent = Path(rel_path).parent
        text = strip_fenced_code(full.read_text(encoding="utf-8", errors="ignore"))

        for target in MD_LINK_RE.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean = target.split("#", 1)[0].split("?", 1)[0]
            if not clean:
                continue
            cand_rel = os.path.normpath(str(parent / clean)).replace("\\", "/")
            if not (root / cand_rel).exists() and not (root / clean).exists():
                errors.append(f"Broken relative markdown link: {rel_path} -> {target}")

        for ptr in AT_PTR_RE.findall(text):
            norm = ptr.lstrip("./")
            if not (root / norm).exists():
                errors.append(f"Broken agent pointer in {rel_path}: @{ptr}")

    walk_result = None
    if args.walk_test:
        walk_result = run_walk_test(nodes, edges, max_hops=3)
        if walk_result["unreachable_core_islands"]:
            warnings.append(
                f"{len(walk_result['unreachable_core_islands'])} core node(s) unreachable from entry/router nodes"
            )
        if walk_result["deep_core_nodes"]:
            warnings.append(
                f"{len(walk_result['deep_core_nodes'])} core node(s) require >3 hops from entry/router nodes"
            )

    status = "pass" if not errors and (not args.strict or not warnings) else "fail"
    report = {
        "status": status,
        "nodes_checked": len(nodes),
        "veins_checked": len(edges),
        "errors": errors,
        "warnings": warnings,
    }
    if walk_result is not None:
        report["walk_test"] = walk_result

    print(json.dumps(report, indent=2))
    if status != "pass":
        sys.exit(1)


if __name__ == "__main__":
    main()
