import { test } from "node:test";
import assert from "node:assert/strict";
import { createHelpResolver, compileManifest, ContextHelpResolver } from "../src/index.js";
import { validateManifest } from "../bin/validate.js";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { join } from "node:path";
import { tmpdir } from "node:os";

const baseURL = "https://app.example/ui/admin";
const endpoint = "/help/index.html?edition=local";
const manifest = {
  context: "network",
  fields: { primary: "address", secondary: "address", dns: { topic:"dns", context:"advanced" } },
  topics: { address: {path:"/help/address.html#ip"}, dns:{path:"/help/dns.html"} }
};
const make = options => createHelpResolver({baseURL, endpoint, manifest, ...options});

test("redirects external source href to the local endpoint; filters unrelated parameters", () => {
  const url = make().resolveLink("https://vendor.example/help?context=network&topic=address&secret=hidden#ip");
  assert.equal(url.href, "https://app.example/help/index.html?edition=local&context=network&topic=address#ip");
});
test("preserves repeated parameters and encodes reserved characters", () => {
  const url = make({parameters:["tag"]}).resolveLink("/vendor?tag=a%26b&tag=c&topic=x%2Fy");
  assert.deepEqual(url.searchParams.getAll("tag"), ["a&b","c"]);
  assert.equal(url.searchParams.get("topic"), "x/y");
});
test("many-to-one mappings and per-field context", () => {
  assert.equal(make().resolveField("primary").href, make().resolveField("secondary").href);
  assert.equal(make().resolveField("dns").searchParams.get("context"), "advanced");
  assert.equal(make().resolveField("unmapped"), null);
  assert.equal(make().resolveField("toString"), null);
});
test("static path, anchor, configured hash override, and no source hash when disabled", () => {
  const r = make({routeMode:"static"});
  assert.equal(r.resolveField("primary").pathname, "/help/address.html");
  assert.equal(r.resolveField("primary").hash, "#ip");
  assert.equal(r.resolveLink("/old?topic=address#more").hash, "#more");
  assert.equal(make({routeMode:"static",preserveHash:false}).resolveLink("/old?topic=address#other").hash,"#ip");
});
test("unknown topics may pass through in query mode or fail closed at resolution", () => {
  assert.ok(make().resolveLink("/old?topic=other"));
  assert.equal(make({unknownTopic:"reject"}).resolveLink("/old?topic=other"), null);
  assert.equal(make({routeMode:"static"}).resolveLink("/old?topic=other"), null);
  assert.ok(make({routeMode:"static"}).resolveLink("/old"));
});
test("invalid protocols, credentials, and untrusted destinations rejected", () => {
  for(const url of ["javascript:alert(1)","data:text/plain,x","https://user:pw@app.example/help","https://other.example/help"]) {
    assert.throws(() => make({endpoint:url}));
  }
  assert.throws(() => make().resolveLink("javascript:alert(1)"));
  assert.throws(() => make({routeMode:"static",manifest:{topics:{x:{path:"//other.example/private"}}}}));
});
test("explicit trusted local server supported", () => {
  assert.equal(make({endpoint:"http://localhost:9000/help",trustedOrigins:["http://localhost:9000"]}).resolveField("primary").origin,"http://localhost:9000");
});
test("invalid manifest and custom URL contract", () => {
  assert.throws(() => compileManifest({fields:{a:"missing"}}), /Unknown topic/);
  assert.throws(() => compileManifest({topics:{a:{path:9}}}));
  const r = make({contextParameter:"volume",topicParameter:"id"});
  assert.equal(r.resolveField("primary").searchParams.get("id"),"address");
  assert.equal(r.resolveField("primary").searchParams.get("volume"),"network");
});
test("manifest copied at initialization", () => {
  const copy = structuredClone(manifest);
  const r = make({manifest:copy});
  copy.fields.primary = "dns";
  assert.equal(r.resolveField("primary").searchParams.get("topic"),"address");
});
test("validator rejects absent anchors and missing files", async () => {
  const root = await mkdtemp(join(tmpdir(),"chr-"));
  try {
    await writeFile(join(root,"a.html"),'<h2 id="ok">Topic</h2>');
    const result = await validateManifest({topics:{a:{path:"/a.html#ok"},b:{path:"/a.html#missing"},c:{path:"/missing.html"}}},root);
    assert.equal(result.errors.length,2);
    assert.match(result.errors[0],/missing anchor/);
  } finally { await rm(root,{recursive:true,force:true}); }
});

function harness(options = {}) {
  const listeners = new Map(), calls = [], failures = [];
  let focus = 0;
  const root = {
    querySelector(){return null},contains(){return true},
    addEventListener(type,fn){listeners.set(type,fn)},
    removeEventListener(type,fn){if(listeners.get(type)===fn)listeners.delete(type)}
  };
  const host = {location:{href:baseURL},open(...args){
    calls.push(args);
    if(options.blocked)return null;
    return {focus(){focus++}};
  }};
  const r = new ContextHelpResolver({window:host,root,endpoint,manifest,fieldHelp:true,onFailure:x=>failures.push(x),...options});
  function fire(type, attrs, extra = {}) {
    const target = {baseURI:baseURL,closest(){return this},getAttribute:n=>attrs[n]??null,hasAttribute:n=>n in attrs};
    const e = {target,cancelable:true,button:0,key:"F1",defaultPrevented:false,
      preventDefault(){this.defaultPrevented=true},stopImmediatePropagation(){this.stopped=true},...extra};
    listeners.get(type)?.(e); return e;
  }
  return {r,listeners,calls,failures,fire,focus:()=>focus};
}
test("delegates clicks, opens named window, focuses it, prevents navigation", () => {
  const h = harness(); h.r.start().start();
  assert.equal(h.listeners.size,2);
  assert.equal(h.fire("click",{href:"/old?topic=address"}).defaultPrevented,true);
  h.fire("click",{href:"/old?topic=dns"});
  assert.equal(h.calls[0][1],h.calls[1][1]);
  assert.equal(h.focus(),2);
  h.r.stop().stop();
  assert.equal(h.listeners.size,0);
});
test("blocked popup reports failure and preserves native behavior", () => {
  const h = harness({blocked:true}); h.r.start();
  assert.equal(h.fire("click",{href:"/old?topic=address"}).defaultPrevented,false);
  assert.equal(h.failures.length,1);
});
test("ignores modified, canceled, non-cancelable, disabled and download clicks", () => {
  const h = harness(); h.r.start();
  for (const extra of [{ctrlKey:true},{button:1},{defaultPrevented:true},{cancelable:false}]) h.fire("click",{href:"/old"},extra);
  h.fire("click",{href:"/old",download:""}); h.fire("click",{href:"/old","aria-disabled":"true"});
  assert.equal(h.calls.length,0);
});
test("optional field shortcut ignores repeats, unknown fields and ordinary keys", () => {
  const h = harness(); h.r.start();
  assert.equal(h.fire("keydown",{name:"primary"}).defaultPrevented,true);
  h.fire("keydown",{name:"unknown"}); h.fire("keydown",{name:"primary"},{repeat:true});
  h.fire("keydown",{name:"primary"},{key:"Escape"});
  assert.equal(h.calls.length,1);
});
test("exclusive capture is opt-in and stops subsequent handlers after success", () => {
  assert.throws(()=>harness({exclusive:true}));
  const h=harness({exclusive:true,capture:true});h.r.start();
  assert.equal(h.fire("click",{href:"/old"}).stopped,true);
});
test("field help disabled leaves only click listener", () => {
  const h=harness({fieldHelp:false});h.r.start();assert.equal(h.listeners.size,1);
});
