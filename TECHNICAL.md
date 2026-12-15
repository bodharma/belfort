# Technical setup

Run Belfort on the sales laptop. Chrome captures the microphone and the selected meeting tab. The Python server sends audio to one transcription provider at a time. A local instruction model turns transcript excerpts into questions and a handoff. The rep exports the result as Markdown.

## Provision a laptop

1. **Install the prerequisites.** Use desktop Chrome, Git (or download and extract the tagged source ZIP), and uv. Belfort requires Python 3.11 or newer. The launch command below lets uv provision Python and the application dependency. [Install uv](https://docs.astral.sh/uv/getting-started/installation/) · [Tagged source](https://github.com/bodharma/belfort/releases/tag/v0.3.0)
2. **Start the local model.** Serve one loaded instruction model on `http://127.0.0.1:8081/v1`. Belfort uses the first model returned by `GET /models` and sends `POST /chat/completions`. Both sample and live calls need this service. One setup option is to download and load an instruction model in LM Studio, then run `lms server start --bind 127.0.0.1 --port 8081`. Visit [the local model list](http://127.0.0.1:8081/v1/models) and check that it contains the intended model ID. [LM Studio server settings](https://lmstudio.ai/docs/cli/serve/server-start)
3. **Supply both transcription keys for live calls.** Set `ASSEMBLYAI_API_KEY` and `DEEPGRAM_API_KEY` in the server process environment through your credential manager. Alternatively, put those two `NAME=value` entries in a user-private file outside the checkout and pass its path via uv’s `--env-file` option before `python server.py`. Sample calls need neither key. AssemblyAI uses two streaming sessions, one per source. Deepgram uses one two-channel stream with `mip_opt_out=true`. Confirm the AssemblyAI account’s training opt-out if zero content retention is required. [AssemblyAI retention](https://support.assemblyai.com/articles/2240096256-does-assemblyai-offer-zero-data-retention) · [Deepgram retention](https://developers.deepgram.com/trust-security/your-data)
4. **Start Belfort.** Run the commands below from a terminal. If you extracted a ZIP, open a terminal in the extracted folder and run only the last command. Keep the model and Belfort running throughout calls. After a laptop restart, start both again.

```sh
git clone --branch v0.3.0 https://github.com/bodharma/belfort.git
cd belfort
uv run --no-project --python 3.11 --with-requirements requirements.txt python server.py
```

## Verify before handing over the laptop

| Check | Expected result |
|---|---|
| Open [Belfort](http://127.0.0.1:8746/) and run **Try sample call** | A suggested question and a handoff with clickable transcript evidence appear. If the page loads but drafting fails, check the model list and whether the model returns the requested JSON. |
| Start a fresh two-person test with verbal agreement | In desktop Chrome, the rep selects the meeting tab, enables tab audio and allows the mic. A distinct sentence from each side appears under **Rep microphone** or **Meeting audio**. |
| Stop and save the handoff | The need and action link to the right turns. In **New call ↗ → Call setup → Prior handoff**, the exported file supplies the next opening question. |

The live trial used macOS, desktop Chrome, Google Meet and AssemblyAI. Deepgram authenticated in a separate connection check. Tests exercise automatic switching in both directions. A switch can lose unfinalized speech. A fresh Windows laptop and the LM Studio configuration above still need end-to-end validation.

## Agent behavior

The local model gets the latest 18 turns, earlier selected evidence and an explicitly imported prior summary. It returns turn IDs for the need, action and ordered steps, plus a question and optional alternatives. The server checks returned IDs against the supplied turns. After the call, unresolved need or action fields get a second pass over earlier evidence. The rep can correct a source before export. In discovery mode the handoff shows a sequence of cited steps. Team-wide history and automatic learning across calls are outside this version.

## Mapping calls

Choose **Process mapping** before capture. The first model request extracts steps, roles, evidence IDs and a clarification question. A second request infers directed connections using those steps and the same transcript. The server discards dangling connections and unknown evidence IDs. It retains up to 12 steps and 20 connections per draft; later updates include the turns supporting the previous map alongside recent conversation. An empty role appears as **Owner open**. Belfort recognizes explicit English descriptions of exclusive and parallel routing. Ambiguous routes stay open in the customer view and handoff. Questions and standalone uncertainty are excluded from task extraction. The full transcript remains available to the rep.

The rep workspace shows citations. **Open customer map** opens a presentation tab on the same laptop. A per-workspace browser channel delivers only the draft graph and its update state to that tab. Markdown export includes a Mermaid diagram plus an evidence list for readers without diagram support. The map is a draft for human review; formal BPMN interchange is outside this version.

## Tests and releases

Run from the checkout. The UI tests also require Node.js with the built-in test runner.

```sh
uv run --no-project --python 3.11 --with-requirements requirements.txt python -m unittest -v
node --test test_handoff.mjs test_map.mjs
```

To replay ten synthetic routing and handoff cases, including separate finalized speech turns, with the configured local model, run Belfort with `BELFORT_PORT=8747` and execute `python check_mapping_calls.py` from the same checkout. The replay exercises the analysis endpoint without capturing audio.

For each release, record the version, UTC timestamp and user-visible changes in [CHANGELOG.md](CHANGELOG.md). Create an annotated tag named `vMAJOR.MINOR.PATCH` on the tested release commit, push that tag and use it for the GitHub release. Update the versioned download and clone instructions above when the supported version changes.
