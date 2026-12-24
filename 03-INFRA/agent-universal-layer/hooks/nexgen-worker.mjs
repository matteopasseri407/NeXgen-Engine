// The hooks' side of `nexgen_core/worker_trace.py`: an Orca worker gets its card at birth, and at each turn's
// end a short hidden program asks Orca whether the work is delivered. Any other session costs one env look.
import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";

export function workerHook(config, turnEnd) {
  const handle = process.env.ORCA_TERMINAL_HANDLE || "";
  if (!handle.startsWith("structworker_") || !config || !config.worker) return;
  const [python, script] = config.worker;
  const quiet = { cwd: homedir(), stdio: "ignore" };
  if (!turnEnd || !existsSync(join(tmpdir(), "nexgen", handle, ".nexgen-card.json"))) {
    spawnSync(python, [script, "birth", handle], { ...quiet, windowsHide: true, timeout: 8000 });
  }
  if (!turnEnd) return;
  const env = { ...process.env };
  delete env.ORCA_TERMINAL_HANDLE; // or it would count itself among the worker's programs
  spawn(python, [script, "delivered", handle], { ...quiet, windowsHide: true, env, detached: true }).on("error", () => {}).unref();
}
