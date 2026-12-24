#!/usr/bin/env python3
"""Generate read-only structural tips and approval-gated pruning proposals in .wjhrouting/proposals.md."""

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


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
    total_runs = network.get("total_runs", 0)

    atrophy_threshold = float(config.get("atrophy_threshold", 0.25))
    min_runs = int(config.get("min_runs_before_prune", 5))
    oversized_limit = int(config.get("oversized_file_tokens", 3000))
    max_depth = int(config.get("max_recommended_depth", 4))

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

        if role not in {"entry", "router"}:
            if total_runs >= min_runs and cond < atrophy_threshold and visits == 0:
                pruning_candidates.append(
                    {
                        "path": path,
                        "reason": f"Atrophied (D={cond:.2f} < {atrophy_threshold}, 0 visits across {total_runs} runs)",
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

        if est_tok > oversized_limit:
            bloat_candidates.append(
                {
                    "path": path,
                    "est_tokens": est_tok,
                    "role": role,
                    "tip": "Split into a concise router/index plus focused sub-modules so agents load only what a task needs.",
                }
            )

        if depth > max_depth:
            nesting_candidates.append({"path": path, "depth": depth})

    crowded_dirs = [(d, c) for d, c in dir_counts.items() if c > 15]
    shortcuts = sorted(
        [e for e in edges if e.get("direct_hop")],
        key=lambda e: (-e.get("conductivity", 0.0), -e.get("traversals", 0)),
    )

    lines = [
        "# wjhrouting Structural Proposals & Pruning Review",
        f"Generated: `{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}` | Archetype: `{config.get('archetype')}` | Total Runs: `{total_runs}`",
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
                f"- None yet. Atrophy proposals activate after `{min_runs}` logged runs (currently `{total_runs}`)."
            )
        else:
            lines.append("- No nodes currently meet the atrophy or dead-end pruning threshold.")

    lines.extend(["", "## 2. Token-Bloat & Modularization Tips"])
    if bloat_candidates:
        bloat_candidates.sort(key=lambda x: -x["est_tokens"])
        for item in bloat_candidates:
            lines.append(
                f"- `{item['path']}` [{item['role']}] (~{item['est_tokens']} tok > {oversized_limit} threshold) - {item['tip']}"
            )
    else:
        lines.append(f"- All files are within the `{oversized_limit}`-token single-file budget.")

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
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
