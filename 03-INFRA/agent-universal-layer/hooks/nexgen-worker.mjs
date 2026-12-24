// The hooks' side of `nexgen_core/worker_trace.py`: an Orca worker gets its card at birth, and at each turn's
// end a short hidden program asks Orca whether the work is delivered. Any other session costs one env look.
import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";

export function workerHook(config, turnEnd) {
  const handle = process.env.ORCA_TERMINAL_HANDLE || "";
  if (!handle.startsWith("structworker_") || !config || !config.enabled || !config.worker) return;
  const [python, script] = config.worker;
  const quiet = { cwd: homedir(), stdio: "ignore" };
  const born = !turnEnd || !existsSync(join(tmpdir(), "nexgen", handle, ".nexgen-card.json"));
  if (born) spawnSync(python, [script, "birth", handle], { ...quiet, windowsHide: true, timeout: 8000 });
  const env = { ...process.env };
  delete env.ORCA_TERMINAL_HANDLE; // or it would count itself among the worker's programs
  const later = (action) =>
    spawn(python, [script, action, handle], { ...quiet, windowsHide: true, env, detached: true }).on("error", () => {}).unref();
  if (born) later("sweep"); // asking Orca must not hold up the session's start
  if (turnEnd) later("delivered");
}
