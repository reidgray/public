// Illustrative helper, not a replacement for your existing gatsby-node.js.
// Call once with your already-computed list of published Markdown/MDX pages.
// Each item contains { source: "relative/path.md", page: { path, component, context } }.
// All source paths are relative to contentDir, with forward slashes.
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { loadRelatedTopics } = require("./related-topics.cjs");

function createDocumentationPages({ actions, publishedPages, contentDir, cacheDir, python = "python3" }) {
  fs.mkdirSync(cacheDir, { recursive: true });
  const manifestPath = path.join(cacheDir, "crosslink-routes.json");
  const reportPath = path.join(cacheDir, "crosslinks.json");
  const routes = Object.create(null);
  for (const { source, page } of publishedPages) {
    if (Object.hasOwn(routes, source)) throw new Error("Duplicate source: " + source);
    routes[source] = page.path;
  }
  fs.writeFileSync(manifestPath, JSON.stringify(routes, null, 2) + "\n", "utf8");
  // Synchronous once per createPages invocation: no code changes to authored docs.
  execFileSync(python, [
    "-m", "smart_cross_linker",
    "--content", contentDir,
    "--manifest", manifestPath,
    "--output", reportPath,
    "--mode", "hybrid",
  ], { stdio: "inherit" });
  const forPage = loadRelatedTopics(reportPath);
  for (const { page } of publishedPages) {
    actions.createPage({
      ...page,
      context: { ...page.context, relatedTopics: forPage(page.path) },
    });
  }
}
module.exports = { createDocumentationPages };
