# Technical setup

Run Belfort on the sales laptop. Chrome captures the microphone and the selected meeting tab. The Python server sends audio to one transcription provider at a time. The selected instruction model turns transcript excerpts into questions and a handoff. The rep exports the result as Markdown.

## Provision a laptop

1. **Install the prerequisites.** Use desktop Chrome, Git (or download and extract the tagged source ZIP), and uv. Belfort requires Python 3.11 or newer. The launch command below lets uv provision Python and the application dependency. [Install uv](https://docs.astral.sh/uv/getting-started/installation/) · [Tagged source](https://github.com/bodharma/belfort/releases/tag/v0.5.0)
2. **Choose how to run inference.** For local inference (default), serve one loaded instruction model on `http://127.0.0.1:8081/v1`. Belfort uses the first model returned by `GET /models` and sends `POST /chat/completions`. One setup option is to download and load an instruction model in LM Studio, then run `lms server start --bind 127.0.0.1 --port 8081`. Visit [the local model list](http://127.0.0.1:8081/v1/models) and check that it contains the intended model ID. [LM Studio server settings](https://lmstudio.ai/docs/cli/serve/server-start)
   To enable **Settings → Call analysis → OpenRouter**, set both `OPENROUTER_API_KEY` and `BELFORT_OPENROUTER_MODEL` (the full model ID from the catalog) in the rep server environment or private env file, then restart Belfort. Choose a chat model that can return JSON. Local inference needs neither variable. OpenRouter inference needs no local model server. The API key stays on the server. OpenRouter billing applies to the selected model. [Model catalog](https://openrouter.ai/models) · [Chat API](https://openrouter.ai/docs/api/api-reference/chat/create-a-chat-completion)
3. **Supply both transcription keys for live calls.** Set `ASSEMBLYAI_API_KEY` and `DEEPGRAM_API_KEY` in the server process environment through your credential manager. Alternatively, put those two `NAME=value` entries in a user-private file outside the checkout and pass its path via uv’s `--env-file` option before `python server.py`. AssemblyAI uses two streaming sessions, one per source. Deepgram uses one two-channel stream with `mip_opt_out=true`. Confirm the AssemblyAI account’s training opt-out if zero content retention is required. [AssemblyAI retention](https://support.assemblyai.com/articles/2240096256-does-assemblyai-offer-zero-data-retention) · [Deepgram retention](https://developers.deepgram.com/trust-security/your-data)
4. **Start Belfort.** The commands below install v0.5.0. To test the provider switch from a development checkout, run the last command inside that checkout. Run from a terminal. If you extracted a ZIP, open a terminal in the extracted folder and run only the last command. Keep Belfort running throughout calls. For local inference, keep the model server running too.

```sh
git clone --branch v0.5.0 https://github.com/bodharma/belfort.git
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

## AI Brain

[Implemented data flows](docs/architecture.md) · [Planned work by component](docs/roadmap.md)

| When | Input → decision → output | Code |
|---|---|---|
| A transcript turn finishes | `analyze_turns` sends current evidence to the local language model. Discovery returns a next question and cited handoff fields. Mapping extracts tasks, then directed connections. Routing rules identify supported gateways and loops. | [Inference](ai_brain.py) · [Map validation](mapping.py) |
| The customer mentions a topic | The data lake checks approved Markdown and queries the separate vector archive for a related document and an earlier meeting from the selected account. `company_question` uses the selected model when the best passage has no prepared question. Earlier customer quotes can also ground a private follow-up. | [Retrieval](team_knowledge.py) · [Model call](ai_brain.py) · [Rep question selection](web/app.js) |
| Reviewed calls accumulate | The daily job groups observations by topic, call type and stage. For up to three eligible source sections, it ranks prepared questions by `(useful + 1) / (shown + 2)`. A question with no observations starts at 0.5. This updates the ranking with the existing model weights. | [Daily job](daily_brief.py) · [Scoring](team_knowledge.py) · [Before/after test](test_team.py) |

In the filmed prose-only replay, the customer says “Our chilled loads wait at dispatch.” The company passage says dispatch checks the recorded trailer temperature before release. The model asks “Do you currently check the trailer temperature before dispatching a chilled load?” The source is company guidance. The customer's answer is still open.

In the separate ranking replay, two eligible questions begin with equal scores. Two useful marks in two displays give “Who reviews the reading?” a score of 0.75. It then ranks above “What does the label say?” at 0.50. The replay measures the ranking change on synthetic records.

Run the brain checks from the development checkout with the local model running.

```sh
BELFORT_TEST_LOCAL_MODEL=1 python -m unittest -v test_team test_history
```

### Transcript evidence

The selected model gets the latest 18 turns, earlier selected evidence and summaries from up to eight explicitly selected Markdown handoffs (2 MB each, a shared 4,000-character context budget divided evenly). It returns turn IDs for the need, action and ordered steps, plus a question and optional alternatives. The server checks returned IDs against the supplied turns. After the call, unresolved need or action fields get a second pass over earlier evidence. The rep can correct a source before export. In discovery mode the handoff shows a sequence of cited steps. An optional customer ID enables local history for follow-ups. The workflow map and handoff citations are extracted from current-call evidence.

## Local customer history

After a rep clicks **Save to customer history**, Belfort writes the reviewed call as a JSON file in `~/.belfort/history`, outside the checkout. Set `BELFORT_HISTORY_DIR` before launch to choose another local folder. Each file includes the transcript, cited need and commitment, next question, call type, optional stage and questions the rep marked useful. Save again to update the same call. Keep this folder under the laptop user's access controls. Separate laptops have independent libraries.

Lookups use the exact customer ID after trimming and case folding. For a live topic the server compares words in the latest customer turn with earlier customer statements and returns up to three quotes from distinct calls. Stage, call type and the reviewed need break ties. The panel counts how many saved calls mention a matching term. It recalculates on lookup, so a newly saved call contributes immediately. The selected model uses a matched quote, current turns, recurrence and topic-related rep feedback to suggest a follow-up. This is retrieval and feedback, without model retraining. This word-based history panel runs alongside the semantic archive used by the private question panel. The customer presentation tab receives only the workflow graph.

Before capture, **Compare this need with earlier calls** searches the same customer’s older transcripts using the latest reviewed need. A first call or missing match supplies no earlier quote. The latest handoff itself is excluded.

While Belfort runs, a background task checks the local date every 15 minutes. On startup it writes yesterday’s brief for each customer who had a reviewed call that day. It catches up across midnight or laptop sleep while the process remains alive. The file lives in the customer folder under `briefs/YYYY-MM-DD.md` and links to the source records and turn numbers. To regenerate a corrected day or one missed while Belfort was closed, run `python daily_brief.py --date YYYY-MM-DD` from the checkout with the same history directory. The job uses saved local text.

Run `BELFORT_TEST_LOCAL_MODEL=1 python -m unittest test_history` with the local model running to exercise save, reopening the library and both call types against two synthetic customers.

## Mapping calls

Every finalized transcript update schedules both discovery and mapping analysis. The workspace shows the diagram once the customer describes a step. The first model request extracts steps, roles, evidence IDs and a clarification question. A second request infers directed connections using those steps and the same transcript. The server discards dangling connections and unknown evidence IDs. It retains up to 12 steps and 20 connections per draft; later updates include the turns supporting the previous map alongside recent conversation. An empty role appears as **Owner open**. Belfort recognizes explicit English descriptions of exclusive and parallel routing. Ambiguous routes stay open in the customer view and handoff. Questions and standalone uncertainty are excluded from task extraction. The full transcript remains available to the rep.

The rep workspace shows citations. **Open customer map** opens a presentation tab on the same laptop. A per-workspace browser channel delivers only the draft graph and its update state to that tab. Markdown export includes a Mermaid diagram plus an evidence list for readers without diagram support. **Download BPMN map** exports a descriptive BPMN 2.0 process with lanes, tasks, supported gateways, sequence flows and diagram coordinates. Unknown routes have no sequence flow. Transcript turn numbers are recorded on tasks. The file is for modeling and handoff.

## Operations discovery playbook

Edit [playbook.json](playbook.json) to maintain the team's reusable questions. Each entry has lowercase topic words and one question. Use general wording the team is happy to reuse with any customer. Restart the server after editing. Only matching customer topics select a pattern. Quotes, documents and “Useful question” feedback stay in the individual account history.

During the call the selected model proposes questions. After capture, it also extracts source turns for six context-pack fields. A rep can correct each source, explicitly record a customer's confirmation or correction against a step, and pass the pack to a colleague as Markdown. Old handoffs remain readable. A tagged export belongs to its named customer.

## Connect the team workspace

The local reference API runs with `python data_lake.py` on loopback port 8748. Supply `BELFORT_LAKE_TOKEN` to the service and rep servers through their environment. On the service, `BELFORT_HISTORY_DIR` holds reviewed calls and daily reports. Put approved Markdown in its `knowledge/` subfolder or set `BELFORT_KNOWLEDGE_DIR`. One heading groups its passages and optional suggested questions ending in a question mark. The API returns the original passage, filename and line number. If the best passage has no prepared question, the rep server asks the selected model for a follow-up grounded in that passage and the customer’s words. Hidden files and symlinked documents are excluded.

Each rep sets `BELFORT_LAKE_URL` to the service origin and runs the normal Belfort server. The URL and bearer token stay on the rep's server. For two laptops, expose the service over an authenticated team's HTTPS gateway. Loopback HTTP works for development. A failed configured lake request is reported to the rep. Calls saved before connecting stay in their original local folder.

### MVP data-lake contract

Use JSON POST with a server-side bearer token. The reference lake exposes four rep operations below and two archive export operations in the next section. A future data lake can implement these contracts directly or through an adapter.

| Operation | Input | Result |
|---|---|---|
| `/v1/knowledge/search` | Topic text, customer ID, call mode and stage | Keywords, cited company passages and account meeting quotes, suggested questions and matching reviewed-call counts. |
| `/v1/calls/lookup` | Customer ID, optional topic, call ID to exclude, mode and stage | Latest handoff and earlier evidence scoped to that customer. |
| `/v1/calls/save` | Customer ID and reviewed call with UUID, transcript and citation IDs | Idempotent save keyed by customer and call UUID. |
| `/v1/team/report` | Empty object | Latest daily snapshot with topic, type, stage, per-customer counts and feedback totals, or an empty object before the first report. |

The service writes the team snapshot when it writes the daily customer briefs. The selected customer’s semantic comparison is read from the latest completed archive sync. The latest seven completed dates are compared with the previous seven. Each distinct displayed question counts once per saved call, with flags for asked and marked useful. Legacy calls without display measurements contribute to topic counts only. Ranking uses prior feedback on approved company questions for the same topic, mode and stage. Reported rates measure rep feedback. They do not establish commercial impact.

### Run the archive service

Run one worker alongside the reference lake. Rep laptops keep their existing setup. The first launch downloads the English MiniLM embedding model. Document text and vector searches stay on the worker.

1. Put approved Markdown or text in `$BELFORT_HISTORY_DIR/knowledge/` and older transcripts in `$BELFORT_HISTORY_DIR/meetings/<customer-id>/` on the lake host. Override those roots with `BELFORT_KNOWLEDGE_DIR` and `BELFORT_MEETINGS_DIR`. Keep the shared and account folders separate. Reviewed Belfort calls are included automatically.
2. Set the same **separate** `BELFORT_ARCHIVE_TOKEN` on the lake and worker. On the lake set `BELFORT_ARCHIVE_URL=http://127.0.0.1:8749` and restart the lake. On the worker set `BELFORT_LAKE_URL=http://127.0.0.1:8748`. For separate hosts use an authenticated HTTPS gateway. Rep servers need only their existing lake credential.
3. From the checkout start the worker with `uv run --no-project --python 3.11 --with-requirements archive_service/requirements.txt python -m archive_service`. The persistent vector database lives in `~/.belfort/archive/archive.sqlite`. Override the directory with `BELFORT_ARCHIVE_DIR`.
4. The running worker syncs at startup and daily at **02:00 UTC**, retrying a failed scheduled sync after 60 seconds. To refresh immediately, run the same command with `sync` appended. Sites using system cron can set `BELFORT_ARCHIVE_SCHEDULE=cron` on the worker and schedule the sync command with `0 2 * * *` in the desired cron timezone. Supply the working directory, absolute executable path and token in the job environment.

The lake exports content hashes at `POST /v1/archive/list` and normalized passages at `POST /v1/archive/read` for a source ID and hash. The archive exposes authenticated `POST /v1/search` with `query` and optional `customer`, and `POST /v1/sync`. Changed and deleted files are applied in one transaction. Readers can use the previous completed snapshot during indexing or after a failed refresh.

Search uses sqlite-vec cosine distance over scoped passages. It returns up to one approved document and one prior meeting for the requested account. Without an account it returns shared documents only. Each hit carries the original quote and line or reviewed turn. CallCapture Markdown also retains speaker and timestamp from the transcript section. The 0.38 similarity cutoff is an MVP choice tested on synthetic English examples. The rep still sees word matches when the archive is unavailable.

After a successful sync, the worker stores the closest passage pair for each pair of distinct meetings with cosine similarity of at least 0.52 and quotes of at least 24 characters. Imported transcripts and reviewed customer turns participate. The five highest-scoring pairs form the latest report. Edited or deleted sources replace their previous findings. This MVP compares passages exhaustively for changed meetings. Evaluate latency and relevance before using a large corpus.

With the archive token on the worker host, append `report` to the launch command to read both cited quotes. The rep-facing team report requests only the selected account's evidence through the lake. An empty customer selection returns zero meeting quotes. [Comparison and account-scoping tests](archive_service/test_archive.py)

Run the archive checks with `uv run --no-project --python 3.11 --with-requirements archive_service/requirements.txt python -m unittest archive_service.test_archive`. [Worker](archive_service/__main__.py) · [Data-lake export](archive_sources.py) · [Archive checks](archive_service/test_archive.py)

### Google Workspace calendar

Set `BELFORT_GOOGLE_CALENDAR_ID` on each rep’s server to their calendar ID or a shared calendar ID. On a shared calendar, set `BELFORT_REP_EMAIL` to that rep’s work address to select events they organize or attend. Provide Google Application Default Credentials authorized for `calendar.events.readonly`, with read access to that calendar. The client calls Google's Events.list endpoint with recurrence expansion and follows page tokens. [Calendar Events.list](https://developers.google.com/workspace/calendar/api/v3/reference/events/list)

Set `BELFORT_INTERNAL_DOMAINS` to comma-separated company domains. Belfort can identify a customer from a single external attendee domain. For an explicit account, set the event's shared extended property `belfortCustomer` to the saved customer ID. Optional properties `belfortType` (discovery or mapping) and `belfortStage` supply call context. All-day, cancelled and declined meetings are skipped. The page checks the next 24 hours and selects a single identifiable meeting already underway or starting within ten minutes. Overlaps require a selection. Capture starts with the rep’s normal action.

### Verify the two-rep workflow

Run `team_demo.py` from the development checkout. It starts two loopback workspaces on 8761–8762, an authenticated reference lake on 8763, a simulated Google Calendar Events.list endpoint on 8764 and an independent vector archive on 8765. Set `BELFORT_DEMO_BASE_PORT` to move all five ports together. Its lake credentials and sample data are temporary. Both demo workspaces also support the optional OpenRouter environment settings above. To exercise recording, use the normal transcription setup or the scripted check below.

With the local model running, use an environment with Playwright and its Chromium installed to run `python check_team_workspaces.py`. Set `BELFORT_TEST_CHROME` to use an existing Chromium executable. The check delivers synthetic finalized transcript turns through the browser's live connection, opens a cited company question, saves the handoff and retrieves it as the second rep.

## Tests and releases

Run from the checkout. The UI tests also require Node.js with the built-in test runner.

```sh
uv run --no-project --python 3.11 --with-requirements requirements.txt python -m unittest -v
node --test test_handoff.mjs test_map.mjs
```

To replay ten synthetic routing and handoff cases, including separate finalized speech turns, with the configured local model, run Belfort with `BELFORT_PORT=8747` and execute `python check_mapping_calls.py` from the same checkout. The replay exercises the analysis endpoint without capturing audio.

For each release, record the version, UTC timestamp and user-visible changes in [CHANGELOG.md](CHANGELOG.md). Create an annotated tag named `vMAJOR.MINOR.PATCH` on the tested release commit, push that tag and use it for the GitHub release. Update the versioned download and clone instructions above when the supported version changes.
