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
