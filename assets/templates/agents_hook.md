<!-- wjhrouting:start -->
## Adaptive Routing (`wjhrouting`)
- **Before starting a task:** Read `.wjhrouting/routes.md` first and jump directly to the highest-conductivity nodes or direct-hop shortcuts.
- **After finishing a task:** Log the run so the network reinforces efficient paths and flags wasteful folders:
  `python3 .wjhrouting/tools/log_run.py . --task "<task>" --nodes "<comma,paths>" --dead-ends "<unused,paths>" --retries <n> --outcome <success|partial|failure>`
  *(Optional: add `--input-tokens <n> --output-tokens <n>` if known. In shell-less agents, append one JSON line to `.wjhrouting/run_log.jsonl`.)*
- **Never prune or move files automatically:** Review `.wjhrouting/proposals.md` and ask the user before applying structural changes.
<!-- wjhrouting:end -->
