# ContextHelpResolver

**GlidePhase · v2.0.0-beta.1 · Vanilla JavaScript (ES modules)**

ContextHelpResolver intercepts existing Help links in web-based management applications, resolves the requests against a locally served documentation endpoint, and opens the result in a reusable, independent browser window. The application page and its state remain in place.

Version 2.0 is a modern reengineering of an event-driven, context-sensitive help system originally developed for an enterprise streaming infrastructure management application. This beta is a new API, not a drop-in replacement for the original. This is an independent implementation using generic sample data, not a redistribution of historical product source.

## Quick start

No runtime dependencies, package installation, compilation, or build step are required for the library and demo. Optional browser tests use Playwright as a development dependency. Extract the ZIP. From the project directory, run:

```sh
python3 -m http.server 8000 --bind 127.0.0.1
```

Open **http://127.0.0.1:8000/examples/demo/** in a desktop browser. Click **Open Help**, select a field and press F1, or add a dynamically generated help link. The visible field links offer keyboard-accessible alternatives. A browser may choose a tab rather than a separate window; allow popups for this local test if needed.

### Attach to an existing application

Place `src/index.js` on your application server. For HTML links targeting the application's existing named help window, no link markup need change:

```html
<a href="/old-help?context=admin&amp;topic=network"
   target="legacy-help">Help</a>
<script type="module">
  import { ContextHelpResolver } from "/js/context-help.js";

  const help = new ContextHelpResolver({
    endpoint: "/docs/local-help.html",
    selector: 'a[target="legacy-help"]',
    windowName: "legacy-help"
  }).start();
</script>
```

The resulting destination is `/docs/local-help.html?context=admin&topic=network`. The matching source link supplies the request parameters, not the destination origin or pathname. The local help endpoint must understand the supplied query contract. Existing link navigation is canceled only after a window handle is obtained.

By default, marked links (`a[data-context-help]`) and links targeting `context-help` are discovered automatically. Explicitly marked buttons can supply `data-help-url`; use `type="button"` and supply a visible link fallback because a button has no native help navigation.

### Existing JavaScript Help handlers

Default interception runs in the bubble phase and respects earlier `preventDefault()` calls. If a legacy click handler opens a vendor window itself, configure `capture: true, exclusive: true` to intercept before descendant handlers and stop subsequent event handlers on successful invocation. Scope the selector narrowly; this may also suppress unrelated application behavior on matched controls. Listeners registered earlier on ancestors may still win. Calls made directly to `window.open()`, synthetic application callbacks, inaccessible iframes and closed shadow roots are not transparently intercepted. Use explicit integration in those cases.

### Field-sensitive help (optional)

```js
const manifest = {
  context: "admin",
  fields: { primaryIp: "network", secondaryIp: "network" },
  topics: { network: { path: "/docs/network/#ip-address" } }
};

const help = new ContextHelpResolver({
  endpoint: "/docs/",
  manifest,
  fieldHelp: true,
  routeMode: "static",
  unknownTopic: "reject"
}).start();
```

The input's `name` or `data-help-field` provides a stable lookup key. F1 is an optional shortcut; the browser/OS may reserve it, so always provide accessible visible help links. No field values are included in the help request.

## Configuration reference

| Option | Default | Purpose |
|---|---|---|
| `endpoint` | Required | Local HTTP(S) documentation URL, relative or absolute |
| `baseURL` | Current page URL (browser wrapper); required for pure resolver | Base for resolving relative source and destination URLs |
| `selector` | Marked links/buttons or links targeting context-help | Delegated CSS selector |
| `windowName` | context-help | Reusable named browsing context; reserved underscore names rejected |
| `features` | popup, 840 × 680, resizable, scrollbars | Advisory window features |
| `manifest` | Empty | Topic catalog and field mappings |
| `routeMode` | query | query: endpoint receives parameters; static: known topic path replaces endpoint |
| `unknownTopic` | passthrough | In query mode, allow unknown IDs or reject them; static mode always rejects unknown supplied IDs |
| `parameters` | context, topic | Forward allowlisted query names; custom context/topic names are always included. Set "*" only if you intentionally want all parameters. |
| `contextParameter`, `topicParameter` | context, topic | Customize legacy query contract |
| `preserveHash` | true | Preserve source fragment when present (otherwise configured fragment remains) |
| `trustedOrigins` | [] | Additional explicitly trusted destination origins; same-origin is always allowed |
| `fieldHelp` | false | Enable keyboard field resolution |
| `helpKey` | F1 | Semantic keyboard shortcut |
| `capture` | false | Register in capture phase |
| `exclusive` | false | Stop further propagation on successful interception; requires capture |
| `onFailure` | no-op | Callback receiving {error, event, url} on URL/open failure |
| `root`, `window` | document, window | DOM scope and browser host |

Lifecycle: `start()` and `stop()` are idempotent. Stop on application teardown if necessary. The help window remains open on stop. New matching elements require no listener registration. Use `createHelpResolver(options)` for pure URL resolution in Node or tests, and `compileManifest(manifest)` for schema checks.

## Manifest format and build validation

A JSON object contains optional context, locale and version metadata, plus `fields` and `topics` objects. A field maps to a topic ID or an object with `topic` and optional `context`. Every mapped topic must exist. Each topic can specify a path (required in static mode). Static route paths resolve relative to the configured endpoint; use root-relative paths for predictable deployments. Locale and version are metadata, not automatically appended to URLs; select the corresponding manifest and endpoint at deployment.

Run the standalone build-time checker against generated HTML:

```sh
node bin/validate.js examples/demo/topics.json examples/demo
# Gatsby after gatsby build:
node bin/validate.js help-topics.json public
```

It checks mapping references, target files, literal HTML id/name anchors, and prevents reads outside the built-site root (including symlinks). Paths passed to the checker are relative to the built-site root, not the browser's endpoint. Use the same root-relative path convention in both environments. The validator intentionally uses a lightweight literal attribute scan, not an HTML parser; it does not validate client-rendered anchors, external links, or entity-encoded IDs.

## Integration with Gatsby

See `examples/gatsby/` for optional `gatsby-browser.js` and a topic manifest. Install this package from a local directory, merge the example's `onClientEntry` into your existing hook, and update the endpoint and manifest paths to match your built site's routes. Run the validator after your normal Gatsby build. The core library has no Gatsby dependency and does not run during SSR. The example is a template, not a complete Gatsby site or tested Gatsby plugin.

## Security and failure behavior

- Only HTTP(S) URLs with no embedded credentials are accepted. Destination origins are checked before opening; origin checks cannot control server-side redirects.
- Query forwarding is allowlisted by default. Do not include tokens, credentials or configuration values in help URLs. Validate all topic parameters on the documentation server.
- A named reusable window intentionally retains a possible opener relationship. **Only serve trusted documentation**, preferably on the same origin; an explicitly trusted cross-origin help service must also be under your control. The library rejects noopener/noreferrer window features because those features prevent reliable named-window reuse and handle-based blocked-popup detection. If opener isolation is mandatory, use normal links with rel=noopener and a fresh target instead of this interceptor.
- If opening fails or the URL is rejected, the original link behavior is preserved. For air-gapped or strictly local-only systems, make the original href local too, or intentionally override failure behavior in your callback to prevent default navigation. Unknown or unmapped topics leave native behavior unchanged (not a failure callback).
- No fetch requests are performed by the core library, no analytics, no AI and no remote dependencies. Local means HTTP(S) served locally or on an approved intranet host; direct file:// paths are not supported.
- Browser policy, popup blocking, CSP, sandboxed iframes and application listeners may affect behavior. A returned window handle does not verify that the document loaded successfully. Focus, sizing and window versus tab are controlled by the browser/user.

## Verification

```sh
npm test
npm run validate:demo
```

Node's built-in test runner exercises pure URL resolution, manifests, browser-adapter control flow using mocks and validator behavior. The demo is designed for manual browser checks; see ARCHITECTURE.md for the test checklist. An optional Chromium smoke script (Node 24+ and installed Chrome/Chromium) is included: `node tests/browser-smoke.mjs`. Set `CHROMIUM` to the executable if necessary. It exercises actual popup reuse and form preservation. It could not be completed in the creation environment because the installed Chromium launcher lacked its executable; browser compatibility remains unverified.

### Cross-browser testing (optional development tooling)

Run from the project root:

```sh
npm install
npx playwright install
npm run test:browser
```

On Linux CI, `npx playwright install --with-deps` installs browser system dependencies too.
The suite exercises the live demonstration in Chromium, Firefox and WebKit, including popup creation, named-context reuse, application state, dynamically inserted Help links and keyboard activation of a visible Help link. The test runner starts a local HTTP server automatically. WebKit is a useful engine-level check, not a replacement for testing the Safari product itself. A blocked-popup simulation verifies the failure callback and native navigation cancellation policy without changing real browser settings.

**Beta status:** the automated cross-browser suite is included for local testing and GitHub Actions; it has not yet been executed against real browser binaries in the creation environment. The package does not include downloaded browser executables. No lockfile is supplied because the registry was unavailable for lockfile generation; run npm install and commit the generated package-lock.json.

## Distribution

The repository is GitHub-ready, with CI configured for Node 20, 22 and 24, plus a separate Chromium, Firefox and WebKit integration-test job. The package is marked private to prevent accidental registry publication. No open-source license is assumed or included; select your preferred license and update package metadata before public distribution.
