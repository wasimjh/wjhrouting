# wjhrouting

**wjhrouting** is a universal, cross-agent AI skill inspired by *Physarum polycephalum* (slime mold) transport networks. It attaches a non-invasive `.wjhrouting/` overlay inside any AI skill or AI-native software repository, maps files as interconnected nodes and veins, reinforces token-efficient pathways on every run, creates direct-hop shortcuts, and proposes folder improvements or pruning only with your approval.

## Features

- **Hybrid & Non-Invasive:** Attaches `.wjhrouting/` and a tiny pointer in `AGENTS.md` without altering existing files.
- **Local & GitHub Support:** Scans local directories directly or shallow-clones public GitHub URLs automatically.
- **Auto-Detect Archetypes:** Distinguishes between AI skills (`SKILL.md`, `references/`, `scripts/`) and AI-native software (`src/`, `agents/`, `prompts/`, `tests/`) to apply tailored token budgets and tips.
- **Input + Output Token Efficiency:** Scores every run using both automatic proxies (estimated tokens read, hop count, dead-end reads, retries) and optional logged `input_tokens` / `output_tokens`.
- **Direct-Hop Synthesis:** Repeated efficient multi-hop chains (`A -> B -> C`) automatically generate 1-hop shortcuts (`A -> C`) in `.wjhrouting/routes.md`.
- **Approval-Gated Pruning:** Unvisited or wasteful nodes decay over runs and are surfaced in `.wjhrouting/proposals.md` with estimated token savings—never deleted automatically.
- **Zero Dependencies:** Pure Python 3 standard library + plain Markdown/JSON. Degrades gracefully in shell-less agents.

## Cross-Agent Installation

Keep the folder named `wjhrouting` (the skill name must match its directory name).

| Agent / Client | Install Location |
| --- | --- |
| **Codex / Shared Agents** | `~/.agents/skills/wjhrouting/` or `.agents/skills/wjhrouting/` |
| **Gemini CLI** | `~/.gemini/skills/wjhrouting/` or `~/.agents/skills/wjhrouting/` |
| **Claude Code** | `~/.claude/skills/wjhrouting/` or `.claude/skills/wjhrouting/` |
| **Cursor / GitHub Copilot** | Client's configured Agent Skills directory |
| **Any Other Agent** | Provide the `wjhrouting/` folder and instruct it to read `SKILL.md` first |

## Quick Start

```bash
# 1. Initialize on a local repo or GitHub URL
python3 wjhrouting/scripts/init_map.py ./my-repo
# or:
python3 wjhrouting/scripts/init_map.py https://github.com/org/repo

# 2. Log a completed agent run (updates conductivity, decay, and direct hops)
python3 wjhrouting/scripts/log_run.py ./my-repo \
  --task "add auth middleware" \
  --nodes "AGENTS.md,src/auth/router.py,src/auth/jwt.py" \
  --dead-ends "src/legacy/session.py" \
  --retries 0 \
  --outcome success \
  --input-tokens 2100 \
  --output-tokens 740

# 3. Generate ranked refactor tips and pruning candidates (read-only)
python3 wjhrouting/scripts/propose.py ./my-repo

# 4. Render interactive HTML network visualizer
python3 wjhrouting/scripts/render_graph.py ./my-repo
```

## Attached Overlay Structure

Inside the target repository:

```text
<target-repo>/
├── AGENTS.md                   # Compact 6-line routing hook
└── .wjhrouting/
    ├── config.json             # Archetype, token budgets, decay & threshold settings
    ├── network.json            # Physarum node-vein graph & conductivity weights
    ├── routes.md               # Ultra-compact (<50 lines) direct-hop index read first
    ├── run_log.jsonl           # Append-only telemetry log for every run
    ├── proposals.md            # Ranked tips & pruning candidates awaiting approval
    ├── graph.html              # Interactive SVG/HTML visualization of the network
    └── tools/                  # Local copies of stdlib scripts for standalone use
```
