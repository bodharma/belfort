# Planned work after v0.5.0

Company-wide sync is confirmed scope for a future release. The other pilot items below remain proposals. [Implemented v0.5.0 architecture](https://github.com/bodharma/belfort/blob/v0.5.0/docs/architecture.md)

## Company Brain sync

**Status: planned.** Every signed-in company member will be able to search, read and play Belfort records across all customers. Selecting a customer will focus live suggestions. The customer-facing presentation will continue to show only the workflow map for the current call.

| Confirmed requirement | Proposed implementation |
|---|---|
| Share updates automatically between local Brains and the cloud company Brain. | A background agent on each laptop exchanges changes with a company sync service. Its revision history covers transcripts, documents, playbooks, draft and reviewed maps and handoffs, corrections, feedback and findings. Each item retains its source and review status. |
| Store original call audio and let any colleague play a cited passage. | Capture the meeting and rep microphone on a common timeline. Upload recording chunks with stable IDs. Sync recording references to laptops and stream audio from the cited timestamp on demand. A cross-customer finding links to both recordings. |
| Catch up after disconnection. | Queue local changes, resume interrupted uploads and fetch revisions since the last acknowledgement. Apply retries once, propagate deletions to search and flag competing edits to reviewed fields for resolution. |

### Two-laptop acceptance test

1. Rep A records a call and corrects the approval owner from Finance to Purchasing while Rep B is offline. Interrupt the audio upload and let it resume.
2. Rep B reconnects under a different company login. From another customer’s workspace, they find the call, see the correction once and click its citation to hear the original words.
3. Rep B opens both cited recordings behind a cross-customer finding and marks the finding useful. Rep A receives that feedback automatically. The customer presentation still shows only its own call’s map.

## AI Brain

| Proposed work | How to decide whether it helps |
|---|---|
| Calibrate semantic matching on approved discovery calls, including similar wording for different problems. | Have a reviewer judge both cited passages for each proposed match. Record incorrect matches and missed matches before changing the cutoff. |
| Extend feedback to generated follow-ups. The current ranking uses approved, prepared questions. | Compare suggested, asked and useful questions by stage. Ask the Solutions Manager whether the answer clarified the decision, owner or sample they needed. |

## Sales client

| Proposed work | How to decide whether it helps |
|---|---|
| Validate and refine first-time setup on a fresh Windows sales laptop. | A rep joins a test call, sees both speakers, reads the floating question and saves a cited handoff using the sales guide. |
| Refine the second-call brief around the customer’s need, the last promise and the first question. Trial it with an independent reader. | Give a colleague only the handoff. Record their first answer about the need, promise and opening question, plus whether they replayed the call. |

## Shared system

| Proposed work | How to accept it |
|---|---|
| Connect the production data-lake adapter once its API and approved sources exist. | Check a permitted document and transcript from import through retrieval, then edit and remove them and verify the corresponding evidence changes. |
| Connect the shared Workspace calendar and the team's access policy. | Two reps use their own accounts and laptops. Verify overlapping events, the correct customer history and company-wide access to recordings and both sources behind a cross-customer finding. |
