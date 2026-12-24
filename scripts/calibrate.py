#!/usr/bin/env python3
"""Inspect run_log.jsonl waste ratios and dead-ends to propose (or on --approve apply) reversible load_policy overrides."""

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from init_map import classify_load_policy, render_routes_md


def load_run_log(log_path: Path) -> list[dict]:
    if not log_path.exists():
        return []
    entries: list[dict] = []
    for line in log_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries


def analyze_calibration(network: dict, config: dict, entries: list[dict], min_runs: int) -> dict:
    nodes: dict = network.get("nodes", {})
    total_runs = max(int(network.get("total_runs", 0)), len(entries))
    oversized_limit = int(config.get("oversized_file_tokens", 3000))

    unused_counts: Counter = Counter()
    cluster_wasted_tokens: Counter = Counter()
    cluster_run_counts: Counter = Counter()

    for entry in entries:
        cluster = entry.get("cluster") or "default"
        cluster_run_counts[cluster] += 1
        cluster_wasted_tokens[cluster] += int(entry.get("est_wasted_tokens") or 0)
        for p in entry.get("unused_refs") or []:
            unused_counts[p] += 1

    cluster_stats: dict[str, dict] = {}
    for c_name, c_obj in network.get("clusters", {}).items():
        cluster_stats[c_name] = {
            "runs": int(c_obj.get("runs", cluster_run_counts.get(c_name, 0))),
            "avg_waste_ratio": round(float(c_obj.get("avg_waste_ratio", 0.0)), 4),
            "total_wasted_tokens": int(cluster_wasted_tokens.get(c_name, 0)),
        }

    if total_runs < min_runs:
        return {
            "status": "insufficient_data",
            "total_runs": total_runs,
            "min_runs_required": min_runs,
            "cluster_stats": cluster_stats,
            "recommendations": {"never_fetch": [], "disk_only": []},
        }

    existing_overrides = config.get("load_policy_overrides") or {}
    existing_nf = set(existing_overrides.get("never_fetch") or [])
    existing_do = set(existing_overrides.get("disk_only") or [])

    rec_never_fetch: list[dict] = []
    rec_disk_only: list[dict] = []

    for path, meta in sorted(nodes.items()):
        role = meta.get("role", "leaf")
        policy = meta.get("load_policy", "on_demand")
        visits = int(meta.get("visits", 0))
        dead_hits = int(meta.get("dead_end_hits", 0))
        est_tok = int(meta.get("est_tokens", 0))
        unused_hits = int(unused_counts.get(path, 0))

        if role in {"entry", "router"} or policy == "never_fetch":
            continue

        # Only propose never_fetch if file has ZERO productive visits (prevents feedback-loop lockout of useful files)
        if visits == 0 and (dead_hits >= 3 or unused_hits >= 4):
            if path not in existing_nf:
                reason = (
                    f"{dead_hits} dead-end hits, 0 productive visits"
                    if dead_hits >= 3
                    else f"over-fetched unused {unused_hits}x, 0 productive visits"
                )
                rec_never_fetch.append(
                    {
                        "path": path,
                        "current_policy": policy,
                        "proposed_policy": "never_fetch",
                        "est_tokens": est_tok,
                        "dead_end_hits": dead_hits,
                        "unused_hits": unused_hits,
                        "visits": visits,
                        "reason": reason,
                    }
                )
            continue

        # Propose disk_only (slice-on-demand) for repeatedly over-fetched files while keeping them reachable
        if policy == "on_demand" and path not in existing_do:
            if (unused_hits >= 2 and est_tok >= oversized_limit) or (unused_hits >= 3 and unused_hits > visits):
                reason = (
                    f"large file (~{est_tok} tok) over-fetched unused {unused_hits}x; slice on demand instead"
                    if est_tok >= oversized_limit
                    else f"over-fetched unused {unused_hits}x vs {visits} productive visits; slice on demand instead"
                )
                rec_disk_only.append(
                    {
                        "path": path,
                        "current_policy": policy,
                        "proposed_policy": "disk_only",
                        "est_tokens": est_tok,
                        "dead_end_hits": dead_hits,
                        "unused_hits": unused_hits,
                        "visits": visits,
                        "reason": reason,
                    }
                )

    return {
        "status": "ok",
        "total_runs": total_runs,
        "min_runs_required": min_runs,
        "cluster_stats": cluster_stats,
        "recommendations": {
            "never_fetch": rec_never_fetch,
            "disk_only": rec_disk_only,
        },
    }


def write_calibration_section(wjh_dir: Path, report: dict) -> None:
    prop_path = wjh_dir / "proposals.md"
    marker = "## Calibration Recommendations (Approval Required)"
    lines = [
        marker,
        f"_Calibrated: `{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}` | Runs analyzed: `{report['total_runs']}`_",
        "",
    ]
    nf = report["recommendations"]["never_fetch"]
    do = report["recommendations"]["disk_only"]
    if report["status"] == "insufficient_data":
        lines.append(
            f"- Waiting for `{report['min_runs_required']}` logged runs before recommending policy overrides (currently `{report['total_runs']}`)."
        )
    elif not nf and not do:
        lines.append("- No new `disk_only` or `never_fetch` policy promotions needed.")
    else:
        for item in nf:
            lines.append(
                f"- [ ] Promote `{item['path']}` -> `never_fetch` (~{item['est_tokens']} tok) — {item['reason']}."
            )
        for item in do:
            lines.append(
                f"- [ ] Promote `{item['path']}` -> `disk_only` (~{item['est_tokens']} tok) — {item['reason']}."
            )
        lines.append("")
        lines.append(
            "Apply with `python3 .wjhrouting/tools/calibrate.py . --approve` (revert anytime with `--reset-overrides`)."
        )

    section_text = "\n".join(lines) + "\n"
    if prop_path.exists():
        existing = prop_path.read_text(encoding="utf-8")
        if marker in existing:
            head = existing.split(marker, 1)[0].rstrip()
            prop_path.write_text(head + "\n\n" + section_text, encoding="utf-8")
        else:
            prop_path.write_text(existing.rstrip() + "\n\n" + section_text, encoding="utf-8")
    else:
        prop_path.write_text("# wjhrouting Structural Proposals & Pruning Review\n\n" + section_text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analyze run_log.jsonl waste & dead-ends to propose or apply reversible load_policy overrides."
    )
    parser.add_argument("target", help="Target repository directory containing .wjhrouting/")
    parser.add_argument("--min-runs", type=int, default=None, help="Minimum runs required before recommending overrides")
    parser.add_argument("--approve", action="store_true", help="Apply recommended overrides to config.json and network.json")
    parser.add_argument(
        "--reset-overrides",
        action="store_true",
        help="Clear load_policy_overrides in config.json and re-classify all nodes to defaults",
    )
    args = parser.parse_args()

    root = Path(args.target).resolve()
    wjh_dir = root / ".wjhrouting"
    net_path = wjh_dir / "network.json"
    cfg_path = wjh_dir / "config.json"
    log_path = wjh_dir / "run_log.jsonl"

    if not net_path.exists() or not cfg_path.exists():
        print(f"Error: .wjhrouting/ not initialized in {root}. Run init_map.py first.", file=sys.stderr)
        sys.exit(1)

    config = json.loads(cfg_path.read_text(encoding="utf-8"))
    network = json.loads(net_path.read_text(encoding="utf-8"))

    if args.reset_overrides:
        config["load_policy_overrides"] = {"never_fetch": [], "disk_only": [], "always": []}
        config["updated_at"] = datetime.now(timezone.utc).isoformat()
        for path, meta in network.get("nodes", {}).items():
            meta["load_policy"] = classify_load_policy(
                path, meta.get("role", "leaf"), int(meta.get("est_tokens", 1)), config
            )
        cfg_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        net_path.write_text(json.dumps(network, indent=2) + "\n", encoding="utf-8")
        (wjh_dir / "routes.md").write_text(render_routes_md(network, config), encoding="utf-8")
        print(json.dumps({"status": "reset", "message": "Cleared load_policy_overrides and restored default policies."}, indent=2))
        return

    min_runs = args.min_runs if args.min_runs is not None else int(config.get("min_runs_before_prune", 5))
    entries = load_run_log(log_path)
    report = analyze_calibration(network, config, entries, min_runs=min_runs)
    write_calibration_section(wjh_dir, report)

    applied = {"never_fetch": [], "disk_only": []}
    if args.approve and report["status"] == "ok":
        overrides = config.setdefault("load_policy_overrides", {"never_fetch": [], "disk_only": [], "always": []})
        overrides.setdefault("never_fetch", [])
        overrides.setdefault("disk_only", [])
        overrides.setdefault("always", [])

        for item in report["recommendations"]["never_fetch"]:
            p = item["path"]
            if p not in overrides["never_fetch"]:
                overrides["never_fetch"].append(p)
                applied["never_fetch"].append(p)
            if p in overrides["disk_only"]:
                overrides["disk_only"].remove(p)

        for item in report["recommendations"]["disk_only"]:
            p = item["path"]
            if p not in overrides["disk_only"] and p not in overrides["never_fetch"]:
                overrides["disk_only"].append(p)
                applied["disk_only"].append(p)

        if applied["never_fetch"] or applied["disk_only"]:
            config["updated_at"] = datetime.now(timezone.utc).isoformat()
            for path, meta in network.get("nodes", {}).items():
                meta["load_policy"] = classify_load_policy(
                    path, meta.get("role", "leaf"), int(meta.get("est_tokens", 1)), config
                )
            cfg_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
            net_path.write_text(json.dumps(network, indent=2) + "\n", encoding="utf-8")
            (wjh_dir / "routes.md").write_text(render_routes_md(network, config), encoding="utf-8")

    report["applied"] = applied if args.approve else None
    report["mode"] = "approved" if args.approve else "dry_run"
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
