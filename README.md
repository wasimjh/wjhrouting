# wjhrouting

**wjhrouting** (v2.1) is a universal, cross-agent AI skill inspired by *Physarum polycephalum* (slime mold) transport networks. It attaches a non-invasive `.wjhrouting/` overlay inside any AI skill or AI-native software repository, maps files as interconnected nodes and veins, indexes Markdown anchors and code symbols using Python stdlib only, serves section-sliced context briefs via `route.py`, learns cluster-scoped conductivity, Hebbian co-activation, anchor flux, and reflex warnings on every run, creates direct-hop shortcuts, avoids dead-end traps, and proposes folder improvements or pruning only with your approval.

**Repository:** [https://github.com/wasimjh/wjhrouting](https://github.com/wasimjh/wjhrouting) | **License:** MIT

## Features

- **Hybrid & Non-Invasive:** Attaches `.wjhrouting/` and a compact pointer in `AGENTS.md` (plus optional 1-line `@AGENTS.md` pointers for `CLAUDE.md` and `GEMINI.md` via `--agent-pointers`) without altering existing docs or source files.
- **Active Router CLI (`route.py`):** Query best files with a cold-start conductivity ramp (`query`), locate symbols across languages (`symbol`), slice large files down to top-scoring sections (`slice`), emit compact task context bundles (`brief`), and inspect inbound/outbound + co-activated neighbors (`web`).
- **Load Policies & Stdlib Indexing:** Auto-classifies lockfiles/minified assets as `never_fetch` and oversized files as `disk_only`; extracts Markdown `##`/`###` anchors, Python AST symbols/sections, and JS/TS/Rust/Go/Java/C++ declarations with zero external packages.
- **Cluster-Scoped Decay & Hebbian Co-Activation:** Scopes conductivity decay to the active folder/domain cluster so cross-domain work never triggers false atrophy, while pairing files that succeed together into `coactivation` companions.
- **Reflex Memory & Over-Fetch Telemetry:** Recurring `--fail-reason` errors promote into `reflex_warnings` surfaced in `routes.md` and `route.py brief`; `--fetched` tracks `waste_ratio` per cluster; `--from-git` optionally harvests modified paths from git.
- **Direct-Hop Synthesis & Trap Avoidance:** Repeated efficient multi-hop chains (`A -> B -> C`) automatically generate 1-hop shortcuts (`A -> C`), while chronic dead-ends surface in an **Avoid** block inside `.wjhrouting/routes.md`.
- **Blind-Agent Walk Test & Approval-Gated Pruning:** `validate.py --walk-test` verifies hop reachability, `load_policy`, and anchor line bounds; `propose.py` flags cluster-scoped atrophy and `load_policy`-aware bloat tips; `apply_proposal.py` executes approved moves/archives safely.
- **Zero Dependencies & Backward Compatible:** Pure Python 3 standard library + plain Markdown/JSON. Existing v1.2.0 overlays auto-upgrade cleanly via `init_map.py --refresh`.

## Cross-Agent Installation

Clone directly from GitHub (keep the folder named `wjhrouting` so the skill name matches its directory):

```bash
git clone https://github.com/wasimjh/wjhrouting.git ~/.agents/skills/wjhrouting
```

| Agent / Client | Install Location / Command |
| --- | --- |
| **Codex / Shared Agents** | `~/.agents/skills/wjhrouting/` or `.agents/skills/wjhrouting/` |
| **Gemini CLI** | `gemini skills install https://github.com/wasimjh/wjhrouting` (or `~/.gemini/skills/wjhrouting/`) |
| **Claude Code** | `~/.claude/skills/wjhrouting/` or `.claude/skills/wjhrouting/` |
| **Cursor / GitHub Copilot** | Client's configured Agent Skills directory |
| **Any Other Agent** | Provide the `wjhrouting/` folder and instruct it to read `SKILL.md` first |

## Quick Start

```bash
# 1. Initialize on a local repo or GitHub URL (+ optional 1-line CLAUDE.md/GEMINI.md pointers)
python3 wjhrouting/scripts/init_map.py ./my-repo --agent-pointers

# 2. Route before starting a task (brief, query, symbol, slice, or web)
python3 wjhrouting/scripts/route.py brief ./my-repo --task "add auth middleware"
python3 wjhrouting/scripts/route.py symbol ./my-repo verify_jwt

# 3. Log a completed agent run (updates cluster conductivity, co-activation, shortcuts & reflex warnings)
python3 wjhrouting/scripts/log_run.py ./my-repo \
  --task "add auth middleware" \
  --nodes "AGENTS.md,src/auth/router.py,src/auth/jwt.py" \
  --dead-ends "src/legacy/session.py" \
  --fetched "AGENTS.md,src/auth/router.py,src/auth/jwt.py,src/legacy/session.py" \
  --sections "src/auth/jwt.py#verify-jwt" \
  --retries 0 \
  --outcome success \
  --input-tokens 2100 \
  --output-tokens 740

# 4. Propose tips, run walk-test, preview crowded-folder indexes, and render graph
python3 wjhrouting/scripts/propose.py ./my-repo
python3 wjhrouting/scripts/calibrate.py ./my-repo  # dry-run; pass --approve to apply or --reset-overrides to revert
python3 wjhrouting/scripts/validate.py ./my-repo --walk-test
python3 wjhrouting/scripts/index_folder.py ./my-repo --crowded
python3 wjhrouting/scripts/render_graph.py ./my-repo

# 5. Preview and safely apply an approved archive or move
python3 wjhrouting/scripts/apply_proposal.py ./my-repo --archive src/legacy/session.py
python3 wjhrouting/scripts/apply_proposal.py ./my-repo --archive src/legacy/session.py --approve
```

## Attached Overlay Structure

Inside the target repository:

```text
<target-repo>/
├── AGENTS.md                   # Compact routing hook
├── CLAUDE.md / GEMINI.md       # Optional 1-line @AGENTS.md pointers (--agent-pointers)
└── .wjhrouting/
    ├── config.json             # Archetype, budgets, load-policy overrides & v2.0 thresholds
    ├── network.json            # Physarum graph, anchors, symbols, clusters, coactivation & reflex warnings
    ├── routes.md               # Ultra-compact (<50 lines) shortcuts, top nodes, never-fetch & reflex warnings
    ├── run_log.jsonl           # Append-only telemetry log for every run
    ├── proposals.md            # Ranked tips & cluster-scoped pruning candidates awaiting approval
    ├── graph.html              # Interactive offline SVG/HTML network visualization
    └── tools/                  # Local copies of all 9 stdlib scripts (including route.py) for standalone use
```
