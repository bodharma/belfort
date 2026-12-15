# Discovery handoff

A local desktop browser demo for two consecutive sales calls. It captures mic and meeting-tab audio and drafts one next question, two source-linked quotes and an ordered workflow when the conversation supplies one. A colleague can open the Markdown handoff in Obsidian or GitHub and load its summary into a fresh call.

## Run locally

Use desktop Chrome and Python 3.11 or newer. Start a local instruction model with an OpenAI-compatible API on port 8081. Both the sample call and live calls use that model to draft the handoff. The sample uses synthetic turns and needs no transcription keys.

```sh
uv venv
uv pip install -r requirements.txt
.venv/bin/python server.py
```

Open [the demo](http://127.0.0.1:8746). **Try sample call** exercises the workflow without capturing audio. **Correct a source** lets the rep choose a different turn or leave the field open. Save the Markdown before closing the page. A new call opens in a separate tab.

For live transcription, supply `ASSEMBLYAI_API_KEY` and `DEEPGRAM_API_KEY` to the server environment before starting it. The default first provider is AssemblyAI. Choose either before starting. The server opens the backup after the first connection fails or disconnects. It keeps completed turns, marks the gap and sends new audio to the backup. A second failure ends capture. Words spoken during connection changes and unfinalized speech can be lost. Audio remains in memory. Confirm the AssemblyAI account’s model-training opt-out for its zero-retention streaming setting.

In desktop Chrome, click **Open call panel** before joining. The floating window can be dragged beside the meeting video. After verbal agreement, click **Start capture** in the panel, select the meeting tab with audio and allow the rep mic. **‹** and **›** cycle through the available questions. Browsing or clicking **Hold question** keeps the selection steady. **Resume updates** returns to the latest recommendation. The Markdown handoff saves the displayed question. Closing the panel stops capture. Keep the workspace tab open for the post-call handoff. Present only the intended tab when screen sharing. Headphones help keep the two sources distinct. Use **Stop** or the browser’s Stop sharing control. Call participants on the same meeting track share one source label.

Drafting uses an OpenAI-compatible local model server at `127.0.0.1:8081/v1` with a loaded instruction model. The latest 18 turns, earlier selected evidence and an explicitly opened prior handoff summary form its working context. At the end of a call, unresolved need and action fields get a second pass over earlier turns together with the recent context. The export includes all captured turns. Model suggestions require rep review. The workflow view shows a draft sequence of cited steps. Formal BPMN lanes, branches and loops remain future work.

## Checks

```sh
.venv/bin/python -m unittest -v
node --test test_handoff.mjs
```

The tests use simulated streaming services and a DOM substitute, including a panel close during a pending capture picker. A two-person Google Meet trial verified live AssemblyAI audio from both sources, followed by Markdown export and import into a fresh call workspace. Deepgram accepted an authenticated streaming connection. The remote attendee’s view was not independently checked.
