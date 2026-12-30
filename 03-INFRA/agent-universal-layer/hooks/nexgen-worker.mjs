// The hooks' side of `nexgen_core/worker_trace.py`: an Orca worker gets its card at birth, and at each turn's
// end a short hidden program asks Orca whether the work is delivered. Any other session costs one env look.
// `commandEnv`, where a CLI hands over a command's environment, gets the worker's folder as temporary folder.
import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";

export function workerHook(config, turnEnd, commandEnv) {
  const handle = process.env.ORCA_TERMINAL_HANDLE || "";
  if (!handle.startsWith("structworker_") || !config || !config.cleanup || !config.worker) return;
  const [python, script] = config.worker;
  const quiet = { cwd: homedir(), stdio: "ignore" };
  const folder = join(tmpdir(), config.workerFolder, handle);
  const born = (!turnEnd && !commandEnv) || !existsSync(join(folder, ".nexgen-card.json"));
  if (born) spawnSync(python, [script, "birth", handle], { ...quiet, windowsHide: true, timeout: 8000 });
  const env = { ...process.env };
  delete env.ORCA_TERMINAL_HANDLE; // or it would count itself among the worker's programs
  const later = (action) =>
    // nexgen: allow reason="on Windows the program is pythonw (save_reminders._worker_command): a GUI program gets no console"
    spawn(python, [script, action, handle], { ...quiet, windowsHide: true, env, detached: true }).on("error", () => {}).unref();
  if (born) later("sweep"); // asking Orca must not hold up the session's start
  if (turnEnd) later("delivered");
  if (commandEnv && existsSync(folder)) commandEnv.TMP = commandEnv.TEMP = commandEnv.TMPDIR = folder;
}
