import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import test from "node:test";

const graph = {nodes:[
  {id:1, role:"Coordinator", label:"Submit", kind:"task", turn:1},
  {id:2, role:"Reviewer", label:"Review", kind:"decision", turn:2},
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
  assert.match(md,/n2\{"2. Review"\}/);
  assert.match(md,/n2 -->\|"Revise"\| n1/);
  assert.match(md,/n2 -->\|"Accept"\| n3/);
  assert.equal((md.match(/\[Evidence\]\(#turn-/g)||[]).length,6);
  assert.match(vm.runInContext("WorkflowMap.markdown(null, s=>s)[0]",scope),/open/i);
});
