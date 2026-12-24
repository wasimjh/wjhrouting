#!/usr/bin/env python3
"""Generate read-only structural tips and approval-gated pruning proposals in .wjhrouting/proposals.md."""

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


def node_natural_cluster(path: str) -> str:
    return path.split("/")[0] if "/" in path else "default"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate ranked refactor tips and pruning proposals (never auto-deletes).")
    parser.add_argument("target", help="Target repository directory containing .wjhrouting/")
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

    nodes: dict = network.get("nodes", {})
    edges: list[dict] = network.get("edges", [])
    clusters: dict = network.get("clusters", {})
    reflex_warnings: dict = network.get("reflex_warnings", {})
    total_runs = network.get("total_runs", 0)

    atrophy_threshold = float(config.get("atrophy_threshold", 0.25))
    min_runs = int(config.get("min_runs_before_prune", 5))
    oversized_limit = int(config.get("oversized_file_tokens", 3000))
    max_depth = int(config.get("max_recommended_depth", 4))
    reflex_min_hits = int(config.get("reflex_min_hits", 2))

    pruning_candidates = []
    bloat_candidates = []
    nesting_candidates = []
    dir_counts: Counter = Counter()

    for path, meta in nodes.items():
        parent_dir = path.rsplit("/", 1)[0] if "/" in path else "."
        dir_counts[parent_dir] += 1

        cond = float(meta.get("conductivity", 1.0))
        visits = int(meta.get("visits", 0))
        dead_hits = int(meta.get("dead_end_hits", 0))
        est_tok = int(meta.get("est_tokens", 0))
        depth = int(meta.get("depth", 0))
        role = meta.get("role", "leaf")
        load_policy = meta.get("load_policy", "on_demand")

        if role not in {"entry", "router"} and load_policy != "never_fetch":
            is_atrophied = False
            atrophy_reason = ""
            if visits == 0:
                if clusters:
                    nc = node_natural_cluster(path)
                    c_info = clusters.get(nc)
                    if c_info and int(c_info.get("runs", 0)) >= min_runs:
                        c_cond = float(c_info.get("nodes", {}).get(path, cond))
                        if c_cond < atrophy_threshold:
                            is_atrophied = True
                            atrophy_reason = (
                                f"Atrophied in cluster `{nc}` (D={c_cond:.2f} < {atrophy_threshold}, "
                                f"0 visits across {c_info['runs']} cluster runs)"
                            )
                elif total_runs >= min_runs and cond < atrophy_threshold:
                    is_atrophied = True
                    atrophy_reason = f"Atrophied (D={cond:.2f} < {atrophy_threshold}, 0 visits across {total_runs} runs)"

            if is_atrophied:
                pruning_candidates.append(
                    {
                        "path": path,
                        "reason": atrophy_reason,
                        "est_tokens": est_tok,
                        "action": "Archive to `_archive/` or confirm removal after checking inbound references.",
                    }
                )
            elif dead_hits >= 3 and dead_hits > visits:
                pruning_candidates.append(
                    {
                        "path": path,
                        "reason": f"Chronic dead-end trap ({dead_hits} dead-end hits vs {visits} productive visits)",
                        "est_tokens": est_tok,
                        "action": "Rename clearly, move to `_archive/`, or add a negative-routing note in `routes.md`.",
                    }
                )

        if load_policy != "never_fetch" and est_tok > oversized_limit:
            if load_policy == "disk_only":
                tip = f"Marked `disk_only`: slice on demand with `python3 .wjhrouting/tools/route.py slice . {path} --query \"<task>\"` instead of loading whole."
            else:
                tip = "Split into a concise router/index plus focused sub-modules so agents load only what a task needs."
            bloat_candidates.append(
                {
                    "path": path,
                    "est_tokens": est_tok,
                    "role": role,
                    "load_policy": load_policy,
                    "tip": tip,
                }
            )

        if depth > max_depth:
            nesting_candidates.append({"path": path, "depth": depth})

    crowded_dirs = [(d, c) for d, c in dir_counts.items() if c > 15]
    shortcuts = sorted(
        [e for e in edges if e.get("direct_hop")],
        key=lambda e: (-e.get("conductivity", 0.0), -e.get("traversals", 0)),
    )
    active_reflex = sorted(
        [(k, v) for k, v in reflex_warnings.items() if int(v.get("hits", 0)) >= reflex_min_hits],
        key=lambda kv: (-int(kv[1].get("hits", 0)), kv[0]),
    )

    lines = [
        "# wjhrouting Structural Proposals & Pruning Review",
        f"Generated: `{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}` | Archetype: `{config.get('archetype')}` | Total Runs: `{total_runs}` | Clusters: `{len(clusters)}`",
        "",
        "> **Safety Rule:** No files have been moved, renamed, or deleted. Review the items below and explicitly approve any change before execution.",
        "",
        "## 1. Pruning & Archiving Candidates (Approval Required)",
    ]

    if pruning_candidates:
        pruning_candidates.sort(key=lambda x: -x["est_tokens"])
        for item in pruning_candidates:
            lines.append(
                f"- [ ] `{item['path']}` (~{item['est_tokens']} tok) - {item['reason']}. **Tip:** {item['action']}"
            )
    else:
        if total_runs < min_runs:
            lines.append(
                f"- None yet. Cluster-scoped atrophy proposals activate after `{min_runs}` logged runs in a cluster (currently `{total_runs}` total runs)."
            )
        else:
            lines.append("- No nodes currently meet the cluster-scoped atrophy or dead-end pruning threshold.")

    lines.extend(["", "## 2. Token-Bloat & Modularization Tips"])
    if bloat_candidates:
        bloat_candidates.sort(key=lambda x: -x["est_tokens"])
        for item in bloat_candidates:
            lines.append(
                f"- `{item['path']}` [{item['role']}/{item['load_policy']}] (~{item['est_tokens']} tok > {oversized_limit} threshold) - {item['tip']}"
            )
    else:
        lines.append(f"- All fetchable files are within the `{oversized_limit}`-token single-file budget.")

    lines.extend(["", "## 3. Folder Depth & Organization Tips"])
    if nesting_candidates or crowded_dirs:
        for item in nesting_candidates[:10]:
            lines.append(
                f"- Deep nesting (`depth={item['depth']}` > `{max_depth}`): `{item['path']}` - Consider flattening or adding a direct-hop entry."
            )
        for d, c in crowded_dirs:
            lines.append(
                f"- Crowded folder (`{c}` files): `{d}/` - Group related files or add a short local index."
            )
    else:
        lines.append("- Directory depth and folder density are healthy.")

    lines.extend(["", "## 4. Active Direct-Hop Shortcuts"])
    if shortcuts:
        for e in shortcuts:
            lines.append(
                f"- `{e['source']}` -> `{e['target']}` (D={e['conductivity']:.2f}, hits={e['traversals']})"
            )
    else:
        lines.append("- No direct-hop shortcuts synthesized yet.")

    if active_reflex:
        lines.extend(["", "## 5. Active Reflex Warnings (Recurring Failures)"])
        for key, info in active_reflex:
            c_list = ", ".join(info.get("clusters", [])) or "default"
            lines.append(f"- `{key}` ({info['hits']}x in `{c_list}`): {info.get('reason', '')}")

    out_path = wjh_dir / "proposals.md"
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "ok",
                "proposals_file": str(out_path),
                "pruning_candidates": len(pruning_candidates),
                "bloat_tips": len(bloat_candidates),
                "nesting_tips": len(nesting_candidates),
                "crowded_dirs": len(crowded_dirs),
                "active_shortcuts": len(shortcuts),
                "active_reflex_warnings": len(active_reflex),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
