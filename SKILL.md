---
name: wjhrouting
description: Universal adaptive folder-structure and node-routing skill inspired by Physarum polycephalum for any AI skill or AI-native software repository (local folder or GitHub URL). Attaches a non-invasive .wjhrouting/ overlay inside the target repo, auto-detects project archetype, indexes stdlib anchors/symbols and load policies, provides an active route.py CLI (query, symbol, slice, brief, web) with cold-start conductivity ramp, logs cluster-scoped token efficiency, Hebbian co-activation, anchor flux, and reflex warnings on every run, reinforces high-efficiency paths with direct-hop shortcuts, and proposes structural refactors or pruning with explicit user approval. Use when asked to map, optimize, route, or evolve a repo or skill folder structure, reduce agent token waste, or invoke @wjhrouting.
---
# wjhrouting

Universal adaptive node-routing and folder-structure evolution skill inspired by *Physarum polycephalum* (v2.1). It maps any local repository or GitHub URL into interconnected nodes and weighted veins, classifies file load policies (`always`, `on_demand`, `disk_only`, `never_fetch`), indexes Markdown headings and code symbols using Python stdlib only, serves compact section-sliced context briefs via `route.py`, learns cluster-scoped conductivity, Hebbian co-activation, anchor flux, and reflex warnings from every agent run, synthesizes direct-hop shortcuts, avoids chronic dead-end traps, and proposes pruning or refactors only with user approval.

Repository: https://github.com/wasimjh/wjhrouting

## When to Use

- The user invokes `wjhrouting` or `@wjhrouting` on a local folder or GitHub repository URL.
- An AI skill or AI-native software repo causes agents to waste input tokens reading bloated folders or lockfiles, or output tokens retrying recurring failures.
- You want a non-invasive routing overlay inside a target repo that serves targeted context slices (`route.py`) and learns from every agent run without mutating user documentation.

## Core Principles

1. **Non-invasive first:** Attach `.wjhrouting/` and a short front-door pointer in `AGENTS.md` without moving, deleting, or editing user docs.
2. **Load policies & section slicing:** Auto-classify lockfiles/minified assets as `never_fetch` and oversized files as `disk_only`, then use `route.py slice` or `route.py brief` to load only relevant sections.
3. **Cluster-scoped nutrient flow:** Paths that finish tasks cleanly with fewer tokens read, fewer hops, and fewer retries gain conductivity within their active cluster, while unrelated clusters decay gently so cross-domain work never causes false atrophy.
4. **Cold-start ramp, co-activation & reflex memory:** `route.py query` smoothly blends lexical matching with learned conductivity (`alpha_eff = alpha * min(1, cluster_runs / cold_start_runs)`), surfaces Hebbian co-activated companion files, and prepends recurring `reflex_warnings`.
5. **Ask before pruning:** Never delete, archive, or move target files without presenting `.wjhrouting/proposals.md` and receiving explicit user approval.

## Workflow

### Step 1: Initialize or Refresh the Map

Run `scripts/init_map.py` against a local directory or a GitHub URL (which it shallow-clones automatically). Add `--agent-pointers` to drop 1-line `@AGENTS.md` pointers for `CLAUDE.md` and `GEMINI.md` if absent, or `--refresh` to upgrade/refresh while preserving learned history:

```bash
python3 scripts/init_map.py <local-path-or-github-url> --agent-pointers
```

This auto-detects the repo archetype (`ai-skill`, `ai-native-software`, or `hybrid`), classifies `role` and `load_policy`, extracts stdlib Markdown anchors and code symbols (Python AST + JS/TS/Rust/Go/Java/C++ regexes), extracts static links/imports as veins, writes `.wjhrouting/` (including all 9 standalone scripts in `.wjhrouting/tools/`), and attaches a compact pointer block to `AGENTS.md`. Read `references/archetypes.md` if you need to inspect or tune archetype heuristics.

### Step 2: Route Every Agent Run

At the start of any task inside a mapped repo, read `.wjhrouting/routes.md` (kept under 50 lines) or invoke the active router directly:

```bash
python3 scripts/route.py brief <target-dir> --task "<task>"
python3 scripts/route.py query <target-dir> "<task>" --top 5
python3 scripts/route.py symbol <target-dir> <SymbolName>
python3 scripts/route.py slice <target-dir> <rel/path> --query "<task>"
python3 scripts/route.py web <target-dir> <rel/path> --depth 1
```

Skip any files listed under Avoid or Never Fetch, and heed any Reflex Warnings surfaced before editing.

### Step 3: Log Run Telemetry

At the end of every agent run, record the path taken and efficiency signals (plus optional `--cluster`, `--fetched`, `--sections`, `--fail-reason`, `--from-git`, and actual token counts):

```bash
python3 scripts/log_run.py <target-dir> \
  --task "short task label" \
  --nodes "path/a,path/b,path/c" \
  --dead-ends "path/unused" \
  --fetched "path/a,path/b,path/c,path/unused" \
  --sections "path/b#section-slug" \
  --retries 0 \
  --outcome success \
  --input-tokens 1800 \
  --output-tokens 650
```

Add `--from-git` to auto-harvest modified/untracked files from git (graceful no-op outside git repos), or `--fail-reason "<error>"` on failed runs to build `reflex_warnings`. This appends one entry to `.wjhrouting/run_log.jsonl`, updates cluster-scoped conductivity, Hebbian `coactivation`, `anchor_flux`, shortcuts, and regenerates `.wjhrouting/routes.md`. If running in a shell-less agent, append a JSON line matching `assets/templates/run_log_entry.json` directly to `.wjhrouting/run_log.jsonl`. See `references/protocol.md` for the exact scoring math.

### Step 4: Propose, Walk-Test, Index, and Visualize

Generate ranked structural tips (cluster-aware atrophy + `load_policy`-aware bloat tips), run the blind-agent hop reachability & anchor-bounds check, preview mini-indexes for crowded folders, and render the visual graph:

```bash
python3 scripts/propose.py <target-dir>
python3 scripts/calibrate.py <target-dir>          # dry-run policy calibration; pass --approve to apply
python3 scripts/validate.py <target-dir> --walk-test
python3 scripts/index_folder.py <target-dir> --crowded
python3 scripts/render_graph.py <target-dir>
```

Pass `--write` to `index_folder.py` only when you want to write `_index.md` router nodes into crowded folders.

### Step 5: Apply Approved Refactors Safely

Preview any candidate move or archive first (read-only dry-run by default), then pass `--approve` only after explicit user confirmation:

```bash
python3 scripts/apply_proposal.py <target-dir> --archive path/to/dead_file.py
python3 scripts/apply_proposal.py <target-dir> --archive path/to/dead_file.py --approve
```

`apply_proposal.py` executes copy, verifies size, rewrites inbound references, removes the old path, and refreshes `.wjhrouting/network.json`. Follow `references/pruning-safety.md` for full guardrails.

## Gotchas

- Never move, rename, or delete target files during initialization or logging; structural edits happen only after explicit user approval of `proposals.md`.
- Keep `.wjhrouting/routes.md` concise (under 50 lines) so the routing layer saves far more tokens than it consumes.
- Always run `scripts/validate.py --walk-test` after any approved refactor to confirm zero broken links, fresh anchor bounds, and clean hop reachability.
