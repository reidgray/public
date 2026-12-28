const fs=require('fs'),vm=require('vm'),assert=require('assert');
const html=fs.readFileSync('Portfolio/index.html','utf8');
const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);assert.equal(new Set(ids).size,ids.length);
class El {
 constructor(tag='div'){this.tag=tag;this.children=[];this.attributes={};this.style={};this.dataset={};this.value='';this.textContent='';this.events={}}
 append(...xs){this.children.push(...xs)}
 replaceChildren(...xs){this.children=[...xs]}
 setAttribute(k,v){this.attributes[k]=String(v)}
 addEventListener(k,f){this.events[k]=f}
}
const elements=Object.fromEntries(ids.map(id=>[id,new El()]));const fields=['hostName','primaryAddress','secondaryAddress','dnsServer'].map(f=>{const el=new El('button');el.dataset.field=f;return el});
elements['show-scope'].checked=true;elements.threshold.value='5';elements.mode.value='progressive';elements.profile.value='STANDARD';
elements['project-data'].textContent=html.match(/<script id="project-data" type="application\/json">([\s\S]*?)<\/script>/)[1];
const data=JSON.parse(elements['project-data'].textContent);
const doc={getElementById:id=>{assert(elements[id],id);return elements[id]},createElement:t=>new El(t),createTextNode:t=>t,createElementNS:(_,t)=>new El(t),querySelectorAll:s=>{assert.equal(s,'[data-field]');return fields}};
const code=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];assert(code);assert(!/\b(fetch|XMLHttpRequest|WebSocket)\s*\(/.test(code));
vm.runInNewContext(code,{document:doc,URL,URLSearchParams,console},{timeout:5000});
const chk=(id,val)=>assert.equal(elements[id].textContent,String(val),id);
function change(id,val,event='change'){elements[id].value=val;elements[id].events[event]()}
assert.equal(elements.ranked.children.length,3);

const graph=data.crossGraph;
assert.equal(graph.nodes.length,9);assert.equal(graph.hotspots.length,4);
const byId=Object.fromEntries(graph.nodes.map(n=>[n.id,n]));
for(const e of graph.edges){
 const saves=(a,b)=>data.cross[a].related.some(r=>r.url.replace(/\/$/,'')===b&&r.score===e.score);
 if(e.kind==="scope"){
  assert(data.cross[e.a].version!==data.cross[e.b].version||data.cross[e.a].locale!==data.cross[e.b].locale);
  assert(!saves(e.a,e.b)&&!saves(e.b,e.a));
 }else{
  assert(saves(e.a,e.b)||saves(e.b,e.a));
  assert.equal(e.kind==="bridge",byId[e.a].group!==byId[e.b].group);
 }
}
const edgeCount=kind=>elements['semantic-map'].children.filter(n=>n.attributes['data-edge-kind']===kind).length;
assert.equal(edgeCount('bridge'),3);assert.equal(edgeCount('scope'),6);
elements['show-scope'].checked=false;elements['show-scope'].events.change();
assert.equal(edgeCount('scope'),0);assert.equal(edgeCount('bridge'),3);
const mapNode=id=>elements['semantic-map'].children.find(n=>n.attributes['data-topic']===id);
mapNode('/docs/v1/recovery').events.click();assert.equal(elements.topic.value,'/docs/v1/recovery');assert.equal(elements.ranked.children.length,1);
mapNode('/docs/v1/reverse-proxy').events.keydown({key:'Enter',preventDefault(){}});
assert.equal(elements.topic.value,'/docs/v1/reverse-proxy');assert.equal(elements.ranked.children.length,3);

change('topic','/docs/v1/database-backup');assert.equal(elements.ranked.children.length,1);
change('topic','/de/docs/v1/ssh');assert.equal(elements.ranked.children.length,0);assert(elements['rank-summary'].textContent.startsWith('No eligible'));
chk('detected',42);chk('false-alerts',0);chk('recall','100.0%');
change('threshold','0.5','input');assert(Number(elements['false-alerts'].textContent)>0);
change('threshold','5','input');chk('detected',42);
for(const r of data.bench) for(const mode of ['range','progressive']){
 change('clients',String(r[0]));change('mode',mode);const range=mode==='range';chk('payload',r[range?4:2].toFixed(1)+'–'+r[range?5:3].toFixed(1));chk('passed',r[range?7:6]+'/2');
}
const measured=JSON.parse(fs.readFileSync('Portfolio/stream-profile-results.json','utf8'));
assert.equal(data.workloads.rows.length,27);
for(const r of measured.results){
 const row=data.workloads.rows.find(x=>x[0]===r.profile&&x[1]===r.clients);
 const details=data.workloads.details[r.profile+"-"+r.clients], trials=[r,...measured.mixed_additional_trials.filter(x=>x.profile===r.profile&&x.clients===r.clients)];
 assert.deepEqual(details.clients,r.group_clients);
 assert.deepEqual(details.requests,Object.fromEntries(r.groups.map(g=>[g.id,g.requests_started])));
 assert.deepEqual(details.starts,r.heavy_starts.map(x=>x.dispatch_s));
 assert.equal(details.passes,trials.filter(x=>x.startup_playback_target_met).length);
 assert.equal(details.trials,trials.length);
 if(r.profile==="mixed"){
   assert.equal(Object.keys(r.group_clients).length,3);assert.equal(details.trials,3);
   assert(r.heavy_starts.every(x=>x.planned_s>=0&&x.planned_s<3&&x.dispatch_s>=x.planned_s-0.01));
 }
 assert.deepEqual(row.slice(0,6),[r.profile,r.clients,r.nominal_mbps,r.max_startup_ms,r.startup_playback_target_met,r.all_started]);
 assert(Math.abs(row[6]-r.groups.reduce((sum,g)=>sum+g.mean_payload_mbps,0))<1e-9);
 change('workload-clients',String(r.clients));change('workload-profile',r.profile);
 chk('workload-throughput',row[6].toFixed(1));chk('workload-demand',String(r.nominal_mbps));chk('workload-startup',r.max_startup_ms===null?'Not observed':r.max_startup_ms.toFixed(1));chk('workload-status',r.startup_playback_target_met?'Met':'Not met');
 const segments=elements['workload-chart'].children.filter(e=>e.tag==='polyline');
 assert.equal(segments.length,24);
 for(const profile of ['light','mixed','heavy'])assert.equal(segments.filter(e=>e.attributes['data-profile']===profile).length,8);
 assert(elements['workload-chart'].attributes['aria-label'].includes(row[6].toFixed(1)+' Mbps'));
 assert(elements['workload-composition'].textContent.includes(details.passes+'/'+details.trials+' trials'));
 assert(elements['workload-chart'].children.some(e=>e.textContent==='Total client payload throughput (Mbps)'));
 const selected=elements['workload-chart'].children.find(e=>e.tag==='circle'&&e.attributes.r==='9');
 const maxThroughput=Math.max(data.workloads.cap,...data.workloads.rows.map(r=>r[6]))*1.1;
 const yMin=Math.log2(data.workloads.tiers[0]/1.2),yMax=Math.log2(data.workloads.tiers.at(-1)*1.23);
 assert(Math.abs(Number(selected.attributes.cx)-(65+row[6]/maxThroughput*(724-65)))<1e-8);
 assert(Math.abs(Number(selected.attributes.cy)-(253-(Math.log2(r.clients)-yMin)/(yMax-yMin)*(253-51)))<1e-8);
}
for(const [i,title,hash] of [[0,'Host name','#hostname'],[1,'IP addresses','#address'],[2,'IP addresses','#address'],[3,'DNS server','#dns']]){
 fields[i].events.click();chk('help-title',title);assert(elements['help-route'].textContent.endsWith(hash));assert.equal(fields[i].attributes['aria-pressed'],'true');
}
const sample=fs.readFileSync('Portfolio/logger-sample.log','utf8').trim();
assert.equal(sample.split('\n').length,1);
assert(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ CRITICAL \[Index\] IDX-500: Index failed\. \| seq=1$/.test(sample));
assert(html.includes('Actual synthetic log record: '+sample));
assert(html.includes('Severity tag')&&html.includes('Timestamp (UTC)')&&html.includes('CRITICAL only'));
for(const [profile,count,sink] of [['DEVELOPMENT','5 / 5','Console + file'],['STANDARD','4 / 5','stderr'],['PRODUCTION','1 / 5','Console + file'],['FATAL_ONLY','1 / 5','stderr · no disk']]){
 change('profile',profile);chk('logcount',count);chk('logsink',sink);
}
assert.equal((data.burst.filter(r=>r[4])).length,42);
assert.equal(data.burst.length,280);
console.log('All five demos passed programmatic interaction tests against a DOM stub; 10 earlier benchmark combinations, 27 three-profile combinations, four help fields, all logging profiles, and threshold/rank changes, semantic-map selection, and excluded-affinity toggling.');
