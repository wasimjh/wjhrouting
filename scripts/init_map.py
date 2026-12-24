#!/usr/bin/env python3
"""Initialize or refresh a non-invasive .wjhrouting/ Physarum routing overlay."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

IGNORE_DIRS = {
    ".git",
    ".wjhrouting",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".next",
    ".nuxt",
    "target",
    "vendor",
}

IGNORE_FILES = {".DS_Store", "Thumbs.db"}

ARCHETYPE_DEFAULTS = {
    "ai-skill": {
        "target_input_budget": 8000,
        "target_output_budget": 2500,
        "oversized_file_tokens": 2500,
        "max_recommended_depth": 3,
    },
    "ai-native-software": {
        "target_input_budget": 16000,
        "target_output_budget": 4000,
        "oversized_file_tokens": 4000,
        "max_recommended_depth": 4,
    },
    "hybrid": {
        "target_input_budget": 12000,
        "target_output_budget": 3000,
        "oversized_file_tokens": 3000,
        "max_recommended_depth": 4,
    },
}

HOOK_START = "<!-- wjhrouting:start -->"
HOOK_END = "<!-- wjhrouting:end -->"
DEFAULT_HOOK = """<!-- wjhrouting:start -->
## Adaptive Routing (`wjhrouting`)
- **Before starting a task:** Read `.wjhrouting/routes.md` first and jump directly to the highest-conductivity nodes or direct-hop shortcuts.
- **After finishing a task:** Log the run so the network reinforces efficient paths and flags wasteful folders:
  `python3 .wjhrouting/tools/log_run.py . --task "<task>" --nodes "<comma,paths>" --dead-ends "<unused,paths>" --retries <n> --outcome <success|partial|failure>`
  *(Optional: add `--input-tokens <n> --output-tokens <n>` if known. In shell-less agents, append one JSON line to `.wjhrouting/run_log.jsonl`.)*
- **Never prune or move files automatically:** Review `.wjhrouting/proposals.md` and ask the user before applying structural changes.
<!-- wjhrouting:end -->
"""

TOOL_SCRIPTS = (
    "init_map.py",
    "log_run.py",
    "propose.py",
    "validate.py",
    "apply_proposal.py",
    "index_folder.py",
    "render_graph.py",
)


def strip_fenced_code(text: str) -> str:
    out_lines: list[str] = []
    in_fence = False
    fence_char = ""
    for line in text.splitlines():
        stripped = line.lstrip()
        if not in_fence:
            if stripped.startswith(("```", "~~~")):
                in_fence = True
                fence_char = stripped[:3]
                continue
            out_lines.append(line)
        else:
            if stripped.startswith(fence_char):
                in_fence = False
    return "\n".join(out_lines)


def is_github_url(target: str) -> bool:
    return bool(re.match(r"^(https?://)?(www\.)?github\.com/[\w.-]+/[\w.-]+", target.strip()))


def clone_github_repo(url: str, clone_dir: str | None) -> Path:
    clean_url = url.strip()
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url
    repo_name = clean_url.rstrip("/").split("/")[-1]
    if repo_name.endswith(".git"):
        repo_name = repo_name[:-4]
    dest = Path(clone_dir) if clone_dir else Path.cwd() / repo_name
    if dest.exists():
        return dest.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["git", "clone", "--depth", "1", clean_url, str(dest)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error cloning {clean_url}: {result.stderr.strip()}", file=sys.stderr)
        sys.exit(1)
    return dest.resolve()


def collect_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORE_DIRS and not d.startswith(".wjhrouting"))
        for fname in sorted(filenames):
            if fname in IGNORE_FILES:
                continue
            full = Path(dirpath) / fname
            if full.is_symlink():
                continue
            files.append(full)
    return files


def detect_archetype(root: Path, rel_paths: list[str]) -> str:
    rel_set = set(rel_paths)
    top_dirs = {p.split("/")[0] for p in rel_paths if "/" in p}
    has_skill = "SKILL.md" in rel_set or any(p.endswith("/SKILL.md") for p in rel_paths)
    has_skill_dirs = bool(top_dirs & {"references", "scripts", "assets"})
    has_sw_dirs = bool(top_dirs & {"src", "agents", "prompts", "tools", "tests", "lib", "app"})
    has_sw_manifests = bool(rel_set & {"pyproject.toml", "package.json", "Cargo.toml", "go.mod", "requirements.txt"})

    if has_skill and not (has_sw_dirs and has_sw_manifests):
        return "ai-skill"
    if (has_sw_dirs or has_sw_manifests) and not has_skill:
        return "ai-native-software"
    if has_skill and (has_sw_dirs or has_sw_manifests):
        return "hybrid"
    if has_skill_dirs:
        return "ai-skill"
    return "hybrid"


def classify_role(rel_path: str) -> str:
    name = Path(rel_path).name
    parts = rel_path.split("/")
    lower = rel_path.lower()

    if name in {"SKILL.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md", "README.md", "main.py", "app.py", "index.ts", "index.js"}:
        return "entry"
    if name in {"package.json", "pyproject.toml", "Cargo.toml", "go.mod", "manifest.json", "routes.md", "index.md", "_index.md"}:
        return "router"
    if "tests" in parts or "test" in parts or name.startswith("test_") or ".spec." in name or ".test." in name:
        return "test"
    if parts[0] in {"src", "agents", "prompts", "tools", "scripts", "references", "lib", "app", "core"}:
        return "core"
    if parts[0] in {"assets", "templates", "docs", "examples", "fixtures", "static"}:
        return "leaf"
    if lower.endswith((".py", ".ts", ".js", ".go", ".rs", ".md")):
        return "core"
    return "leaf"


def extract_static_edges(root: Path, rel_paths: list[str]) -> list[dict]:
    rel_set = set(rel_paths)
    by_stem: dict[str, list[str]] = {}
    for rp in rel_paths:
        stem = rp.rsplit(".", 1)[0]
        by_stem.setdefault(stem, []).append(rp)

    edges: dict[tuple[str, str], dict] = {}
    md_link_re = re.compile(r"\[[^\]]*\]\(([^)#\s]+)")
    at_ptr_re = re.compile(r"^\s*@([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)\s*$", re.MULTILINE)
    backtick_path_re = re.compile(r"`([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)`")
    py_import_re = re.compile(r"^\s*(?:from|import)\s+([A-Za-z0-9_.]+)", re.MULTILINE)
    js_import_re = re.compile(r"""(?:from|require\()\s*['"](\.[^'"]+)['"]""")

    text_exts = {".md", ".txt", ".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".yaml", ".yml", ".toml"}

    for rp in rel_paths:
        full = root / rp
        if full.suffix.lower() not in text_exts:
            continue
        try:
            raw_content = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        content = strip_fenced_code(raw_content) if full.suffix.lower() in {".md", ".txt"} else raw_content
        parent = Path(rp).parent
        candidates: set[str] = set()

        for match in md_link_re.findall(content):
            if match.startswith(("http://", "https://", "mailto:", "#")):
                continue
            resolved = os.path.normpath(str(parent / match)).replace("\\", "/")
            if resolved in rel_set:
                candidates.add(resolved)
            elif match in rel_set:
                candidates.add(match)

        for match in at_ptr_re.findall(content):
            norm = match.lstrip("./")
            if norm in rel_set:
                candidates.add(norm)

        for match in backtick_path_re.findall(content):
            norm = match.lstrip("./")
            if norm in rel_set:
                candidates.add(norm)
            else:
                resolved = os.path.normpath(str(parent / norm)).replace("\\", "/")
                if resolved in rel_set:
                    candidates.add(resolved)

        if full.suffix.lower() == ".py":
            for mod in py_import_re.findall(content):
                mod_path = mod.lstrip(".").replace(".", "/")
                for suffix in (".py", "/__init__.py"):
                    cand = mod_path + suffix
                    if cand in rel_set:
                        candidates.add(cand)
                    rel_cand = os.path.normpath(str(parent / cand)).replace("\\", "/")
                    if rel_cand in rel_set:
                        candidates.add(rel_cand)

        if full.suffix.lower() in {".js", ".ts", ".jsx", ".tsx"}:
            for imp in js_import_re.findall(content):
                base = os.path.normpath(str(parent / imp)).replace("\\", "/")
                if base in rel_set:
                    candidates.add(base)
                elif base in by_stem:
                    candidates.update(by_stem[base])

        for target in sorted(candidates):
            if target != rp:
                edges[(rp, target)] = {
                    "source": rp,
                    "target": target,
                    "kind": "static",
                    "conductivity": 1.0,
                    "traversals": 0,
                    "direct_hop": False,
                }

    return list(edges.values())


def render_routes_md(network: dict, config: dict) -> str:
    nodes = network.get("nodes", {})
    edges = network.get("edges", [])
    shortcuts = sorted(
        [e for e in edges if e.get("direct_hop")],
        key=lambda e: (-e.get("conductivity", 0.0), -e.get("traversals", 0)),
    )[:7]

    top_nodes = sorted(
        nodes.items(),
        key=lambda kv: (-kv[1].get("conductivity", 0.0), -kv[1].get("visits", 0), kv[0]),
    )[:10]

    traps = sorted(
        [
            (path, meta)
            for path, meta in nodes.items()
            if meta.get("dead_end_hits", 0) >= 2 and meta.get("dead_end_hits", 0) > meta.get("visits", 0)
        ],
        key=lambda kv: (-kv[1].get("dead_end_hits", 0), -kv[1].get("est_tokens", 0)),
    )[:4]

    atrophy_threshold = config.get("atrophy_threshold", 0.25)
    min_runs = config.get("min_runs_before_prune", 5)
    total_runs = network.get("total_runs", 0)
    atrophy_count = sum(
        1
        for n in nodes.values()
        if total_runs >= min_runs and n.get("conductivity", 1.0) < atrophy_threshold and n.get("visits", 0) == 0
    )

    lines = [
        "# wjhrouting Fast-Path Map",
        f"Archetype: `{config.get('archetype', 'hybrid')}` | Runs: `{total_runs}` | Nodes: `{len(nodes)}` | Atrophy watch: `{atrophy_count}`",
        "",
        "## Direct-Hop Shortcuts",
    ]
    if shortcuts:
        for e in shortcuts:
            lines.append(
                f"- `{e['source']}` -> `{e['target']}` (D={e['conductivity']:.2f}, hits={e['traversals']})"
            )
    else:
        lines.append("- *(None yet - shortcuts synthesize automatically after 2 clean multi-hop runs.)*")

    lines.extend(["", "## High-Conductivity Nodes (Read First)"])
    for path, meta in top_nodes:
        lines.append(
            f"- `{path}` [{meta['role']}] ~{meta['est_tokens']} tok | D={meta['conductivity']:.2f} | visits={meta['visits']}"
        )

    if traps:
        lines.extend(["", "## Avoid (Dead-End Traps - Do NOT Load Unless Required)"])
        for path, meta in traps:
            lines.append(
                f"- `{path}` (~{meta['est_tokens']} tok | dead_ends={meta['dead_end_hits']}, visits={meta['visits']})"
            )

    lines.extend(
        [
            "",
            "## End-of-Run Check-In",
            "Log visited nodes & dead-ends via `.wjhrouting/tools/log_run.py` (or append to `.wjhrouting/run_log.jsonl`).",
        ]
    )
    return "\n".join(lines[:48]) + "\n"


def attach_agents_hook(root: Path, skill_root: Path) -> bool:
    template_path = skill_root / "assets" / "templates" / "agents_hook.md"
    hook_text = template_path.read_text(encoding="utf-8") if template_path.exists() else DEFAULT_HOOK
    agents_file = root / "AGENTS.md"
    if agents_file.exists():
        existing = agents_file.read_text(encoding="utf-8", errors="ignore")
        if HOOK_START in existing:
            return False
        sep = "\n\n" if existing and not existing.endswith("\n\n") else ""
        agents_file.write_text(existing + sep + hook_text, encoding="utf-8")
        return True
    agents_file.write_text(f"# Agent Entry Guide\n\n{hook_text}", encoding="utf-8")
    return True


def attach_agent_pointers(root: Path) -> list[str]:
    created: list[str] = []
    for fname in ("CLAUDE.md", "GEMINI.md"):
        p = root / fname
        if not p.exists():
            p.write_text("@AGENTS.md\n", encoding="utf-8")
            created.append(fname)
    return created


def copy_tools(wjh_dir: Path, script_dir: Path) -> None:
    tools_dir = wjh_dir / "tools"
    tools_dir.mkdir(parents=True, exist_ok=True)
    for name in TOOL_SCRIPTS:
        src = script_dir / name
        if src.exists():
            shutil.copy2(src, tools_dir / name)


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize or refresh .wjhrouting/ overlay inside a target repo.")
    parser.add_argument("target", help="Local folder path or GitHub repository URL")
    parser.add_argument("--clone-dir", default=None, help="Destination directory when cloning a GitHub URL")
    parser.add_argument("--refresh", action="store_true", help="Refresh file inventory while preserving conductivity history")
    parser.add_argument("--no-hook", action="store_true", help="Skip attaching pointer block to AGENTS.md")
    parser.add_argument(
        "--agent-pointers",
        action="store_true",
        help="Create 1-line @AGENTS.md pointers for CLAUDE.md and GEMINI.md if absent",
    )
    args = parser.parse_args()

    root = clone_github_repo(args.target, args.clone_dir) if is_github_url(args.target) else Path(args.target).resolve()
    if not root.is_dir():
        print(f"Error: target directory not found: {root}", file=sys.stderr)
        sys.exit(1)

    wjh_dir = root / ".wjhrouting"
    wjh_dir.mkdir(parents=True, exist_ok=True)

    script_dir = Path(__file__).resolve().parent
    skill_root = script_dir.parent

    hook_attached = False
    if not args.no_hook:
        hook_attached = attach_agents_hook(root, skill_root)

    created_pointers: list[str] = []
    if args.agent_pointers:
        created_pointers = attach_agent_pointers(root)

    files = collect_files(root)
    rel_paths = [f.relative_to(root).as_posix() for f in files]
    archetype = detect_archetype(root, rel_paths)
    defaults = ARCHETYPE_DEFAULTS[archetype]

    config_path = wjh_dir / "config.json"
    if config_path.exists() and args.refresh:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["version"] = "1.2.0"
        config["archetype"] = archetype
        config["updated_at"] = datetime.now(timezone.utc).isoformat()
    else:
        config = {
            "version": "1.2.0",
            "repository": "https://github.com/wasimjh/wjhrouting",
            "archetype": archetype,
            "gamma_decay": 0.15,
            "alpha_reinforce": 0.45,
            "atrophy_threshold": 0.25,
            "min_runs_before_prune": 5,
            "shortcut_min_efficiency": 0.70,
            "shortcut_min_repeats": 2,
            **defaults,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")

    net_path = wjh_dir / "network.json"
    prior_net = json.loads(net_path.read_text(encoding="utf-8")) if (net_path.exists() and args.refresh) else {}
    prior_nodes = prior_net.get("nodes", {})
    prior_edges = {(e["source"], e["target"]): e for e in prior_net.get("edges", [])}

    static_edges = extract_static_edges(root, rel_paths)
    inbound_counts: dict[str, int] = {}
    for e in static_edges:
        inbound_counts[e["target"]] = inbound_counts.get(e["target"], 0) + 1

    nodes: dict[str, dict] = {}
    for f, rp in zip(files, rel_paths):
        size_bytes = f.stat().st_size
        est_tokens = max(1, round(size_bytes / 4))
        depth = rp.count("/")
        role = classify_role(rp)
        if role == "leaf" and inbound_counts.get(rp, 0) == 0:
            role = "dormant"

        if rp in prior_nodes:
            meta = dict(prior_nodes[rp])
            meta["est_tokens"] = est_tokens
            meta["depth"] = depth
            meta["role"] = role if meta.get("visits", 0) == 0 else meta.get("role", role)
            meta["inbound_static"] = inbound_counts.get(rp, 0)
            nodes[rp] = meta
        else:
            nodes[rp] = {
                "role": role,
                "est_tokens": est_tokens,
                "depth": depth,
                "inbound_static": inbound_counts.get(rp, 0),
                "conductivity": 1.0,
                "visits": 0,
                "dead_end_hits": 0,
                "last_visited_run": 0,
            }

    merged_edges: dict[tuple[str, str], dict] = {}
    for e in static_edges:
        key = (e["source"], e["target"])
        if key in prior_edges:
            merged_edges[key] = prior_edges[key]
        else:
            merged_edges[key] = e

    for key, e in prior_edges.items():
        if key not in merged_edges and key[0] in nodes and key[1] in nodes:
            merged_edges[key] = e

    network = {
        "total_runs": prior_net.get("total_runs", 0),
        "chain_counts": prior_net.get("chain_counts", {}),
        "nodes": nodes,
        "edges": list(merged_edges.values()),
    }
    net_path.write_text(json.dumps(network, indent=2) + "\n", encoding="utf-8")

    run_log = wjh_dir / "run_log.jsonl"
    if not run_log.exists():
        run_log.write_text("", encoding="utf-8")

    (wjh_dir / "routes.md").write_text(render_routes_md(network, config), encoding="utf-8")
    copy_tools(wjh_dir, script_dir)

    print(
        json.dumps(
            {
                "status": "ok",
                "target": str(root),
                "archetype": archetype,
                "nodes": len(nodes),
                "static_veins": len(merged_edges),
                "agents_hook_updated": hook_attached,
                "agent_pointers_created": created_pointers,
                "overlay": str(wjh_dir),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
