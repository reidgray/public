"use strict";
// Fixed projection of the Python catalog. A synchronization test prevents drift.
// This is a format allowlist, not authentication of the child process.
const catalog = require("./diagnostic-catalog.json");
const events = new Map(Object.entries(catalog.events));
const exceptionClasses = new Set(catalog.exception_classes);
const emergency = new Set([
  "CRITICAL GP-5002: Diagnostic output unavailable.",
  "CRITICAL SCL-5006: Application initialization or boundary failed."
]);

function safeLine(line) {
  if (line.length > 4096) return false;
  if (emergency.has(line)) return true;
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z) (DEBUG|INFO|WARNING|ERROR|CRITICAL) \[SmartCrossLinker\] ((?:GP|SCL)-\d{4}): (.*)$/.exec(line);
  if (!match) return false;
  const [, , , code, remainder] = match;
  const event = events.get(code);
  if (!event) return false;
  const sections = remainder.split(" | ");
  if (sections.shift() !== event.message) return false;
  const seq = sections.pop();
  if (!/^seq=[1-9]\d{0,19}$/.test(seq || "")) return false;
  // Optional metrics and sanitized exception class/frame count, in logger order.
  if (sections.length && sections[sections.length - 1].startsWith("exception=")) {
    const exception = /^exception=([A-Za-z]+) frames=(\d{1,5})$/.exec(sections.pop());
    if (!exception || !exceptionClasses.has(exception[1]) || Number(exception[2]) > 10000) return false;
  }
  if (sections.length > 1) return false;
  if (!sections.length) return true;
  const metrics = sections[0].split(" ");
  let index = 0;
  for (const token of metrics) {
    const pair = /^([A-Za-z][A-Za-z0-9_]*)=([-+]?\d{1,19}(?:\.\d{1,18})?|True|False)$/.exec(token);
    if (!pair) return false;
    while (index < event.fields.length && event.fields[index].name !== pair[1]) index++;
    if (index === event.fields.length) return false;
    const field = event.fields[index++];
    const boolean = pair[2] === "True" || pair[2] === "False";
    const value = boolean ? Number(pair[2] === "True") : Number(pair[2]);
    if ((field.kind === "bool" && !boolean) ||
        ((field.kind === "int" || field.kind === "float") && boolean) ||
        (field.kind === "int" && (!/^[-+]?\d+$/.test(pair[2]) || !Number.isSafeInteger(value))) ||
        !Number.isFinite(value) || value < field.min || value > field.max) return false;
  }
  return true;
}

function forwardDiagnostics(text, stream) {
  // A partial final line (e.g. truncated child) is never forwarded.
  const lines = (text || "").split("\n");
  lines.pop();
  for (const line of lines) {
    const normalized = line.endsWith("\r") ? line.slice(0, -1) : line;
    if (safeLine(normalized)) stream.write(normalized + "\n");
  }
}
module.exports = { safeLine, forwardDiagnostics };
