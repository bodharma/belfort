let floating = null;
const el = id => document.getElementById(id) || floating?.document.getElementById(id);
let held = false, openerQuestions = [], importVersion = 0;
let questions = [], questionIndex = 0;
function packOpener() {
  if (!draft.pack || !Object.keys(packRefs()).length || (session && !session.finished)) return "";
  const refs = packRefs();
  const gaps = {
    decision:"Which decision should we demonstrate on a real example?",
    constraint:"What rule must the demonstration respect?",
    sample:"Could you share one redacted example for the demonstration?",
    owner:"Who can provide that example?",
    input:"Which example should we use as the demo input?",
    outcome:"What would you expect the demo to show for that example?"
  };
  return gaps[Object.keys(gaps).find(key=>!refs[key])] || "Who should review the demo result with us?";
}
function showQuestion() {
  if (!held) {
    const past = historySuggestion();
    const suggested = [packOpener(), window.BelfortTeam?.question(), draft.map?.nodes?.length ? draft.mapQuestion : "", draft.history_question ? past : "", draft.question, past,
      ...(draft.question ? draft.alternatives || [] : [...openerQuestions, previousOpener])];
    const seen = new Set();
    questions = suggested.filter(text => {
      const key = (text || "").trim().toLowerCase().replace(/[?.!]+$/, "");
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    });
    const open = questions.filter(q => !asked.has(questionKey(q)));
    if (open.length) questions = open;
    questionIndex = 0;
  }
  el("hold").disabled = !questions.length;
  el("choices").hidden = questions.length < 2;
  el("position").textContent = (questionIndex + 1) + " / " + questions.length;
  el("question").textContent = questions[questionIndex] || "Waiting for the conversation.";
  for (const q of questions) seenQuestions.set(questionKey(q), q);
  const visible = questions[questionIndex], key = questionKey(visible);
  if (visible && session && !session.finished && turns.length && !exposures.has(key) && exposures.size < 256) {
    const company = visible === window.BelfortTeam?.question();
    exposures.set(key, {question:visible, topic:company ? window.BelfortTeam.topic() : spokenQuery, company});
  }
  renderHistory(); updateWorkspace();
}
function setHeld(value) {
  held = value;
  el("hold").setAttribute("aria-pressed", String(held));
  el("hold").textContent = held ? "Resume updates" : "Hold question";
  showQuestion();
}
function browseQuestion(step) {
  if (questions.length < 2) return;
  questionIndex = (questionIndex + step + questions.length) % questions.length;
  setHeld(true);
}
el("prevQ").onclick = () => browseQuestion(-1);
el("nextQ").onclick = () => browseQuestion(1);
function issue(message = "") {
  el("issue").textContent = message;
  el("issue").hidden = !message;
}
function updateWorkspace() {
  const active = !!session && !session.finished;
  const hasTurns = turns.length > 0;
  const finished = hasTurns && !active;
  el("dock").hidden = !active && !hasTurns && !questions.length;
  el("setupCard").hidden = (finished && !floating) || (active && el("float").onclick === start);
  el("setupTitle").textContent = active ? "Call in progress" : finished ? "Call finished" : "Before the call";
  el("contextOptions").hidden = el("settings").hidden = active || finished;
  el("newCall").hidden = !hasTurns;
  el("handoffSection").hidden = !finished;
  el("transcript").hidden = !hasTurns;
  el("mapSection").hidden = !draft.map?.nodes?.length;
}
function captureButtons(active) {
  updateWorkspace();
  el("review").hidden = active || !turns.length;
  if (floating) el("float").textContent = active ? "Stop and return panel" : "Return panel here";
  el("stop").hidden = !active;
  el("start").hidden = active || !!turns.length;
  if (el("float").onclick === start) el("float").hidden = active || !!turns.length;
}
async function openPanel() {
  if (floating) { floating.close(); return; }
  const button = el("float");
  button.disabled = true;
  try {
    const panel = el("callPanel");
    const pip = await window.documentPictureInPicture.requestWindow({width:410, height:customer() ? 365 : 258});
    floating = pip;
    pip.document.title = "Discovery · Call panel";
    pip.document.documentElement.lang = "en";
    const css = pip.document.createElement("link");
    css.rel = "stylesheet"; css.href = new URL("/style.css", location.href).href;
    pip.document.head.append(css);
    pip.document.body.className = "floating";
    pip.document.body.append(panel);
    el("panelHint").textContent = "Panel open. Return to your meeting. Closing the panel stops capture.";
    button.textContent = el("stop").disabled ? "Return panel here" : "Stop and return panel";
    pip.addEventListener("pagehide", () => {
      document.getElementById("dock").append(panel);
      floating = null; updateWorkspace();
      if (session && !session.stopping && !el("stop").disabled) stop(session, "Panel closed. Finishing transcript…");
      button.textContent = "Open call panel";
      el("panelHint").textContent = "Open the floating panel to see the next question over your meeting.";
    }, {once:true});
  } catch {
    useInlineCapture();
    el("panelHint").textContent = "The floating panel could not open. You can start capture in this window.";
  } finally { button.disabled = false; }
}
function useInlineCapture() {
  el("dock").className = "";
  el("float").textContent = "Start capture";
  el("float").onclick = start;
  el("panelHint").textContent = "After everyone agrees, select the meeting tab and share its audio.";
}
if ("documentPictureInPicture" in window) {
  el("dock").className = "panel-available";
  el("float").onclick = openPanel;
} else {
  useInlineCapture();
}
el("review").onclick = () => {
  if (floating) { window.focus(); floating.close(); }
  el("handoffTitle").focus();
};
el("hold").onclick = () => setHeld(!held);
const turns = [], events = [], reviews = [];
const packLabels = {decision:"Decision to demonstrate", constraint:"Operating rule", sample:"Sample requested",
  owner:"Who will provide it", input:"Demo input", outcome:"Expected demo result"};
let draft = {need:0, action:0, question:"", steps:[]};
let prior = "", busy = false, finalizing = false, change = 0, analyzed = -1, timer;
let session, mapChannel, mapToken;
const callType = () => window.BelfortTeam?.mode() || (draft.map?.nodes?.length ? "mapping" : "discovery");
el("panelMap").onclick = el("shareMap").onclick = () => {
  if (!mapChannel) {
    mapToken = crypto.randomUUID();
    mapChannel = new BroadcastChannel("belfort-map-" + mapToken);
    mapChannel.onmessage = ({data}) => {
      if (data.type === "ready") {
        mapChannel.postMessage({type:"map", graph:draft.map});
      }
    };
  }
  window.open("/map.html#" + mapToken, "_blank", "noopener");
};
const callDate = new Date().toISOString();
let callId, memoryVersion = 0, memory = null, memoryTimer;
const exposures = new Map(), seenQuestions = new Map(), topicQueries = new Map();
let spokenQuery = "", previousOpener = "", memoryMessage = "";
const asked = new Map(), dismissed = new Set(), helpful = new Map();
const questionKey = text => (text || "").toLowerCase().replace(/[^\p{L}\p{N}\s]/gu, " ").trim().replace(/\s+/g," ");
const customer = () => (el("customer").value || "").trim();
function historyArgs() {
  if (!callId) callId = crypto.randomUUID();
  return {customer:customer(), stage:(el("stage").value || "").trim(), id:callId, mode:callType(), topic:el("historyTopic").value || spokenQuery};
}
async function historyRequest(action, data) {
  const response = await fetch("/api/history/" + action, {method:"POST",
    headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)});
  if (!response.ok) throw Error(response.status === 413 ? "Call exceeds the local history size limit. Save the Markdown handoff." :
    (await response.text()).slice(0,200) || "Customer history unavailable.");
  return response.json();
}
function historySuggestion() {
  const hit = memory?.evidence[0];
  if (!hit) return "";
  const source = draft.history_source;
  return source?.[0] === hit.call && source[1] === hit.turn && draft.history_question
    ? draft.history_question : "What has changed about " + hit.topics.slice(0,2).join(" and ") + " since that call?";
}
function renderHistory() {
  const active = !!customer();
  el("repMemory").hidden = !active && !turns.length;
  el("memoryDetails").hidden = !active;
  const canSave = turns.length > 0 && (!session || session.finished);
  el("saveHistory").hidden = !canSave;
  el("lateCustomer").hidden = !canSave || active;
  if (!active && !turns.length) return;
  const hits = memory?.evidence || [];
  const topic = hits[0]?.topics.join(", ") || memory?.topics.slice(0,3).join(", ");
  el("memoryStatus").textContent = memoryMessage || (hits.length ? "Earlier calls · " + topic :
    spokenQuery ? "No earlier quote" + (topic ? " · " + topic : "") : "Customer history");
  const box = el("memoryEvidence");
  box.replaceChildren();
  appendHistoryQuotes(box, hits);
  for (const [term,n] of Object.entries(memory?.recurring || {})) {
    const line = document.createElement("p"); line.textContent = term + " came up in " + n + " earlier calls."; box.append(line);
  }
  if (!hits.length) box.textContent = memoryMessage || (spokenQuery ? "No matching customer statement in saved calls." : "Matching quotes appear when the customer speaks.");
  const q = questions[questionIndex] || "", key = questionKey(q);
  el("asked").disabled = el("helpful").disabled = !key;
  el("asked").setAttribute("aria-pressed", String(asked.has(key)));
  el("asked").textContent = asked.has(key) ? "Undo asked" : "Mark asked";
  el("helpful").setAttribute("aria-pressed", String(helpful.has(key)));
  el("question").className = asked.has(key) ? "asked" : "";
  el("askedLog").textContent = asked.size ? "Asked · " + [...asked.values()].slice(-2).join(" · ") : "";
}
function appendHistoryQuotes(box, hits) {
  for (const hit of hits) {
    const quote = document.createElement("blockquote");
    quote.textContent = "“" + hit.quote + "”";
    const source = document.createElement("small");
    source.textContent = hit.date.slice(0,10) + " · " + hit.mode + (hit.stage ? " · " + hit.stage : "") + " · turn " + hit.turn + " · " + hit.call.slice(0,8);
    box.append(quote, source);
  }
}

el("compareCalls").ontoggle = async () => {
  const details = el("compareCalls"), latest = memory?.latest;
  if (!details.open || !latest?.need) return;
  const version = memoryVersion;
  const box = el("callComparison");
  box.replaceChildren();
  box.textContent = "Looking for earlier customer quotes…";
  try {
    const data = await historyRequest("lookup", {...historyArgs(), id:latest.id,
      topic:latest.need.text.slice(0,1600), mode:latest.mode, stage:latest.stage});
    if (version !== memoryVersion || !details.open) return;
    box.textContent = data.evidence.length ? "" : "No matching earlier customer quote.";
    appendHistoryQuotes(box, data.evidence);
  } catch (e) {
    if (version === memoryVersion && details.open) box.textContent = e.message;
  }
};

async function loadMemory(version) {
  try {
    const args = historyArgs();
    const data = await historyRequest("lookup", args);
    if (version !== memoryVersion) return;
    memory = data; memoryMessage = "";
    const topic = data.evidence[0]?.topics[0] || data.topics[0];
    if (topic && args.topic && !topicQueries.has(topic)) {
      topicQueries.set(topic, args.topic);
      el("historyTopic").add(new Option(topic, args.topic));
      el("topicPicker").hidden = false;
    }
    const last = data.latest;
    previousOpener = last?.next || "";
    el("compareCalls").hidden = !!turns.length || !last?.need;
    el("pastPack").hidden = !last || !(Object.keys(last.pack || {}).length || last.map || last.reviews?.length);
    if (!el("pastPack").hidden) {
      const fields = Object.entries(packLabels).map(([key,label]) => label + " — " + (last.pack?.[key]
        ? last.pack[key].text + " (turn " + last.pack[key].id + ")" : "Open"));
      for (const r of last.reviews || []) fields.push(r.status + " · " + r.label + " — " + r.text + " (turn " + r.quote + ")");
      el("pastFields").textContent = fields.join("\n");
      el("pastMap").replaceChildren();
      if (last.map) WorkflowMap.render(el("pastMap"), last.map);
    }
    el("lastCall").textContent = last ? "Last call · " + last.date.slice(0,10) + " · " + last.mode +
      (last.stage ? " · " + last.stage : "") + (last.need ? " · Need: " + last.need.text : "") +
      (last.action ? " · Commitment: " + last.action.text : "") : "No saved calls for this customer.";
  } catch (e) {
    if (version !== memoryVersion) return;
    memoryMessage = e.message; el("lastCall").textContent = e.message;
  }
  if (held) renderHistory(); else showQuestion();
}
el("historyTopic").onchange = () => { queueMemory(); change++; if (turns.length) scheduleAnalysis(); };
function queueMemory(delay = 0) {
  const version = ++memoryVersion;
  el("compareCalls").open = false; el("compareCalls").hidden = true;
  el("callComparison").textContent = "";
  if (memoryTimer) clearTimeout(memoryTimer);
  el("pastPack").hidden = true; el("pastPack").open = false; el("pastFields").textContent = ""; el("pastMap").replaceChildren();
  memory = null; previousOpener = ""; memoryMessage = customer() ? "Looking up customer history…" : "";
  el("lastCall").hidden = !customer(); el("lastCall").textContent = memoryMessage;
  if (customer()) memoryTimer = setTimeout(() => loadMemory(version), delay);
  if (!turns.length) showQuestion(); else renderHistory();
}
el("customer").oninput = () => {
  held = false; el("hold").setAttribute("aria-pressed","false"); el("hold").textContent = "Hold question";
  seenQuestions.clear(); asked.clear(); dismissed.clear(); helpful.clear();
  importVersion++; prior = ""; openerQuestions = []; el("prior").value = ""; el("priorText").textContent = "";
  queueMemory(300);
};
el("stage").oninput = () => queueMemory(300);
function lockCustomer(value) {
  el("customer").disabled = el("stage").disabled = el("llmProvider").disabled = value;
}
function markSpoken(text) {
  const spoken = " " + questionKey(text) + " ";
  for (const [key,q] of seenQuestions) {
    if (key && !dismissed.has(key) && spoken.includes(" " + key + " ")) asked.set(key, q);
  }
}
el("asked").onclick = () => {
  const q = questions[questionIndex], key = questionKey(q);
  if (!key) return;
  if (asked.delete(key)) dismissed.add(key);
  else { asked.set(key,q); dismissed.delete(key); }
  renderHistory(); window.BelfortTeam?.paint();
};
el("helpful").onclick = () => {
  const q = questions[questionIndex], key = questionKey(q);
  if (!key) return;
  if (!helpful.delete(key) && helpful.size < 64) helpful.set(key,{question:q, topic:el("historyTopic").value || spokenQuery || q});
  renderHistory();
};
el("saveHistory").onclick = async () => {
  const button = el("saveHistory");
  if (finalizing) return;
  button.disabled = true;
  try {
    const next = [questions[questionIndex], ...questions].find(q => q && !asked.has(questionKey(q))) || "";
    const key = customer() || (el("saveCustomer").value || "").trim();
    if (!key) { el("saveCustomer").focus(); throw Error("Enter the customer ID to save this call."); }
    await historyRequest("save", {...historyArgs(), customer:key, mode:callType(), date:callDate, turns, need:selected("need"), action:selected("action"),
      exposures:[...exposures].map(([key,item])=>({...item,asked:asked.has(key),useful:helpful.has(key)})),
      pack:packRefs(), map:draft.map || null, reviews, next, helpful:[...helpful.values()]});
    el("customer").value = key; renderHistory();
    el("saveStatus").textContent = "Saved for " + customer() + ".";
  } catch (e) { el("saveStatus").textContent = e.message; }
  finally { button.disabled = false; }
};

const overrides = {};
const selected = key => overrides[key] ?? draft[key];
const byId = id => turns.find(t => t.id === id);
const time = seconds => new Date(Math.floor(seconds) * 1000).toISOString().slice(11,19);
const status = message => { el("status").textContent = message; };

function citation(id, short = false) {
  const turn = byId(id);
  if (!turn) return document.createTextNode("Open");
  const link = document.createElement("a");
  link.href = "#turn-" + id;
  link.onclick = () => { el("transcript").open = true; };
  link.textContent = short ? "Evidence " + id : turn.text;
  return link;
}
function packRefs() {
  const refs = {};
  for (const key of Object.keys(packLabels)) {
    const id = overrides[key] ?? draft.pack?.[key];
    if (byId(id)) refs[key] = id;
  }
  return refs;
}
function renderPack() {
  const refs = packRefs(), fields = el("packFields");
  fields.replaceChildren();
  for (const [key,label] of Object.entries(packLabels)) {
    const term = document.createElement("dt"), value = document.createElement("dd");
    term.textContent = label;
    value.append(citation(refs[key]));
    fields.append(term,value);
  }
  const log = el("reviewLog"); log.replaceChildren();
  for (const r of reviews) {
    const row = document.createElement("p");
    row.append(r.status + " · " + r.label + " — ", citation(r.quote));
    const undo = document.createElement("button"); undo.textContent = "Remove";
    undo.onclick = () => { reviews.splice(reviews.indexOf(r),1); renderPack(); };
    row.append(" ",undo); log.append(row);
  }
  el("mapReview").hidden = !draft.map?.nodes?.length;
  if (draft.map?.nodes?.length && !reviews.length) log.textContent = "No explicit customer feedback recorded.";
  if (el("mapReview").open) reviewOptions();
}
function reviewOptions() {
  const menu = el("reviewStep"), previous = menu.value;
  menu.replaceChildren(new Option("Choose a step",""));
  for (const n of draft.map?.nodes || []) {
    menu.add(new Option([n.role,n.label].filter(Boolean).join(" · "), JSON.stringify([n.turn,n.role,n.label])));
  }
  menu.value = previous || "";
  const quote = el("reviewQuote"), saved = quote.value;
  quote.replaceChildren(new Option("Choose the customer’s reply",""));
  const step = menu.value ? JSON.parse(menu.value)[0] : Infinity;
  for (const t of turns.filter(t => t.id >= step && t.source === "Meeting audio" && !t.text.trim().endsWith("?"))) {
    quote.add(new Option("Turn " + t.id + " · " + t.text,t.id));
  }
  quote.value = saved || "";
  el("confirmStep").disabled = el("correctStep").disabled = !quote.value;
}
el("mapReview").ontoggle = () => { if (el("mapReview").open) reviewOptions(); };
el("reviewStep").onchange = reviewOptions;
el("reviewQuote").onchange = () => {el("confirmStep").disabled = el("correctStep").disabled = !el("reviewQuote").value;};
for (const [id,label] of [["confirmStep","Confirmed"],["correctStep","Corrected"]]) {
  el(id).onclick = () => {
    if (!el("reviewStep").value || !el("reviewQuote").value) return;
    const [step,role,name] = JSON.parse(el("reviewStep").value);
    const entry = {step,label:[role,name].filter(Boolean).join(" · "),quote:Number(el("reviewQuote").value),status:label};
    const index = reviews.findIndex(r=>r.step===step && r.label===entry.label);
    if (index < 0) reviews.push(entry); else reviews[index] = entry;
    el("reviewReceipt").textContent = label + " · " + entry.label + " · turn " + entry.quote;
    renderPack();
  };
}
function renderDraft() {
  renderPack();
  for (const key of ["need","action"]) el(key).replaceChildren(citation(selected(key)));
  showQuestion();
  const graph = draft.map;
  el("panelMap").hidden = el("saveBpmn").hidden = !graph?.nodes?.length;
  const last = graph?.nodes?.at(-1);
  el("mapUpdate").hidden = !last;
  el("mapUpdate").textContent = last ? "Mapped · " + [last.role, last.label].filter(Boolean).join(" · ") : "";
  if (graph) {
    WorkflowMap.render(el("repMap"), draft.map, citation);
    if (mapChannel) mapChannel.postMessage({type:"map", graph:draft.map});
  }
  const steps = el("steps");
  steps.replaceChildren();
  for (const id of draft.steps) {
    if (steps.childElementCount) {
      const arrow = document.createElement("span");
      arrow.className = "arrow"; arrow.textContent = "↓"; steps.append(arrow);
    }
    const node = citation(id);
    node.className = "mapstep"; steps.append(node);
  }
  if (!steps.childElementCount) steps.textContent = "Awaiting evidence of ordered steps.";
}
async function analyzeEvidence(rows, mode = "discovery") {
  const evidence = rows.map(t => ({id:t.id, source:t.source, text:t.text.slice(0,1600)}));
  const response = await fetch("/api/analyze", {method:"POST", headers:{"Content-Type":"application/json"},
    body:JSON.stringify({...(customer() ? historyArgs() : {}), turns:evidence, llm_provider:el("llmProvider").value, include_pack:mode === "discovery" && (!session || session.finished), prior:mode === "mapping" ? "" : prior, mode})});
  if (!response.ok) throw Error(response.status === 503 ? await response.text() : "Draft unavailable. Refresh to retry. Transcript evidence is available.");
  return response.json();
}
function hasOpenField() {
  return ["need", "action"].some(key => !draft[key] && overrides[key] === undefined) ||
    (draft.pack && Object.keys(packLabels).some(key => !draft.pack[key] && overrides[key] === undefined));
}
async function recoverEarlyEvidence(earlier, recent) {
  // Review older turns in bounded batches only for unresolved handoff fields.
  for (let offset = 0; offset < earlier.length && hasOpenField(); offset += 18) {
    const batch = earlier.slice(offset, offset + 18);
    const context = [...batch, ...recent.slice(-(64 - batch.length))].sort((a,b) => a.id - b.id);
    const review = await analyzeEvidence(context);
    for (const key of Object.keys(packLabels)) {
      const ref = review.pack?.[key];
      if (draft.pack && !draft.pack[key] && overrides[key] === undefined && batch.some(t=>t.id===ref)) draft.pack[key] = ref;
    }
    for (const key of ["need", "action"]) {
      if (!draft[key] && overrides[key] === undefined && context.some(t => t.id === review[key])) {
        draft[key] = review[key];
      }
    }
  }
}
async function analyze() {
  if (busy || !turns.length) return;
  busy = true;
  const revision = change;
  if (session?.finished) { finalizing = true; el("saveHistory").disabled = true; }
  el("analysis").textContent = "Updating from transcript evidence…";
  try {
    const retained = new Set([draft.need, draft.action, ...draft.steps, ...Object.values(packRefs()), ...turns.slice(-18).map(t => t.id)]);
    if (draft.map) {
      for (const item of [...draft.map.nodes, ...draft.map.edges]) {
        retained.add(item.turn);
        if (item.gatewayTurn) retained.add(item.gatewayTurn);
      }
    }
    const recent = turns.slice(-18);
    const priority = [...recent.map(t=>t.id), draft.need, draft.action, ...Object.values(packRefs()), ...retained];
    const bounded = new Set([...new Set(priority.filter(Boolean))].slice(0,64));
    const rows = turns.filter(t => bounded.has(t.id));
    const results = await Promise.allSettled([analyzeEvidence(rows),
      analyzeEvidence(rows, "mapping")]);
    const [discovery, workflow] = results;
    if (discovery.status === "fulfilled") {
      draft = {...discovery.value, map:draft.map, mapQuestion:draft.mapQuestion};
    }
    if (workflow.status === "fulfilled") {
      draft.map = workflow.value.map;
      draft.mapQuestion = workflow.value.question;
    }
    if (discovery.status === "fulfilled" && (!session || session.finished) && hasOpenField()) {
      await recoverEarlyEvidence(turns.filter(t => !bounded.has(t.id)), rows);
    }
    renderDraft();
    if (discovery.status === "rejected" || workflow.status === "rejected") {
      throw (discovery.reason || workflow.reason);
    }
    analyzed = revision;
    if (el("issue").textContent === "Question update unavailable.") issue();
    el("analysis").textContent = "Review the selected quotes and proposed order before sharing.";
  } catch (e) {
    el("analysis").textContent = e.message;
    if (!el("issue").textContent) issue("Question update unavailable.");
    if (mapChannel) mapChannel.postMessage({type:"stale"});
  }
  finally {
    busy = false;
    if (revision === change && finalizing) { finalizing = false; el("saveHistory").disabled = false; }
    if (revision !== change) scheduleAnalysis();
  }
}
function scheduleAnalysis() {
  if (timer || busy) return;
  timer = setTimeout(() => {timer = null; void analyze();}, 1800);
}
function addTurn(item) {
  const turn = {...item, id:turns.length + 1}; turns.push(turn);
  const li = document.createElement("li"); li.id = "turn-" + turn.id;
  li.textContent = time(turn.at) + " · " + turn.source + " · " + turn.text;
  el("turns").append(li); updateWorkspace();
  el("save").disabled = el("refresh").disabled = false;
  for (const id of ["fixNeed", "fixAction"]) el(id).add(new Option("Turn " + turn.id + " · " + turn.text.slice(0,65), String(turn.id)));
  if (item.source === "Meeting audio") {
    spokenQuery = item.text.slice(-1600);
    void window.BelfortTeam?.hear(spokenQuery);
    if (customer() && !el("historyTopic").value) queueMemory(250);
  } else { markSpoken(item.text); renderHistory(); window.BelfortTeam?.paint(); }
  if (el("mapReview").open) reviewOptions();
  for (const key of Object.keys(packLabels)) {
    if (key === "sample" || (!item.text.trim().endsWith("?") && (item.source === "Meeting audio" ||
        (key === "owner" && /\b(?:I|we)(?:[’']ll| will| promise to| agree to)\b/i.test(item.text))))) {
      el("fix-" + key).add(new Option("Turn " + turn.id + " · " + turn.text.slice(0,65), String(turn.id)));
    }
  }
  change++; scheduleAnalysis();
}
function release(s) {
  for (const track of s.tracks) track.stop();
  s.tracks.length = 0;
  if (s.context && s.context.state !== "closed") void s.context.close();
  if (s.processor) s.processor.port.onmessage = null;
}
function stop(s, message = "Stopping capture…") {
  if (!s || s.stopping) return;
  s.stopping = true; release(s); status(message); el("stop").disabled = true;
  if (s.socket?.readyState === WebSocket.OPEN) s.socket.send("stop");
  else s.socket?.close();
}
function collect(s, stream) {
  if (s.stopping) { stream.getTracks().forEach(t => t.stop()); throw Error("Capture cancelled."); }
  for (const track of stream.getTracks()) {
    s.tracks.push(track);
    track.addEventListener("ended", () => stop(s, "Sharing ended. Finishing transcript…"), {once:true});
  }
  return stream;
}
async function start() {
  if (el("llmProvider").value === "openrouter" && !window.BelfortModelSettings.ready()) {
    issue(el("llmStatus").textContent);
    return;
  }
  if (customer() && !/^[a-z0-9][a-z0-9._@-]{0,95}$/i.test(customer())) {
    issue("Enter a customer ID or domain without spaces before starting.");
    if (floating) { window.focus(); floating.close(); }
    el("contextOptions").open = true; el("panelHint").textContent = "Enter a customer ID without spaces, or leave it empty.";
    el("customer").focus(); return;
  }
  const s = {tracks:[], stopping:false}; session = s;
  lockCustomer(true);
  const devices = (floating || window).navigator.mediaDevices;
  captureButtons(true); issue(); status("Choose the meeting tab and enable tab audio.");

  el("start").disabled = el("first").disabled = true; el("stop").disabled = false;
  try {
    const tab = collect(s, await devices.getDisplayMedia({video:{displaySurface:"browser"}, audio:true, selfBrowserSurface:"exclude"}));
    if (tab.getVideoTracks()[0]?.getSettings().displaySurface !== "browser" || !tab.getAudioTracks().length)
      throw Error("Select the meeting tab and enable Share tab audio, then retry.");
    const mic = collect(s, await devices.getUserMedia({audio:{echoCancellation:true}}));
    s.context = new AudioContext({sampleRate:16000});
    await s.context.resume();
    await s.context.audioWorklet.addModule("/pcm.js");
    if (s.stopping) throw Error("Capture cancelled.");
    s.processor = new AudioWorkletNode(s.context,"call-pcm",{numberOfInputs:2, numberOfOutputs:1, channelCount:1, channelCountMode:"explicit"});
    [mic, tab].forEach((stream,i) => s.context.createMediaStreamSource(new MediaStream(stream.getAudioTracks())).connect(s.processor,0,i));
    s.processor.connect(s.context.destination); // Output stays silent.
    status("Connecting to " + el("first").value + "…");
    s.socket = new WebSocket("ws://" + location.host + "/api/live?first=" + encodeURIComponent(el("first").value));
    s.processor.port.onmessage = e => {
      if (!s.stopping && s.socket.readyState === WebSocket.OPEN) {
        if (s.socket.bufferedAmount > 640000) stop(s, "Local connection stalled. Stopping capture.");
        else s.socket.send(e.data);
      }
    };
    s.socket.onmessage = e => {
      const msg = JSON.parse(e.data);
      if (msg.type === "turn") addTurn(msg);
      if (msg.type === "gap" || msg.type === "live") {
        const label = msg.type === "live" ? msg.provider + " connected" : msg.text;
        events.push(time(msg.at) + " · " + label);
        if (msg.type === "gap") {
          issue(label);
          status("Transcription interrupted");
        } else status("Live · " + msg.provider);
        const li = document.createElement("li"); li.textContent = events.at(-1); el("turns").append(li);
      }
      if (msg.type === "end") {s.ended = true; status(msg.text);}
    };
    s.socket.onclose = () => {
      s.finished = true; lockCustomer(!!turns.length); renderHistory();
      release(s); el("stop").disabled = true; captureButtons(false);
      if (!s.ended) status("Connection closed. Review the transcript for missing speech.");
      if (!turns.length) el("start").disabled = el("first").disabled = false;
      if (turns.length) {
        finalizing = true; el("saveHistory").disabled = true;
        el("analysis").textContent = "Preparing the context pack from the transcript…";
        change++; scheduleAnalysis();
      }
    };
  } catch (e) {
    s.finished = true; lockCustomer(!!turns.length); renderHistory();
    release(s); captureButtons(false); status(e.message); el("panelHint").textContent = e.message; el("start").disabled = el("first").disabled = false; el("stop").disabled = true;
  }
}
const md = text => String(text).replace(/[\\`*_{}\[\]()#+.!<>|~-]/g, "\\$&").replace(/\r?\n/g," ");
function exportNote() {
  const claim = id => byId(id) ? md(byId(id).text) + " [Evidence](#turn-" + id + ")" : "Open";
  const account = customer() || (el("saveCustomer").value || "").trim();
  const lines = ["---","type: call-handoff","status: draft",
    ...(/^[a-z0-9][a-z0-9._@-]{0,95}$/i.test(account) ? ["customer: " + JSON.stringify(account.toLowerCase())] : []),
    "---","","# Solutions Manager context pack","",
    "**Need** — " + claim(selected("need")),"","**Agreed action** — " + claim(selected("action")),"",
    "**Suggested next question** — " + md(questions[questionIndex] || "Open"),"","## Demo requirements",""];
  const refs = packRefs();
  for (const [key,label] of Object.entries(packLabels)) lines.push("- " + label + " — " + claim(refs[key]));
  lines.push("","## Customer map feedback","");
  if (!reviews.length) lines.push("No explicit customer feedback recorded.");
  for (const r of reviews) lines.push("- " + r.status + " · " + md(r.label) + " [Mapped step](#turn-" + r.step + ") — " + claim(r.quote));
  lines.push("","## Reported workflow","");
  if (analyzed !== change) lines.push("Draft review pending for the latest evidence.","");
  if (draft.map?.nodes?.length) lines.push(...WorkflowMap.markdown(draft.map, md));
  else lines.push(...(draft.steps.length ? draft.steps.map((id,i) => (i+1) + ". " + claim(id)) : ["Order open."]));
  lines.push("","## Capture events","", ...events.map(e => "- " + md(e)), "", "## Transcript evidence","");
  for (const t of turns) lines.push("### turn-" + t.id,"",time(t.at) + " · " + t.source + " · " + t.provider,"",md(t.text),"");
  const url = URL.createObjectURL(new Blob([lines.join("\n")], {type:"text/markdown"}));
  const link = document.createElement("a"); link.href = url; link.download = "call-handoff-" + new Date().toISOString().replaceAll(":","-") + ".md";
  link.click(); setTimeout(() => URL.revokeObjectURL(url),1000);
}
el("start").onclick = start; el("stop").onclick = () => stop(session);
el("saveBpmn").onclick = () => {
  if (!draft.map?.nodes?.length) return;
  const url = URL.createObjectURL(new Blob([WorkflowMap.bpmn(draft.map)], {type:"application/xml"}));
  const link = document.createElement("a");
  link.href = url; link.download = "call-process.bpmn"; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
el("refresh").onclick = analyze; el("save").onclick = exportNote;
el("prior").onchange = async e => {
  const files = Array.from(e.target.files), version = ++importVersion;
  prior = ""; openerQuestions = [];
  change++; showQuestion();
  el("priorText").textContent = files.length ? "Reading handoffs…" : "";
  if (turns.length) scheduleAnalysis();
  if (!files.length) return;
  try {
    if (files.length > 8 || files.some(file => file.size > 2000000)) {
      throw Error("Choose up to 8 Markdown handoffs, each 2 MB or smaller.");
    }
    const parts = [];
    const openers = [], previews = [];
    let packAccount = customer().toLowerCase();
    const budget = Math.floor(4000 / files.length);
    for (const [i,file] of files.entries()) {
      const text = await file.text();
      if (version !== importVersion) return;
      const summary = text.split(/^## (?:Capture events|Transcript evidence)\s*$/m)[0].trim();
      if (!summary) throw Error("A selected file has no handoff summary.");
      const header = text.match(/^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/);
      const accountTag = header?.[1].match(/^customer: "([a-z0-9][a-z0-9._@-]{0,95})"\r?$/im);
      if (accountTag) {
        const account = accountTag[1].toLowerCase();
        if (packAccount && packAccount !== account) throw Error("Choose handoffs for the same customer.");
        packAccount = account;
      }
      const label = (file.name || "Handoff " + (i+1)).slice(0,80) + "\n";
      const line = summary.match(/^\*\*Suggested next question\*\* — (.+)$/m);
      if (line && line[1] !== "Open") openers.push(line[1].replace(/\\([^a-zA-Z0-9])/g, "$1"));
      previews.push(label + summary);
      const openFields = [...summary.matchAll(/^- ([^\n]+?) — Open$/gm)].map(match=>match[1]);
      const gaps = openFields.length ? "Open: " + openFields.join(", ") + "\n" : "";
      parts.push((label + gaps + summary).slice(0, budget - 2));
    }
    prior = parts.join("\n\n"); openerQuestions = openers;
    el("priorText").textContent = previews.join("\n\n");
    if (packAccount && !customer()) {el("customer").value = packAccount; queueMemory();}
  } catch (error) {
    if (version !== importVersion) return;
    e.target.value = "";
    el("priorText").textContent = "No handoffs loaded. " + error.message;
  }
  showQuestion();
  change++; if (turns.length) scheduleAnalysis();
};
window.addEventListener("pagehide", () => {
  stop(session);
  if (mapChannel) { mapChannel.postMessage({type:"closed"}); mapChannel.close(); }
});

for (const [key,label] of Object.entries(packLabels)) {
  const field = document.createElement("label"), menu = document.createElement("select");
  menu.id = "fix-" + key; field.textContent = label + " "; field.append(menu); el("packEdits").append(field);
}
for (const [id, key] of [["fixNeed","need"], ["fixAction","action"], ...Object.keys(packLabels).map(key=>["fix-"+key,key])]) {
  const menu = el(id);
  menu.add(new Option("Use suggested quote", ""));
  menu.add(new Option("Open", "0"));
  menu.onchange = () => {
    if (menu.value === "") delete overrides[key];
    else overrides[key] = Number(menu.value);
    renderDraft();
  };
}

window.BelfortTeam?.connect({el, refresh:showQuestion, reload:()=>{ if (customer()) void loadMemory(++memoryVersion); }, asked:q=>asked.has(questionKey(q)), mode:callType, locked:()=>!!session && !session.finished || !!turns.length,
  setCustomer:(id,stage)=>{
    el("customer").value=id; el("stage").value=stage;
    el("customer").oninput(); el("contextOptions").open=!!id;
  }});
