# Physarum Routing Protocol (v2.1)

`wjhrouting` models a repository as a living transport network of **Nodes** (files), **Anchors/Symbols** (in-file sections and code declarations), and **Veins** (directed links between nodes). Nutrient flow rewards pathways that solve tasks cleanly with minimal input and output token waste.

## 1. Network Representation

Stored in `.wjhrouting/network.json`:

- **Nodes (`nodes`)**: Keyed by POSIX relative path (`src/router.py`). Tracks:
  - `role`: `entry`, `router`, `core`, `leaf`, `test`, or `dormant`
  - `load_policy`: `always`, `on_demand`, `disk_only`, or `never_fetch`
  - `est_tokens`: `max(1, round(bytes / 4))`
  - `depth`: folder nesting depth from repo root
  - `conductivity`: float in `[0.05, 5.0]`, initialized at `1.0`
  - `visits`: count of productive runs touching this node
  - `dead_end_hits`: count of runs where this node was opened and abandoned
  - `last_visited_run`: integer run index (`0` if never visited)
  - `anchors`: `[{slug, title, kind, lines: [start, end]}]` (Markdown `##`/`###` headings and Python top-level functions/classes)
  - `symbols`: `[{name, kind, line}]` (Python AST + JS/TS/Rust/Go/Java/C++ regexes)
- **Veins (`edges`)**: Directed transitions `{source, target, kind, conductivity, traversals, direct_hop}`:
  - `kind`: `static` (import/markdown link), `traversal` (agent moved `A -> B`), or `shortcut` (synthesized direct hop `A -> C`)
- **Clusters (`clusters`)**: Keyed by emergent folder/domain name (`src`, `docs`, `default`, etc.). Tracks `{runs, avg_waste_ratio, nodes: {path: D}}`.
- **Hebbian Co-Activation (`coactivation`)**: Unordered pairs `"pathA|pathB": D` reinforced whenever two `on_demand`/`disk_only` files succeed together.
- **Anchor Flux (`anchor_flux`)**: `"path#slug": D` reinforced when a specific section is passed via `--sections`.
- **Reflex Warnings (`reflex_warnings`)**: Normalized failure keys `{hits, reason, clusters, last_seen}` surfaced once `hits >= reflex_min_hits`.

## 2. Nutrient Flow (Input + Output Token Efficiency)

Each logged run produces an efficiency score `E` in `[0.0, 1.0]` combining input efficiency and output efficiency.

### Input Efficiency (`E_in`)
- **Token footprint**: Uses logged `input_tokens` when provided; otherwise sums `est_tokens` of visited + dead-end nodes.
- **Budget ratio**: `r_in = footprint / target_input_budget` (default `8000` tokens for `ai-skill`, `16000` for `ai-native-software`).
- **Dead-end penalty**: Each dead-end file opened subtracts `0.12`.
- **Hop efficiency**: `hop_penalty = max(0.0, (len(nodes) - 4) * 0.05)`.
- `E_in = clamp(1.0 / (1.0 + max(0.0, r_in - 1.0)) - dead_end_penalty - hop_penalty, 0.05, 1.0)`

### Output Efficiency (`E_out`)
- **Outcome base**: `1.0` for `success`, `0.55` for `partial`, `0.15` for `failure`.
- **Retry penalty**: Each retry or error loop subtracts `0.18`.
- **Output token ratio** (when `output_tokens` is logged): if `output_tokens > target_output_budget`, subtract `min(0.35, 0.20 * (output_tokens / budget - 1.0))`.
- `E_out = clamp(outcome_base - retry_penalty - output_penalty, 0.05, 1.0)`

### Combined Nutrient Score
- `E = round(0.45 * E_in + 0.55 * E_out, 4)` (slightly weighted toward clean output token efficiency).

## 3. Cluster-Scoped Conductivity Update and Decay

On every run `t` inside active cluster `C` (explicit `--cluster` or auto-inferred from dominant top-level directory of visited nodes):

1. **Cluster-scoped decay**: Nodes in active cluster `C` decay by `D * (1.0 - gamma)` (default `gamma = 0.15`). Nodes in unrelated clusters decay globally at a gentler rate `gamma * 0.25`, preventing cross-domain work from falsely atrophying other parts of the repo.
2. **Nutrient reinforcement**: Every productively visited node and traversed vein `(u -> v)` gains `+ alpha * E` (default `alpha = 0.45`, clamped to `[0.05, 5.0]`).
3. **Dead-end drag**: Nodes marked in `--dead-ends` lose `-0.10`.
4. **Hebbian co-activation & anchor flux**: On `outcome == "success"`, pairs of non-`always` visited nodes gain `+ alpha * E` in `coactivation` (decaying at `gamma * 0.5`, pruned `<= 0.07`, capped at `max_coactivation_pairs`). Sections in `--sections` gain `+ alpha * E` in `anchor_flux`.

## 4. Cold-Start Query Ramp (`route.py`)

When `route.py query` ranks files for a task:
- Nodes with `load_policy == "never_fetch"` are excluded.
- Lexical score combines word-boundary matches across path segments (`2.5x`), symbols (`2.2x`), and anchors (`2.0x`).
- Conductivity influence ramps linearly with cluster experience:
  `alpha_eff = alpha * min(1.0, cluster_runs / cold_start_runs)` (default `cold_start_runs = 3`).
- On run 0 (`alpha_eff = 0.0`), ranking is 100% lexical; as the cluster matures, learned conductivity smoothly boosts proven files.

## 5. Direct-Hop Shortcut Synthesis

Whenever a run visits a chain of 3 or more nodes `[n_0, n_1, ..., n_k]` with `E >= 0.70`:

- `wjhrouting` records the pair `(n_0 -> n_k)` in `chain_counts`.
- Once `(n_0 -> n_k)` succeeds `>= 2` times cleanly, `wjhrouting` synthesizes a **direct-hop shortcut vein** (`kind: "shortcut"`, `direct_hop: true`, initial conductivity `1.35`) connecting `n_0` directly to `n_k`.
- Top direct-hop shortcuts, `Never Fetch` exclusions, and active `Reflex Warnings` are surfaced in `.wjhrouting/routes.md` (strictly capped `<= 48` lines).

## 6. Policy Calibration (`calibrate.py`)

After `min_runs_before_prune` runs (default `5`), `calibrate.py` inspects `run_log.jsonl` over-fetch counts (`unused_refs`) and `dead_end_hits` to propose reversible `load_policy_overrides` in `.wjhrouting/proposals.md`:
- **`never_fetch`**: Proposed only when `visits == 0` and (`dead_end_hits >= 3` or `unused_hits >= 4`), preventing feedback-loop lockout of any productively used file.
- **`disk_only`**: Proposed for `on_demand` files repeatedly over-fetched unused (`>= 2x` when oversized, or `>= 3x` and `unused_hits > visits`), keeping them searchable and sliceable via `route.py slice`.
- Dry-run by default; pass `--approve` to persist overrides into `config.json` and `--reset-overrides` to revert cleanly.
