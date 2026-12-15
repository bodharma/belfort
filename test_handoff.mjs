import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";
import test from "node:test";

test("sample -> reviewed Markdown with working heading targets -> next call", async () => {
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
    vm.runInNewContext(script,scope);
    return {get:id => document.getElementById(id),queries};
  }
  const first = page();
  first.get("sample").onclick();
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
  next.get("sample").onclick(); await next.get("refresh").onclick();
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
  const document = {getElementById:element};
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
  const scope = vm.createContext({document:{getElementById:get,createTextNode:t=>t,createElement:()=>({})},
    window:{addEventListener(){}}, Option:class{}, fetch:async (_, options) => {
      const rows = JSON.parse(options.body).turns;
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
