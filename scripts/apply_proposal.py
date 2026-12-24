#!/usr/bin/env python3
"""Approval-gated safe refactor executor (copy -> rewrite inbound links -> verify -> remove)."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

TEXT_EXTS = {".md", ".txt", ".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".yaml", ".yml", ".toml"}
IGNORE_DIRS = {".git", ".wjhrouting", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}


def find_inbound_references(root: Path, rel_src: str) -> list[str]:
    hits: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        for fname in filenames:
            full = Path(dirpath) / fname
            if full.suffix.lower() not in TEXT_EXTS:
                continue
            rel = full.relative_to(root).as_posix()
            if rel == rel_src:
                continue
            try:
                content = full.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if rel_src in content:
                hits.append(rel)
    return sorted(hits)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Safely archive or move an approved file with copy-verify-remove and inbound link rewrites."
    )
    parser.add_argument("target", help="Target repository directory containing .wjhrouting/")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--archive", metavar="REL_PATH", help="Archive a file into _archive/<REL_PATH>")
    group.add_argument("--move", nargs=2, metavar=("SRC_PATH", "DST_PATH"), help="Move SRC_PATH to DST_PATH")
    parser.add_argument(
        "--approve",
        action="store_true",
        help="Required explicit approval flag. Without --approve, runs in read-only dry-run mode.",
    )
    args = parser.parse_args()

    root = Path(args.target).resolve()
    if args.archive:
        rel_src = args.archive.strip().lstrip("./").replace("\\", "/")
        rel_dst = f"_archive/{rel_src}"
    else:
        rel_src = args.move[0].strip().lstrip("./").replace("\\", "/")
        rel_dst = args.move[1].strip().lstrip("./").replace("\\", "/")

    src_path = root / rel_src
    dst_path = root / rel_dst

    if not src_path.exists() or not src_path.is_file():
        print(json.dumps({"status": "error", "message": f"Source file not found: {rel_src}"}, indent=2))
        sys.exit(1)

    case_only_rename = rel_src.lower() == rel_dst.lower() and rel_src != rel_dst
    if dst_path.exists() and not case_only_rename:
        print(json.dumps({"status": "error", "message": f"Destination already exists: {rel_dst}"}, indent=2))
        sys.exit(1)

    inbound = find_inbound_references(root, rel_src)

    plan = {
        "mode": "execute" if args.approve else "dry-run",
        "source": rel_src,
        "destination": rel_dst,
        "case_only_rename": case_only_rename,
        "inbound_references_to_update": inbound,
    }

    if not args.approve:
        plan["note"] = "Dry-run only. No files modified. Re-run with --approve after user confirmation."
        print(json.dumps(plan, indent=2))
        return

    # Copy -> Verify -> Update inbound refs -> Remove (safe on case-insensitive filesystems)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    if case_only_rename:
        tmp_path = src_path.with_name(src_path.name + ".wjh_tmp")
        shutil.copy2(src_path, tmp_path)
        assert tmp_path.exists() and tmp_path.stat().st_size == src_path.stat().st_size
        src_path.unlink()
        tmp_path.rename(dst_path)
    else:
        shutil.copy2(src_path, dst_path)
        assert dst_path.exists() and dst_path.stat().st_size == src_path.stat().st_size
        src_path.unlink()

    updated_refs: list[str] = []
    for ref_rel in inbound:
        ref_full = root / ref_rel
        content = ref_full.read_text(encoding="utf-8", errors="ignore")
        new_content = content.replace(rel_src, rel_dst)
        if new_content != content:
            ref_full.write_text(new_content, encoding="utf-8")
            updated_refs.append(ref_rel)

    # Refresh .wjhrouting/ map if init_map.py is present
    script_dir = Path(__file__).resolve().parent
    init_script = script_dir / "init_map.py"
    refreshed = False
    if init_script.exists():
        res = subprocess.run([sys.executable, str(init_script), str(root), "--refresh"], capture_output=True, text=True)
        refreshed = res.returncode == 0

    plan["status"] = "applied"
    plan["updated_references"] = updated_refs
    plan["map_refreshed"] = refreshed
    print(json.dumps(plan, indent=2))


if __name__ == "__main__":
    main()
