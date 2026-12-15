---
type: call-handoff
status: draft
---

# Solutions Manager context pack

**Need** — Our chilled loads wait at dispatch whenever our own trucks are full\. [Evidence](#turn-1)

**Agreed action** — I am the dispatch lead\. I will send the redacted dispatch sheet tomorrow\. [Evidence](#turn-4)

**Suggested next question** — Who should review the demo result with us?

## Demo requirements

- Decision to demonstrate — The dispatcher decides whether to use our trucks or an outside carrier\. [Evidence](#turn-2)
- Operating rule — For chilled loads, the carrier must have a refrigerated truck\. [Evidence](#turn-3)
- Sample requested — I am the dispatch lead\. I will send the redacted dispatch sheet tomorrow\. [Evidence](#turn-4)
- Who will provide it — I am the dispatch lead\. I will send the redacted dispatch sheet tomorrow\. [Evidence](#turn-4)
- Demo input — I am the dispatch lead\. I will send the redacted dispatch sheet tomorrow\. [Evidence](#turn-4)
- Expected demo result — For that sheet, the demo should show which loads need an outside carrier\. [Evidence](#turn-5)

## Customer map feedback

No explicit customer feedback recorded.

## Reported workflow

```mermaid
flowchart LR
  subgraph lane0["dispatcher"]
    n2["2. decides whether to use own trucks or outside carrier"]
    %% Routing unconfirmed after n2
    n3["3. ensures refrigerated truck for chilled loads"]
  end
  subgraph lane1["dispatch lead"]
    n4["4. owns dispatch decision process"]
  end
  subgraph lane2["demo team"]
    n5["5. identifies loads requiring outside carrier"]
  end
  n4 -->|"owns dispatch decision process"| n2
```

### Map evidence

- 2. dispatcher · decides whether to use own trucks or outside carrier [Evidence](#turn-2)
- 3. dispatcher · ensures refrigerated truck for chilled loads [Evidence](#turn-3)
- 4. dispatch lead · owns dispatch decision process [Evidence](#turn-4)
- 5. demo team · identifies loads requiring outside carrier [Evidence](#turn-5)
- After step 2: routing unconfirmed.
- Possible next step after 2: 3 \(routing unconfirmed\) · chilled loads require refrigerated truck [Evidence](#turn-3)
- 4 → 2 · owns dispatch decision process [Evidence](#turn-4)
- Possible next step after 2: 5 \(routing unconfirmed\) · identifies loads needing outside carrier [Evidence](#turn-5)

## Capture events

- 00:00:00 · Transcript replay connected

## Transcript evidence

### turn-1

00:00:03 · Meeting audio · Replay

Our chilled loads wait at dispatch whenever our own trucks are full\.

### turn-2

00:00:06 · Meeting audio · Replay

The dispatcher decides whether to use our trucks or an outside carrier\.

### turn-3

00:00:09 · Meeting audio · Replay

For chilled loads, the carrier must have a refrigerated truck\.

### turn-4

00:00:12 · Meeting audio · Replay

I am the dispatch lead\. I will send the redacted dispatch sheet tomorrow\.

### turn-5

00:00:15 · Meeting audio · Replay

For that sheet, the demo should show which loads need an outside carrier\.
