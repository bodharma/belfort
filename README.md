# Belfort

Belfort helps a sales rep discover which operations decision a customer wants to automate. A Solutions Manager receives the workflow, the rules the customer described, and a real example to test in a demo.

[Watch the demo](https://bodharma.github.io/belfort/) · [Use-case guides](docs/guides/README.md) · [Architecture diagrams](docs/architecture.md) · [Planned features](docs/roadmap.md)

<img src="docs/sell-me-this-pen.jpg" width="640" alt="A pinstriped wolf says, ‘Sell me this pen.’ The sales rep asks, ‘Sure. Who approves pen purchases?’">

*A nod to Jordan Belfort’s pen pitch in [The Wolf of Wall Street](https://clip.cafe/the-wolf-of-wall-street-2013/sell-me-this-pen/).*

## AI Brain

The live agent takes the customer’s words, identifies workflow steps and decisions, and proposes the rep’s next question. In **Settings → Call analysis**, the rep can use Claude Sonnet 5.5 via OpenRouter (default) or a local model for questions, BPMN and the handoff. Belfort checks its source turn IDs and routing before displaying the result. [Live inference code](ai_brain.py) · [Routing rules](mapping.py)

When the customer mentions chilled freight, the knowledge lookup retrieves a passage from the dispatch guide. Belfort uses a prepared question if the passage has one. Otherwise, it asks the selected model to write a question using that passage and the customer’s words. A daily job uses rep feedback to rank eligible prepared questions for future calls. [Knowledge lookup and ranking](team_knowledge.py) · [Worked example and test commands](TECHNICAL.md#ai-brain)

An independent archive worker indexes approved company documents and past meeting transcripts on a daily schedule. During a call, related wording can bring up a policy and a quote from the same customer’s previous meeting. Both carry source references in the private rep panel. [Service setup](TECHNICAL.md#run-the-archive-service)

## Try the team workflow locally

From the development checkout, run `uv run --no-project --python 3.11 --with-requirements requirements.txt python team_demo.py`. Open the [first rep workspace](http://127.0.0.1:8761/) and the [second rep workspace](http://127.0.0.1:8762/). Each receives its own scheduled meeting and reads reviewed handoffs through the same local data-lake API. The calendar, company guide and customer records are synthetic. Ctrl-C removes the demo data. For a full call replay without audio credentials, see [the browser acceptance check](TECHNICAL.md#verify-the-two-rep-workflow).

## See Belfort in action

[Watch the narrated walkthrough · 3 min 17 sec](docs/call-walkthrough.mp4?raw=true)

| Jump to | What to watch |
|---|---|
| [00:22 · A rejected request](docs/call-walkthrough.mp4?raw=true#t=22) | The manager’s decision splits. Approval goes to Finance. Rejection goes back to the requester and then returns to the same manager. |
| [00:39 · Parallel work](docs/call-walkthrough.mp4?raw=true#t=39) | Finance and Operations work independently. A spoken correction changes the diagram to payment first, shipping second. |
| [00:59 · An unclear rule](docs/call-walkthrough.mp4?raw=true#t=59) | Belfort leaves the route open and suggests a question the rep can ask. |
| [01:16 · The handoff](docs/call-walkthrough.mp4?raw=true#t=76) | Open the exported process in a BPMN modeler. A fleet-dispatch example shows the decision, operating rule, sample owner and expected demo result. |
| [01:49 · Private company lookup](docs/call-walkthrough.mp4?raw=true#t=109.25) | A chilled-load question brings up the dispatch rule and its source. Belfort tracks the question when the rep asks it aloud. |
| [02:03 · A second rep](docs/call-walkthrough.mp4?raw=true#t=123) | The scheduled meeting selects the customer and loads the first rep’s saved handoff. |
| [02:15 · Team feedback](docs/call-walkthrough.mp4?raw=true#t=135) | Compare two weeks of question usage, then see feedback change the top question in a separate replay. |
| [02:34 · Inside the AI Brain](docs/call-walkthrough.mp4?raw=true#t=154) | See the customer’s words, the company passage, and the question the local model generated. |
| [02:50 · Semantic archive](docs/call-walkthrough.mp4?raw=true#t=170) | A paraphrase retrieves a policy and a quote from the same customer’s previous meeting. |
| [03:03 · Related meetings](docs/call-walkthrough.mp4?raw=true#t=183.29) | Two accounts describe delayed approval in different words. The archive report cites both meetings. |

![A rejected purchase request loops back to the same review. Parallel work changes to a sequence after a correction. The rep receives a cited handoff.](docs/call-walkthrough.gif)

These fictional conversations were replayed as finalized transcript turns through the local model. The walkthrough follows the resulting diagrams, with narration and animated arrows. [BPMN file](docs/purchase-review.bpmn) · [Purchase request and its evidence](docs/purchase-review.md) · [Dispatch handoff](docs/dispatch-handoff.md)

| When | What the rep can do |
|---|---|
| Before the call | Enter a customer ID to see the last reviewed need and commitment, compare earlier quotes, or import up to eight Markdown handoffs. Customer details are optional. |
| During the call | After verbal agreement, capture the rep’s mic and meeting tab. The floating panel suggests questions, lets the rep browse or hold one, and tracks asked and useful questions. Transcription switches between AssemblyAI and Deepgram if the first provider fails. |
| When a workflow comes up | Belfort draws the map automatically. Optionally share the customer map tab to discuss owners, decisions, parallel steps and return paths together. The rep’s questions and source quotes stay in the workspace. |
| After the call | Review the decision, constraint, sample, owner, demo input and expected result. Export the context pack with its diagram and cited customer feedback. Saved local calls inform future questions and daily briefs. |

[Sales setup and first call](setup.md) · [Technical setup](TECHNICAL.md) · [Changelog](CHANGELOG.md)
