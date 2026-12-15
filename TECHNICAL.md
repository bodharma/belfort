# Technical setup

Run Belfort on the sales laptop. Chrome captures the microphone and the selected meeting tab. The Python server sends audio to one transcription provider at a time. A local instruction model turns transcript excerpts into questions and a handoff. The rep exports the result as Markdown.

## Provision a laptop

1. **Install the prerequisites.** Use desktop Chrome, Git (or download and extract the tagged source ZIP), and uv. Belfort requires Python 3.11 or newer. The launch command below lets uv provision Python and the application dependency. [Install uv](https://docs.astral.sh/uv/getting-started/installation/) · [Tagged source](https://github.com/bodharma/belfort/releases/tag/v0.4.0)
2. **Start the local model.** Serve one loaded instruction model on `http://127.0.0.1:8081/v1`. Belfort uses the first model returned by `GET /models` and sends `POST /chat/completions`. One setup option is to download and load an instruction model in LM Studio, then run `lms server start --bind 127.0.0.1 --port 8081`. Visit [the local model list](http://127.0.0.1:8081/v1/models) and check that it contains the intended model ID. [LM Studio server settings](https://lmstudio.ai/docs/cli/serve/server-start)
3. **Supply both transcription keys for live calls.** Set `ASSEMBLYAI_API_KEY` and `DEEPGRAM_API_KEY` in the server process environment through your credential manager. Alternatively, put those two `NAME=value` entries in a user-private file outside the checkout and pass its path via uv’s `--env-file` option before `python server.py`. AssemblyAI uses two streaming sessions, one per source. Deepgram uses one two-channel stream with `mip_opt_out=true`. Confirm the AssemblyAI account’s training opt-out if zero content retention is required. [AssemblyAI retention](https://support.assemblyai.com/articles/2240096256-does-assemblyai-offer-zero-data-retention) · [Deepgram retention](https://developers.deepgram.com/trust-security/your-data)
4. **Start Belfort.** The commands below install the tagged release. Run from a terminal. If you extracted a ZIP, open a terminal in the extracted folder and run only the last command. Keep the model and Belfort running throughout calls. After a laptop restart, start both again.

```sh
git clone --branch v0.4.0 https://github.com/bodharma/belfort.git
cd belfort
uv run --no-project --python 3.11 --with-requirements requirements.txt python server.py
```

## Verify before handing over the laptop

| Check | Expected result |
|---|---|
| Open [Belfort](http://127.0.0.1:8746/) and choose **Open call panel** | The companion opens. After the first finalized speech turns, verify that a suggested question appears. |
| Start a fresh two-person test with verbal agreement | In desktop Chrome, the rep selects the meeting tab, enables tab audio and allows the mic. A distinct sentence from each side appears under **Rep microphone** or **Meeting audio**. |
| Stop and save the handoff | The need and action link to the right turns. In **New call ↗ → Add customer or prior handoffs → Prior handoffs**, the exported file supplies the next opening question. |

The live trial used macOS, desktop Chrome, Google Meet and AssemblyAI. Deepgram authenticated in a separate connection check. Tests exercise automatic switching in both directions. A switch can lose unfinalized speech. A fresh Windows laptop and the LM Studio configuration above still need end-to-end validation.

## Agent behavior

The local model gets the latest 18 turns, earlier selected evidence and summaries from up to eight explicitly selected Markdown handoffs (2 MB each, a shared 4,000-character context budget divided evenly). It returns turn IDs for the need, action and ordered steps, plus a question and optional alternatives. The server checks returned IDs against the supplied turns. After the call, unresolved need or action fields get a second pass over earlier evidence. The rep can correct a source before export. In discovery mode the handoff shows a sequence of cited steps. An optional customer ID enables local history for follow-ups. The workflow map and handoff citations are extracted from current-call evidence.

## Local customer history

After a rep clicks **Save to customer history**, Belfort writes the reviewed call as a JSON file in `~/.belfort/history`, outside the checkout. Set `BELFORT_HISTORY_DIR` before launch to choose another local folder. Each file includes the transcript, cited need and commitment, next question, call type, optional stage and questions the rep marked useful. Save again to update the same call. Keep this folder under the laptop user's access controls. Separate laptops have independent libraries.

Lookups use the exact customer ID after trimming and case folding. For a live topic the server compares words in the latest customer turn with earlier customer statements and returns up to three quotes from distinct calls. Stage, call type and the reviewed need break ties. The panel counts how many saved calls mention a matching term. It recalculates on lookup, so a newly saved call contributes immediately. The local model uses a matched quote, current turns, recurrence and topic-related rep feedback to suggest a follow-up. This is retrieval and feedback, without model retraining. Synonyms with no word overlap can miss. The customer presentation tab receives only the workflow graph.

Before capture, **Compare this need with earlier calls** searches the same customer’s older transcripts using the latest reviewed need. A first call or missing match supplies no earlier quote. The latest handoff itself is excluded.

While Belfort runs, a background task checks the local date every 15 minutes. On startup it writes yesterday’s brief for each customer who had a reviewed call that day. It catches up across midnight or laptop sleep while the process remains alive. The file lives in the customer folder under `briefs/YYYY-MM-DD.md` and links to the source records and turn numbers. To regenerate a corrected day or one missed while Belfort was closed, run `python daily_brief.py --date YYYY-MM-DD` from the checkout with the same history directory. The job uses saved local text.

Run `BELFORT_TEST_LOCAL_MODEL=1 python -m unittest test_history` with the local model running to exercise save, reopening the library and both call types against two synthetic customers.

## Mapping calls

Every finalized transcript update schedules both discovery and mapping analysis. The workspace shows the diagram once the customer describes a step. The first model request extracts steps, roles, evidence IDs and a clarification question. A second request infers directed connections using those steps and the same transcript. The server discards dangling connections and unknown evidence IDs. It retains up to 12 steps and 20 connections per draft; later updates include the turns supporting the previous map alongside recent conversation. An empty role appears as **Owner open**. Belfort recognizes explicit English descriptions of exclusive and parallel routing. Ambiguous routes stay open in the customer view and handoff. Questions and standalone uncertainty are excluded from task extraction. The full transcript remains available to the rep.

The rep workspace shows citations. **Open customer map** opens a presentation tab on the same laptop. A per-workspace browser channel delivers only the draft graph and its update state to that tab. Markdown export includes a Mermaid diagram plus an evidence list for readers without diagram support. **Download BPMN map** exports a descriptive BPMN 2.0 process with lanes, tasks, supported gateways, sequence flows and diagram coordinates. Unknown routes have no sequence flow. Transcript turn numbers are recorded on tasks. The file is for modeling and handoff.

## Operations discovery playbook

Edit [playbook.json](playbook.json) to maintain the team's reusable questions. Each entry has lowercase topic words and one question. Use general wording the team is happy to reuse with any customer. Restart the server after editing. Only matching customer topics select a pattern. Quotes, documents and “Useful question” feedback stay in the individual account history.

During the call the local model proposes questions. After capture, it also extracts source turns for six context-pack fields. A rep can correct each source, explicitly record a customer's confirmation or correction against a step, and pass the pack to a colleague as Markdown. Old handoffs remain readable. A tagged export belongs to its named customer.

## Tests and releases

Run from the checkout. The UI tests also require Node.js with the built-in test runner.

```sh
uv run --no-project --python 3.11 --with-requirements requirements.txt python -m unittest -v
node --test test_handoff.mjs test_map.mjs
```

To replay ten synthetic routing and handoff cases, including separate finalized speech turns, with the configured local model, run Belfort with `BELFORT_PORT=8747` and execute `python check_mapping_calls.py` from the same checkout. The replay exercises the analysis endpoint without capturing audio.

For each release, record the version, UTC timestamp and user-visible changes in [CHANGELOG.md](CHANGELOG.md). Create an annotated tag named `vMAJOR.MINOR.PATCH` on the tested release commit, push that tag and use it for the GitHub release. Update the versioned download and clone instructions above when the supported version changes.
