# Changelog

## [v0.6.0](https://github.com/bodharma/belfort/releases/tag/v0.6.0) · 2026-12-15 18:06 UTC

- Choose Local model or OpenRouter for live questions, process mapping and post-call handoffs. New workspaces start with Claude Sonnet 5.5 via OpenRouter. Reps can save and replace OpenRouter, AssemblyAI and Deepgram keys in Settings.

## [v0.5.0](https://github.com/bodharma/belfort/releases/tag/v0.5.0) · 2026-12-15 17:29 UTC

- Receive a cited company passage and an earlier customer quote from a paraphrased live question. The rep can see how the local model turns that evidence into a follow-up.
- Retrieve a scheduled customer’s handoff across two rep workspaces through the reference data-lake API. Review question usage and feedback by call type and stage.
- Sync approved documents and meeting transcripts into a separate local vector database. Daily comparisons link related passages across meetings. Rep reports show the selected account’s evidence.
- Watch 18 standalone narrated guides or the full walkthrough. Explore the implemented data flows and planned pilot work. [Video guides](https://bodharma.github.io/belfort/) · [Architecture](docs/architecture.md) · [Roadmap](docs/roadmap.md)

## [v0.4.0](https://github.com/bodharma/belfort/releases/tag/v0.4.0) · 2026-12-15 16:47 UTC

- Discovery and BPMN mapping now run together. Spoken decisions, branches, loops and corrections update the map automatically. Download the BPMN file after the call.
- Give the Solutions Manager a cited handoff covering the decision, operating rule, sample, owner, demo input and expected result.
- Save reviewed calls on the sales laptop, compare earlier quotes by customer and import up to eight prior handoffs. Daily briefs summarize local call history.
- The floating panel suggests follow-ups using the operations playbook and earlier customer conversations. Reps can revisit a topic or hold a question during the call.
- Preview the workflow before installation with a narrated walkthrough, captioned GIF and downloadable examples.

## [v0.3.0](https://github.com/bodharma/belfort/releases/tag/v0.3.0) · 2026-12-15 15:23 UTC

- Live process maps show exclusive and parallel BPMN gateways. When the customer leaves a route unclear, the rep sees a clarification question and the map keeps that route open.
- Spoken corrections update the map and its Markdown handoff. The handoff links transitions to supporting turns and can ask who takes over after the last confirmed step.
- Practice approval, parallel work or unclear routing from the [sales setup guide](setup.md#run-a-process-mapping-call).

## [v0.2.0](https://github.com/bodharma/belfort/releases/tag/v0.2.0) · 2026-12-15 14:41 UTC

- Choose **Process mapping** to draft a workflow during a call. Steps are grouped by owner, with approval outcomes and return paths linked to transcript evidence.
- Present the customer map in its own tab while keeping suggested questions and source quotes in the rep workspace.
- Save the diagram and supporting quotes in the Markdown handoff. Try the four-turn approval example from [sales setup](setup.md#run-a-process-mapping-call).

## [v0.1.0](https://github.com/bodharma/belfort/releases/tag/v0.1.0) · 2026-12-15 14:31 UTC

First tagged release. The original, previously untagged demo was committed on 2026-12-15 at 14:21 UTC. [Implementation commit](https://github.com/bodharma/belfort/commit/41c2e696ba574cf3133deb1ca3f653efda293300)

- Capture microphone and meeting-tab audio separately, with automatic fallback between AssemblyAI and Deepgram.
- Read, hold or switch live questions in a floating Chrome panel.
- Review source-linked needs, actions and ordered workflow steps. Export the handoff as Markdown and reopen it for the next call.
- Follow the [sales setup guide](setup.md) or [technical setup guide](TECHNICAL.md).
