# wjhrouting

**wjhrouting** is a universal, cross-agent AI skill inspired by *Physarum polycephalum* (slime mold) transport networks. It attaches a non-invasive `.wjhrouting/` overlay inside any AI skill or AI-native software repository, maps files as interconnected nodes and veins, reinforces token-efficient pathways on every run, creates direct-hop shortcuts, avoids dead-end traps, and proposes folder improvements or pruning only with your approval.

**Repository:** [https://github.com/wasimjh/wjhrouting](https://github.com/wasimjh/wjhrouting) | **License:** MIT

## Features

- **Hybrid & Non-Invasive:** Attaches `.wjhrouting/` and a tiny pointer in `AGENTS.md` (plus optional 1-line `@AGENTS.md` pointers for `CLAUDE.md` and `GEMINI.md` via `--agent-pointers`) without altering existing files.
- **Local & GitHub Support:** Scans local directories directly or shallow-clones public GitHub URLs automatically.
- **Auto-Detect Archetypes:** Distinguishes between AI skills (`SKILL.md`, `references/`, `scripts/`) and AI-native software (`src/`, `agents/`, `prompts/`, `tests/`) to apply tailored token budgets and tips.
- **Input + Output Token Efficiency:** Scores every run using both automatic proxies (estimated tokens read, hop count, dead-end reads, retries) and optional logged `input_tokens` / `output_tokens`.
- **Direct-Hop Synthesis & Trap Avoidance:** Repeated efficient multi-hop chains (`A -> B -> C`) automatically generate 1-hop shortcuts (`A -> C`), while chronic dead-ends surface in an **Avoid** block inside `.wjhrouting/routes.md`.
- **Blind-Agent Walk Test & Crowded-Folder Indexer:** `validate.py --walk-test` checks hop reachability from entry nodes and ignores links inside fenced code blocks; `index_folder.py` creates compact `_index.md` router nodes for crowded folders (>15 files).
- **Approval-Gated Pruning & Safe Executor:** Unvisited or wasteful nodes decay over runs and surface in `.wjhrouting/proposals.md`. Execute approved moves/archives safely via `apply_proposal.py` (dry-run by default; copy-verify-remove + inbound reference rewrite on `--approve`).
- **Zero Dependencies:** Pure Python 3 standard library + plain Markdown/JSON. Degrades gracefully in shell-less agents.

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

# 2. Log a completed agent run (updates conductivity, decay, shortcuts, and dead-end traps)
python3 wjhrouting/scripts/log_run.py ./my-repo \
  --task "add auth middleware" \
  --nodes "AGENTS.md,src/auth/router.py,src/auth/jwt.py" \
  --dead-ends "src/legacy/session.py" \
  --retries 0 \
  --outcome success \
  --input-tokens 2100 \
  --output-tokens 740

# 3. Propose tips, run walk-test, preview crowded-folder indexes, and render graph
python3 wjhrouting/scripts/propose.py ./my-repo
python3 wjhrouting/scripts/validate.py ./my-repo --walk-test
python3 wjhrouting/scripts/index_folder.py ./my-repo --crowded
python3 wjhrouting/scripts/render_graph.py ./my-repo

# 4. Preview and safely apply an approved archive or move
python3 wjhrouting/scripts/apply_proposal.py ./my-repo --archive src/legacy/session.py
python3 wjhrouting/scripts/apply_proposal.py ./my-repo --archive src/legacy/session.py --approve
```

## Attached Overlay Structure

Inside the target repository:

```text
<target-repo>/
├── AGENTS.md                   # Compact 6-line routing hook
├── CLAUDE.md / GEMINI.md       # Optional 1-line @AGENTS.md pointers (--agent-pointers)
└── .wjhrouting/
    ├── config.json             # Archetype, token budgets, decay & threshold settings
    ├── network.json            # Physarum node-vein graph & conductivity weights
    ├── routes.md               # Ultra-compact (<50 lines) shortcuts, top nodes & dead-end traps
    ├── run_log.jsonl           # Append-only telemetry log for every run
    ├── proposals.md            # Ranked tips & pruning candidates awaiting approval
    ├── graph.html              # Interactive offline SVG/HTML network visualization
    └── tools/                  # Local copies of all 7 stdlib scripts for standalone use
```
