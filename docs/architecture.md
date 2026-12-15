# How Belfort uses a sales conversation

A salesperson can ask the next question, show the customer their workflow and hand the case to a Solutions Manager. Each output draws on different evidence. The following diagrams describe the current checkout. The model provider setting was added after v0.5.0.

## From meeting to handoff

```mermaid
flowchart TD
    Calendar["Calendar event and attendees"] -->|customer, type, stage| Chrome["Rep workspace in desktop Chrome"]
    Chrome -->|meeting tab audio and rep microphone| Rep["Local rep server"]
    Rep -->|stream to one provider at a time| STT["AssemblyAI or Deepgram"]
    STT -->|finalized, source-labelled turns| Rep
    Rep --> Brain["AI Brain on the rep server"]
    Brain <-->|selected for this call| LLM["Local model by default, or OpenRouter over HTTPS"]
    Rep <-->|customer history and company lookup| Lake["Reference data-lake API"]
    Lake <-->|semantic lookup and daily findings| Archive["Archive service and SQLite vector database"]
    Brain -->|questions and cited draft| Private["Private floating panel"]
    Brain -->|current-call steps and connections| Map["Customer map tab"]
    Chrome -->|review and save| Lake
    Chrome -->|export| Pack["Markdown handoff and BPMN file"]
    Lake -->|previous handoff| Next["Next rep or Solutions Manager"]
```

The calendar selects a meeting and account. The rep starts capture after verbal agreement. On a transcription provider failure Belfort tries the alternate once and retains finalized turns. The presenter shares the customer map tab. The browser sends the graph to that tab through a local channel. [Audio and API](../server.py) · [Calendar](../work_calendar.py) · [Browser workflow](../web/app.js)

## How the AI Brain makes a suggestion

```mermaid
flowchart TD
    T["Numbered turns from this call"] --> D["Selected model identifies need, commitment and open questions"]
    T --> M["Model extracts steps, roles, then connections"]
    M --> V["Validate evidence IDs, edges and gateway rules"]
    V --> G["Live map and BPMN export"]
    D --> H["Handoff fields linked to transcript turns"]
    T --> K["Latest customer words"]
    K --> L["Word lookup in approved company guidance"]
    K --> S["Semantic lookup in approved docs and this account's meetings"]
    L --> Q["Choose a prepared question or generate one from cited evidence"]
    S --> Q
    Prior["Earlier handoffs and same-account quotes"] --> D
    Feedback["Past displays and useful marks"] -->|rank eligible prepared questions| L
    Q --> P["One suggested question in the rep panel"]
    D --> P
```

When a customer changes “in parallel” to “only after Finance pays,” the next analysis can replace the parallel split with a sequence. When the customer leaves a route unclear, it stays open. Guidance and earlier meetings can inform a question. Current-call evidence supplies the customer’s map. [Inference and prompts](../ai_brain.py) · [Map validation](../mapping.py) · [Question selection](../web/app.js)

## What happens between calls

```mermaid
flowchart LR
    Docs["Approved documents"] --> Lake["Data-lake export"]
    Old["Historical transcripts and reviewed calls"] --> Lake
    Lake -->|hashes and changed passages| Job["Archive sync at startup and 02:00 UTC"]
    Job --> Vec["Local MiniLM embeddings in SQLite"]
    Vec -->|related passages| Live["Live account-scoped lookup"]
    Vec --> Compare["Compare passages from distinct meetings"]
    Compare --> Admin["Archive report with both citations"]
    Compare --> Team["Rep report with selected account's citations"]
    Reviews["Reviewed calls and rep feedback"] --> Daily["Daily briefs and seven-day team comparison"]
    Daily --> Ranking["Rank approved questions for the same topic, call type and stage"]
```

The archive saves the closest qualifying passage pair for each pair of meetings. The report shows up to five pairs. For example, “Invoices sit unpaid while we wait for a manager to approve them” matched “Supplier bills are overdue because the supervisor takes days to sign off.” A match is a candidate for review. The quotes let a reader judge whether the underlying problems are the same. Replacing or deleting a source updates the comparison in the same transaction. [Archive service](../archive_service/__main__.py) · [Regression test](../archive_service/test_archive.py)

The reference lake uses shared server credentials. Customer selection scopes the rep view. Production identity and account permissions belong to the deployment plan. The recorded pilot used synthetic team data, two browser workspaces on one Mac and a simulated calendar. [Operating guide](../TECHNICAL.md) · [Planned work](roadmap.md)
