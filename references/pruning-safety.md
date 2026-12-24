# Hybrid Overlay and Pruning Safety Protocol

`wjhrouting` follows a strict **observe first, propose with evidence, mutate only on approval** policy.

## 1. Non-Invasive Overlay Guarantee

During `init_map.py`, `log_run.py`, `propose.py`, and `render_graph.py`:

- Existing project files are **never moved, renamed, or deleted**.
- Only `.wjhrouting/` and the compact routing hook in `AGENTS.md` are created or updated.
- If `AGENTS.md` already exists, `init_map.py` appends the `<!-- wjhrouting:start --> ... <!-- wjhrouting:end -->` hook block once and never duplicates it on re-runs.

## 2. Approval-Gated Pruning Criteria

A node is proposed for pruning or archiving in `.wjhrouting/proposals.md` only when at least one holds:

1. **Atrophy across runs:** `total_runs >= min_runs_before_prune` (default `5`) AND `conductivity < atrophy_threshold` (default `0.25`) AND `visits == 0`.
2. **Chronic dead-end trap:** `dead_end_hits >= 3` AND `dead_end_hits > visits`.
3. **Orphaned dormant leaf:** Zero inbound static links and zero visits across `>= 5` runs.

Every proposal must include:
- Exact file path and role.
- Evidence (`conductivity`, `visits`, `dead_end_hits`, `est_tokens`).
- Estimated token savings per run.
- Recommended action (`archive to _archive/`, `split into smaller modules`, `merge into parent`, or `add direct-hop alias`).

## 3. Safe Execution Checklist (Only After Explicit User Approval)

When the user approves specific items from `.wjhrouting/proposals.md`:

1. **Check inbound references:** Search the repo for every import, path, or markdown link pointing to the target file.
2. **Watch case-insensitive filesystems:** On macOS and Windows, never rename a file solely by casing (e.g., `context.md` -> `CONTEXT.md`) in one step; use a temporary name first.
3. **Copy -> Verify -> Remove:** Copy the file to its new destination or `_archive/`, update all inbound references, run tests or link verification, and only then remove the old path.
4. **Refresh the map:** Re-run `scripts/init_map.py <target-dir> --refresh` so `.wjhrouting/network.json` and `routes.md` reflect the new topology while preserving existing conductivity history for unchanged paths.
