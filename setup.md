# Set up Belfort for a sales call

Open [Belfort on your laptop](http://127.0.0.1:8746/) in **desktop Chrome**. Bookmark the page. If it does not open, ask your technical teammate to start Belfort on your laptop. On a new laptop, send them the [technical setup guide](TECHNICAL.md) first.

[Watch a guide for your task](docs/guides/README.md) or [watch the full walkthrough](README.md#see-belfort-in-action).

Before your first call, open **Settings**. Paste your **OpenRouter**, **AssemblyAI** and **Deepgram** API keys and click **Save** beside each. **Configured** means a key is available on this laptop. New workspaces use **Claude Sonnet 5.5 via OpenRouter** for questions, the process map and handoff. This sends transcript excerpts, relevant customer history, prior handoffs and cited company passages to the cloud. Choose **Local model** for on-device analysis. Your browser remembers that choice. Choose the first transcription provider below it. Belfort uses the other if the first fails. [Watch the settings guide](docs/guides/model-provider.mp4?raw=true)

## Run a meeting

1. **Before joining**, open **Open call panel**. Drag it beside the customer’s video. Keep the workspace tab open. For a returning customer, open **Add customer or prior handoffs** and enter their usual ID. For a first call, you can enter it when saving. The latest saved need and commitment appear. Open **Compare this need with earlier calls** to check what the customer said on previous dates before you join. Under **Add customer or prior handoffs → Prior handoffs**, select one or more Markdown handoffs from that customer together (⌘-click on Mac or Ctrl-click on Windows). The filenames appear with their summaries.
2. **Get verbal agreement** to transcribe. Click **Start capture** in the floating panel. In Chrome’s picker, select the meeting **tab**, turn on **Share tab audio**, then click **Share**. Allow microphone access. Headphones help keep the two sides separate.
3. **Stay in the meeting.** Wait for **Live** in the panel. Read the suggested question or use **‹ / ›** to see alternatives. **Hold question** keeps it in view. **Resume updates** follows the latest suggestion. Open **Earlier calls** in the panel for matching quotes. Use **Topic** to revisit an earlier subject. A question spoken word for word is marked asked. For a paraphrase, click **Mark asked**. Click **Useful question** when a suggestion helps. If presenting, share only the customer map tab.
4. **Click Stop capture**, then **Review handoff**. Check the **Solutions Manager context pack**. Follow the quotes for the decision, rule, sample, owner and demo result. Use **Correct a source** to change a citation. Leave an unknown answer **Open**.
5. Click **Save to customer history** after reviewing. On this laptop, enter the same customer ID and choose **Open the last context pack**. On a shared team workspace, the next rep gets the saved handoff when they select the same account. For a file handoff, choose **Save Markdown handoff** and pass the file through your usual channel.

If you hear the customer but only your own words appear, stop capture and reselect the meeting tab with **Share tab audio** enabled. If the panel reports an interruption, check the handoff for missing speech.

## Calls on the team calendar

When your workspace is connected, open Belfort before the call. A single current or imminent meeting with an identified customer loads its history. If meetings overlap, choose yours under **Scheduled call**. Check the customer name before capturing.

During the call, Belfort looks up what the customer just said. **Company sources found** shows related company guidance and, when available, a quote from this customer’s earlier meeting. Select a keyword to see the company passage, its document and line, and a suggested question. **Follow conversation** resumes the latest topic. The customer's map stays separate. After the call, choose **Save to customer history** so the next rep can pick it up.

Under **Add customer or prior handoffs → Team discovery report**, compare how often reps asked or marked displayed questions useful in two consecutive weeks. Under **Related meetings**, read the quoted lines or turns for the selected customer. A cross-account finding shows only this customer’s evidence.

## When the customer explains a workflow

1. Ask them to walk through one real request. Belfort draws the BPMN map as they speak and links each step to its source. You can stay in the meeting.
2. When a route is unclear, the panel can suggest a question. If the customer corrects the order aloud, the next analysis uses that correction.
3. To show the diagram, choose **Open customer map** and share that tab. Your questions and transcript stay in your workspace.
4. After capture, use **Download BPMN map** for a modeling tool or **Save Markdown handoff** for the Solutions Manager.
