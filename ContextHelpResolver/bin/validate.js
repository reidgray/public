#!/usr/bin/env node
import { readFile, realpath, stat } from "node:fs/promises";
import { resolve, relative, isAbsolute, sep } from "node:path";
import { pathToFileURL } from "node:url";
import { compileManifest } from "../src/index.js";

function inside(root, path) {
  const rel = relative(root, path);
  return !isAbsolute(rel) && rel !== ".." && !rel.startsWith(".." + sep);
}

// Validate a manifest against already-built HTML. Paths are site-root relative
// (or relative without a leading slash); directories resolve to index.html.
export async function validateManifest(manifest, siteRoot) {
  const { topicMap, fieldMap } = compileManifest(manifest);
  const root = await realpath(siteRoot);
  const errors = [];
  for (const [id, spec] of topicMap) {
    if (!spec.path) { errors.push(id + ": missing documentation path"); continue; }
    try {
      const input = spec.path;
      if (/^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(input) || input.includes("\\")) {
        throw new Error("expected a local site path");
      }
      const url = new URL(input, "https://validation.invalid/");
      const decoded = decodeURIComponent(url.pathname);
      const candidate = resolve(root, "." + decoded);
      if (!inside(root, candidate)) throw new Error("path escapes site root");
      let path = await realpath(candidate);
      if (!inside(root, path)) throw new Error("symlink escapes site root");
      if ((await stat(path)).isDirectory()) path = await realpath(resolve(path, "index.html"));
      if (!inside(root, path)) throw new Error("symlink escapes site root");
      if (!(await stat(path)).isFile()) throw new Error("not a file");
      const html = await readFile(path, "utf8");
      if (url.hash) {
        const anchor = decodeURIComponent(url.hash.slice(1));
        // Deliberately limited to literal HTML id/name attribute values.
        const values = [...html.matchAll(/\s(?:id|name)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/gi)]
          .map(match => match[1] ?? match[2] ?? match[3]);
        if (!values.includes(anchor)) throw new Error("missing anchor #" + anchor);
      }
    } catch (error) { errors.push(id + ": " + error.message); }
  }
  return { topics: topicMap.size, fields: fieldMap.size, errors };
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try {
    const [, , manifestPath, siteRoot] = process.argv;
    if (!manifestPath || !siteRoot) throw new Error("Usage: node bin/validate.js <manifest.json> <built-site-root>");
    const result = await validateManifest(JSON.parse(await readFile(manifestPath, "utf8")), siteRoot);
    for (const error of result.errors) console.error(error);
    console.log(`Checked ${result.topics} topics, ${result.fields} fields; ${result.errors.length} error(s).`);
    if (result.errors.length) process.exitCode = 1;
  } catch (error) { console.error(error.message); process.exitCode = 1; }
}
