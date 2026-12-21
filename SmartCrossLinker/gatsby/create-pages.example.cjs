// Illustrative Gatsby helper; use with the already-computed published pages.
// All source paths are relative to contentDir, with forward slashes.
"use strict";
const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { loadRelatedTopics } = require("./related-topics.cjs");
const { forwardDiagnostics } = require("./safe-diagnostics.cjs");

function sanitizedFailure() {
  const failure = new Error("SmartCrossLinker failed; see sanitized diagnostics.");
  failure.stack = failure.message; // Do not expose host source paths through a stack.
  return failure;
}

function createDocumentationPages(options) {
  let workDir;
  try {
    const { actions, publishedPages, contentDir, cacheDir, python = "python3",
            logProfile = "FATAL_ONLY", logDir = path.join(cacheDir, "logs"),
            logLevel, logDetail, logDestination, logRequireCriticalPersistence,
            timeoutMs = 600000, maxDiagnosticBytes = 1024 * 1024 } = options;
    if (!Number.isSafeInteger(timeoutMs) || timeoutMs <= 0 ||
        !Number.isSafeInteger(maxDiagnosticBytes) || maxDiagnosticBytes <= 0 ||
        maxDiagnosticBytes > 16 * 1024 * 1024)
      throw new Error("Invalid build resource limits.");
    fs.mkdirSync(cacheDir, { recursive: true, mode: 0o700 });
    // A unique private staging directory prevents reading a stale report after
    // a child failure. Preserve the last completed report in the cache.
    workDir = fs.mkdtempSync(path.join(cacheDir, "crosslink-run-"));
    const manifestPath = path.join(workDir, "crosslink-routes.json");
    const reportPath = path.join(workDir, "crosslinks.json");
    const routes = Object.create(null);
    for (const { source, page } of publishedPages) {
      if (Object.hasOwn(routes, source)) throw new Error("Duplicate published source.");
      routes[source] = page.path;
    }
    fs.writeFileSync(manifestPath, JSON.stringify(routes, null, 2) + "\n", {encoding:"utf8", mode:0o600, flag:"wx"});
    const args = [
      "-m", "smart_cross_linker", "--content", contentDir, "--manifest", manifestPath,
      "--output", reportPath, "--mode", "hybrid", "--log-profile", logProfile, "--log-dir", logDir,
    ];
    if (logLevel) args.push("--log-level", logLevel);
    if (logDetail) args.push("--log-detail", logDetail);
    if (logDestination) args.push("--log-destination", logDestination);
    if (typeof logRequireCriticalPersistence === "boolean")
      args.push(logRequireCriticalPersistence ? "--log-require-critical-persistence" : "--no-log-require-critical-persistence");
    // Never inherit uncontrolled child output, including boot/import errors.
    // Bound captured diagnostic memory and the child execution time.
    const result = spawnSync(python, args, {
      stdio: ["ignore", "pipe", "pipe"], encoding: "utf8",
      timeout: timeoutMs, maxBuffer: maxDiagnosticBytes, killSignal: "SIGKILL",
    });
    forwardDiagnostics(result.stdout, process.stdout);
    forwardDiagnostics(result.stderr, process.stderr);
    if (result.error || result.status !== 0) throw new Error("Child execution failed.");
    if (!fs.lstatSync(reportPath).isFile()) throw new Error("Invalid build report.");
    fs.chmodSync(reportPath, 0o600);
    const forPage = loadRelatedTopics(reportPath);
    const generated = publishedPages.map(({page}) => ({
      ...page, context: { ...page.context, relatedTopics: forPage(page.path) },
    }));
    // Validate all page contexts before publishing. Rename only fresh validated data.
    fs.renameSync(manifestPath, path.join(cacheDir, "crosslink-routes.json"));
    fs.renameSync(reportPath, path.join(cacheDir, "crosslinks.json"));
    fs.rmSync(workDir, { recursive: true, force: true });
    workDir = undefined;
    for (const page of generated) actions.createPage(page);
  } catch {
    // No path, route, raw arguments, cause, child output, or fs error details.
    throw sanitizedFailure();
  } finally {
    if (workDir) {
      try { fs.rmSync(workDir, { recursive: true, force: true }); }
      catch { throw sanitizedFailure(); }
    }
  }
}
module.exports = { createDocumentationPages };
