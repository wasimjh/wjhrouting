#!/usr/bin/env python3
"""Generate compact _index.md router nodes for crowded folders so agents scan ~100 tokens instead of 20 files."""

import argparse
import ast
import json
import os
import re
import sys
from pathlib import Path

IGNORE_FILES = {"_index.md", "index.md", ".DS_Store", "Thumbs.db", "__init__.py"}
IGNORE_DIRS = {".git", ".wjhrouting", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}


def summarize_file(path: Path) -> str:
    ext = path.suffix.lower()
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""

    if ext == ".py":
        try:
            doc = ast.get_docstring(ast.parse(text))
            if doc:
                return doc.strip().splitlines()[0][:100]
        except SyntaxError:
            pass

    if ext in {".md", ".txt"}:
        body = text
        if body.startswith("---"):
            end = body.find("\n---", 3)
            if end != -1:
                body = body[end + 4 :]
        for line in body.splitlines():
            s = line.strip()
            if s.startswith("#"):
                return s.lstrip("#").strip()[:100]
            if s and not s.startswith(("<!--", "```")):
                return s[:100]

    for line in text.splitlines()[:10]:
        s = line.strip()
        if s.startswith(("//", "#", "/*", "*")) and not s.startswith("#!"):
            cleaned = s.lstrip("/#* ").rstrip("*/ ").strip()
            if cleaned:
                return cleaned[:100]
    return ""


def find_crowded_folders(root: Path, threshold: int = 15) -> list[str]:
    crowded: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORE_DIRS)
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        files = [f for f in filenames if f not in IGNORE_FILES]
        if len(files) > threshold:
            crowded.append(rel_dir)
    return crowded


def build_index_md(folder: Path, rel_folder: str) -> tuple[str, int]:
    entries = sorted(
        f for f in folder.iterdir()
        if f.is_file() and f.name not in IGNORE_FILES and not f.name.startswith(".")
    )
    lines = [
        f"# Index: `{rel_folder}`",
        f"Auto-generated router node ({len(entries)} files). Regenerate with `index_folder.py`; do not hand-edit.",
        "",
    ]
    for f in entries:
        est_tok = max(1, round(f.stat().st_size / 4))
        summary = summarize_file(f)
        suffix = f" - {summary}" if summary else ""
        lines.append(f"- [`{f.name}`]({f.name}) (~{est_tok} tok){suffix}")
    return "\n".join(lines) + "\n", len(entries)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate compact _index.md router nodes for crowded folders.")
    parser.add_argument("target", help="Target repository root directory")
    parser.add_argument("folders", nargs="*", help="Relative folder path(s) to index")
    parser.add_argument("--crowded", action="store_true", help="Auto-find folders with more than --threshold files")
    parser.add_argument("--threshold", type=int, default=15, help="File count threshold for --crowded (default: 15)")
    parser.add_argument("--write", action="store_true", help="Write _index.md files (without --write, runs dry-run)")
    args = parser.parse_args()

    root = Path(args.target).resolve()
    if not root.is_dir():
        print(json.dumps({"status": "error", "message": f"Target not found: {root}"}, indent=2))
        sys.exit(1)

    target_folders = list(args.folders)
    if args.crowded:
        for cf in find_crowded_folders(root, args.threshold):
            if cf not in target_folders:
                target_folders.append(cf)

    results = []
    for rel in target_folders:
        clean_rel = rel.strip().lstrip("./").rstrip("/") or "."
        folder = root if clean_rel == "." else (root / clean_rel)
        if not folder.is_dir():
            results.append({"folder": clean_rel, "status": "skipped_not_found"})
            continue
        content, count = build_index_md(folder, clean_rel)
        out_path = folder / "_index.md"
        if args.write:
            out_path.write_text(content, encoding="utf-8")
            results.append({"folder": clean_rel, "files": count, "written": str(out_path.relative_to(root).as_posix())})
        else:
            results.append({"folder": clean_rel, "files": count, "mode": "dry-run", "would_write": str(out_path.relative_to(root).as_posix())})

    print(json.dumps({"status": "ok", "mode": "write" if args.write else "dry-run", "indexes": results}, indent=2))


if __name__ == "__main__":
    main()
