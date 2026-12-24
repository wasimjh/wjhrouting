<!-- wjhrouting:start -->
## Adaptive Routing (`wjhrouting`)
- **Before starting a task:** Read `.wjhrouting/routes.md` first, or query the router directly:
  `python3 .wjhrouting/tools/route.py brief . --task "<task>"` (also supports `query`, `symbol`, `slice`, `web`).
- **After finishing a task:** Log the run so the network reinforces efficient paths and flags wasteful folders:
  `python3 .wjhrouting/tools/log_run.py . --task "<task>" --nodes "<comma,paths>" --dead-ends "<unused,paths>" --retries <n> --outcome <success|partial|failure>`
  *(Optional: `--cluster <name>`, `--fetched "<paths>"`, `--sections "<path#slug>"`, `--fail-reason "<err>"`, `--from-git`, `--input-tokens <n>`, `--output-tokens <n>`.)*
- **Never prune or move files automatically:** Review `.wjhrouting/proposals.md` and ask the user before applying structural changes.
<!-- wjhrouting:end -->
