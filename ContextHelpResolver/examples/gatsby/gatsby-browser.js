// Example integration to merge into an existing Gatsby app.
// Install the local package first (npm install ../ContextHelpResolver).
import { ContextHelpResolver } from "context-help-resolver";
import manifest from "./help-topics.json";

let resolver;

export const onClientEntry = () => {
  resolver?.stop();
  resolver = new ContextHelpResolver({
    endpoint: "/help/",
    manifest,
    routeMode: "static",
    unknownTopic: "reject",
    fieldHelp: true,
    selector: 'a[data-context-help], a[target="legacy-help"]',
    windowName: "legacy-help"
  }).start();
};
