// ContextHelpResolver — independently implemented for GlidePhase.
const own = (object, key) => Object.prototype.hasOwnProperty.call(object, key);
const record = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
const nonempty = (value) => typeof value === "string" && value.trim().length > 0;

function httpURL(value, base) {
  const url = new URL(value, base);
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) {
    throw new TypeError("Help URLs must use HTTP(S) without credentials.");
  }
  return url;
}

/** Validate and copy a JSON topic manifest into lookup maps. */
export function compileManifest(manifest = {}) {
  if (!record(manifest)) throw new TypeError("Manifest must be an object.");
  for (const key of ["version", "locale", "context"]) {
    if (own(manifest, key) && !nonempty(manifest[key])) throw new TypeError("Invalid manifest " + key);
  }
  const fields = manifest.fields ?? {};
  const topics = manifest.topics ?? {};
  if (!record(fields) || !record(topics)) throw new TypeError("fields and topics must be objects.");
  const fieldMap = new Map();
  const topicMap = new Map();
  for (const [id, spec] of Object.entries(topics)) {
    if (!nonempty(id) || !record(spec) || (own(spec, "path") && !nonempty(spec.path))) {
      throw new TypeError("Invalid topic: " + id);
    }
    topicMap.set(id, Object.freeze({ path: spec.path }));
  }
  for (const [name, raw] of Object.entries(fields)) {
    const spec = typeof raw === "string" ? { topic: raw } : raw;
    if (!nonempty(name) || !record(spec) || !nonempty(spec.topic) ||
        (own(spec, "context") && !nonempty(spec.context))) {
      throw new TypeError("Invalid field mapping: " + name);
    }
    if (!topicMap.has(spec.topic)) throw new TypeError("Unknown topic " + spec.topic + " for field " + name);
    fieldMap.set(name, Object.freeze({ topic: spec.topic, context: spec.context }));
  }
  return { fieldMap, topicMap, context: manifest.context, version: manifest.version, locale: manifest.locale };
}

/** Pure URL resolution; usable in Node and browsers. */
export function createHelpResolver({
  endpoint, baseURL, manifest = {}, trustedOrigins = [],
  parameters = ["context", "topic"], preserveHash = true,
  contextParameter = "context", topicParameter = "topic",
  routeMode = "query", unknownTopic = "passthrough"
} = {}) {
  if (!nonempty(endpoint) || !nonempty(baseURL)) throw new TypeError("endpoint and baseURL are required.");
  if (!["query", "static"].includes(routeMode)) throw new TypeError("Invalid routeMode.");
  if (!["passthrough", "reject"].includes(unknownTopic)) throw new TypeError("Invalid unknownTopic policy.");
  if (!nonempty(contextParameter) || !nonempty(topicParameter) || contextParameter === topicParameter) {
    throw new TypeError("Context and topic parameter names must be distinct.");
  }
  if (!Array.isArray(trustedOrigins) || (parameters !== "*" &&
      (!Array.isArray(parameters) || !parameters.every(nonempty)))) throw new TypeError("Invalid URL options.");
  const base = httpURL(baseURL);
  const allowed = new Set([base.origin, ...trustedOrigins.map(value => httpURL(value).origin)]);
  const check = value => {
    const url = httpURL(value, base.href);
    if (!allowed.has(url.origin)) throw new TypeError("Untrusted help origin: " + url.origin);
    return url;
  };
  const destination = check(httpURL(endpoint, base.href).href);
  const { fieldMap, topicMap, context } = compileManifest(manifest);
  const accepted = parameters === "*" ? null : new Set([...parameters, contextParameter, topicParameter]);

  // Validate configured static routes at initialization, not on an event.
  if (routeMode === "static") {
    for (const [id, spec] of topicMap) {
      if (!spec.path) throw new TypeError("Missing static path for topic " + id);
      check(new URL(spec.path, destination).href);
    }
  }

  function resolve(sourceParams, hash = "") {
    const topic = sourceParams.get(topicParameter);
    const spec = topicMap.get(topic);
    if (topic !== null && !spec && unknownTopic === "reject") return null;
    if (routeMode === "static" && topic !== null && !spec) return null;
    const url = routeMode === "static" && spec
      ? check(new URL(spec.path, destination).href)
      : new URL(destination.href);
    // Copy allowed query names, retaining repeated values and configured defaults.
    for (const key of new Set(sourceParams.keys())) {
      if (accepted && !accepted.has(key)) continue;
      url.searchParams.delete(key);
      for (const value of sourceParams.getAll(key)) url.searchParams.append(key, value);
    }
    if (preserveHash && hash) url.hash = hash;
    return url;
  }

  return Object.freeze({
    resolveLink(href) {
      // The source link contributes context only; its origin is never the destination.
      const source = httpURL(href, base.href);
      return resolve(source.searchParams, source.hash);
    },
    resolveField(name) {
      const field = fieldMap.get(name);
      if (!field) return null;
      const params = new URLSearchParams();
      if (field.context ?? context) params.set(contextParameter, field.context ?? context);
      params.set(topicParameter, field.topic);
      return resolve(params);
    }
  });
}

const defaultSelector = 'a[data-context-help], a[target="context-help"], button[data-context-help][data-help-url]';

/**
 * Browser integration. Registers delegated event listeners on start().
 * No automatic network requests or dependencies. Construct only in the browser.
 */
export class ContextHelpResolver {
  #root;
  #window;
  #resolver;
  #selector;
  #windowName;
  #features;
  #fieldHelp;
  #key;
  #capture;
  #exclusive;
  #onFailure;
  #started = false;

  constructor({
    root = globalThis.document,
    window: host = globalThis.window,
    selector = defaultSelector,
    windowName = "context-help",
    features = "popup=yes,width=840,height=680,resizable=yes,scrollbars=yes",
    fieldHelp = false, helpKey = "F1", capture = false, exclusive = false,
    onFailure = () => {}, ...resolution
  } = {}) {
    if (!root?.addEventListener || !root?.querySelector || !host?.open) {
      throw new TypeError("A browser document or element and window are required.");
    }
    if (!nonempty(selector) || !nonempty(windowName) || /^_/.test(windowName) ||
        typeof features !== "string" || /(?:^|[,\s])(?:noopener|noreferrer)(?:\s*=|[,\s]|$)/i.test(features) ||
        !nonempty(helpKey) || typeof onFailure !== "function" || (exclusive && !capture)) {
      throw new TypeError("Invalid event/window configuration. Exclusive interception requires capture.");
    }
    root.querySelector(selector); // Validate selector early.
    this.#root = root;
    this.#window = host;
    this.#resolver = createHelpResolver({ baseURL: host.location.href, ...resolution });
    this.#selector = selector;
    this.#windowName = windowName;
    this.#features = features;
    this.#fieldHelp = fieldHelp;
    this.#key = helpKey;
    this.#capture = capture;
    this.#exclusive = exclusive;
    this.#onFailure = onFailure;
  }

  start() {
    if (!this.#started) {
      this.#root.addEventListener("click", this.#click, this.#capture);
      if (this.#fieldHelp) this.#root.addEventListener("keydown", this.#keydown, this.#capture);
      this.#started = true;
    }
    return this;
  }

  stop() {
    if (this.#started) {
      this.#root.removeEventListener("click", this.#click, this.#capture);
      if (this.#fieldHelp) this.#root.removeEventListener("keydown", this.#keydown, this.#capture);
      this.#started = false;
    }
    return this;
  }

  resolveLink(href) { return this.#resolver.resolveLink(href); }
  resolveField(name) { return this.#resolver.resolveField(name); }

  #failure(error, event, url = null) {
    this.#onFailure({ error, event, url });
  }

  #open(resolve, event) {
    let url;
    let handle;
    try {
      url = resolve();
      if (!url) return;
      handle = this.#window.open(url.href, this.#windowName, this.#features);
    } catch (error) {
      this.#failure(error, event, url);
      return;
    }
    if (!handle) {
      this.#failure(new Error("Help window could not be opened."), event, url);
      return;
    }
    event.preventDefault();
    if (this.#exclusive) event.stopImmediatePropagation();
    try { handle.focus(); } catch { /* Focus is advisory. */ }
  }

  #click = event => {
    if (event.defaultPrevented || !event.cancelable || event.button !== 0 ||
        event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const target = event.target?.closest?.(this.#selector);
    if (!target || !this.#root.contains(target) || target.hasAttribute("download") ||
        target.getAttribute("aria-disabled") === "true") return;
    // Links support native fallback; buttons may explicitly supply a URL.
    const href = target.getAttribute("href") ?? target.getAttribute("data-help-url");
    if (!href) return;
    this.#open(() => this.resolveLink(new URL(href, target.baseURI || this.#window.location.href).href), event);
  };

  #keydown = event => {
    if (event.defaultPrevented || !event.cancelable || event.key !== this.#key ||
        event.repeat || event.isComposing || event.ctrlKey || event.metaKey ||
        event.shiftKey || event.altKey) return;
    const target = event.target?.closest?.("[data-help-field], [name]");
    if (!target || !this.#root.contains(target)) return;
    const name = target.getAttribute("data-help-field") ?? target.getAttribute("name");
    this.#open(() => this.resolveField(name), event);
  };
}
