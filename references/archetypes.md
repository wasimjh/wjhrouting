# Archetype Detection and Node Classification

`init_map.py` automatically detects the repository archetype so token budgets and refactor tips match the project's actual shape.

## 1. Archetype Detection Rules

| Archetype | Detection Signals | Default Input Budget | Default Output Budget | Oversized File Threshold |
| --- | --- | --- | --- | --- |
| `ai-skill` | `SKILL.md` at root (or `references/`, `scripts/`, `assets/` alongside `SKILL.md`) | `8,000` tokens | `2,500` tokens | `2,500` tokens (~10 KB) |
| `ai-native-software` | `agents/`, `prompts/`, `tools/`, `src/`, `pyproject.toml`, `package.json`, or `tests/` | `16,000` tokens | `4,000` tokens | `4,000` tokens (~16 KB) |
| `hybrid` | Both skill markers and software markers, or general repo fallback | `12,000` tokens | `3,000` tokens | `3,000` tokens (~12 KB) |

## 2. Node Role Classification

Every tracked file (excluding `.git/`, `node_modules/`, `__pycache__/`, `.venv/`, `dist/`, `build/`, `.wjhrouting/`) is assigned one role:

- `entry`: Front-door files (`SKILL.md`, `AGENTS.md`, `CLAUDE.md`, `README.md`, `main.py`, `index.ts`, `app.py`).
- `router`: Indexes, manifests, and config files (`package.json`, `pyproject.toml`, `routes.md`, `index.md`, `manifest.json`).
- `core`: Primary logic, scripts, prompts, agents, and references (`src/`, `agents/`, `prompts/`, `scripts/`, `references/`).
- `test`: Test suites and fixtures (`tests/`, `test_*.py`, `*.spec.*`, `*.test.*`).
- `leaf`: Supporting templates, assets, docs, or static resources (`assets/`, `templates/`, `docs/`, `examples/`).
- `dormant`: Files with zero inbound static references and zero visits (updated dynamically after static link extraction).

## 3. Archetype-Specific Structural Tips

### For `ai-skill` Repos
- Flag `SKILL.md` over `2,000` tokens: split detailed specs into `references/` and deterministic work into `scripts/`.
- Flag unreferenced files inside `references/` or `assets/` that inflate repo noise.
- Flag nesting deeper than 3 levels (`a/b/c/d/file`).

### For `ai-native-software` Repos
- Flag prompt/context files or god-modules over `4,000` tokens that force agents to load unrelated logic.
- Flag high-fan-in bottlenecks (single file imported by many modules) that benefit from an explicit interface/router node.
- Flag folders with `> 15` loose files and no local index.
- Flag nesting deeper than 4 levels.
