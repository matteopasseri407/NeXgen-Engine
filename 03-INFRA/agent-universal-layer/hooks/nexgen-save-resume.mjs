// NeXgen Engine -- reads only what a session log gained since the last time.
//
// One job: a bot's chat lasts days and its log grows to many megabytes, while this runs at the end of
// every turn. What was already counted is saved under `<stateDir>/save-scan/` with the position it
// reached, and the next call reads from there. A log that is another file, shorter, or no longer ends
// where we stopped as it did, is read again from the start. Where the state cannot be written (a
// sandboxed hook) every call reads the whole log, which is slower and just as right.
import { closeSync, fstatSync, mkdirSync, openSync, readFileSync, readSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { feedLine, newState, workOf } from "./nexgen-save-scan.mjs";

const CHUNK = 4 * 1024 * 1024;
//: How many bytes before the position are kept, to recognise the same file.
const TAIL = 64;

function keptPath(stateDir, key) {
  return join(stateDir, "save-scan", `${key}.json`);
}

export function loadKept(stateDir, key) {
  try {
    return JSON.parse(readFileSync(keptPath(stateDir, key), "utf8")) || {};
  } catch {
    return {};
  }
}

// True when it was written: whoever must not repeat itself speaks only then.
export function saveKept(stateDir, key, kept) {
  try {
    mkdirSync(join(stateDir, "save-scan"), { recursive: true });
    writeFileSync(keptPath(stateDir, key), JSON.stringify(kept));
    return true;
  } catch {
    return false;
  }
}

function bytesAt(handle, position, length) {
  const buffer = Buffer.alloc(length);
  return buffer.subarray(0, readSync(handle, buffer, 0, length, position));
}

function tailAt(handle, position) {
  const from = Math.max(0, position - TAIL);
  return bytesAt(handle, from, position - from).toString("base64");
}

function isJson(text) {
  try {
    JSON.parse(text);
    return true;
  } catch {
    return false;
  }
}

// Feeds every finished line from `offset` on and returns the new position. A last line with no newline
// is taken only when it is already whole; a half-written one waits for the next call.
function feedFrom(handle, size, offset, scan, cwd) {
  let position = offset;
  let rest = Buffer.alloc(0);
  for (let read = offset; read < size;) {
    const chunk = bytesAt(handle, read, Math.min(CHUNK, size - read));
    if (!chunk.length) break;
    read += chunk.length;
    const data = rest.length ? Buffer.concat([rest, chunk]) : chunk;
    let start = 0;
    for (let end = data.indexOf(10); end !== -1; end = data.indexOf(10, start)) {
      feedLine(scan, data.toString("utf8", start, end).replace(/\r$/, ""), cwd);
      start = end + 1;
    }
    position += start;
    rest = data.subarray(start);
  }
  const last = rest.toString("utf8");
  if (last && isJson(last)) {
    feedLine(scan, last, cwd);
    position += rest.length;
  }
  return position;
}

// {work, kept}: what the session holds now, and what was saved about it. Throws when the log cannot be read.
// `cwd` is the session's folder: it says which `MEMORY.md` a bare name means.
export function readWork(stateDir, key, transcript, cwd = "") {
  const kept = loadKept(stateDir, key);
  const handle = openSync(transcript, "r");
  try {
    const { size } = fstatSync(handle);
    const same = kept.transcript === transcript && kept.scan && kept.offset <= size
      && tailAt(handle, kept.offset) === kept.tail;
    const scan = same ? kept.scan : newState();
    const offset = feedFrom(handle, size, same ? kept.offset : 0, scan, cwd);
    const next = { ...kept, transcript, offset, tail: tailAt(handle, offset), scan };
    saveKept(stateDir, key, next);
    return { work: workOf(scan), kept: next };
  } finally {
    closeSync(handle);
  }
}
