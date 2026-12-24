#!/usr/bin/env python3
"""Active query, symbol lookup, section slicing, brief bundling, and neighbor web CLI for wjhrouting v2.0."""

import argparse
import json
import re
import sys
from collections import Counter, deque
from pathlib import Path

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
    "in", "into", "is", "it", "of", "on", "or", "that", "the", "this", "to",
    "with", "what", "where", "when", "why", "who", "will", "can", "do", "does",
}


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    out: list[str] = []
    for tok in tokens:
        if len(tok) >= 2 and tok not in STOP_WORDS and tok not in out:
            out.append(tok)
    return out


def load_overlay(target: str) -> tuple[Path, dict, dict]:
    root = Path(target).resolve()
    wjh_dir = root / ".wjhrouting"
    net_path = wjh_dir / "network.json"
    cfg_path = wjh_dir / "config.json"
    if not net_path.exists() or not cfg_path.exists():
        print(f"Error: .wjhrouting/ not initialized in {root}. Run init_map.py first.", file=sys.stderr)
        sys.exit(1)
    return (
        root,
        json.loads(cfg_path.read_text(encoding="utf-8")),
        json.loads(net_path.read_text(encoding="utf-8")),
    )


def _word_match_score(tokens: list[str], text: str) -> float:
    if not tokens or not text:
        return 0.0
    lower = text.lower()
    words = set(re.findall(r"[a-z0-9_]+", lower))
    score = 0.0
    for tok in tokens:
        if tok in words:
            score += 1.0
        elif tok in lower:
            score += 0.45
    return score


def _node_cluster(path: str) -> str:
    return path.split("/")[0] if "/" in path else "default"


def _active_reflex_warnings(network: dict, config: dict, cluster: str | None, tokens: list[str]) -> list[dict]:
    reflex = network.get("reflex_warnings", {})
    min_hits = int(config.get("reflex_min_hits", 2))
    matched: list[tuple[int, int, dict]] = []
    for key, info in reflex.items():
        hits = int(info.get("hits", 0))
        if hits < min_hits:
            continue
        clusters = info.get("clusters", [])
        c_match = 1 if (cluster and cluster in clusters) else 0
        t_match = 1 if _word_match_score(tokens, f"{key} {info.get('reason', '')}") > 0 else 0
        matched.append((c_match + t_match, hits, {"key": key, **info}))
    matched.sort(key=lambda item: (-item[0], -item[1], item[2]["key"]))
    return [item[2] for item in matched[:5]]


def _coactivation_companions(network: dict, top_paths: list[str], limit: int = 4) -> list[dict]:
    coact = network.get("coactivation", {})
    nodes = network.get("nodes", {})
    top_set = set(top_paths)
    scores: dict[str, tuple[float, str]] = {}
    for pair_key, weight in coact.items():
        if "|" not in pair_key or weight < 0.20:
            continue
        a, b = pair_key.split("|", 1)
        if a in top_set and b not in top_set and b in nodes:
            if nodes[b].get("load_policy") != "never_fetch":
                if b not in scores or weight > scores[b][0]:
                    scores[b] = (float(weight), a)
        elif b in top_set and a not in top_set and a in nodes:
            if nodes[a].get("load_policy") != "never_fetch":
                if a not in scores or weight > scores[a][0]:
                    scores[a] = (float(weight), b)
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1][0], kv[0]))[:limit]
    return [
        {
            "path": path,
            "coactivation": round(w, 4),
            "paired_with": partner,
            "load_policy": nodes[path].get("load_policy", "on_demand"),
            "est_tokens": nodes[path].get("est_tokens", 0),
        }
        for path, (w, partner) in ranked
    ]


def run_query(network: dict, config: dict, task: str, cluster: str | None = None, top: int = 5) -> dict:
    nodes = network.get("nodes", {})
    clusters = network.get("clusters", {})
    tokens = tokenize(task)

    # First pass: compute lexical scores for all non-never_fetch nodes
    lexical_scores: dict[str, tuple[float, list[str]]] = {}
    for path, meta in nodes.items():
        if meta.get("load_policy") == "never_fetch":
            continue
        reasons: list[str] = []
        p_score = _word_match_score(tokens, path.replace("/", " ").replace(".", " ").replace("-", " ")) * 2.5
        if p_score > 0:
            reasons.append("path")

        a_score = 0.0
        for anc in meta.get("anchors", []):
            s = _word_match_score(tokens, f"{anc.get('title', '')} {anc.get('slug', '')}")
            if s > a_score:
                a_score = s
        a_score *= 2.0
        if a_score > 0:
            reasons.append("anchor")

        s_score = 0.0
        for sym in meta.get("symbols", []):
            s = _word_match_score(tokens, sym.get("name", ""))
            if s > s_score:
                s_score = s
        s_score *= 2.2
        if s_score > 0:
            reasons.append("symbol")

        lex = p_score + a_score + s_score
        lexical_scores[path] = (lex, reasons)

    # Infer cluster from top lexical matches if not explicitly provided
    active_cluster = cluster
    if not active_cluster:
        lex_hits = [p for p, (sc, _) in sorted(lexical_scores.items(), key=lambda kv: -kv[1][0])[:5] if sc > 0]
        if lex_hits:
            counts = Counter(_node_cluster(p) for p in lex_hits)
            active_cluster = counts.most_common(1)[0][0]
        else:
            active_cluster = "default"

    c_data = clusters.get(active_cluster, {})
    cluster_runs = int(c_data.get("runs", 0))
    cold_start = max(1, int(config.get("cold_start_runs", 3)))
    alpha = float(config.get("alpha_reinforce", 0.45))
    alpha_eff = round(alpha * min(1.0, cluster_runs / cold_start), 4)
    c_nodes = c_data.get("nodes", {})

    any_lexical = any(sc > 0 for sc, _ in lexical_scores.values())
    ranked: list[dict] = []
    for path, (lex, reasons) in lexical_scores.items():
        meta = nodes[path]
        cond = float(c_nodes.get(path, meta.get("conductivity", 1.0)))
        cond_norm = min(1.0, cond / 2.5)
        if any_lexical:
            if lex <= 0:
                continue
            score = lex * (1.0 + alpha_eff * cond_norm)
        else:
            score = cond_norm + (0.25 if meta.get("role") in {"entry", "router"} else 0.0)
            reasons = ["conductivity"]

        if meta.get("load_policy") == "disk_only":
            score *= 0.85

        ranked.append(
            {
                "path": path,
                "score": round(score, 4),
                "lexical": round(lex, 4),
                "conductivity": round(cond, 4),
                "role": meta.get("role", "leaf"),
                "load_policy": meta.get("load_policy", "on_demand"),
                "est_tokens": meta.get("est_tokens", 0),
                "matched_on": reasons,
            }
        )

    ranked.sort(key=lambda r: (-r["score"], -r["conductivity"], r["path"]))
    results = ranked[: max(1, top)]
    companions = _coactivation_companions(network, [r["path"] for r in results])
    warnings = _active_reflex_warnings(network, config, active_cluster, tokens)

    return {
        "task": task,
        "cluster": active_cluster,
        "cluster_runs": cluster_runs,
        "alpha_eff": alpha_eff,
        "results": results,
        "coactivation_companions": companions,
        "reflex_warnings": warnings,
    }


def run_web(network: dict, path: str, depth: int = 1) -> dict:
    nodes = network.get("nodes", {})
    edges = network.get("edges", [])
    depth = max(1, min(3, depth))
    clean = path.lstrip("./").replace("\\", "/")

    out_adj: dict[str, list[dict]] = {}
    in_adj: dict[str, list[dict]] = {}
    for e in edges:
        s, t = e.get("source"), e.get("target")
        if s and t:
            out_adj.setdefault(s, []).append(e)
            in_adj.setdefault(t, []).append(e)

    outbound: list[dict] = []
    inbound: list[dict] = []
    seen_out = {clean}
    q = deque([(clean, 0)])
    while q:
        cur, d = q.popleft()
        if d >= depth:
            continue
        for e in sorted(out_adj.get(cur, []), key=lambda x: -x.get("conductivity", 0.0)):
            nxt = e["target"]
            if nxt not in seen_out:
                seen_out.add(nxt)
                outbound.append({"path": nxt, "hop": d + 1, "kind": e.get("kind"), "conductivity": e.get("conductivity")})
                q.append((nxt, d + 1))

    seen_in = {clean}
    q = deque([(clean, 0)])
    while q:
        cur, d = q.popleft()
        if d >= depth:
            continue
        for e in sorted(in_adj.get(cur, []), key=lambda x: -x.get("conductivity", 0.0)):
            prv = e["source"]
            if prv not in seen_in:
                seen_in.add(prv)
                inbound.append({"path": prv, "hop": d + 1, "kind": e.get("kind"), "conductivity": e.get("conductivity")})
                q.append((prv, d + 1))

    companions = _coactivation_companions(network, [clean], limit=6)
    return {
        "path": clean,
        "exists": clean in nodes,
        "depth": depth,
        "outbound": outbound,
        "inbound": inbound,
        "coactivation": companions,
    }


def run_symbol(network: dict, name: str, top: int = 10) -> dict:
    nodes = network.get("nodes", {})
    needle = name.strip()
    needle_low = needle.lower()
    matches: list[tuple[float, dict]] = []

    for path, meta in nodes.items():
        if meta.get("load_policy") == "never_fetch":
            continue
        for sym in meta.get("symbols", []):
            sname = sym.get("name", "")
            s_low = sname.lower()
            short_name = sname.split(".")[-1]
            short_low = short_name.lower()
            tier = 0.0
            if sname == needle or short_name == needle:
                tier = 3.0
            elif s_low == needle_low or short_low == needle_low:
                tier = 2.5
            elif s_low.startswith(needle_low) or short_low.startswith(needle_low):
                tier = 1.5
            elif needle_low in s_low:
                tier = 1.0
            if tier > 0:
                web_1 = run_web(network, path, depth=1)
                neighbors = sorted(
                    {item["path"] for item in web_1["outbound"] + web_1["inbound"] + web_1["coactivation"]}
                )[:6]
                matches.append(
                    (
                        tier,
                        {
                            "name": sname,
                            "kind": sym.get("kind"),
                            "path": path,
                            "line": sym.get("line"),
                            "load_policy": meta.get("load_policy", "on_demand"),
                            "neighbors": neighbors,
                        },
                    )
                )

    matches.sort(key=lambda item: (-item[0], item[1]["path"], item[1]["line"]))
    return {"query": needle, "matches": [m[1] for m in matches[: max(1, top)]]}


def run_slice(
    root: Path,
    network: dict,
    path: str,
    query: str,
    max_sections: int = 3,
    max_chars: int = 4500,
) -> dict:
    clean = path.lstrip("./").replace("\\", "/")
    full = root / clean
    if not full.exists() or not full.is_file():
        print(f"Error: file not found: {clean}", file=sys.stderr)
        sys.exit(1)

    text = full.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    total_lines = len(lines)
    orig_tokens = max(1, round(len(text) / 4))
    tokens = tokenize(query)

    meta = network.get("nodes", {}).get(clean, {})
    anchors = meta.get("anchors", [])
    anchor_flux = network.get("anchor_flux", {})

    selected_chunks: list[dict] = []
    if anchors:
        scored: list[tuple[float, dict]] = []
        for anc in anchors:
            start, end = anc.get("lines", [1, 1])
            start = max(1, min(total_lines, int(start)))
            end = max(start, min(total_lines, int(end)))
            snippet = "\n".join(lines[start - 1 : min(end, start + 25)])
            q_score = (
                _word_match_score(tokens, f"{anc.get('title', '')} {anc.get('slug', '')}") * 2.5
                + _word_match_score(tokens, snippet)
            )
            flux = float(anchor_flux.get(f"{clean}#{anc.get('slug', '')}", 0.0))
            total_score = q_score + flux * 0.5
            scored.append((total_score, {**anc, "lines": [start, end], "score": round(total_score, 4)}))

        scored.sort(key=lambda item: (-item[0], item[1]["lines"][0]))
        top_anchors = [item[1] for item in scored[: max(1, max_sections)] if item[0] > 0]
        if not top_anchors:
            top_anchors = [item[1] for item in scored[: max(1, max_sections)]]
        top_anchors.sort(key=lambda a: a["lines"][0])

        remaining = max_chars
        for anc in top_anchors:
            if remaining <= 0:
                break
            s, e = anc["lines"]
            body = "\n".join(lines[s - 1 : e])
            if len(body) > remaining:
                body = body[:remaining].rstrip() + "\n... [truncated]"
            remaining -= len(body)
            selected_chunks.append(
                {
                    "slug": anc.get("slug"),
                    "title": anc.get("title"),
                    "lines": [s, e],
                    "content": body,
                }
            )
    else:
        # 120-line window fallback centered on best query match
        best_line = 1
        best_hits = 0.0
        for idx, line in enumerate(lines, start=1):
            hits = _word_match_score(tokens, line)
            if hits > best_hits:
                best_hits = hits
                best_line = idx
        half = 60
        start = max(1, best_line - half) if best_hits > 0 else 1
        end = min(total_lines, start + 119)
        body = "\n".join(lines[start - 1 : end])
        if len(body) > max_chars:
            body = body[:max_chars].rstrip() + "\n... [truncated]"
        selected_chunks.append(
            {
                "slug": f"lines-{start}-{end}",
                "title": f"Lines {start}-{end}",
                "lines": [start, end],
                "content": body,
            }
        )

    sliced_text = "\n\n".join(c["content"] for c in selected_chunks)
    sliced_tokens = max(1, round(len(sliced_text) / 4))
    savings_pct = round(max(0.0, (1.0 - sliced_tokens / orig_tokens) * 100.0), 1)

    return {
        "path": clean,
        "query": query,
        "orig_tokens": orig_tokens,
        "sliced_tokens": sliced_tokens,
        "savings_pct": savings_pct,
        "sections": selected_chunks,
    }


def run_brief(
    root: Path,
    network: dict,
    config: dict,
    task: str,
    cluster: str | None = None,
    max_files: int = 3,
    max_chars_per_file: int = 3000,
) -> str:
    q = run_query(network, config, task, cluster=cluster, top=max_files)
    lines = [
        f"# wjhrouting Context Brief",
        f"Task: `{task}` | Cluster: `{q['cluster']}` (runs={q['cluster_runs']}, alpha_eff={q['alpha_eff']})",
        "",
    ]
    if q["reflex_warnings"]:
        lines.append("## Reflex Warnings (Read Before Editing)")
        for w in q["reflex_warnings"]:
            lines.append(f"- ({w['hits']}x) {w.get('reason', '')}")
        lines.append("")

    if q["coactivation_companions"]:
        comp_str = ", ".join(f"`{c['path']}` (w={c['coactivation']})" for c in q["coactivation_companions"])
        lines.append(f"**Co-activated companions:** {comp_str}")
        lines.append("")

    total_orig = 0
    total_sliced = 0
    for item in q["results"]:
        path = item["path"]
        sl = run_slice(root, network, path, query=task, max_sections=2, max_chars=max_chars_per_file)
        total_orig += sl["orig_tokens"]
        total_sliced += sl["sliced_tokens"]
        lines.append(
            f"## `{path}` [{item['role']}/{item['load_policy']}] "
            f"(score={item['score']}, ~{sl['sliced_tokens']}/{sl['orig_tokens']} tok, saved {sl['savings_pct']}%)"
        )
        for sec in sl["sections"]:
            s, e = sec["lines"]
            lines.append(f"### {sec['title']} (L{s}-L{e})")
            lines.append("```")
            lines.append(sec["content"])
            lines.append("```")
        lines.append("")

    overall_saved = round(max(0.0, (1.0 - total_sliced / max(1, total_orig)) * 100.0), 1)
    lines.append(f"_Brief footprint: ~{total_sliced} tok vs ~{total_orig} full-file tok ({overall_saved}% saved)._")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Active query, symbol, slice, brief, and web router for wjhrouting.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_query = sub.add_parser("query", help="Rank best files for a task using lexical + cluster-ramped conductivity")
    p_query.add_argument("target", help="Target repository directory containing .wjhrouting/")
    p_query.add_argument("task", help="Task description or search query")
    p_query.add_argument("--cluster", default=None, help="Optional cluster name override")
    p_query.add_argument("--top", type=int, default=5, help="Max results to return")

    p_sym = sub.add_parser("symbol", help="Locate functions, classes, types, or methods across indexed files")
    p_sym.add_argument("target", help="Target repository directory containing .wjhrouting/")
    p_sym.add_argument("name", help="Symbol name (exact, prefix, or substring)")
    p_sym.add_argument("--top", type=int, default=10, help="Max matches to return")

    p_slice = sub.add_parser("slice", help="Extract only the highest-relevance sections of a file")
    p_slice.add_argument("target", help="Target repository directory containing .wjhrouting/")
    p_slice.add_argument("path", help="Relative path to the file inside target")
    p_slice.add_argument("--query", required=True, help="Task query used to score sections")
    p_slice.add_argument("--max-sections", type=int, default=3, help="Maximum sections to return")
    p_slice.add_argument("--max-chars", type=int, default=4500, help="Maximum characters to return")

    p_brief = sub.add_parser("brief", help="Generate a compact markdown context brief for a task")
    p_brief.add_argument("target", help="Target repository directory containing .wjhrouting/")
    p_brief.add_argument("--task", required=True, help="Task description")
    p_brief.add_argument("--cluster", default=None, help="Optional cluster name override")
    p_brief.add_argument("--max-files", type=int, default=3, help="Maximum files to slice into the brief")
    p_brief.add_argument("--max-chars-per-file", type=int, default=3000, help="Max characters per file")

    p_web = sub.add_parser("web", help="Inspect inbound/outbound graph neighbors and co-activated companions")
    p_web.add_argument("target", help="Target repository directory containing .wjhrouting/")
    p_web.add_argument("path", help="Relative path of the node")
    p_web.add_argument("--depth", type=int, default=1, help="BFS depth (1..3)")

    args = parser.parse_args()
    root, config, network = load_overlay(args.target)

    if args.cmd == "query":
        print(json.dumps(run_query(network, config, args.task, cluster=args.cluster, top=args.top), indent=2))
    elif args.cmd == "symbol":
        print(json.dumps(run_symbol(network, args.name, top=args.top), indent=2))
    elif args.cmd == "slice":
        print(
            json.dumps(
                run_slice(root, network, args.path, args.query, max_sections=args.max_sections, max_chars=args.max_chars),
                indent=2,
            )
        )
    elif args.cmd == "brief":
        print(
            run_brief(
                root,
                network,
                config,
                args.task,
                cluster=args.cluster,
                max_files=args.max_files,
                max_chars_per_file=args.max_chars_per_file,
            )
        )
    elif args.cmd == "web":
        print(json.dumps(run_web(network, args.path, depth=args.depth), indent=2))


if __name__ == "__main__":
    main()
