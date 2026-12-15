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

  function diagram(graph) {
    const roles = [...new Set(graph.nodes.map(n => n.role || "Owner open"))];
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const laneHeight = 148, bottom = roles.length * laneHeight + 8;
    let column = 227;
    const points = new Map(graph.nodes.map(n => {
      const confirmed = Boolean(gatewayMark[n.gateway]);
      const point = {x:column, y:8 + (roles.indexOf(n.role || "Owner open") + .5)*laneHeight,
                     exit:column + (confirmed ? 144 : 64), gateway:n.gateway};
      column += confirmed ? 265 : 170;
      return [n.id, point];
    }));
    const width = column - 70;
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
      if (a.gateway === "unknown") return;
      const start=a.exit, end=b.x-64;
      let path;
      if (end > start && end-start < 100) {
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
