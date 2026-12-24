# Physarum Routing Protocol

`wjhrouting` models a repository as a living transport network of **Nodes** (files) and **Veins** (directed or undirected links between nodes). Nutrient flow rewards pathways that solve tasks cleanly with minimal input and output token waste.

## 1. Network Representation

Stored in `.wjhrouting/network.json`:

- **Nodes (`nodes`)**: Keyed by POSIX relative path (`src/router.py`). Tracks:
  - `role`: `entry`, `router`, `core`, `leaf`, `test`, or `dormant`
  - `est_tokens`: `max(1, round(bytes / 4))`
  - `depth`: folder nesting depth from repo root
  - `conductivity`: float in `[0.05, 5.0]`, initialized at `1.0`
  - `visits`: count of productive runs touching this node
  - `dead_end_hits`: count of runs where this node was opened and abandoned
  - `last_visited_run`: integer run index (`0` if never visited)
- **Veins (`edges`)**: Directed transitions `{source, target, kind, conductivity, traversals, direct_hop}`:
  - `kind`: `static` (import/markdown link), `traversal` (agent moved `A -> B`), or `shortcut` (synthesized direct hop `A -> C`)
  - `conductivity`: float in `[0.05, 5.0]`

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
- **Output token ratio** (when `output_tokens` is logged): if `output_tokens > target_output_budget` (default `2500` for `ai-skill`, `4000` for `ai-native-software`), subtract `min(0.35, 0.20 * (output_tokens / budget - 1.0))`.
- `E_out = clamp(outcome_base - retry_penalty - output_penalty, 0.05, 1.0)`

### Combined Nutrient Score
- `E = round(0.45 * E_in + 0.55 * E_out, 4)` (slightly weighted toward clean output token efficiency).

## 3. Conductivity Update and Decay

On every run `t`:

1. **Global gentle decay** on all nodes and veins:
   - `D_decayed = max(0.05, D_prev * (1.0 - gamma))` (default `gamma = 0.15`).
2. **Nutrient reinforcement** on every productively visited node and traversed vein `(u -> v)`:
   - `D_new = min(5.0, D_decayed + alpha * E)` (default `alpha = 0.45`).
3. **Dead-end drag** on nodes marked in `--dead-ends`:
   - `D_dead = max(0.05, D_decayed - 0.10)`.

With `gamma = 0.15` and an atrophy threshold of `0.25`, an unvisited node starting at `1.0` crosses the proposal threshold after 9 runs (`0.85^9 = 0.2316`), preventing premature pruning proposals.

## 4. Direct-Hop Shortcut Synthesis

Whenever a run visits a chain of 3 or more nodes `[n_0, n_1, ..., n_k]` with `E >= 0.70`:

- `wjhrouting` records the pair `(n_0 -> n_k)` in `chain_counts`.
- Once `(n_0 -> n_k)` succeeds `>= 2` times cleanly, `wjhrouting` synthesizes a **direct-hop shortcut vein** (`kind: "shortcut"`, `direct_hop: true`, initial conductivity `1.35`) connecting `n_0` directly to `n_k`.
- Top direct-hop shortcuts are promoted to the top of `.wjhrouting/routes.md` so future agents jump in 1 hop instead of walking intermediate directories.
