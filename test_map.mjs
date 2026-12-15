import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import test from "node:test";

const graph = {nodes:[
  {id:1, role:"Coordinator", label:"Submit", kind:"task", turn:1},
  {id:2, role:"Reviewer", label:"Review", kind:"task", gateway:"exclusive", gatewayTurn:2, turn:2},
  {id:3, role:"Reviewer", label:"Archive", kind:"task", turn:3}
], edges:[
  {from:1,to:2,label:"Submit",turn:1},
  {from:2,to:1,label:"Revise",turn:2},
  {from:2,to:3,label:"Accept",turn:3}
]};

test("map export preserves lanes, both outcomes, return path and clickable evidence", () => {
  const scope=vm.createContext({document:{getElementById:()=>null},graph});
  vm.runInContext(fs.readFileSync(new URL("web/map.js",import.meta.url),"utf8"),scope);
  const md=vm.runInContext("WorkflowMap.markdown(graph, s=>s).join('\\n')",scope);
  assert.match(md,/subgraph lane0\["Coordinator"\]/);
  assert.match(md,/n2 --> g2\{"× One route"\}/);
  assert.match(md,/g2 -->\|"Revise"\| n1/);
  assert.match(md,/g2 -->\|"Accept"\| n3/);
  assert.equal((md.match(/\[Evidence\]\(#turn-/g)||[]).length,7);
  assert.match(vm.runInContext("WorkflowMap.markdown(null, s=>s)[0]",scope),/open/i);
});

test("parallel and unresolved splits stay distinct in the handoff", () => {
  const sample = structuredClone(graph);
  const scope = vm.createContext({document:{getElementById:()=>null},graph:sample});
  vm.runInContext(fs.readFileSync(new URL("web/map.js",import.meta.url),"utf8"),scope);
  const render = () => vm.runInContext("WorkflowMap.markdown(graph, s=>s).join('\\n')",scope);
  sample.nodes[1].gateway = "parallel";
  assert.match(render(), /g2\{"\+ All routes"\}/);
  sample.nodes[1].gateway = "unknown";
  delete sample.nodes[1].gatewayTurn;
  assert.match(render(), /routing unconfirmed/i);
  assert.doesNotMatch(render(), /g2|n2 -->/);
});

test("the customer and rep see unconfirmed routes as possibilities", () => {
  class Element {
    children = [];
    attributes = {};
    append(...items) { this.children.push(...items); }
    replaceChildren() { this.children = []; }
    setAttribute(key, value) { this.attributes[key] = value; }
    get text() {
      return [this.textContent, ...this.children.map(c=>typeof c === "string" ? c : c.text)].filter(Boolean).join(" ");
    }
  }
  const doc = {getElementById:()=>null, createElement:()=>new Element(), createElementNS:()=>new Element()};
  const sample = structuredClone(graph);
  sample.nodes[1].gateway = "unknown";
  const scope = vm.createContext({document:doc, graph:sample, target:new Element()});
  vm.runInContext(fs.readFileSync(new URL("web/map.js",import.meta.url),"utf8"),scope);
  vm.runInContext("WorkflowMap.render(target,graph)",scope);
  assert.match(scope.target.text,/Possible next step after 2: 3/);
  assert.doesNotMatch(scope.target.text,/2 → 3|Evidence/);
  vm.runInContext('WorkflowMap.render(target,graph, id=>"Evidence "+id)',scope);
  assert.match(scope.target.text,/Routing unconfirmed\s+Evidence 2/);
  const md = vm.runInContext('WorkflowMap.markdown(graph,s=>s).join("\\n")',scope);
  assert.match(md,/Possible next step after 2: 3/);
  assert.doesNotMatch(md,/2 → 3|g2 -->/);
});

test("BPMN export connects both branches and the return flow, and omits uncertain routing", () => {
  class Element {
    constructor(tag) { this.tag=tag; this.attrs={}; this.children=[]; }
    appendChild(child) { this.children.push(child); }
    setAttribute(k,v) { this.attrs[k]=v; }
  }
  const doc = {documentElement:new Element("definitions"),createElementNS:(_,tag)=>new Element(tag)};
  const document = {getElementById:()=>null,implementation:{createDocument:()=>doc}};
  const sample=structuredClone(graph);
  const scope=vm.createContext({document,graph:sample,XMLSerializer:class { serializeToString() { return ""; } }});
  vm.runInContext(fs.readFileSync(new URL("web/map.js",import.meta.url),"utf8"),scope);
  function elements() {
    doc.documentElement.children=[];
    vm.runInContext("WorkflowMap.bpmn(graph)",scope);
    function walk(node) {return [node,...node.children.flatMap(walk)];}
    return walk(doc.documentElement);
  }
  let nodes=elements();
  const attrs=tag=>nodes.filter(n=>n.tag===tag).map(n=>n.attrs);
  assert.equal(attrs("bpmn:exclusiveGateway").length,1);
  assert.deepEqual(attrs("bpmn:sequenceFlow").map(f=>[f.sourceRef,f.targetRef]),[
    ["Task_2","Gateway_2"],["Task_1","Task_2"],["Gateway_2","Task_1"],["Gateway_2","Task_3"]]);
  assert.deepEqual(attrs("bpmndi:BPMNEdge").map(e=>e.bpmnElement),attrs("bpmn:sequenceFlow").map(f=>f.id));
  sample.nodes[1].gateway="parallel"; nodes=elements();
  assert.equal(attrs("bpmn:parallelGateway").length,1);
  sample.nodes[1].gateway="unknown"; nodes=elements();
  assert.equal(attrs("bpmn:sequenceFlow").length,1);
  assert.equal(attrs("bpmn:exclusiveGateway").length,0);
});
