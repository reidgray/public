"use strict";
const fs = require("node:fs");

function key(route) {
  if (typeof route !== "string" || !route.startsWith("/") || route.startsWith("//")) {
    throw new Error("Expected an internal Gatsby route");
  }
  let decoded;
  try { decoded = decodeURIComponent(route); }
  catch { throw new Error("Invalid Gatsby route"); }
  if (/\s|[?#\\<>"']|\/\//.test(decoded) || decoded.split("/").some(s => s === "." || s === "..")) {
    throw new Error("Invalid Gatsby route");
  }
  return route.replace(/\/+$/, "") || "/";
}

function loadRelatedTopics(path) {
  let report;
  try { report = JSON.parse(fs.readFileSync(path, "utf8")); }
  catch { throw new Error("Invalid or unavailable SmartCrossLinker report"); }
  if (report.schema_version !== 1 || !report.pages || typeof report.pages !== "object" || Array.isArray(report.pages)) {
    throw new Error("Unsupported SmartCrossLinker report");
  }
  const pages = new Map(Object.entries(report.pages));
  const index = new Map();
  for (const [route, page] of pages) {
    if (key(page.url) !== route || !Array.isArray(page.related)) throw new Error("Invalid page");
    const seen = new Set();
    const links = page.related.map(({url, title}) => {
      const targetKey = key(url);
      const target = pages.get(targetKey);
      if (!target || target.url !== url || targetKey === route || seen.has(targetKey) ||
          typeof title !== "string" || !title.trim() || title !== target.title ||
          target.version !== page.version || target.locale !== page.locale) {
        throw new Error("Invalid related target");
      }
      seen.add(targetKey);
      return {url, title};
    });
    index.set(route, links);
  }
  return route => (index.get(key(route)) || []).map(link => ({...link}));
}

module.exports = {loadRelatedTopics};
