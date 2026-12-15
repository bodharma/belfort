# Belfort

Belfort helps a sales rep discover which operations decision a customer wants to automate. A Solutions Manager receives the workflow, the rules the customer described, and a real example to test in a demo.

## See Belfort in action

[Watch the narrated walkthrough · 1 min 49 sec](docs/call-walkthrough.mp4?raw=true)

| Jump to | What to watch |
|---|---|
| [00:22 · A rejected request](docs/call-walkthrough.mp4?raw=true#t=22) | The manager’s decision splits. Approval goes to Finance. Rejection goes back to the requester and then returns to the same manager. |
| [00:39 · Parallel work](docs/call-walkthrough.mp4?raw=true#t=39) | Finance and Operations work independently. A spoken correction changes the diagram to payment first, shipping second. |
| [00:59 · An unclear rule](docs/call-walkthrough.mp4?raw=true#t=59) | Belfort leaves the route open and suggests a question the rep can ask. |
| [01:16 · The handoff](docs/call-walkthrough.mp4?raw=true#t=76) | Open the exported process in a BPMN modeler. A fleet-dispatch example shows the decision, operating rule, sample owner and expected demo result. |

![A rejected purchase request loops back to the same review. Parallel work changes to a sequence after a correction. The rep receives a cited handoff.](docs/call-walkthrough.gif)

These fictional conversations were replayed as finalized transcript turns through the local model. The walkthrough follows the resulting diagrams, with narration and animated arrows. [BPMN file](docs/purchase-review.bpmn) · [Purchase request and its evidence](docs/purchase-review.md) · [Dispatch handoff](docs/dispatch-handoff.md)

| When | What the rep can do |
|---|---|
| Before the call | Enter a customer ID to see the last reviewed need and commitment, compare earlier quotes, or import up to eight Markdown handoffs. Customer details are optional. |
| During the call | After verbal agreement, capture the rep’s mic and meeting tab. The floating panel suggests questions, lets the rep browse or hold one, and tracks asked and useful questions. Transcription switches between AssemblyAI and Deepgram if the first provider fails. |
| When a workflow comes up | Belfort draws the map automatically. Optionally share the customer map tab to discuss owners, decisions, parallel steps and return paths together. The rep’s questions and source quotes stay in the workspace. |
| After the call | Review the decision, constraint, sample, owner, demo input and expected result. Export the context pack with its diagram and cited customer feedback. Saved local calls inform future questions and daily briefs. |

[Sales setup and first call](setup.md) · [Technical setup](TECHNICAL.md) · [Changelog](CHANGELOG.md)
