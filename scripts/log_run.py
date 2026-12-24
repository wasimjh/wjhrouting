#!/usr/bin/env python3
"""Log an agent run, update Physarum conductivity & decay, and synthesize direct-hop shortcuts."""

import argparse
import json
import sys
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


def render_routes_md(network: dict, config: dict) -> str:
    nodes = network.get("nodes", {})
    edges = network.get("edges", [])
    shortcuts = sorted(
        [e for e in edges if e.get("direct_hop")],
        key=lambda e: (-e.get("conductivity", 0.0), -e.get("traversals", 0)),
    )[:7]

    top_nodes = sorted(
        nodes.items(),
        key=lambda kv: (-kv[1].get("conductivity", 0.0), -kv[1].get("visits", 0), kv[0]),
    )[:10]

    traps = sorted(
        [
            (path, meta)
            for path, meta in nodes.items()
            if meta.get("dead_end_hits", 0) >= 2 and meta.get("dead_end_hits", 0) > meta.get("visits", 0)
        ],
        key=lambda kv: (-kv[1].get("dead_end_hits", 0), -kv[1].get("est_tokens", 0)),
    )[:4]

    atrophy_threshold = config.get("atrophy_threshold", 0.25)
    min_runs = config.get("min_runs_before_prune", 5)
    total_runs = network.get("total_runs", 0)
    atrophy_count = sum(
        1
        for n in nodes.values()
        if total_runs >= min_runs and n.get("conductivity", 1.0) < atrophy_threshold and n.get("visits", 0) == 0
    )

    lines = [
        "# wjhrouting Fast-Path Map",
        f"Archetype: `{config.get('archetype', 'hybrid')}` | Runs: `{total_runs}` | Nodes: `{len(nodes)}` | Atrophy watch: `{atrophy_count}`",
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
        lines.append(
            f"- `{path}` [{meta['role']}] ~{meta['est_tokens']} tok | D={meta['conductivity']:.2f} | visits={meta['visits']}"
        )

    if traps:
        lines.extend(["", "## Avoid (Dead-End Traps - Do NOT Load Unless Required)"])
        for path, meta in traps:
            lines.append(
                f"- `{path}` (~{meta['est_tokens']} tok | dead_ends={meta['dead_end_hits']}, visits={meta['visits']})"
            )

    lines.extend(
        [
            "",
            "## End-of-Run Check-In",
            "Log visited nodes & dead-ends via `.wjhrouting/tools/log_run.py` (or append to `.wjhrouting/run_log.jsonl`).",
        ]
    )
    return "\n".join(lines[:48]) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Log an agent run and update .wjhrouting/ Physarum weights.")
    parser.add_argument("target", help="Target repository directory containing .wjhrouting/")
    parser.add_argument("--task", required=True, help="Short description of the completed task")
    parser.add_argument("--nodes", required=True, help="Comma-separated relative paths of productively visited nodes")
    parser.add_argument("--dead-ends", default="", help="Comma-separated relative paths opened then abandoned")
    parser.add_argument("--retries", type=int, default=0, help="Number of retries or error loops during the run")
    parser.add_argument("--outcome", choices=["success", "partial", "failure"], default="success")
    parser.add_argument("--input-tokens", type=int, default=None, help="Optional actual input token count")
    parser.add_argument("--output-tokens", type=int, default=None, help="Optional actual output token count")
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
    dead_ends = [p for p in parse_csv_paths(args.dead_ends) if p not in nodes_visited]

    nodes_map: dict = network.setdefault("nodes", {})
    for p in nodes_visited + dead_ends:
        if p not in nodes_map:
            full = root / p
            est_tok = max(1, round(full.stat().st_size / 4)) if full.exists() and full.is_file() else 250
            nodes_map[p] = {
                "role": "core",
                "est_tokens": est_tok,
                "depth": p.count("/"),
                "inbound_static": 0,
                "conductivity": 1.0,
                "visits": 0,
                "dead_end_hits": 0,
                "last_visited_run": 0,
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
    alpha = float(config.get("alpha_reinforce", 0.45))

    for meta in nodes_map.values():
        meta["conductivity"] = round(clamp(meta.get("conductivity", 1.0) * (1.0 - gamma), 0.05, 5.0), 4)

    edge_index: dict[tuple[str, str], dict] = {}
    for edge in network.get("edges", []):
        edge["conductivity"] = round(clamp(edge.get("conductivity", 1.0) * (1.0 - gamma), 0.05, 5.0), 4)
        edge_index[(edge["source"], edge["target"])] = edge

    for p in nodes_visited:
        meta = nodes_map[p]
        meta["conductivity"] = round(clamp(meta["conductivity"] + alpha * efficiency, 0.05, 5.0), 4)
        meta["visits"] = meta.get("visits", 0) + 1
        meta["last_visited_run"] = run_id
        if meta.get("role") == "dormant":
            meta["role"] = "leaf"

    for p in dead_ends:
        meta = nodes_map[p]
        meta["conductivity"] = round(clamp(meta["conductivity"] - 0.10, 0.05, 5.0), 4)
        meta["dead_end_hits"] = meta.get("dead_end_hits", 0) + 1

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

    network["edges"] = list(edge_index.values())
    net_path.write_text(json.dumps(network, indent=2) + "\n", encoding="utf-8")
    (wjh_dir / "routes.md").write_text(render_routes_md(network, config), encoding="utf-8")

    entry = {
        "run_id": run_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "task": args.task,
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
    }
    with (wjh_dir / "run_log.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")

    print(json.dumps(entry, indent=2))


if __name__ == "__main__":
    main()
