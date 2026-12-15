// Fixed lanes and numbered steps keep the map readable without a diagramming dependency.
const WorkflowMap = (() => {
  function text(tag, value) {
    const node = document.createElement(tag);
    node.textContent = value;
    return node;
  }
  const gatewayNames = {exclusive:"One route", parallel:"All routes", unknown:"Routing unconfirmed"};
  const gatewayMark = {exclusive:"×", parallel:"+"};

  function describeEdge(graph, edge) {
    const source = graph.nodes.find(n => n.id === edge.from);
    const route = source.gateway === "unknown"
      ? "Possible next step after "+edge.from+": "+edge.to+" (routing unconfirmed)"
      : edge.from+" → "+edge.to;
    return edge.label ? route+" · "+edge.label : route;
  }

  function layout(graph) {
    const roles = [...new Set(graph.nodes.map(n => n.role || "Owner open"))];
    const laneHeight = 120, bottom = roles.length * laneHeight + 8;
    let column = 175;
    const points = new Map(graph.nodes.map(n => {
      const confirmed = Boolean(gatewayMark[n.gateway]);
      const point = {x:column, y:8 + (roles.indexOf(n.role || "Owner open") + .5)*laneHeight,
                     exit:column + (confirmed ? 144 : 64), gateway:n.gateway};
      column += confirmed ? 315 : 205;
      return [n.id, point];
    }));
    const width = Math.max(...[...points.values()].map(p=>p.exit)) + 42;
    let tracks = 0;
    const routes = [];
    for (const edge of graph.edges) {
      const a=points.get(edge.from), b=points.get(edge.to);
      if (a.gateway === "unknown") continue;
      const start=a.exit, end=b.x-64, back=b.x <= a.x;
      let path;
      if (back) {
        const rail=bottom+22+tracks++*25;
        path=[[a.x,a.y+40],[a.x,rail],[b.x,rail],[b.x,b.y+40]];
        // A loop leaving a gateway must start at its diamond.
        if (gatewayMark[a.gateway]) path.splice(0,2,[a.x+120,a.y+24],[a.x+120,rail]);
      } else {
        const mid=end-start < 110 ? (start+end)/2 : end-23;
        // A long branch travels along the lane edge to clear intermediate tasks.
        const rail=a.y + (b.y < a.y ? -50 : 50);
        path=end-start < 110 ? [[start,a.y],[mid,a.y],[mid,b.y],[end,b.y]]
          : [[start,a.y],[start+12,a.y],[start+12,rail],[mid,rail],[mid,b.y],[end,b.y]];
      }
      routes.push({edge,path,back});
    }
    return {roles,laneHeight,bottom,width,points,routes,height:bottom+(tracks?28+tracks*25:6)};
  }

  function diagram(graph) {
    const {roles,laneHeight,width,points,routes,height}=layout(graph);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const lines = (str, size) => Array.from(str.matchAll(new RegExp(".{1," + size + "}(?:\\s+|$)|.{1," + size + "}", "gu")), m=>m[0].trim()).filter(Boolean);
    function draw(tag, attrs, value) {
      const node = document.createElementNS(svg.namespaceURI,tag);
      for (const [k,v] of Object.entries(attrs)) node.setAttribute(k,String(v));
      if (value !== undefined) node.textContent = value;
      svg.append(node);
      return node;
    }
    roles.forEach((role,i) => {
      const y = 8 + i*laneHeight;
      draw("rect",{x:1,y,width:width-2,height:laneHeight,fill:i%2?"#f2f6f1":"#fafbf8",stroke:"#d1ddd4"});
      lines(role,16).forEach((line,j)=>draw("text",{x:12,y:y+30+j*16,class:"laneTitle"},line));
    });
    for (const {edge,path,back} of routes) {
      const color=back ? "#994717" : "#286555";
      draw("polyline",{points:path.map(p=>p.join(",")).join(" "),fill:"none",stroke:color,"stroke-width":2.4,"data-route":edge.from+"-"+edge.to});
      const [x,y]=path.at(-1);
      draw("path",{d:back ? `M ${x-4} ${y+7} l 4 -7 4 7` : `M ${x-7} ${y-4} l 7 4 -7 4`,fill:"none",stroke:color,"stroke-width":2.5});
      const source=points.get(edge.from);
      if (back || (source.gateway === "exclusive" && edge.label)) {
        const [lx,ly]=path.length===4 && !back ? path[1] : path[2];
        const label=back ? "Back to step "+edge.to : edge.label;
        const xLabel=back ? (path[1][0]+lx)/2 : lx+4;
        draw("text",{x:xLabel,y:ly-6,class:"routeLabel","text-anchor":back?"middle":"start"},label);
      }
    }
    graph.nodes.forEach(n => {
      const {x,y}=points.get(n.id);
      draw("rect",{x:x-64,y:y-40,width:128,height:80,rx:7,fill:"#e2f1e7",stroke:"#527a61"});
      if (gatewayMark[n.gateway]) {
        const center = x + 120;
        draw("path",{d:"M "+(x+64)+" "+y+" h 32 m -6 -4 l 6 4 -6 4",fill:"none",stroke:"#385548"});
        draw("polygon",{points:[[center-24,y],[center,y-24],[center+24,y],[center,y+24]].map(p=>p.join(",")).join(" "),
                        fill:"white",stroke:"#385548","stroke-width":2});
        draw("text",{x:center,y:y+7,"text-anchor":"middle","font-size":24},gatewayMark[n.gateway]);
        draw("text",{x:center,y:y+40,class:"edgeLabel","text-anchor":"middle"},gatewayNames[n.gateway]);
      } else if (n.gateway === "unknown") {
        draw("text",{x,y:y+56,class:"edgeLabel","text-anchor":"middle"},gatewayNames.unknown);
      }
      const label=lines(n.label,16);
      draw("text",{x,y:y-23,class:"nodeKind","text-anchor":"middle"},"Step "+n.id);
      label.slice(0,3).forEach((line,i)=>draw("text",{x,y:y-4+i*15,class:"nodeLabel","text-anchor":"middle"},line+(i===2 && label.length>3?"…":"")));
    });
    svg.setAttribute("width",width);
    svg.setAttribute("height",height);
    svg.setAttribute("viewBox", [0,0,width,height].join(" "));
    svg.setAttribute("role","img");
    svg.setAttribute("aria-label","Draft workflow grouped by role. Steps and connections are listed below.");
    return svg;
  }
  function render(target, graph, evidenceLink) {
    target.replaceChildren();
    if (!graph?.nodes.length) {
      target.textContent="Waiting for stated workflow steps.";
      return;
    }
    const scroll=document.createElement("div");
    scroll.className="mapScroll"; scroll.tabIndex=0;
    scroll.setAttribute("aria-label","Process diagram");
    scroll.append(diagram(graph)); target.append(scroll);
    const list=document.createElement("ul");
    for (const n of graph.nodes) {
      const item=text("li",n.id+". "+(n.role || "Owner open")+" · "+n.label);
      if (evidenceLink) item.append(" ",evidenceLink(n.turn,true));
      if (gatewayNames[n.gateway]) {
        item.append(" · " + gatewayNames[n.gateway]);
        if (evidenceLink && n.gatewayTurn) item.append(" ",evidenceLink(n.gatewayTurn,true));
      }
      list.append(item);
    }
    target.append(list);
    if (!graph.edges.length) target.append(text("p","Connections open."));
    else {
      target.append(text("h3","Connections"));
      const transitions=document.createElement("ul");
      for (const e of graph.edges) {
        const item=text("li",describeEdge(graph, e));
        if (evidenceLink) item.append(" ",evidenceLink(e.turn,true));
        transitions.append(item);
      }
      target.append(transitions);
    }
  }
  function markdown(graph, escape) {
    if (!graph?.nodes.length) return ["Workflow open."];
    // Mermaid gets only letters, numbers and plain separators from model-generated labels.
    const safe=s=>s.replace(/[^\p{L}\p{M}\p{N} ,.-]/gu," ").trim();
    const out=["```mermaid","flowchart LR"];
    const roles=[...new Set(graph.nodes.map(n=>n.role || "Owner open"))];
    roles.forEach((role,i)=>{
      out.push('  subgraph lane'+i+'["'+safe(role)+'"]');
      for(const n of graph.nodes.filter(n=>(n.role || "Owner open")===role)) {
        const name='"'+n.id+'. '+safe(n.label)+'"';
        out.push("    n"+n.id+"["+name+"]");
        if (gatewayMark[n.gateway]) out.push("    n"+n.id+" --> g"+n.id+'{"'+gatewayMark[n.gateway]+' '+gatewayNames[n.gateway]+'"}');
        if (n.gateway === "unknown") out.push("    %% Routing unconfirmed after n"+n.id);
      }
      out.push("  end");
    });
    for(const e of graph.edges) {
      const label=safe(e.label);
      const source = graph.nodes.find(n=>n.id===e.from);
      if (source.gateway === "unknown") continue;
      out.push("  "+(gatewayMark[source.gateway] ? "g" : "n")+e.from+" -->"+(label?'|"'+label+'"|':"")+" n"+e.to);
    }
    out.push("```","","### Map evidence","");
    for(const n of graph.nodes) out.push("- "+n.id+". "+escape(n.role || "Owner open")+" · "+escape(n.label)+" [Evidence](#turn-"+n.turn+")");
    for (const n of graph.nodes) {
      if (n.gatewayTurn) out.push("- After step "+n.id+": "+gatewayNames[n.gateway]+" [Evidence](#turn-"+n.gatewayTurn+")");
      if (n.gateway === "unknown" && !n.gatewayTurn) out.push("- After step "+n.id+": routing unconfirmed.");
    }
    for(const e of graph.edges) out.push("- "+escape(describeEdge(graph, e))+" [Evidence](#turn-"+e.turn+")");
    return out;
  }
  function bpmn(graph) {
    const model="http://www.omg.org/spec/BPMN/20100524/MODEL";
    const di="http://www.omg.org/spec/BPMN/20100524/DI";
    const dc="http://www.omg.org/spec/DD/20100524/DC";
    const dd="http://www.omg.org/spec/DD/20100524/DI";
    const doc=document.implementation.createDocument(model,"bpmn:definitions",null);
    const root=doc.documentElement;
    root.setAttribute("targetNamespace","urn:belfort:workflow");
    function add(parent,tag,attrs={},ns=model) {
      const element=doc.createElementNS(ns,tag);
      for (const [k,v] of Object.entries(attrs)) element.setAttribute(k,String(v));
      parent.appendChild(element);
      return element;
    }
    const process=add(root,"bpmn:process",{id:"Process_1",isExecutable:false});
    const lanes=add(process,"bpmn:laneSet",{id:"Lanes"});
    const collaboration=add(root,"bpmn:collaboration",{id:"Collaboration"});
    add(collaboration,"bpmn:participant",{id:"Participant",processRef:"Process_1"});
    const view=add(root,"bpmndi:BPMNDiagram",{id:"Diagram"},di);
    const plane=add(view,"bpmndi:BPMNPlane",{id:"Plane",bpmnElement:"Collaboration"},di);
    function shape(id,x,y,width,height,horizontal=false) {
      const node=add(plane,"bpmndi:BPMNShape",{id:"Shape_"+id,bpmnElement:id,...(horizontal?{isHorizontal:true}:{})},di);
      add(node,"dc:Bounds",{x,y,width,height},dc);
    }
    function flow(id,from,to,path,name) {
      add(process,"bpmn:sequenceFlow",{id,sourceRef:from,targetRef:to,...(name?{name}:{})});
      const edge=add(plane,"bpmndi:BPMNEdge",{id:"Edge_"+id,bpmnElement:id},di);
      for (const [x,y] of path) add(edge,"di:waypoint",{x,y},dd);
    }
    const {roles,laneHeight,width,height,points,routes}=layout(graph);
    shape("Participant",0,8,width,height-8,true);
    const laneNodes=roles.map((name,i)=>{
      const id="Lane_"+i;
      shape(id,30,8+i*laneHeight,width-30,i===roles.length-1 ? height-8-i*laneHeight : laneHeight,true);
      return add(lanes,"bpmn:lane",{id,name});
    });
    for (const n of graph.nodes) {
      const task="Task_"+n.id, gate="Gateway_"+n.id, {x,y}=points.get(n.id);
      const lane=laneNodes[roles.indexOf(n.role || "Owner open")];
      add(lane,"bpmn:flowNodeRef").textContent=task;
      const node=add(process,"bpmn:task",{id:task,name:n.label});
      add(node,"bpmn:documentation").textContent="Transcript turn "+n.turn;
      shape(task,x-64,y-40,128,80);
      if (gatewayMark[n.gateway]) {
        add(lane,"bpmn:flowNodeRef").textContent=gate;
        add(process,n.gateway==="parallel"?"bpmn:parallelGateway":"bpmn:exclusiveGateway",{id:gate,gatewayDirection:"Diverging"});
        shape(gate,x+96,y-24,48,48);
        flow("Decision_"+n.id,task,gate,[[x+64,y],[x+96,y]]);
      }
    }
    for (const {edge,path} of routes) {
      const source=(gatewayMark[points.get(edge.from).gateway]?"Gateway_":"Task_")+edge.from;
      flow("Flow_"+edge.from+"_"+edge.to,source,"Task_"+edge.to,path,edge.label);
    }
    return new XMLSerializer().serializeToString(doc);
  }
  return {render,markdown,bpmn};
})();

if (document.getElementById("customerMap")) {
  const token=location.hash.slice(1);
  if (/^[a-f0-9-]{36}$/.test(token)) {
    const channel=new BroadcastChannel("belfort-map-"+token);
    channel.onmessage=({data})=>{
      if (data.type==="map") {
        WorkflowMap.render(document.getElementById("customerMap"),data.graph);
        document.getElementById("mapStatus").textContent="Draft · generated from the conversation.";
      } else if (data.type==="paused") document.getElementById("mapStatus").textContent="Mapping paused · last draft.";
      else if (data.type==="working") document.getElementById("mapStatus").textContent="Updating from the conversation…";
      else if (data.type==="stale") document.getElementById("mapStatus").textContent="Update unavailable · showing the last draft.";
      else if (data.type==="closed") document.getElementById("mapStatus").textContent="Workspace closed · last received draft.";
    };
    channel.postMessage({type:"ready"});
    window.addEventListener("pagehide",()=>channel.close(),{once:true});
  } else document.getElementById("mapStatus").textContent="Open this view from a mapping call.";
}
