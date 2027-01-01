# 4. Permissions as data

**Status:** accepted

## Context

Rules written as prose drift apart between assistants, and nobody notices when an edit quietly allows something dangerous.

## Decision

`permissions.yaml` lists every action, marks those that are `irreversible` or `outward`, and gives each role its `allow` and `approval` lists. Everything else is denied.

- The protocol that agents read is generated from this file.
- `acac validate` refuses a role that may take an irreversible or outward action without approval.
- An unattended agent has an empty approval list, because nobody is there to ask.

## Consequences

One reviewed change updates the rules for every agent, and CI blocks an unsafe one. This remains guidance to a language model, not enforcement. Connector access must still be limited separately, and adding a run-time check in front of tool calls, based on the same file, would be the natural next step.
