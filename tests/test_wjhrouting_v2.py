#!/usr/bin/env python3
"""Comprehensive verification suite for wjhrouting v2.0.0 (stdlib unittest only)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(
    os.environ.get("WJH_SCRIPTS_DIR", str(Path(__file__).resolve().parent.parent / "scripts"))
).resolve()


def run_script(script_name: str, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPTS_DIR / script_name), *args]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if check and res.returncode != 0:
        raise AssertionError(
            f"{script_name} failed (rc={res.returncode}):\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    return res


def build_polyglot_repo(root: Path) -> None:
    (root / "README.md").write_text(
        "# Demo Repo\n\nSee [Guide](docs/guide.md) and `backend/auth.py`.\n",
        encoding="utf-8",
    )
    (root / "CHANGELOG.md").write_text("# Changelog\n\n## 1.0.0\nInitial release.\n", encoding="utf-8")
    (root / "package-lock.json").write_text('{"name": "demo", "lockfileVersion": 3}\n' * 100, encoding="utf-8")

    (root / "backend").mkdir()
    (root / "backend" / "auth.py").write_text(
        '''"""Authentication router."""
from backend.jwt import verify_jwt


class AuthService:
    def login(self, user: str) -> bool:
        return bool(user)


def authenticate_request(token: str) -> bool:
    return verify_jwt(token)
''',
        encoding="utf-8",
    )
    (root / "backend" / "jwt.py").write_text(
        '''"""JWT helper."""


def verify_jwt(token: str) -> bool:
    return token.startswith("Bearer ")
''',
        encoding="utf-8",
    )
    (root / "backend" / "stale.py").write_text("def unused_legacy_helper():\n    return 42\n", encoding="utf-8")

    (root / "frontend").mkdir()
    (root / "frontend" / "app.ts").write_text(
        """export interface UserSession {
  id: string;
}

export async function renderDashboard(session: UserSession) {
  return session.id;
}
""",
        encoding="utf-8",
    )
    (root / "frontend" / "bundle.min.js").write_text("var a=1;" * 500, encoding="utf-8")

    (root / "native").mkdir()
    (root / "native" / "engine.rs").write_text(
        "pub struct FastEngine;\npub fn compute_flux(x: f64) -> f64 { x * 2.0 }\n",
        encoding="utf-8",
    )
    (root / "native" / "server.go").write_text(
        "package main\ntype ApiServer struct{}\nfunc StartServer() {}\n",
        encoding="utf-8",
    )

    (root / "docs").mkdir()
    (root / "docs" / "guide.md").write_text(
        """# Architecture Guide

## Overview
This section introduces the system.
""" + ("Filler paragraph for overview.\n" * 40) + """
## Authentication Flow
JWT tokens are verified via `authenticate_request` and `verify_jwt`.
```markdown
## Fake Heading Inside Fence
Should NOT be indexed as an anchor.
```
""" + ("More auth details.\n" * 40) + """
## Deployment
Run migrations and set JWT_SECRET before starting workers.
""" + ("Deployment checklist line.\n" * 40),
        encoding="utf-8",
    )
    # Huge file > 15,000 tokens (~64,000 bytes)
    (root / "docs" / "massive_dump.md").write_text(
        "# Massive Dump\n\n## Intro\n" + ("alpha beta gamma delta\n" * 2800) + "\n## Target Needle\nSecret needle config value.\n",
        encoding="utf-8",
    )


class TestWjhRoutingV2(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="wjh_v2_test_"))
        build_polyglot_repo(self.tmp)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_01_init_load_policies_anchors_symbols_and_routes(self) -> None:
        res = run_script("init_map.py", str(self.tmp), "--agent-pointers")
        summary = json.loads(res.stdout)
        self.assertEqual(summary["version"], "2.1.0")
        self.assertGreater(summary["anchors_indexed"], 0)
        self.assertGreater(summary["symbols_indexed"], 0)

        net = json.loads((self.tmp / ".wjhrouting" / "network.json").read_text(encoding="utf-8"))
        nodes = net["nodes"]

        # Load policy checks
        self.assertEqual(nodes["package-lock.json"]["load_policy"], "never_fetch")
        self.assertEqual(nodes["frontend/bundle.min.js"]["load_policy"], "never_fetch")
        self.assertEqual(nodes["CHANGELOG.md"]["load_policy"], "disk_only")
        self.assertEqual(nodes["docs/massive_dump.md"]["load_policy"], "disk_only")
        self.assertEqual(nodes["README.md"]["load_policy"], "always")
        self.assertEqual(nodes["backend/auth.py"]["load_policy"], "on_demand")

        # Markdown anchors (fenced heading must be excluded)
        guide_slugs = [a["slug"] for a in nodes["docs/guide.md"]["anchors"]]
        self.assertIn("overview", guide_slugs)
        self.assertIn("authentication-flow", guide_slugs)
        self.assertIn("deployment", guide_slugs)
        self.assertNotIn("fake-heading-inside-fence", guide_slugs)

        # Multi-language symbol checks
        py_syms = {s["name"] for s in nodes["backend/auth.py"]["symbols"]}
        self.assertTrue({"AuthService", "AuthService.login", "authenticate_request"}.issubset(py_syms))
        ts_syms = {s["name"] for s in nodes["frontend/app.ts"]["symbols"]}
        self.assertTrue({"UserSession", "renderDashboard"}.issubset(ts_syms))
        rs_syms = {s["name"] for s in nodes["native/engine.rs"]["symbols"]}
        self.assertTrue({"FastEngine", "compute_flux"}.issubset(rs_syms))
        go_syms = {s["name"] for s in nodes["native/server.go"]["symbols"]}
        self.assertTrue({"ApiServer", "StartServer"}.issubset(go_syms))

        # Tool copy & routes.md line cap
        self.assertTrue((self.tmp / ".wjhrouting" / "tools" / "route.py").exists())
        routes_text = (self.tmp / ".wjhrouting" / "routes.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(routes_text.splitlines()), 48)
        self.assertIn("## Never Fetch", routes_text)

    def test_02_route_cli_cold_start_symbol_slice_brief_web(self) -> None:
        run_script("init_map.py", str(self.tmp))

        # Cold-start query: alpha_eff must be 0.0 and never_fetch excluded
        q = json.loads(run_script("route.py", "query", str(self.tmp), "authenticate jwt token").stdout)
        self.assertEqual(q["alpha_eff"], 0.0)
        returned_paths = [r["path"] for r in q["results"]]
        self.assertNotIn("package-lock.json", returned_paths)
        self.assertTrue(any(p in returned_paths for p in ("backend/auth.py", "backend/jwt.py", "docs/guide.md")))

        # Symbol lookup
        sym = json.loads(run_script("route.py", "symbol", str(self.tmp), "compute_flux").stdout)
        self.assertEqual(sym["matches"][0]["path"], "native/engine.rs")
        self.assertEqual(sym["matches"][0]["kind"], "fn")

        # Slice on large disk_only doc
        sl = json.loads(
            run_script("route.py", "slice", str(self.tmp), "docs/massive_dump.md", "--query", "target needle config").stdout
        )
        self.assertGreater(sl["savings_pct"], 80.0)
        self.assertIn("Secret needle config value", sl["sections"][0]["content"])

        # Brief output
        brief = run_script("route.py", "brief", str(self.tmp), "--task", "verify jwt authentication").stdout
        self.assertIn("# wjhrouting Context Brief", brief)
        self.assertIn("Brief footprint:", brief)

        # Web neighbors
        web = json.loads(run_script("route.py", "web", str(self.tmp), "backend/auth.py", "--depth", "1").stdout)
        self.assertIn("backend/jwt.py", [x["path"] for x in web["outbound"]])

    def test_03_cluster_decay_coactivation_flux_reflex_waste_and_propose(self) -> None:
        run_script("init_map.py", str(self.tmp))

        # Run 10 backend tasks so backend/stale.py atrophies, while frontend/app.ts stays safe
        for i in range(10):
            run_script(
                "log_run.py",
                str(self.tmp),
                "--task", f"auth fix {i}",
                "--cluster", "backend",
                "--nodes", "AGENTS.md,backend/auth.py,backend/jwt.py",
                "--fetched", "AGENTS.md,backend/auth.py,backend/jwt.py,docs/guide.md",
                "--sections", "docs/guide.md#deployment",
                "--outcome", "success",
            )

        # Log 2 failures to trigger reflex warning
        for _ in range(2):
            run_script(
                "log_run.py",
                str(self.tmp),
                "--task", "deploy worker",
                "--cluster", "backend",
                "--nodes", "backend/auth.py",
                "--outcome", "failure",
                "--fail-reason", "missing JWT_SECRET env var",
            )

        net = json.loads((self.tmp / ".wjhrouting" / "network.json").read_text(encoding="utf-8"))
        # Coactivation between backend/auth.py and backend/jwt.py
        self.assertIn("backend/auth.py|backend/jwt.py", net["coactivation"])
        # Anchor flux recorded
        self.assertIn("docs/guide.md#deployment", net["anchor_flux"])
        # Waste ratio computed on backend cluster
        self.assertGreater(net["clusters"]["backend"]["avg_waste_ratio"], 0.0)
        # Cold start ramp now saturated at alpha (0.45) for backend
        q = json.loads(run_script("route.py", "query", str(self.tmp), "auth", "--cluster", "backend").stdout)
        self.assertEqual(q["alpha_eff"], 0.45)
        self.assertTrue(len(q["reflex_warnings"]) >= 1)

        # Reflex warnings surfaced in routes.md and brief
        routes_text = (self.tmp / ".wjhrouting" / "routes.md").read_text(encoding="utf-8")
        self.assertIn("## Reflex Warnings", routes_text)
        self.assertIn("JWT_SECRET", routes_text)
        brief = run_script("route.py", "brief", str(self.tmp), "--task", "auth deploy", "--cluster", "backend").stdout
        self.assertIn("## Reflex Warnings", brief)

        # Propose: backend/stale.py flagged for atrophy; frontend/app.ts NOT flagged; package-lock.json skipped from bloat
        run_script("propose.py", str(self.tmp))
        prop_text = (self.tmp / ".wjhrouting" / "proposals.md").read_text(encoding="utf-8")
        self.assertIn("backend/stale.py", prop_text)
        self.assertNotIn("frontend/app.ts", prop_text)
        self.assertNotIn("package-lock.json", prop_text)
        self.assertIn("route.py slice", prop_text)

    def test_04_from_git_graceful_and_active(self) -> None:
        run_script("init_map.py", str(self.tmp))
        # Non-git repo: graceful no-op when paired with --nodes
        res = json.loads(
            run_script("log_run.py", str(self.tmp), "--task", "non-git", "--nodes", "backend/jwt.py", "--from-git").stdout
        )
        self.assertEqual(res["git_harvested"], [])

        # Real git repo: harvests modified file
        subprocess.run(["git", "init"], cwd=str(self.tmp), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.tmp), capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=str(self.tmp), capture_output=True, check=True)
        subprocess.run(["git", "add", "."], cwd=str(self.tmp), capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=str(self.tmp), capture_output=True, check=True)
        (self.tmp / "backend" / "jwt.py").write_text("# modified\ndef verify_jwt(t): return True\n", encoding="utf-8")

        res2 = json.loads(
            run_script("log_run.py", str(self.tmp), "--task", "git harvest", "--from-git").stdout
        )
        self.assertIn("backend/jwt.py", res2["git_harvested"])
        self.assertIn("backend/jwt.py", res2["nodes_visited"])

    def test_05_v120_backward_compat_refresh_and_validate(self) -> None:
        # Simulate an existing v1.2.0 overlay
        wjh = self.tmp / ".wjhrouting"
        wjh.mkdir()
        (wjh / "config.json").write_text(
            json.dumps(
                {
                    "version": "1.2.0",
                    "archetype": "ai-native-software",
                    "gamma_decay": 0.15,
                    "alpha_reinforce": 0.45,
                    "atrophy_threshold": 0.25,
                    "min_runs_before_prune": 5,
                    "shortcut_min_efficiency": 0.70,
                    "shortcut_min_repeats": 2,
                }
            ),
            encoding="utf-8",
        )
        (wjh / "network.json").write_text(
            json.dumps(
                {
                    "total_runs": 7,
                    "chain_counts": {"README.md->backend/jwt.py": 1},
                    "nodes": {
                        "backend/auth.py": {
                            "role": "core",
                            "est_tokens": 50,
                            "depth": 1,
                            "inbound_static": 1,
                            "conductivity": 2.42,
                            "visits": 6,
                            "dead_end_hits": 0,
                            "last_visited_run": 7,
                        }
                    },
                    "edges": [],
                }
            ),
            encoding="utf-8",
        )

        run_script("init_map.py", str(self.tmp), "--refresh")
        cfg = json.loads((wjh / "config.json").read_text(encoding="utf-8"))
        net = json.loads((wjh / "network.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["version"], "2.1.0")
        self.assertEqual(cfg["cold_start_runs"], 3)
        self.assertEqual(net["total_runs"], 7)
        self.assertEqual(net["nodes"]["backend/auth.py"]["conductivity"], 2.42)
        self.assertEqual(net["nodes"]["backend/auth.py"]["load_policy"], "on_demand")
        self.assertIn("clusters", net)
        self.assertIn("coactivation", net)

        # Validate passes cleanly
        val = json.loads(run_script("validate.py", str(self.tmp)).stdout)
        self.assertEqual(val["status"], "pass")

        # Mutate docs/guide.md to shrink lines -> validate should warn about stale anchor bounds
        (self.tmp / "docs" / "guide.md").write_text("# Tiny\n", encoding="utf-8")
        val_stale = json.loads(run_script("validate.py", str(self.tmp), check=False).stdout)
        self.assertTrue(any("Stale anchor bounds" in w for w in val_stale["warnings"]))

    def test_06_dogfood_self(self) -> None:
        dog = self.tmp / "self_copy"
        shutil.copytree(SCRIPTS_DIR.parent, dog)
        run_script("init_map.py", str(dog))
        val = json.loads(run_script("validate.py", str(dog), "--walk-test").stdout)
        self.assertEqual(val["status"], "pass")
        self.assertEqual(val["errors"], [])
        brief = run_script("route.py", "brief", str(dog), "--task", "cluster decay and coactivation").stdout
        self.assertIn("log_run.py", brief)


    def test_07_calibrate_dry_run_approve_and_reset(self) -> None:
        run_script("init_map.py", str(self.tmp))
        self.assertTrue((self.tmp / ".wjhrouting" / "tools" / "calibrate.py").exists())

        # Before min_runs (5), calibrate returns insufficient_data
        early = json.loads(run_script("calibrate.py", str(self.tmp)).stdout)
        self.assertEqual(early["status"], "insufficient_data")

        # Log 5 runs: backend/stale.py is a chronic dead-end (0 visits, 3 dead_end_hits),
        # docs/guide.md is over-fetched unused 4x (with 1 productive visit so it must only get disk_only, NEVER never_fetch)
        run_script(
            "log_run.py", str(self.tmp),
            "--task", "read guide once", "--cluster", "docs",
            "--nodes", "docs/guide.md", "--outcome", "success",
        )
        for i in range(4):
            run_script(
                "log_run.py", str(self.tmp),
                "--task", f"auth task {i}", "--cluster", "backend",
                "--nodes", "backend/auth.py,backend/jwt.py",
                "--dead-ends", "backend/stale.py" if i < 3 else "",
                "--fetched", "backend/auth.py,backend/jwt.py,docs/guide.md",
                "--outcome", "success",
            )

        # Dry-run: proposes backend/stale.py -> never_fetch, docs/guide.md -> disk_only, does NOT mutate config.json
        dry = json.loads(run_script("calibrate.py", str(self.tmp)).stdout)
        self.assertEqual(dry["status"], "ok")
        self.assertEqual(dry["mode"], "dry_run")
        nf_paths = [r["path"] for r in dry["recommendations"]["never_fetch"]]
        do_paths = [r["path"] for r in dry["recommendations"]["disk_only"]]
        self.assertIn("backend/stale.py", nf_paths)
        self.assertIn("docs/guide.md", do_paths)
        self.assertNotIn("docs/guide.md", nf_paths)

        cfg_before = json.loads((self.tmp / ".wjhrouting" / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg_before["load_policy_overrides"]["never_fetch"], [])
        prop_text = (self.tmp / ".wjhrouting" / "proposals.md").read_text(encoding="utf-8")
        self.assertIn("## Calibration Recommendations (Approval Required)", prop_text)

        # Approve: persists overrides to config.json and updates network.json + routes.md
        approved = json.loads(run_script("calibrate.py", str(self.tmp), "--approve").stdout)
        self.assertEqual(approved["mode"], "approved")
        self.assertIn("backend/stale.py", approved["applied"]["never_fetch"])
        self.assertIn("docs/guide.md", approved["applied"]["disk_only"])

        net = json.loads((self.tmp / ".wjhrouting" / "network.json").read_text(encoding="utf-8"))
        self.assertEqual(net["nodes"]["backend/stale.py"]["load_policy"], "never_fetch")
        self.assertEqual(net["nodes"]["docs/guide.md"]["load_policy"], "disk_only")

        # Reset overrides: restores both back to on_demand cleanly
        reset = json.loads(run_script("calibrate.py", str(self.tmp), "--reset-overrides").stdout)
        self.assertEqual(reset["status"], "reset")
        net_after = json.loads((self.tmp / ".wjhrouting" / "network.json").read_text(encoding="utf-8"))
        self.assertEqual(net_after["nodes"]["backend/stale.py"]["load_policy"], "on_demand")
        self.assertEqual(net_after["nodes"]["docs/guide.md"]["load_policy"], "on_demand")


if __name__ == "__main__":
    unittest.main(verbosity=2)
