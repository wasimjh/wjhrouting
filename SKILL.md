---
name: wjhrouting
description: Universal adaptive folder-structure and node-routing skill inspired by Physarum polycephalum for any AI skill or AI-native software repository (local folder or GitHub URL). Attaches a non-invasive .wjhrouting/ overlay inside the target repo, auto-detects project archetype, logs input and output token efficiency on every run, reinforces high-efficiency paths with direct-hop shortcuts, and proposes structural refactors or pruning with explicit user approval. Use when asked to map, optimize, route, or evolve a repo or skill folder structure, reduce agent token waste, or invoke @wjhrouting.
---

# wjhrouting

Universal adaptive node-routing and folder-structure evolution skill inspired by *Physarum polycephalum*. It maps any local repository or GitHub URL into interconnected nodes and weighted veins, reinforces paths that complete tasks cleanly with minimal input and output token waste, synthesizes direct-hop shortcuts, and proposes pruning or refactors only with user approval.

## When to Use

- The user invokes `wjhrouting` or `@wjhrouting` on a local folder or GitHub repository URL.
- An AI skill or AI-native software repo causes agents to waste input tokens reading bloated folders or output tokens retrying and rewriting boilerplate.
- You want a non-invasive routing overlay inside a target repo that learns from every agent run and flags dead-end or noisy structures over time.

## Core Principles

1. **Non-invasive first:** Attach `.wjhrouting/` and a short front-door pointer in `AGENTS.md` without moving or deleting existing files.
2. **Token efficiency is nutrient flow:** Paths that finish tasks cleanly with fewer tokens read, fewer hops, and fewer retries gain conductivity; noisy or unused paths decay.
3. **Direct hopping:** Repeated multi-hop chains (`A -> B -> C`) automatically sprout direct-hop shortcuts (`A -> C`) in `.wjhrouting/routes.md`.
4. **Ask before pruning:** Never delete, archive, or move target files without presenting `.wjhrouting/proposals.md` and receiving explicit user approval.

## Workflow

### Step 1: Initialize or Refresh the Map

Run `scripts/init_map.py` against a local directory or a GitHub URL (which it shallow-clones automatically):

```bash
python3 scripts/init_map.py <local-path-or-github-url>
```

This auto-detects the repo archetype (`ai-skill`, `ai-native-software`, or `hybrid`), classifies files as nodes, extracts static links and imports as veins, writes `.wjhrouting/` inside the target repo, and attaches a compact pointer block to `AGENTS.md`. Read `references/archetypes.md` if you need to inspect or tune archetype heuristics.

### Step 2: Route Every Agent Run

At the start of any task inside a mapped repo, read `.wjhrouting/routes.md` first (kept under 50 lines) to jump directly to the highest-conductivity nodes and direct-hop shortcuts instead of scanning the full directory tree.

### Step 3: Log Output Run Telemetry

At the end of every agent run, record the path taken and efficiency signals (automatic proxies plus optional actual `input_tokens` and `output_tokens`):

```bash
python3 scripts/log_run.py <target-dir> \
  --task "short task label" \
  --nodes "path/a,path/b,path/c" \
  --dead-ends "path/unused" \
  --retries 0 \
  --outcome success \
  --input-tokens 1800 \
  --output-tokens 650
```

This appends one entry to `.wjhrouting/run_log.jsonl`, updates vein conductivity, decays unvisited paths, synthesizes direct-hop shortcuts, and regenerates `.wjhrouting/routes.md`. If running in a shell-less agent, append a JSON line matching `assets/templates/run_log_entry.json` directly to `.wjhrouting/run_log.jsonl`. See `references/protocol.md` for the exact scoring math.

### Step 4: Generate Proposals and Visualize

Generate ranked structural tips and atrophy/pruning candidates:

```bash
python3 scripts/propose.py <target-dir>
python3 scripts/render_graph.py <target-dir>
```

Review `.wjhrouting/proposals.md` and `.wjhrouting/graph.html` with the user. Follow `references/pruning-safety.md` before executing any approved file move, split, or archive.

## Gotchas

- Never move, rename, or delete target files during initialization or logging; structural edits happen only after explicit user approval of `proposals.md`.
- Keep `.wjhrouting/routes.md` concise (under 50 lines) so the routing layer saves far more tokens than it consumes.
- When renaming files after approval on macOS or Windows, watch for case-insensitive collisions (for example, `context.md` vs `CONTEXT.md`).
