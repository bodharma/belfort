import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";
import test from "node:test";

const testTurns = [
  ["Meeting audio","We lose the approval date whenever a request moves between teams."],
  ["Meeting audio","First the coordinator logs the request."],
  ["Meeting audio","Then a manager approves it."],
  ["Rep microphone","I will email a sample handoff tomorrow."]
];
function replayTurns(scope) {
  scope.testTurns = testTurns;
  vm.runInContext(`testTurns.forEach(([source,text],i) =>
    addTurn({at:i*4,source,text,provider:"Test"}))`, scope);
}

test("transcript -> reviewed Markdown with working heading targets -> next call", async () => {
  const script = await readFile(new URL("web/app.js", import.meta.url), "utf8");
  let saved;
  class Item {
    constructor() { this.children = []; this.textContent = ""; }
    append(item) { this.children.push(item); }
    replaceChildren(...items) { this.children = items; }
    add(item) { this.append(item); }
    get childElementCount() { return this.children.length; }
    click() {}
    setAttribute(key,value) { this[key] = value; }
  }
  function page() {
    const nodes = new Map();
    const document = {
      getElementById(id) { if (!nodes.has(id)) nodes.set(id,new Item()); return nodes.get(id); },
      createTextNode(value) { return value; }, createElement() { return new Item(); }
    };
    const queries = [];
    const scope = {document, window:{addEventListener(){}}, Option:class {},
      setTimeout:() => 1, Blob, URL:{ createObjectURL(blob){ saved = blob; return "blob:test"; }},
      fetch:async (_,options) => {
        queries.push(JSON.parse(options.body));
        return {ok:true, json:async () => ({need:1,action:3,steps:[2,3],question:"Who owns the date?",alternatives:["When does it get lost?","Who needs the date?"]})};
      }};
    vm.createContext(scope); vm.runInContext(script,scope);
    return {get:id => document.getElementById(id),queries,scope};
  }
  const first = page();
  replayTurns(first.scope);
  await first.get("refresh").onclick();
  assert.equal(first.get("position").textContent,"1 / 3");
  first.get("prevQ").onclick();
  assert.equal(first.get("position").textContent,"3 / 3");
  first.get("nextQ").onclick();
  first.get("nextQ").onclick();
  await first.get("refresh").onclick();
  assert.equal(first.get("question").textContent,"When does it get lost?");
  assert.equal(first.get("hold")["aria-pressed"],"true");
  first.get("hold").onclick();
  assert.equal(first.get("question").textContent,"Who owns the date?");
  first.get("nextQ").onclick();
  first.get("fixAction").value = "4"; first.get("fixAction").onchange();
  first.get("save").onclick();
  const md = await saved.text();
  assert.match(md,/Agreed action\*\* — I will email a sample handoff tomorrow/);
  for (const [,id] of md.matchAll(/\(#(turn-\d+)\)/g)) assert.ok(md.includes("### " + id + "\n"));
  const next = page();
  await next.get("prior").onchange({target:{files:[saved]}});
  replayTurns(next.scope); await next.get("refresh").onclick();
  assert.ok(next.queries[0].prior.includes("When does it get lost?"));
  assert.ok(!next.queries[0].prior.includes("## Transcript evidence"));
});

test("closing the panel while the picker is pending releases late tracks and restores the controls", async () => {
  const script = await readFile(new URL("web/app.js", import.meta.url), "utf8");
  const items = new Map(), listeners = new Map();
  const element = id => {
    if (!items.has(id)) items.set(id, {add(){}, append(){}, disabled:false});
    return items.get(id);
  };
  element("stop").disabled = true;
  const document = {getElementById:element,createElement:()=>({append(){}})};
  let finishPicker, stopped = false;
  const pip = {
    document:{documentElement:{}, body:{append(){}}, head:{append(){}}, createElement:()=>({})},
    navigator:{mediaDevices:{getDisplayMedia:() => new Promise(resolve => {finishPicker = resolve;})}},
    addEventListener:(name, fn) => listeners.set(name,fn),
    close:() => listeners.get("pagehide")()
  };
  const window = {documentPictureInPicture:{requestWindow:async () => pip}, addEventListener(){}};
  vm.runInNewContext(script,{document,window,URL,location:{href:"http://localhost/"},Option:class{},WebSocket:{OPEN:1}});
  await element("float").onclick();
  const capture = element("start").onclick();
  assert.equal(element("stop").disabled,false);
  assert.equal(element("handoffSection").hidden,true);
  assert.equal(element("contextOptions").hidden,true);
  pip.close();
  finishPicker({getTracks:() => [{stop(){stopped = true;}}]});
  await capture;
  assert.equal(stopped,true);
  assert.equal(element("start").disabled,false);
  assert.equal(element("stop").hidden,true);
  assert.equal(element("float").textContent,"Open call panel");
});

test("post-call review recovers only missing fields from older evidence", async () => {
  const script = await readFile(new URL("web/app.js", import.meta.url), "utf8");
  const nodes = new Map();
  function get(id) {
    if (!nodes.has(id)) nodes.set(id, {add(){},replaceChildren(){},append(){}});
    return nodes.get(id);
  }
  const batches = [];
  const scope = vm.createContext({WorkflowMap:{render(){}}, document:{getElementById:get,createTextNode:t=>t,createElement:()=>({append(){}})},
    window:{addEventListener(){}}, Option:class{}, fetch:async (_, options) => {
      const {mode, turns:rows} = JSON.parse(options.body);
      if (mode === "mapping") return {ok:true,json:async()=>({map:{nodes:[],edges:[]}})};
      batches.push(rows.map(t=>t.id));
      const early = rows.some(t=>t.id===1);
      return {ok:true,json:async()=>({action:early?1:0, need:early?0:15,
        question:early?"Historical question?":"Latest question?",steps:early?[2,3]:[]})};
    }});
  vm.runInContext(script,scope);
  await vm.runInContext(`turns.push(...Array.from({length:26},(_,i)=>({id:i+1,text:"Example",source:"Meeting audio"})));
    analyze()`,scope);
  assert.deepEqual(batches.map(b=>b.length),[18,26]);
  assert.equal(vm.runInContext("draft.action",scope),1);
  assert.equal(vm.runInContext("draft.need",scope),15);
  assert.equal(vm.runInContext("draft.steps.length",scope),0);
  assert.equal(vm.runInContext("draft.question",scope),"Latest question?");
});

test("rep opens prior call, asks a cited follow-up, marks feedback, and saves the reviewed call", async () => {
  const script = await readFile(new URL("web/app.js", import.meta.url), "utf8");
  const nodes = new Map(), requests = [];
  function item() { return {value:"", textContent:"", children:[], add(){}, append(...x){this.children.push(...x);},
    replaceChildren(...x){this.children=x;}, setAttribute(k,v){this[k]=v;}}; }
  function get(id) { if (!nodes.has(id)) nodes.set(id,item()); return nodes.get(id); }
  const memory = {latest:{id:"previous-id",date:"2026-01-02",mode:"discovery",need:{text:"Approvals stall."},next:"Who owns approval?"},
    topics:["approval"],recurring:{approval:2},helpful:[], evidence:[]};
  const document = {getElementById:get, createElement:item,createTextNode:t=>t};
  const scope = vm.createContext({document,window:{addEventListener(){}}, Option:class{},
    crypto:{randomUUID:()=>"test-id"}, setTimeout:()=>1,clearTimeout(){},
    fetch:async(path,options) => {
      const body=JSON.parse(options.body); requests.push([path,body]);
      return {ok:true,json:async()=>path.endsWith("lookup") ? structuredClone(memory) :
        path.endsWith("analyze") ? {steps:[],need:1,action:0,question:"Which team is involved?",
          history_question:"What changed about approval ownership?",history_source:["source-1",1]} : {saved:true}};
    }});
  vm.runInContext(script,scope);
  get("customer").value="example"; get("customer").oninput();
  await vm.runInContext("loadMemory(memoryVersion)",scope);
  assert.match(get("lastCall").textContent,/Approvals stall/);
  assert.equal(get("question").textContent,"Who owns approval?");
  assert.equal(get("compareCalls").hidden,false);
  get("compareCalls").open=true;
  await get("compareCalls").ontoggle();
  assert.equal(requests.at(-1)[1].id,"previous-id");
  assert.equal(requests.at(-1)[1].topic,"Approvals stall.");
  assert.equal(get("callComparison").textContent,"No matching earlier customer quote.");
  memory.evidence=[{date:"2026-01-02",mode:"discovery",topics:["approval"],quote:"Approvals stall.",call:"source-1",turn:1}];
  vm.runInContext('addTurn({source:"Meeting audio",text:"We changed approval.",at:1})',scope);
  await vm.runInContext("loadMemory(memoryVersion)",scope);
  await get("refresh").onclick();
  assert.equal(get("question").textContent,"What changed about approval ownership?");
  assert.match(get("memoryEvidence").children[0].textContent,/Approvals stall/);
  get("helpful").onclick();
  vm.runInContext('addTurn({source:"Rep microphone",text:"What changed about approval ownership?",at:2})',scope);
  assert.equal(get("question").className,"asked");
  get("asked").onclick();
  assert.equal(get("question").className,"");
  get("asked").onclick();
  await get("saveHistory").onclick();
  const [,saved]=requests.at(-1);
  assert.equal(saved.customer,"example");
  assert.equal(saved.helpful[0].topic,"We changed approval.");
  assert.equal(saved.next,"Which team is involved?");
  assert.match(get("saveStatus").textContent,/Saved for example/);
  get("customer").value=""; get("saveCustomer").value="returning-customer";
  vm.runInContext("session={finished:true}; renderHistory(); updateWorkspace()",scope);
  assert.equal(get("lateCustomer").hidden,false);
  assert.equal(get("handoffSection").hidden,false);
  await get("saveHistory").onclick();
  assert.equal(requests.at(-1)[1].customer,"returning-customer");
  assert.equal(get("lateCustomer").hidden,true);
});

test("multiple prior summaries and a process map share one discovery handoff", async () => {
  const script = await readFile(new URL("web/app.js", import.meta.url), "utf8");
  const nodes = new Map(), requests = [];
  const item = () => ({textContent:"",add(){},append(){},click(){},replaceChildren(){},setAttribute(){}});
  function get(id) { if (!nodes.has(id)) nodes.set(id,item()); return nodes.get(id); }
  let exported;
  const graph = {nodes:[{turn:2}],edges:[]};
  const scope = vm.createContext({document:{getElementById:get,createElement:item,createTextNode:t=>t},
    window:{addEventListener(){}}, Option:class{},Blob,setTimeout:()=>1,
    URL:{createObjectURL(blob){exported=blob;return "blob:test";}},
    WorkflowMap:{render(){},markdown:g=>g ? ["Mapped task from turn 2"] : []},
    fetch:async(_,opts)=>{
      const data=JSON.parse(opts.body); requests.push(data);
      const result=data.mode==="mapping" ? {map:graph,question:"Which route follows?",action:0,need:0,steps:[]} :
        {question:"What causes the delay?",need:1,action:4,steps:[2,3],...(data.include_pack ? {pack:{decision:3,sample:4}} : {})};
      return {ok:true,json:async()=>result};
    }});
  vm.runInContext(script,scope);
  function handoff(name,opener) {
    return {name,size:6000,text:async()=>"**Suggested next question** — "+opener+"\n"+"detail ".repeat(780)+"\n## Transcript evidence\nPrivate appendix"};
  }
  await get("prior").onchange({target:{files:[handoff("one.md","Who owns it?"),handoff("two.md","When is it due?")]}});
  assert.equal(get("question").textContent,"Who owns it?");
  get("nextQ").onclick();
  assert.equal(get("question").textContent,"When is it due?");
  get("hold").onclick();
  vm.runInContext("session={finished:false}",scope);
  replayTurns(scope);
  await get("refresh").onclick();
  const [discovery,map]=requests.slice(-2);
  assert.deepEqual(map.turns,discovery.turns);
  assert.ok(discovery.prior.length<=4000);
  assert.match(discovery.prior,/one.md[\s\S]+two.md/);
  assert.doesNotMatch(discovery.prior,/Private appendix/);
  assert.equal(map.prior,"");
  assert.equal(get("question").textContent,"Which route follows?");
  assert.equal(get("panelMap").hidden,false);
  assert.equal(get("turns").hidden,undefined);
  vm.runInContext("session.finished=true",scope);
  await get("refresh").onclick();
  assert.equal(get("question").textContent,"What rule must the demonstration respect?");
  get("reviewStep").value = JSON.stringify([2,"Coordinator","Log the request"]);
  get("reviewQuote").value = "3";
  get("correctStep").onclick();
  get("confirmStep").onclick();
  get("save").onclick();
  const md=await exported.text();
  assert.match(md,/Decision to demonstrate — Then a manager approves it/);
  assert.match(md,/Expected demo result — Open/);
  assert.match(md,/Confirmed · Coordinator · Log the request.*#turn-3/);
  assert.doesNotMatch(md,/Corrected · Coordinator/);
  assert.match(md,/We lose the approval date/);
  assert.match(md,/I will email a sample handoff tomorrow/);
  assert.match(md,/Mapped task from turn 2/);
  let finish;
  const reading=get("prior").onchange({target:{files:[{size:20,text:()=>new Promise(r=>{finish=r;})}]}});
  await get("prior").onchange({target:{files:[{size:2000001}]}});
  finish("Old customer data"); await reading;
  assert.match(get("priorText").textContent,/No handoffs loaded/);
  assert.equal(vm.runInContext("prior",scope),"");
});
