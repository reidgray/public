const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {loadRelatedTopics} = require("./related-topics.cjs");
const example = path.join(__dirname,"../examples/crosslinks.json");

test("loads only per-page title and internal URL", () => {
  const forPage = loadRelatedTopics(example);
  const items = forPage("/docs/v1/sftp/");
  assert.ok(items.length > 0);
  assert.deepEqual(Object.keys(items[0]).sort(), ["title","url"]);
  assert.deepEqual(items,forPage("/docs/v1/sftp"));
  assert.deepEqual(forPage("/missing/"), []);
  assert.deepEqual(forPage("/docs/v2/sftp/"), []);
});
test("rejects external link or cross-version tampering", () => {
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),"crosslinks-"));
  try {
    const p=path.join(dir,"report.json");
    const data=JSON.parse(fs.readFileSync(example,"utf8"));
    const links=data.pages["/docs/v1/sftp"].related;
    links[0]={url:"https://evil.example",title:"External"};
    fs.writeFileSync(p,JSON.stringify(data));
    assert.throws(()=>loadRelatedTopics(p),/internal Gatsby route/);
    const target=data.pages["/docs/v2/sftp"];
    links[0]={url:target.url,title:target.title};
    fs.writeFileSync(p,JSON.stringify(data));
    assert.throws(()=>loadRelatedTopics(p),/Invalid related target/);
  } finally { fs.rmSync(dir,{recursive:true,force:true}); }
});
test("createPages helper writes manifest, invokes Python and preserves existing context", () => {
  const {createDocumentationPages} = require("./create-pages.example.cjs");
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),"crosslink-build-"));
  try {
    const report=JSON.parse(fs.readFileSync(example,"utf8"));
    const publishedPages=Object.values(report.pages).map(p=>({
      source:p.source,
      page:{path:p.url,component:"/template.jsx",context:{id:p.source}},
    }));
    const generated=[];
    createDocumentationPages({
      actions:{createPage:page=>generated.push(page)},
      publishedPages,contentDir:path.join(__dirname,"../examples/content"),cacheDir:dir
    });
    assert.equal(generated.length,publishedPages.length);
    assert.equal(fs.existsSync(path.join(dir,"logs")), false);
    const ssh=generated.find(p=>p.path==="/docs/v1/sftp/");
    assert.equal(ssh.context.id,"v1/sftp-overview.md");
    assert.ok(ssh.context.relatedTopics.some(l=>l.url==="/docs/v1/reverse-proxy/"));
    assert.ok(generated.every(p=>Array.isArray(p.context.relatedTopics)));
    assert.deepEqual(generated.find(p=>p.path==="/docs/v2/sftp/").context.relatedTopics,[]);
  } finally {fs.rmSync(dir,{recursive:true,force:true});}
});

test("createPages stops on a failed build without leaking arguments or creating log files", () => {
  const {createDocumentationPages} = require("./create-pages.example.cjs");
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),"crosslink-failure-"));
  try {
    const generated=[];
    const sentinel="SYNTHETIC_SECRET_PATH";
    assert.throws(()=>createDocumentationPages({
      actions:{createPage:page=>generated.push(page)},
      publishedPages:[],contentDir:path.join(dir,sentinel),cacheDir:dir
    }), error=>error.message === "SmartCrossLinker failed; see sanitized diagnostics." &&
        !error.message.includes(sentinel));
    assert.deepEqual(generated,[]);
    assert.equal(fs.existsSync(path.join(dir,"logs")),false);
    assert.equal(fs.existsSync(path.join(dir,"crosslinks.json")),false);
  } finally {fs.rmSync(dir,{recursive:true,force:true});}
});

test("cache creation and report-validation failures do not reflect paths or routes", () => {
  const {createDocumentationPages} = require("./create-pages.example.cjs");
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),"crosslink-audit-"));
  try {
    const secret="SYNTHETIC_SECRET_FOR_AUDIT";
    const cache=path.join(dir,secret);
    fs.writeFileSync(cache,"not a directory");
    assert.throws(()=>createDocumentationPages({
      actions:{createPage(){}},publishedPages:[],contentDir:dir,cacheDir:cache
    }), e=>e.message==="SmartCrossLinker failed; see sanitized diagnostics." &&
      !e.stack.includes(secret) && !e.stack.includes(dir));
    const report=path.join(dir,"report.json");
    fs.writeFileSync(report,JSON.stringify({schema_version:1,pages:{"/a":{url:"/a",related:[{url:"/"+secret,title:"x"}]}}}));
    assert.throws(()=>loadRelatedTopics(report), e=>e.message==="Invalid related target" && !e.message.includes(secret));
    fs.writeFileSync(report,'{"private":"' + secret);
    assert.throws(()=>loadRelatedTopics(report), e=>!e.message.includes(secret) && /Invalid or unavailable/.test(e.message));
  } finally { fs.rmSync(dir,{recursive:true,force:true}); }
});

test("child diagnostic allowlist suppresses arbitrary text and malformed records", () => {
  const {safeLine,forwardDiagnostics}=require("./safe-diagnostics.cjs");
  const good="2031-01-01T02:03:04Z INFO [SmartCrossLinker] SCL-1002: Corpus extraction completed. | topics=2 skipped=0 elapsed_ms=3 | seq=1";
  const bad=[
    "Traceback: SYNTHETIC_SECRET",
    good.replace("Corpus extraction completed.","SYNTHETIC_SECRET"),
    good.replace("topics=2","topics=SYNTHETIC_SECRET"),
    good.replace("topics=2","unregistered=123"),
    good.replace("topics=2","topics=9999999999999999999"),
    good.replace("topics=2","topics=2 topics=3"),
    good.replace("seq=1","seq=1 SYNTHETIC_SECRET"),
    good.replace("[SmartCrossLinker]","[OtherApp]"),
    good.replace(" | seq=1"," | exception=SYNTHETIC frames=2 | seq=1"),
  ];
  assert.equal(safeLine(good),true);
  for (const line of bad) assert.equal(safeLine(line),false);
  let out="";
  forwardDiagnostics([good,...bad,good].join("\n"),{write:s=>out+=s});
  assert.equal(out,good+"\n"); // Unterminated last record suppressed.
});

function createShim(dir, source) {
  const shim=path.join(dir,"synthetic-child");
  fs.writeFileSync(shim,"#!/usr/bin/env node\n"+source+"\n",{mode:0o700});
  return shim;
}

test("child raw output is discarded and a stale cached report is not reused", {skip:process.platform==="win32"}, () => {
  const {createDocumentationPages}=require("./create-pages.example.cjs");
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),"crosslink-audit-"));
  const oldOut=process.stdout.write, oldErr=process.stderr.write;
  let output="";
  try {
    const token="SYNTHETIC_SECRET_CHILD";
    const cache=path.join(dir,"cache");fs.mkdirSync(cache);
    const previous=fs.readFileSync(example);
    fs.writeFileSync(path.join(cache,"crosslinks.json"),previous);
    const python=createShim(dir,`
      process.stdout.write("RAW ${token}\\n");
      process.stderr.write("Traceback: ${token}\\n");
      process.stderr.write("2031-01-01T02:03:04Z CRITICAL [SmartCrossLinker] SCL-5002: Corpus extraction failed. | seq=1\\n");
    `);
    process.stdout.write=process.stderr.write=s=>{output+=s; return true;};
    const generated=[];
    assert.throws(()=>createDocumentationPages({
      actions:{createPage:p=>generated.push(p)},publishedPages:[],contentDir:dir,cacheDir:cache,python
    }), e=>!e.stack.includes(token) && /SmartCrossLinker failed/.test(e.message));
    assert.equal(generated.length,0);
    assert.deepEqual(fs.readFileSync(path.join(cache,"crosslinks.json")),previous);
    assert.equal(fs.readdirSync(cache).filter(x=>x.startsWith("crosslink-run-")).length,0);
    assert.ok(output.includes("SCL-5002"));
    assert.ok(!output.includes(token));
  } finally {
    process.stdout.write=oldOut;process.stderr.write=oldErr;
    fs.rmSync(dir,{recursive:true,force:true});
  }
});

test("trusted child diagnostics retain original console destination on successful builds", {skip:process.platform==="win32"}, () => {
  const {createDocumentationPages}=require("./create-pages.example.cjs");
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),"crosslink-audit-"));
  const oldOut=process.stdout.write, oldErr=process.stderr.write;
  let out="",err="";
  try {
    const token="SYNTHETIC_SECRET_CHILD";
    const python=createShim(dir,`
      const fs=require("node:fs");
      const args=process.argv;
      fs.writeFileSync(args[args.indexOf("--output")+1],JSON.stringify({schema_version:1,pages:{}}),{mode:0o600});
      process.stdout.write("2031-01-01T02:03:04Z INFO [SmartCrossLinker] SCL-1000: Cross-linking run started. | seq=1\\n");
      process.stderr.write("RAW ${token}\\n");
    `);
    process.stdout.write=s=>{out+=s;return true;};
    process.stderr.write=s=>{err+=s;return true;};
    createDocumentationPages({actions:{createPage(){}},publishedPages:[],
      contentDir:dir,cacheDir:path.join(dir,"cache"),python,logProfile:"STANDARD",logDestination:"STDOUT"});
    assert.ok(out.includes("SCL-1000"));
    assert.equal(err,"");
    assert.ok(!out.includes(token));
  } finally {
    process.stdout.write=oldOut;process.stderr.write=oldErr;
    fs.rmSync(dir,{recursive:true,force:true});
  }
});

test("child runtime and diagnostic memory limits fail closed", {skip:process.platform==="win32"}, () => {
  const {createDocumentationPages}=require("./create-pages.example.cjs");
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),"crosslink-audit-"));
  try {
    const cache=path.join(dir,"cache");
    const generated=[];
    const options={actions:{createPage:p=>generated.push(p)},publishedPages:[],contentDir:dir,cacheDir:cache};
    const python=createShim(dir,'setInterval(()=>{},1000);');
    const start=Date.now();
    assert.throws(()=>createDocumentationPages({...options,python,timeoutMs:150}),/SmartCrossLinker failed/);
    assert.ok(Date.now()-start<5000);
    createShim(dir,'process.stderr.write("SYNTHETIC_SECRET".repeat(100000));');
    assert.throws(()=>createDocumentationPages({...options,python,maxDiagnosticBytes:4096}),/SmartCrossLinker failed/);
    assert.equal(generated.length,0);
    assert.equal(fs.existsSync(path.join(cache,"crosslinks.json")),false);
  } finally {fs.rmSync(dir,{recursive:true,force:true});}
});
