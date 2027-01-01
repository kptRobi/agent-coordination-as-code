# Architecture

## How an agent works with the workspace

```mermaid
sequenceDiagram
    actor Person
    participant A as claude-alex
    participant M as Shared memory
    participant T as Task board
    participant B as claude-sam

    Person->>A: Request
    A->>M: Read 00_START_HERE
    A->>M: Read 02_NOW and messages in 03_INBOX
    A->>T: Look for an existing card
    A->>M: Re-read the document, write, read it back
    A->>M: Add an OPEN entry for claude-sam to 03_INBOX
    Note over A,B: No direct channel between the agents
    B->>M: Read 03_INBOX when next started
    B->>M: Do the work, mark the entry CLOSED with the result
    A->>Person: Ask before anything outward or irreversible
```

The agents never call each other. They are started at different times, by different people, in different products, so the hand-off has to survive in a document. The price is latency: a message waits until its recipient next runs.

## Where information lives

| Place | Holds | Owner of the content |
| --- | --- | --- |
| `00_START_HERE`, `System/` | Protocol, permissions, procedures | This repository |
| `01_ABOUT_US`, `02_NOW`, `Topics/` | Facts, decisions, knowledge | People and agents |
| `03_INBOX`, `04_JOURNAL` | Hand-offs, history of changes | People and agents |
| Trello board | Tasks, deadlines, progress | People and agents |
| Private memory, one per user | Health, money, private matters | Its user, in their own account |

Each kind of information has one home. Documents link to cards instead of copying their status.

## The tool

| Module | Responsibility |
| --- | --- |
| `config.py` | Load YAML, report every problem, render templates, list the desired resources |
| `engine.py` | Compare and apply. All decisions are here |
| `backends/` | Thin adapters for Drive, Trello and a local file. They have no delete operation |
| `policy.py` | Answer whether an agent may take an action |
| `cli.py`, `auth.py` | Commands, exit codes, Google sign-in |

### One write to a managed document

1. Read the document again. Stop if it differs from what the plan saw.
2. Upload the content with the new source hash and the applied hash set to `pending`.
3. Read it back. Google Docs reformats imported Markdown, so the result differs from the template.
4. Store the hash of what was read back. The next plan compares against that.

If the process dies between steps 2 and 4, the next plan reports the document as interrupted instead of guessing.

## Known limits

- There is a short gap between step 1 and step 2 in which an edit could be lost. Drive keeps the earlier version in its revision history.
- If Google changes how it exports Markdown, unchanged documents will show as drift.
- Trello lists have no field for metadata. Renaming one in the config creates a new list and leaves the old one.
- Moving a document to another folder is not detected.
- Two people running `apply` at the same moment could create duplicates. The next Drive plan stops and names both files.
