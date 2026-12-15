let floating = null;
const el = id => document.getElementById(id) || floating?.document.getElementById(id);
let held = false, openerQuestion = "";
let questions = [], questionIndex = 0;
function showQuestion() {
  if (!held) {
    const suggested = draft.question ? [draft.question, ...(draft.alternatives || [])] : [openerQuestion];
    const seen = new Set();
    questions = suggested.filter(text => {
      const key = text.trim().toLowerCase().replace(/[?.!]+$/, "");
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    });
    questionIndex = 0;
  }
  el("hold").disabled = !questions.length;
  el("choices").hidden = questions.length < 2;
  el("position").textContent = (questionIndex + 1) + " / " + questions.length;
  el("question").textContent = questions[questionIndex] || "Waiting for the conversation.";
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
function captureButtons(active) {
  el("review").hidden = active || !turns.length;
  if (floating) el("float").textContent = active ? "Stop and return panel" : "Return panel here";
  el("stop").hidden = !active;
  el("start").hidden = active || !!turns.length;
}
async function openPanel() {
  if (floating) { floating.close(); return; }
  const button = el("float");
  button.disabled = true;
  try {
    const panel = el("callPanel");
    const pip = await window.documentPictureInPicture.requestWindow({width:410, height:258});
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
      floating = null;
      if (session && !session.stopping && !el("stop").disabled) stop(session, "Panel closed. Finishing transcript…");
      button.textContent = "Open call panel";
      el("panelHint").textContent = "Open the floating panel to see the next question over your meeting.";
    }, {once:true});
  } catch {
    el("panelHint").textContent = "Chrome could not open the panel. Try again or place this window beside the meeting.";
  } finally { button.disabled = false; }
}
if ("documentPictureInPicture" in window) {
  el("dock").className = "panel-available";
  el("float").onclick = openPanel;
} else {
  el("float").hidden = true;
  el("panelHint").textContent = "For a floating panel, open this page in desktop Chrome. You can also place this window beside the meeting.";
}
el("review").onclick = () => {
  if (floating) { window.focus(); floating.close(); }
  el("handoffTitle").focus();
};
el("hold").onclick = () => setHeld(!held);
const turns = [], events = [];
let draft = {need:0, action:0, question:"", steps:[]};
let prior = "", busy = false, change = 0, analyzed = -1, timer;
let session, mapChannel, mapToken;
const callType = () => el("mode").value === "mapping" ? "mapping" : "discovery";
el("mode").onchange = () => {
  const mapping = callType() === "mapping";
  el("mapSection").hidden = !mapping;
  el("sampleTopic").hidden = !mapping;
  el("sequence").hidden = mapping;
  if (mapping) WorkflowMap.render(el("repMap"), draft.map, citation);
};
el("shareMap").onclick = () => {
  if (!mapChannel) {
    mapToken = crypto.randomUUID();
    mapChannel = new BroadcastChannel("belfort-map-" + mapToken);
    mapChannel.onmessage = ({data}) => {
      if (data.type === "ready") mapChannel.postMessage({type:"map", graph:draft.map});
    };
  }
  window.open("/map.html#" + mapToken, "_blank", "noopener");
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
  link.textContent = short ? "Evidence " + id : turn.text;
  return link;
}
function renderDraft() {
  for (const key of ["need","action"]) el(key).replaceChildren(citation(selected(key)));
  showQuestion();
  if (callType() === "mapping") {
    WorkflowMap.render(el("repMap"), draft.map, citation);
    if (mapChannel) mapChannel.postMessage({type:"map", graph:draft.map});
    return;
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
    body:JSON.stringify({turns:evidence, prior, mode})});
  if (!response.ok) throw Error("Draft unavailable. Refresh to retry. Transcript evidence is available.");
  return response.json();
}
function hasOpenField() {
  return ["need", "action"].some(key => !draft[key] && overrides[key] === undefined);
}
async function recoverEarlyEvidence(earlier, recent) {
  // Review older turns in bounded batches only for unresolved handoff fields.
  for (let offset = 0; offset < earlier.length && hasOpenField(); offset += 18) {
    const batch = earlier.slice(offset, offset + 18);
    const context = [...batch, ...recent].sort((a,b) => a.id - b.id);
    const review = await analyzeEvidence(context);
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
  el("analysis").textContent = "Updating from transcript evidence…";
  try {
    const retained = new Set([draft.need, draft.action, ...draft.steps, ...turns.slice(-18).map(t => t.id)]);
    if (draft.map) {
      for (const item of [...draft.map.nodes, ...draft.map.edges]) {
        retained.add(item.turn);
        if (item.gatewayTurn) retained.add(item.gatewayTurn);
      }
    }
    const rows = turns.filter(t => retained.has(t.id));
    draft = await analyzeEvidence(rows, callType());
    if (callType() === "discovery" && (!session || session.finished) && hasOpenField()) {
      await recoverEarlyEvidence(turns.filter(t => !retained.has(t.id)), rows);
    }
    analyzed = revision; renderDraft();
    if (el("issue").textContent === "Question update unavailable.") issue();
    el("analysis").textContent = "Review the selected quotes and proposed order before sharing.";
  } catch (e) {
    el("analysis").textContent = e.message;
    if (!el("issue").textContent) issue("Question update unavailable.");
    if (mapChannel) mapChannel.postMessage({type:"stale"});
  }
  finally {
    busy = false;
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
  el("turns").append(li);
  el("save").disabled = el("refresh").disabled = false;
  for (const id of ["fixNeed", "fixAction"]) el(id).add(new Option("Turn " + turn.id + " · " + turn.text.slice(0,65), String(turn.id)));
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
  const s = {tracks:[], stopping:false}; session = s;
  const devices = (floating || window).navigator.mediaDevices;
  el("mode").disabled = true;
  captureButtons(true); issue(); status("Choose the meeting tab and enable tab audio.");

  el("sample").disabled = el("start").disabled = el("first").disabled = true; el("stop").disabled = false;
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
      s.finished = true;
      release(s); el("stop").disabled = true; captureButtons(false);
      if (!s.ended) status("Connection closed. Review the transcript for missing speech.");
      if (!turns.length) el("mode").disabled = el("sample").disabled = el("start").disabled = el("first").disabled = false;
      if (turns.length && (analyzed !== change || (turns.length > 18 && hasOpenField()))) scheduleAnalysis();
    };
  } catch (e) {
    release(s); captureButtons(false); status(e.message); el("mode").disabled = false; el("sample").disabled = el("start").disabled = el("first").disabled = false; el("stop").disabled = true;
  }
}
const md = text => String(text).replace(/[\\`*_{}\[\]()#+.!<>|~-]/g, "\\$&").replace(/\r?\n/g," ");
function exportNote() {
  const claim = id => byId(id) ? md(byId(id).text) + " [Evidence](#turn-" + id + ")" : "Open";
  const lines = ["---","type: call-handoff","status: draft","---","","# Call handoff","",
    "**Need** — " + claim(selected("need")),"","**Agreed action** — " + claim(selected("action")),"",
    "**Suggested next question** — " + md(questions[questionIndex] || "Open"),"","## Reported workflow",""];
  if (analyzed !== change) lines.push("Draft review pending for the latest evidence.","");
  if (callType() === "mapping") lines.push(...WorkflowMap.markdown(draft.map, md));
  else lines.push(...(draft.steps.length ? draft.steps.map((id,i) => (i+1) + ". " + claim(id)) : ["Order open."]));
  lines.push("","## Capture events","", ...events.map(e => "- " + md(e)), "", "## Transcript evidence","");
  for (const t of turns) lines.push("### turn-" + t.id,"",time(t.at) + " · " + t.source + " · " + t.provider,"",md(t.text),"");
  const url = URL.createObjectURL(new Blob([lines.join("\n")], {type:"text/markdown"}));
  const link = document.createElement("a"); link.href = url; link.download = "call-handoff-" + new Date().toISOString().replaceAll(":","-") + ".md";
  link.click(); setTimeout(() => URL.revokeObjectURL(url),1000);
}
el("start").onclick = start; el("stop").onclick = () => stop(session);
el("refresh").onclick = analyze; el("save").onclick = exportNote;
el("prior").onchange = async e => {
  const file = e.target.files[0]; if (!file) return;
  if (file.size > 2000000) {status("Choose a Markdown handoff under 2 MB."); return;}
  const text = await file.text();
  prior = text.split("## Capture events")[0].slice(0,4000);
  el("priorText").textContent = prior;
  const line = prior.match(/^\*\*Suggested next question\*\* — (.+)$/m);
  openerQuestion = line && line[1] !== "Open" ? line[1].replace(/\\([^a-zA-Z0-9])/g, "$1") : "";
  showQuestion();
  change++; if (turns.length) scheduleAnalysis();
};
window.addEventListener("pagehide", () => {
  stop(session);
  if (mapChannel) { mapChannel.postMessage({type:"closed"}); mapChannel.close(); }
});

for (const [id, key] of [["fixNeed","need"], ["fixAction","action"]]) {
  const menu = el(id);
  menu.add(new Option("Use suggested quote", ""));
  menu.add(new Option("Open", "0"));
  menu.onchange = () => {
    if (menu.value === "") delete overrides[key];
    else overrides[key] = Number(menu.value);
    renderDraft();
  };
}
el("sample").onclick = () => {
  el("mode").disabled = true;
  el("sample").disabled = el("start").disabled = el("first").disabled = true;
  if (!floating && "documentPictureInPicture" in window) void openPanel();
  status("Sample call · capture off");
  events.push("Synthetic example. No audio captured.");
  const mappingExamples = {exclusive:[
    ["Meeting audio","The requester submits a purchase request to the manager."],
    ["Meeting audio","The manager reviews the submitted request and decides whether to approve or reject it."],
    ["Meeting audio","If approved, Finance pays the vendor."],
    ["Meeting audio","If rejected, the requester revises the request and sends it back to the manager for the same review."]
  ], parallel:[
    ["Meeting audio","The manager approves the order."],
    ["Meeting audio","After approval, Finance pays the vendor and Operations ships the goods. Both activities happen independently."]
  ], unknown:[
    ["Meeting audio","The manager approves the order."],
    ["Meeting audio","After the manager approves, the order goes to Finance for payment and to Operations for shipment. I don't know whether both happen independently or only one happens."]
  ]};
  el("example").disabled = true;
  const example = callType() === "mapping" ? mappingExamples[el("example").value] : [
    ["Meeting audio","We lose the approval date whenever a request moves between teams."],
    ["Meeting audio","First the coordinator logs the request."],
    ["Meeting audio","Then a manager approves it."],
    ["Rep microphone","I will email a sample handoff tomorrow."]
  ];
  example.forEach(([source,text],i) => addTurn({at:i*4,source,text,provider:"Sample"}));
  captureButtons(false);
};
