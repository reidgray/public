# Architecture

ContextHelpResolver divides the integration boundary into event capture, request resolution, and browser presentation. Documentation remains a separately built and deployed resource.

```mermaid
flowchart TD
    A[Existing web application Help link] --> B[Delegated click listener]
    F[Optional field shortcut] --> C[Field-to-topic manifest]
    C --> D[URL resolver]
    B --> D
    D --> E{Valid mapped local destination?}
    E -- No --> G[Preserve original behavior]
    E -- Yes --> H[window.open with stable name]
    H --> I{Window handle returned?}
    I -- No --> G
    I -- Yes --> J[Cancel link default; request focus]
    J --> K[Local documentation]
```

## Design decisions

- **One click listener:** delegated listeners keep registration overhead independent of the number of GUI elements; optional keyboard handling adds one listener. DOM traversal to find a matching ancestor is proportional to ancestor depth, not constant time.
- **Deterministic dispatch:** the manifest is compiled into maps in O(fields + topics) initialization time. Typical lookup is constant-time; URL parsing and encoding also depend on input length.
- **Local destination:** the source href contributes allowlisted parameters and optional fragment. The configured endpoint or catalog path owns the destination.
- **Named window:** the browser maintains browsing-context identity; no stored window handle is required. Reuse can depend on browser policies and browsing-context group changes. Focus is best-effort after successful interception.
- **Progressive enhancement:** a valid native link still functions when the script is absent or popup creation fails. This deliberately prioritizes fallback, which may be a legacy remote link unless configured locally.
- **Explicit ownership:** the caller selects the integration scope and trusted origins. Existing custom event handlers may require capture/exclusive mode.
- **Build/runtime boundary:** static validation resolves topic IDs to built HTML, while runtime resolution works without scanning documentation files. A manifest can be generated during docs builds and delivered with each product version.

## Browser acceptance checklist

1. Start the local server and open the demo. Confirm the status says Resolver ready.
2. Click Open Help. Confirm documentation opens and the form remains unchanged.
3. Edit a field in the application. Click a different Help link. Confirm the same named window navigates to the new topic and the form edit remains.
4. Click both the primary address and host name Help links; check the appropriate anchors.
5. Add a dynamic help link, then click it.
6. Focus the secondary address field and press F1. If the browser reserves the shortcut, use the visible address help link instead.
7. Disable JavaScript; verify the native Help links function.
8. Test blocked popups and ensure fallback or the configured failure message remains usable.
9. Test modified clicks, keyboard activation of a visible link, and browser back/forward behavior.
10. For an actual product, test against its CSP, origin, app handlers, deployment path, and support browser matrix.

## Known limitations

There is no interception of arbitrary network requests, browser-native Help UI, or calls to window.open outside the configured DOM event path. This is not a proxy or browser extension. It cannot control browser chrome or guarantee focus. It assumes trusted and accessible documentation endpoints. The static validator's anchor checking is intentionally basic and should be replaced with an HTML parser if generated pages use complex markup. It does not enumerate UI fields missing from the manifest; add product-specific inventory checks if required.
