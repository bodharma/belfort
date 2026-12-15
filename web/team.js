// This panel belongs to the rep. The customer presentation receives only the process map.
window.BelfortTeam = (() => {
  let ui, requestNumber = 0, selected = "", current = "", meetingId = "", manual = false;
  const topics = new Map();
  let events = [], pending = [], latestKeys = [];
  async function load(path, data={}) {
    const response = await fetch("/api/team/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
    if (!response.ok) throw Error(path==="calendar" ? "Calendar unavailable. Enter the customer manually." : "Team library unavailable.");
    return response.json();
  }
  function question() {
    const item = topics.get(selected || current);
    if (!item?.sources.length) return "";
    if (item.archive && !item.sources[0].question) return "How do you handle that today?";
    return item.sources[0].question || "How does "+item.topic+" work in your process?";
  }
  function paint() {
    const list=ui.el("topicNodes"), detail=ui.el("topicSource");
    list.replaceChildren(); detail.replaceChildren();
    for (const label of pending) {
      const status=document.createElement("span"); status.className="pendingTopic"; status.textContent=label+" · checking"; list.append(status);
    }
    if (selected) {
      const follow=document.createElement("button");follow.textContent="Follow conversation";
      follow.onclick=()=>{selected="";paint();ui.refresh();};list.append(follow);
    }
    const visible=[...new Set([selected,current,...latestKeys,...[...topics.keys()].reverse()].filter(Boolean))].slice(0,6);
    for (const key of visible) {
      const item=topics.get(key);
      if (!item) continue;
      const active=key===(selected || current);
      const button=document.createElement("button");
      button.type="button"; button.setAttribute("aria-pressed",String(active));
      button.dataset.found=String(!!item.sources.length);
      button.textContent=item.topic+(item.sources.length ? " · found" : " · no source");
      button.onclick=()=>{
        selected=key===selected ? "" : key;
        paint(); ui.refresh();
      };
      list.append(button);
      if (!active) continue;
      for (const source of item.sources) {
        const node=document.createElement("details"), title=document.createElement("summary"), quote=document.createElement("blockquote");
        const location=source.turn != null ? "turn "+source.turn : "line "+source.line;
        const kind=source.kind==="meeting" ? "Earlier meeting" : "Company document";
        title.textContent=kind+" · "+source.section+" · "+source.document+" · "+location+(source.speaker ? " · "+source.speaker+" ("+source.timestamp+")" : "");
        quote.textContent=source.quote; node.append(title,quote); detail.append(node);
        node.open=source===item.sources[0];
      }
      if (!item.sources.length) detail.textContent="No matching passage in the company library.";
      if (item.sources.length) {
        const q=document.createElement("p"); q.className=ui.asked(question()) ? "askedTopic" : "";
        q.textContent="Suggested question · "+question(); detail.append(q);
      }
      if (item.calls) {
        const note=document.createElement("small");
        note.textContent="This topic appeared in "+item.calls+" reviewed calls of this type and stage.";
        detail.append(note);
      }
    }
    const older=[...topics.keys()].filter(key=>!visible.includes(key));
    if (older.length) {
      const menu=document.createElement("select");
      menu.setAttribute("aria-label","Earlier topics");
      menu.add(new Option("Earlier topics",""));
      for (const key of older) menu.add(new Option(topics.get(key).topic,key));
      menu.onchange=()=>{selected=menu.value;paint();ui.refresh();};
      list.append(menu);
    }
  }
  async function hear(text) {
    const seq=++requestNumber, account=ui.el("customer").value.trim();
    current="";
    pending=[...new Set(text.match(/[\p{L}\p{N}-]{3,}/gu) || [])].filter(w=>!topics.has(w.toLowerCase())).slice(0,5);
    paint();
    const state=ui.el("knowledgeStatus");
    ui.el("knowledgePanel").hidden=false;
    state.textContent="Looking up company topics…";
    try {
      const result=await load("knowledge",{topic:text.slice(-1600),llm_provider:ui.el("llmProvider").value,customer:account,mode:ui.mode(),stage:ui.el("stage").value});
      if (account!==ui.el("customer").value.trim()) return;
      // Late results can add earlier topics, but cannot replace the active turn.
      for (const item of result.topics) {
        const key=item.topic.toLowerCase();
        if (seq!==requestNumber && topics.has(key)) continue;
        topics.set(key,item);
      }
      if (seq===requestNumber) {
        pending=[]; latestKeys=result.topics.map(item=>item.topic.toLowerCase()); current=latestKeys[0] || "";
        state.textContent=result.topics.some(t=>t.sources.length) ? "Company sources found" : "No company source found";
        if (result.archive_status==="stale") state.textContent+=" · using last archive sync";
        if (result.archive_status==="unavailable" || result.archive_status==="building") state.textContent+=" · archive "+result.archive_status;
      }
      paint(); ui.refresh();
    } catch (e) {
      if (seq===requestNumber) {pending=[];state.textContent=e.message;paint();ui.refresh();}
    }
  }
  function clearSources() {
    ui.el("teamNumbers").textContent="";
    ++requestNumber; topics.clear(); selected=""; current=""; latestKeys=[]; pending=[];
    ui.el("knowledgePanel").hidden=true; paint(); ui.refresh();
  }
  function apply(event) {
    if ((event?.customer || "")!==ui.el("customer").value) clearSources();
    meetingId=event?.id || "";
    ui.setCustomer(event?.customer || "",event?.stage || "");
    ui.el("meetingStatus").textContent=event ? event.name+(event.customer ? " · "+event.customer : " · enter the customer ID") : "";
    ui.el("meetingSelect").value=meetingId;
    if(ui.el("teamReport").open) void report();
  }
  async function calendar() {
    if (ui.locked()) return;
    try {
      const result=await load("calendar");
      if (ui.locked()) return;
      events=result.events;
      const menu=ui.el("meetingSelect");
      menu.replaceChildren(new Option("Choose a meeting",""));
      for (const event of events) menu.add(new Option(new Date(event.start).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})+" · "+event.name,event.id));
      ui.el("meetingPicker").hidden=!events.length;
      menu.value=meetingId;
      if (!manual && meetingId!==result.auto) apply(events.find(e=>e.id===result.auto));
      else if (meetingId && events.some(e=>e.id===meetingId)) ui.reload();
      if (!manual && !meetingId && events.length) ui.el("meetingStatus").textContent="Choose the meeting to load its customer history.";
    } catch(e) {ui.el("meetingPicker").hidden=false;ui.el("meetingStatus").textContent=e.message;}
  }
  function rate(m) {
    return m.shown ? (m.useful || 0)+"/"+m.shown+" marked useful ("+Math.round(100*(m.useful || 0)/m.shown)+"%), "+(m.asked || 0)+" asked" : "No measured suggestions";
  }
  async function report() {
    if (!ui.el("teamReport").open) return;
    const box=ui.el("teamNumbers"); box.textContent="Loading…";
    try {
      const account=ui.el("customer").value.trim();
      const data=await load("report",{customer:account});
      if(account!==ui.el("customer").value.trim()) return;
      box.textContent=data.through ? "Through "+data.through+"\nLast 7 days · "+rate(data.current)+"\nPrevious 7 days · "+rate(data.previous)
        +"\n\n"+(data.patterns.map(p=>p.topic+" · "+p.mode+" · "+(p.stage || "stage open")+" · "+p.calls+" calls across "+p.customers+" customers ("+Object.entries(p.by_customer || {}).map(([id,n])=>id+" × "+n).join(", ")+")").join("\n") || "No recurring topics in this period.") : "The first daily report appears after reviewed calls are saved.";
      const comparison=data.comparison;
      if (comparison) {
        const lines=["Related meetings"+(comparison.as_of ? " · "+comparison.as_of.slice(0,10) : "")];
        if (comparison.status!=="ready") lines.push("Archive "+comparison.status);
        if (!account) lines.push("Select a customer to see meeting evidence.");
        else if (!comparison.findings.length && comparison.status==="ready") lines.push("No related meeting passages found.");
        for (const pair of comparison.findings) {
          lines.push(pair.evidence.length===1 ? "Similar wording in another account’s meeting" : "Similar wording across two meetings");
          for (const s of pair.evidence) lines.push("“"+s.quote+"” — "+s.document+" · "+(s.turn ? "turn "+s.turn : "line "+s.line));
        }
        box.textContent += "\n\n"+lines.join("\n");
      }
    } catch (e) {box.textContent=e.message;}
  }
  function connect(callbacks) {
    ui=callbacks;
    ui.el("customer").addEventListener("input",()=>{clearSources();manual=true;meetingId="";ui.el("meetingSelect").value="";if(ui.el("teamReport").open) void report();});
    ui.el("prior").addEventListener("change",()=>{manual=true;});
    ui.el("stage").addEventListener("input",()=>{manual=true;});
    ui.el("meetingSelect").onchange=e=>{manual=true; apply(events.find(m=>m.id===e.target.value));};
    ui.el("teamReport").ontoggle=report;
    void calendar(); window.setInterval(calendar,60000);
  }
  return {connect,hear,question,paint,mode:()=>events.find(e=>e.id===meetingId)?.mode || "",
          topic:()=>topics.get(selected || current)?.topic || ""};
})();
