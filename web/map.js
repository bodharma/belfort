// Fixed lanes and numbered steps keep the map readable without a diagramming dependency.
const WorkflowMap = (() => {
  function text(tag, value) {
    const node = document.createElement(tag);
    node.textContent = value;
    return node;
  }
  function diagram(graph) {
    const roles = [...new Set(graph.nodes.map(n => n.role || "Owner open"))];
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const width = 156 + graph.nodes.length * 170;
    const laneHeight = 148, bottom = roles.length * laneHeight + 8;
    const points = new Map(graph.nodes.map((n,i) => [n.id, {
      x: 155 + i*170 + 72, y: 8 + (roles.indexOf(n.role || "Owner open") + .5)*laneHeight
    }]));
    const lines = (str, size) => Array.from(str.matchAll(new RegExp(".{1," + size + "}(?:\\s+|$)|.{1," + size + "}", "gu")), m=>m[0].trim()).filter(Boolean);
    let tracks = 0;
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
    graph.edges.forEach(edge => {
      const a=points.get(edge.from), b=points.get(edge.to);
      const start=a.x+64, end=b.x-64;
      let path;
      if (b.x-a.x===170) {
        const mid=(start+end)/2;
        path="M "+start+" "+a.y+" H "+mid+" V "+b.y+" H "+end;
      } else {
        const rail=bottom+16+tracks++*14;
        path="M "+start+" "+a.y+" h 9 V "+rail+" H "+(end-9)+" V "+b.y+" H "+end;
      }
      draw("path",{d:path,fill:"none",stroke:"#507365","stroke-width":2});
      draw("path",{d:"M "+(end-6)+" "+(b.y-4)+" l 6 4 -6 4",fill:"none",stroke:"#385548","stroke-width":2});
    });
    graph.nodes.forEach(n => {
      const {x,y}=points.get(n.id);
      if(n.kind==="decision") {
        draw("polygon",{points:[[-64,0],[-46,-40],[46,-40],[64,0],[46,40],[-46,40]].map(([dx,dy])=>(x+dx)+","+(y+dy)).join(" "),fill:"#fff0cd",stroke:"#947335"});
      } else draw("rect",{x:x-64,y:y-40,width:128,height:80,rx:7,fill:"#e2f1e7",stroke:"#527a61"});
      if (n.kind === "decision") {
        const exits = graph.edges.filter(e=>e.from===n.id);
        const summary = exits.map(e=>(e.label || "Open")+" → "+e.to).join(" / ");
        lines(summary,24).slice(0,2).forEach((line,i)=>draw("text",{x,y:y+52+i*12,class:"edgeLabel","text-anchor":"middle"},line));
      }
      const label=lines(n.label,16);
      draw("text",{x,y:y-23,class:"nodeKind","text-anchor":"middle"},(n.kind==="decision"?"Decision ":"Step ")+n.id);
      label.slice(0,3).forEach((line,i)=>draw("text",{x,y:y-4+i*15,class:"nodeLabel","text-anchor":"middle"},line+(i===2 && label.length>3?"…":"")));
    });
    svg.setAttribute("width",width);
    svg.setAttribute("height",bottom+(tracks?24+tracks*14:6));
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
      list.append(item);
    }
    target.append(list);
    if (!graph.edges.length) target.append(text("p","Connections open."));
    else {
      target.append(text("h3","Connections"));
      const transitions=document.createElement("ul");
      for (const e of graph.edges) {
        const item=text("li",e.from+" → "+e.to+(e.label?" · "+e.label:""));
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
        out.push("    n"+n.id+(n.kind==="decision"?"{"+name+"}":"["+name+"]"));
      }
      out.push("  end");
    });
    for(const e of graph.edges) {
      const label=safe(e.label);
      out.push("  n"+e.from+" -->"+(label?'|"'+label+'"|':"")+" n"+e.to);
    }
    out.push("```","","### Map evidence","");
    for(const n of graph.nodes) out.push("- "+n.id+". "+escape(n.role || "Owner open")+" · "+escape(n.label)+" [Evidence](#turn-"+n.turn+")");
    for(const e of graph.edges) out.push("- "+e.from+" → "+e.to+" "+escape(e.label)+" [Evidence](#turn-"+e.turn+")");
    return out;
  }
  return {render,markdown};
})();

if (document.getElementById("customerMap")) {
  const token=location.hash.slice(1);
  if (/^[a-f0-9-]{36}$/.test(token)) {
    const channel=new BroadcastChannel("belfort-map-"+token);
    channel.onmessage=({data})=>{
      if (data.type==="map") {
        WorkflowMap.render(document.getElementById("customerMap"),data.graph);
        document.getElementById("mapStatus").textContent="Draft · review the steps and connections together.";
      } else if (data.type==="stale") document.getElementById("mapStatus").textContent="Update unavailable · showing the last draft.";
      else if (data.type==="closed") document.getElementById("mapStatus").textContent="Workspace closed · last received draft.";
    };
    channel.postMessage({type:"ready"});
    window.addEventListener("pagehide",()=>channel.close(),{once:true});
  } else document.getElementById("mapStatus").textContent="Open this view from a mapping call.";
}
