#!/usr/bin/env python3
"""Log an agent run, update cluster-scoped Physarum conductivity, Hebbian co-activation, anchor flux, and reflex warnings."""

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


def clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def parse_csv_paths(raw: str | None) -> list[str]:
    if not raw:
        return []
    out: list[str] = []
    for item in raw.split(","):
        cleaned = item.strip().lstrip("./").replace("\\", "/")
        if cleaned and cleaned not in out:
            out.append(cleaned)
    return out


def normalize_fail_key(reason: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", reason.lower()).strip("_")
    return cleaned[:64] or "unknown_failure"


def infer_cluster(nodes_visited: list[str], explicit: str | None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    dirs = [p.split("/")[0] for p in nodes_visited if "/" in p]
    if dirs:
        return Counter(dirs).most_common(1)[0][0]
    return "default"


def node_natural_cluster(path: str) -> str:
    return path.split("/")[0] if "/" in path else "default"


def collect_git_paths(root: Path) -> list[str]:
    if not (root / ".git").exists():
        return []
    found: list[str] = []
    try:
        diff = subprocess.run(
            ["git", "diff", "--name-only"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if diff.returncode == 0:
            for line in diff.stdout.splitlines():
                p = line.strip().lstrip("./").replace("\\", "/")
                if p and not p.startswith(".wjhrouting/") and p not in found:
                    found.append(p)
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if status.returncode == 0:
            for line in status.stdout.splitlines():
                if len(line) < 4:
                    continue
                raw_path = line[3:].strip()
                if " -> " in raw_path:
                    raw_path = raw_path.split(" -> ", 1)[1].strip()
                p = raw_path.strip('"').lstrip("./").replace("\\", "/")
                if p and not p.startswith(".wjhrouting/") and p not in found:
                    found.append(p)
    except (OSError, subprocess.SubprocessError):
        return []
    return found


def compute_efficiency(
    nodes_visited: list[str],
    dead_ends: list[str],
    retries: int,
    outcome: str,
    input_tokens: int | None,
    output_tokens: int | None,
    nodes_map: dict,
    config: dict,
) -> tuple[float, float, float]:
    if input_tokens is not None and input_tokens > 0:
        in_footprint = input_tokens
    else:
        in_footprint = sum(
            nodes_map.get(p, {}).get("est_tokens", 250)
            for p in set(nodes_visited + dead_ends)
        )
    in_budget = max(1, config.get("target_input_budget", 12000))
    r_in = in_footprint / in_budget
    dead_end_penalty = len(dead_ends) * 0.12
    hop_penalty = max(0.0, (len(nodes_visited) - 4) * 0.05)
    e_in = clamp(1.0 / (1.0 + max(0.0, r_in - 1.0)) - dead_end_penalty - hop_penalty, 0.05, 1.0)

    outcome_scores = {"success": 1.0, "partial": 0.55, "failure": 0.15}
    base_out = outcome_scores.get(outcome, 0.55)
    retry_penalty = max(0, retries) * 0.18
    out_penalty = 0.0
    if output_tokens is not None and output_tokens > 0:
        out_budget = max(1, config.get("target_output_budget", 3000))
        if output_tokens > out_budget:
            out_penalty = min(0.35, 0.20 * ((output_tokens / out_budget) - 1.0))
    e_out = clamp(base_out - retry_penalty - out_penalty, 0.05, 1.0)

    combined = round(0.45 * e_in + 0.55 * e_out, 4)
    return round(e_in, 4), round(e_out, 4), combined


def count_atrophy_watch(network: dict, config: dict) -> int:
    nodes = network.get("nodes", {})
    clusters = network.get("clusters", {})
    atrophy_threshold = float(config.get("atrophy_threshold", 0.25))
    min_runs = int(config.get("min_runs_before_prune", 5))
    total_runs = int(network.get("total_runs", 0))

    count = 0
    for path, meta in nodes.items():
        if meta.get("role") in {"entry", "router"} or meta.get("load_policy") == "never_fetch":
            continue
        if meta.get("visits", 0) != 0:
            continue
        if clusters:
            nc = node_natural_cluster(path)
            c_info = clusters.get(nc)
            if not c_info or c_info.get("runs", 0) < min_runs:
                continue
            cond = c_info.get("nodes", {}).get(path, meta.get("conductivity", 1.0))
            if cond < atrophy_threshold:
                count += 1
        else:
            if total_runs >= min_runs and meta.get("conductivity", 1.0) < atrophy_threshold:
                count += 1
    return count


def render_routes_md(network: dict, config: dict) -> str:
    nodes = network.get("nodes", {})
    edges = network.get("edges", [])
    clusters = network.get("clusters", {})
    reflex_warnings = network.get("reflex_warnings", {})
    reflex_min_hits = int(config.get("reflex_min_hits", 2))

    shortcuts = sorted(
        [e for e in edges if e.get("direct_hop")],
        key=lambda e: (-e.get("conductivity", 0.0), -e.get("traversals", 0)),
    )[:5]

    top_nodes = sorted(
        [(p, m) for p, m in nodes.items() if m.get("load_policy") != "never_fetch"],
        key=lambda kv: (-kv[1].get("conductivity", 0.0), -kv[1].get("visits", 0), kv[0]),
    )[:8]

    traps = sorted(
        [
            (path, meta)
            for path, meta in nodes.items()
            if meta.get("dead_end_hits", 0) >= 2 and meta.get("dead_end_hits", 0) > meta.get("visits", 0)
        ],
        key=lambda kv: (-kv[1].get("dead_end_hits", 0), -kv[1].get("est_tokens", 0)),
    )[:3]

    never_fetch = sorted(
        [(p, m) for p, m in nodes.items() if m.get("load_policy") == "never_fetch"],
        key=lambda kv: (-kv[1].get("est_tokens", 0), kv[0]),
    )[:4]

    active_reflex = sorted(
        [(k, v) for k, v in reflex_warnings.items() if v.get("hits", 0) >= reflex_min_hits],
        key=lambda kv: (-kv[1].get("hits", 0), kv[0]),
    )[:3]

    total_runs = network.get("total_runs", 0)
    atrophy_count = count_atrophy_watch(network, config)

    lines = [
        "# wjhrouting Fast-Path Map",
        f"Archetype: `{config.get('archetype', 'hybrid')}` | Runs: `{total_runs}` | Nodes: `{len(nodes)}` | Clusters: `{len(clusters)}` | Atrophy watch: `{atrophy_count}`",
        "",
        "## Direct-Hop Shortcuts",
    ]
    if shortcuts:
        for e in shortcuts:
            lines.append(
                f"- `{e['source']}` -> `{e['target']}` (D={e['conductivity']:.2f}, hits={e['traversals']})"
            )
    else:
        lines.append("- *(None yet - shortcuts synthesize automatically after 2 clean multi-hop runs.)*")

    lines.extend(["", "## High-Conductivity Nodes (Read First)"])
    for path, meta in top_nodes:
        pol = meta.get("load_policy", "on_demand")
        pol_tag = f"/{pol}" if pol != "on_demand" else ""
        lines.append(
            f"- `{path}` [{meta['role']}{pol_tag}] ~{meta['est_tokens']} tok | D={meta['conductivity']:.2f} | visits={meta['visits']}"
        )

    if traps:
        lines.extend(["", "## Avoid (Dead-End Traps)"])
        for path, meta in traps:
            lines.append(
                f"- `{path}` (~{meta['est_tokens']} tok | dead_ends={meta['dead_end_hits']}, visits={meta['visits']})"
            )

    if never_fetch:
        lines.extend(["", "## Never Fetch"])
        for path, meta in never_fetch:
            lines.append(f"- `{path}` (~{meta['est_tokens']} tok | load_policy=never_fetch)")

    if active_reflex:
        lines.extend(["", "## Reflex Warnings"])
        for _, info in active_reflex:
            lines.append(f"- ({info['hits']}x) {info.get('reason', '')[:110]}")

    lines.extend(
        [
            "",
            "## Quick Commands",
            "- Route: `python3 .wjhrouting/tools/route.py brief . --task \"<task>\"` (`query`, `symbol`, `slice`, `web`)",
            "- Log: `python3 .wjhrouting/tools/log_run.py . --task \"<task>\" --nodes \"<paths>\" --outcome success`",
        ]
    )
    return "\n".join(lines[:48]) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Log an agent run and update .wjhrouting/ Physarum weights.")
    parser.add_argument("target", help="Target repository directory containing .wjhrouting/")
    parser.add_argument("--task", required=True, help="Short description of the completed task")
    parser.add_argument("--nodes", default="", help="Comma-separated relative paths of productively visited nodes")
    parser.add_argument("--dead-ends", default="", help="Comma-separated relative paths opened then abandoned")
    parser.add_argument("--retries", type=int, default=0, help="Number of retries or error loops during the run")
    parser.add_argument("--outcome", choices=["success", "partial", "failure"], default="success")
    parser.add_argument("--input-tokens", type=int, default=None, help="Optional actual input token count")
    parser.add_argument("--output-tokens", type=int, default=None, help="Optional actual output token count")
    parser.add_argument("--cluster", default=None, help="Optional domain/folder cluster name (auto-inferred if omitted)")
    parser.add_argument("--fail-reason", default="", help="Optional failure/gotcha reason to record in reflex_warnings")
    parser.add_argument("--fetched", default="", help="Comma-separated paths fetched/read during run (for waste_ratio)")
    parser.add_argument("--sections", default="", help="Comma-separated path#slug anchors used during run")
    parser.add_argument("--from-git", action="store_true", help="Auto-harvest modified/untracked paths from git (graceful no-op if unavailable)")
    args = parser.parse_args()

    root = Path(args.target).resolve()
    wjh_dir = root / ".wjhrouting"
    net_path = wjh_dir / "network.json"
    cfg_path = wjh_dir / "config.json"

    if not net_path.exists() or not cfg_path.exists():
        print(f"Error: .wjhrouting/ not initialized in {root}. Run init_map.py first.", file=sys.stderr)
        sys.exit(1)

    config = json.loads(cfg_path.read_text(encoding="utf-8"))
    network = json.loads(net_path.read_text(encoding="utf-8"))

    nodes_visited = parse_csv_paths(args.nodes)
    git_harvested: list[str] = []
    if args.from_git:
        git_harvested = collect_git_paths(root)
        for p in git_harvested:
            if p not in nodes_visited:
                nodes_visited.append(p)

    dead_ends = [p for p in parse_csv_paths(args.dead_ends) if p not in nodes_visited]
    fetched_paths = parse_csv_paths(args.fetched)
    sections_used = [s.strip() for s in args.sections.split(",") if "#" in s.strip()] if args.sections else []

    if not nodes_visited and not dead_ends and not args.fail_reason:
        print("Error: provide --nodes, --dead-ends, --fail-reason, or --from-git with local changes.", file=sys.stderr)
        sys.exit(1)

    nodes_map: dict = network.setdefault("nodes", {})
    for p in nodes_visited + dead_ends + fetched_paths:
        if p not in nodes_map:
            full = root / p
            est_tok = max(1, round(full.stat().st_size / 4)) if full.exists() and full.is_file() else 250
            nodes_map[p] = {
                "role": "core",
                "load_policy": "on_demand",
                "est_tokens": est_tok,
                "depth": p.count("/"),
                "inbound_static": 0,
                "conductivity": 1.0,
                "visits": 0,
                "dead_end_hits": 0,
                "last_visited_run": 0,
                "anchors": [],
                "symbols": [],
            }

    e_in, e_out, efficiency = compute_efficiency(
        nodes_visited,
        dead_ends,
        args.retries,
        args.outcome,
        args.input_tokens,
        args.output_tokens,
        nodes_map,
        config,
    )

    run_id = network.get("total_runs", 0) + 1
    network["total_runs"] = run_id

    gamma = float(config.get("gamma_decay", 0.15))
    gamma_global = gamma * 0.25
    alpha = float(config.get("alpha_reinforce", 0.45))
    active_cluster = infer_cluster(nodes_visited or dead_ends, args.cluster)

    clusters: dict = network.setdefault("clusters", {})
    cluster_obj = clusters.setdefault(active_cluster, {"runs": 0, "avg_waste_ratio": 0.0, "nodes": {}})
    cluster_obj["runs"] = int(cluster_obj.get("runs", 0)) + 1
    cluster_nodes: dict = cluster_obj.setdefault("nodes", {})

    # Seed cluster_nodes with nodes belonging to active_cluster if not yet tracked
    for p, meta in nodes_map.items():
        if node_natural_cluster(p) == active_cluster and p not in cluster_nodes:
            cluster_nodes[p] = float(meta.get("conductivity", 1.0))

    # Decay active cluster nodes at full gamma; other nodes globally at gentler gamma_global
    for p in list(cluster_nodes.keys()):
        cluster_nodes[p] = round(clamp(float(cluster_nodes[p]) * (1.0 - gamma), 0.05, 5.0), 4)

    for p, meta in nodes_map.items():
        decay = gamma if node_natural_cluster(p) == active_cluster else gamma_global
        meta["conductivity"] = round(clamp(meta.get("conductivity", 1.0) * (1.0 - decay), 0.05, 5.0), 4)

    edge_index: dict[tuple[str, str], dict] = {}
    for edge in network.get("edges", []):
        edge["conductivity"] = round(clamp(edge.get("conductivity", 1.0) * (1.0 - gamma_global), 0.05, 5.0), 4)
        edge_index[(edge["source"], edge["target"])] = edge

    for p in nodes_visited:
        meta = nodes_map[p]
        meta["conductivity"] = round(clamp(meta["conductivity"] + alpha * efficiency, 0.05, 5.0), 4)
        meta["visits"] = meta.get("visits", 0) + 1
        meta["last_visited_run"] = run_id
        if meta.get("role") == "dormant":
            meta["role"] = "leaf"
        prev_c = float(cluster_nodes.get(p, meta["conductivity"]))
        cluster_nodes[p] = round(clamp(prev_c + alpha * efficiency, 0.05, 5.0), 4)

    for p in dead_ends:
        meta = nodes_map[p]
        meta["conductivity"] = round(clamp(meta["conductivity"] - 0.10, 0.05, 5.0), 4)
        meta["dead_end_hits"] = meta.get("dead_end_hits", 0) + 1
        if p in cluster_nodes:
            cluster_nodes[p] = round(clamp(float(cluster_nodes[p]) - 0.10, 0.05, 5.0), 4)

    for i in range(len(nodes_visited) - 1):
        src, dst = nodes_visited[i], nodes_visited[i + 1]
        if src == dst:
            continue
        key = (src, dst)
        if key not in edge_index:
            edge_index[key] = {
                "source": src,
                "target": dst,
                "kind": "traversal",
                "conductivity": 0.85,
                "traversals": 0,
                "direct_hop": False,
            }
        e = edge_index[key]
        e["conductivity"] = round(clamp(e["conductivity"] + alpha * efficiency, 0.05, 5.0), 4)
        e["traversals"] = e.get("traversals", 0) + 1

    new_shortcuts: list[str] = []
    min_eff = float(config.get("shortcut_min_efficiency", 0.70))
    min_rep = int(config.get("shortcut_min_repeats", 2))
    chain_counts: dict = network.setdefault("chain_counts", {})

    if len(nodes_visited) >= 3 and efficiency >= min_eff:
        src, dst = nodes_visited[0], nodes_visited[-1]
        if src != dst:
            chain_key = f"{src}->{dst}"
            chain_counts[chain_key] = chain_counts.get(chain_key, 0) + 1
            if chain_counts[chain_key] >= min_rep:
                key = (src, dst)
                if key not in edge_index:
                    edge_index[key] = {
                        "source": src,
                        "target": dst,
                        "kind": "shortcut",
                        "conductivity": 1.35,
                        "traversals": chain_counts[chain_key],
                        "direct_hop": True,
                    }
                    new_shortcuts.append(chain_key)
                else:
                    e = edge_index[key]
                    if not e.get("direct_hop"):
                        e["direct_hop"] = True
                        e["kind"] = "shortcut"
                        new_shortcuts.append(chain_key)
                    e["conductivity"] = round(clamp(e["conductivity"] + alpha * efficiency, 0.05, 5.0), 4)
                    e["traversals"] = max(e.get("traversals", 0) + 1, chain_counts[chain_key])

    # Hebbian co-activation pairs (on success with >= 2 non-always visited nodes)
    coact: dict = network.setdefault("coactivation", {})
    max_coact = int(config.get("max_coactivation_pairs", 64))
    for k in list(coact.keys()):
        decayed = round(float(coact[k]) * (1.0 - gamma * 0.5), 4)
        if decayed <= 0.07:
            del coact[k]
        else:
            coact[k] = decayed
    if args.outcome == "success":
        eligible = [p for p in nodes_visited if nodes_map.get(p, {}).get("load_policy", "on_demand") != "always"]
        if len(eligible) >= 2:
            for i in range(len(eligible)):
                for j in range(i + 1, len(eligible)):
                    a, b = sorted((eligible[i], eligible[j]))
                    if a == b:
                        continue
                    pk = f"{a}|{b}"
                    coact[pk] = round(clamp(float(coact.get(pk, 0.0)) + alpha * efficiency, 0.05, 5.0), 4)
    if len(coact) > max_coact:
        trimmed = sorted(coact.items(), key=lambda kv: -kv[1])[:max_coact]
        network["coactivation"] = dict(trimmed)

    # Anchor flux reinforcement
    anchor_flux: dict = network.setdefault("anchor_flux", {})
    max_flux = int(config.get("max_anchor_flux", 64))
    for k in list(anchor_flux.keys()):
        decayed = round(float(anchor_flux[k]) * (1.0 - gamma * 0.5), 4)
        if decayed <= 0.05:
            del anchor_flux[k]
        else:
            anchor_flux[k] = decayed
    for sec in sections_used:
        anchor_flux[sec] = round(clamp(float(anchor_flux.get(sec, 0.0)) + alpha * efficiency, 0.05, 5.0), 4)
    if len(anchor_flux) > max_flux:
        network["anchor_flux"] = dict(sorted(anchor_flux.items(), key=lambda kv: -kv[1])[:max_flux])

    # Reflex warnings on failure / gotcha reason
    if args.fail_reason.strip():
        reflex: dict = network.setdefault("reflex_warnings", {})
        max_reflex = int(config.get("max_reflex_warnings", 32))
        fkey = normalize_fail_key(args.fail_reason)
        rec = reflex.setdefault(
            fkey,
            {
                "hits": 0,
                "reason": args.fail_reason.strip(),
                "clusters": [],
                "last_seen": "",
            },
        )
        rec["hits"] = int(rec.get("hits", 0)) + 1
        rec["reason"] = args.fail_reason.strip()
        if active_cluster not in rec["clusters"]:
            rec["clusters"].append(active_cluster)
        rec["last_seen"] = datetime.now(timezone.utc).isoformat()
        if len(reflex) > max_reflex:
            trimmed_r = sorted(reflex.items(), key=lambda kv: (-kv[1].get("hits", 0), kv[1].get("last_seen", "")))[:max_reflex]
            network["reflex_warnings"] = dict(trimmed_r)

    # Over-fetch waste telemetry
    unused_refs: list[str] = []
    est_wasted_tokens = 0
    waste_ratio = 0.0
    if fetched_paths:
        visited_set = set(nodes_visited)
        unused_refs = [p for p in fetched_paths if p not in visited_set]
        total_fetched_tok = sum(nodes_map.get(p, {}).get("est_tokens", 250) for p in fetched_paths)
        est_wasted_tokens = sum(nodes_map.get(p, {}).get("est_tokens", 250) for p in unused_refs)
        waste_ratio = round(est_wasted_tokens / max(1, total_fetched_tok), 4)
        prev_avg = float(cluster_obj.get("avg_waste_ratio", 0.0))
        c_runs = cluster_obj["runs"]
        cluster_obj["avg_waste_ratio"] = round(((prev_avg * (c_runs - 1)) + waste_ratio) / c_runs, 4)

    network["edges"] = list(edge_index.values())
    net_path.write_text(json.dumps(network, indent=2) + "\n", encoding="utf-8")
    (wjh_dir / "routes.md").write_text(render_routes_md(network, config), encoding="utf-8")

    entry = {
        "run_id": run_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "task": args.task,
        "cluster": active_cluster,
        "nodes_visited": nodes_visited,
        "dead_ends": dead_ends,
        "retries": args.retries,
        "outcome": args.outcome,
        "input_tokens": args.input_tokens,
        "output_tokens": args.output_tokens,
        "input_efficiency": e_in,
        "output_efficiency": e_out,
        "efficiency_score": efficiency,
        "new_shortcuts": new_shortcuts,
        "unused_refs": unused_refs,
        "est_wasted_tokens": est_wasted_tokens,
        "waste_ratio": waste_ratio,
        "sections_used": sections_used,
        "fail_reason": args.fail_reason.strip() or None,
        "git_harvested": git_harvested,
    }
    with (wjh_dir / "run_log.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")

    print(json.dumps(entry, indent=2))


if __name__ == "__main__":
    main()
