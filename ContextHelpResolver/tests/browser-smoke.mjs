// Optional desktop-browser smoke test. Node 24+, Chromium available on PATH.
// Starts an isolated browser and HTTP server on ephemeral ports.
import { spawn, spawnSync } from "node:child_process";
import { createServer } from "node:http";
import { readFile, mkdtemp, rm } from "node:fs/promises";
import { resolve, extname, relative, isAbsolute } from "node:path";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";

const chromium = process.env.CHROMIUM || "chromium";
const availability = spawnSync(chromium, ["--version"], { encoding: "utf8" });
if (availability.status !== 0) {
  console.error("Chromium executable unavailable. Set CHROMIUM to a working Chromium/Chrome binary.");
  process.exit(1);
}
const root = fileURLToPath(new URL("../", import.meta.url));
const server = createServer(async (req,res) => {
  try {
    let pathname = decodeURIComponent(new URL(req.url,"http://localhost").pathname);
    if(pathname.endsWith("/")) pathname += "index.html";
    const path=resolve(root,"."+pathname);
    const rel=relative(root,path);
    if(isAbsolute(rel)||rel.startsWith("..")) throw Error("outside root");
    const content=await readFile(path);
    res.setHeader("Content-Type", {".html":"text/html",".js":"text/javascript",".json":"application/json"}[extname(path)]||"text/plain");
    res.end(content);
  } catch {res.writeHead(404);res.end();}
});
await new Promise(resolve => server.listen(0,"127.0.0.1",resolve));
const base = "http://127.0.0.1:"+server.address().port;
const profile = await mkdtemp(resolve(tmpdir(),"chr-browser-"));
const browser = spawn(chromium, [
  "--headless","--disable-dev-shm-usage","--no-first-run",
  "--remote-debugging-port=0","--user-data-dir="+profile,base+"/examples/demo/"
], {stdio:"ignore"});
const pause = ms=>new Promise(r=>setTimeout(r,ms));
async function until(fn) {
  for(let i=0;i<100;i++){try{const result=await fn();if(result)return result;}catch{}await pause(100);}
  throw Error("Timed out waiting for browser");
}
let ws;
try {
  const port = await until(async()=> (await readFile(resolve(profile,"DevToolsActivePort"),"utf8")).split("\n")[0]);
  const tabs = async()=>await (await fetch("http://127.0.0.1:"+port+"/json/list")).json();
  const app=await until(async()=> (await tabs()).find(t=>t.url===base+"/examples/demo/"));
  ws=new WebSocket(app.webSocketDebuggerUrl);
  await new Promise((r,j)=>{ws.addEventListener("open",r,{once:true});ws.addEventListener("error",j,{once:true});});
  let id=0;const pending=new Map();
  ws.addEventListener("message",event=>{const msg=JSON.parse(event.data);if(msg.id&&pending.has(msg.id)){const {r,j}=pending.get(msg.id);pending.delete(msg.id);msg.error?j(Error(msg.error.message)):r(msg.result);}});
  function call(method,params={}) {return new Promise((r,j)=>{const key=++id;pending.set(key,{r,j});ws.send(JSON.stringify({id:key,method,params}));});}
  async function evaluate(expression){const result=await call("Runtime.evaluate",{expression,returnByValue:true,userGesture:true});if(result.exceptionDetails)throw Error("Runtime exception");return result.result.value;}
  await until(async()=>await evaluate('document.querySelector("#status")?.textContent==="Resolver ready."'));
  await evaluate('document.querySelector("#host").value="edited-host"');
  async function click(selector){
    const {x,y}=await evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});el.scrollIntoView({block:"center"});const r=el.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()`);
    await call("Input.dispatchMouseEvent",{type:"mousePressed",x,y,button:"left",clickCount:1});
    await call("Input.dispatchMouseEvent",{type:"mouseReleased",x,y,button:"left",clickCount:1});
  }
  await click('a.action');
  const help = await until(async()=> (await tabs()).find(t=>t.url===base+"/examples/demo/help/network.html"));
  await click('a[href*="topic=hostname"]');
  const same = await until(async()=> (await tabs()).find(t=>t.id===help.id&&t.url.includes("topic=hostname")&&t.url.endsWith("#hostname")));
  assert.equal(same.id,help.id);
  assert.equal(await evaluate('document.querySelector("#host").value'),"edited-host");
  await click("#add");
  await click("#dynamic a");
  await until(async()=> (await tabs()).find(t=>t.id===help.id&&t.url.includes("topic=dns")&&t.url.endsWith("#dns")));
  assert.equal((await tabs()).filter(t=>t.type==="page"&&t.url.includes("/help/network.html")).length,1);
  console.log("Browser smoke passed: separate browsing context, named reuse, form state, dynamic link.");
} finally {
  ws?.close();browser.kill();server.close();
  await new Promise(r=>{if(browser.exitCode!==null||browser.signalCode!==null)r();else browser.once("exit",r);});
  await pause(300);
  await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:100});
}
