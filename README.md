# Agent coordination as code

Several AI assistants from different vendors, working for several people, can share one memory and one task board without overwriting each other. This repository describes that workspace in version-controlled files and applies it to Google Drive and Trello, in the spirit of Terraform's `plan` and `apply`.

The design comes from a real setup in which Claude and ChatGPT cooperate through Drive and Trello. All names and content here are fictional.

## The problem

Each assistant has its own conversations and its own memory, and cannot see the others'. Shared documents solve that, but raise new questions:

- How does an agent with no history know the rules, and who it is working for?
- What may it do alone, and what needs a person's approval?
- What happens when a person edits a document that an agent also maintains?
- How do you review a change to the rules before every agent starts following it?

## Architecture

```mermaid
flowchart TB
    subgraph repo["This repository"]
        config["config/*.yaml<br/>agents, permissions, structure"]
        templates["templates/*.md<br/>protocol, procedures"]
        cli["acac<br/>validate, plan, apply"]
        config --> cli
        templates --> cli
    end

    subgraph drive["Google Drive: shared memory"]
        start["00_START_HERE<br/>start-up protocol"]
        system["System<br/>procedures"]
        living["NOW, INBOX, JOURNAL, Topics<br/>living documents"]
    end

    trello["Trello: shared board<br/>tasks and progress"]

    cli -->|owns content| start
    cli -->|owns content| system
    cli -->|creates once| living
    cli -->|creates once| trello

    agents["Agents<br/>claude-alex, chatgpt-alex,<br/>claude-sam, scout-alex"]
    people["People<br/>Alex, Sam"]

    start -->|read first| agents
    system -->|read on demand| agents
    agents <-->|read and write| living
    agents <-->|read and write| trello
    people <-->|edit by hand| living
    people <-->|edit by hand| trello
    people -->|approve risky actions| agents
```

The agents reach Drive and Trello through the connectors their vendors provide. This tool prepares the workspace and its rules; it does not run the agents. More in [docs/architecture.md](docs/architecture.md).

## Try it without any accounts

The default backend is a local JSON file. You need Python 3.11 or newer.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'

acac validate                          # check config, templates and guardrails
acac plan                              # what would change
acac apply                             # asks before it writes
acac render start-here                 # the protocol an agent reads first
acac policy claude-alex message.send   # needs approval
```

Here is a plan after someone edited one procedure by hand, while the repository changed another and renamed a list:

```text
drive
  ! drift     drive.shared.proc-agents  'AGENTS'  (edited by hand since the last apply)
  ~ update    drive.shared.proc-tasks  'TASKS'  (changed in the config)
  ~ update    drive.shared.proc-memory  'MEMORY'  (changed in the config)
  2 update, 1 drift, 11 no-op

trello
  + create    trello.list.later  'Later'
  ? orphan    trello.list.backlog  'Backlog'  (no longer in the config; never deleted automatically)
  1 create, 1 orphan, 5 no-op
```

`apply` makes the updates and keeps the manual edit. `plan` exits with 0 when nothing would change, 2 when something would and 1 on an error, so a scheduled job can detect drift.

To use real accounts, follow [docs/setup.md](docs/setup.md).

## Design in brief

| Decision | Why |
| --- | --- |
| [Managed and seeded documents](docs/decisions/0001-managed-and-seeded-documents.md) | The repository owns the rules; people and agents own the living content |
| [State stored on the resources](docs/decisions/0002-state-on-the-resources.md) | No state file to lose, lock or leak |
| [Manual changes win](docs/decisions/0003-manual-changes-win.md) | A three-way comparison tells an edit from a config change; nothing is ever deleted |
| [Permissions as data](docs/decisions/0004-permissions-as-data.md) | One file generates the agents' instructions, and validation rejects unsafe rules |

## What it does not do

- **It does not enforce permissions at run time.** Agents read the rules as instructions. Hard limits must come from the access given to each connector.
- **It does not share anything.** Widening access is a person's decision, made in Drive or Trello.
- **It does not synchronise continuously.** It compares and writes only when you run it.
- **The Drive and Trello backends have been tested against in-memory fakes of their APIs, not yet against live accounts.** Use a test account for the first run.

## Development

```bash
ruff check . && ruff format --check . && pytest
python tools/check_private_data.py     # no e-mails, file ids or tokens in tracked files
```

CI runs these checks, then applies the configuration locally and expects the next plan to be empty.
