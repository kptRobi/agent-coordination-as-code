# 2. State stored on the resources

**Status:** accepted

## Context

To recognise its own resources and detect drift, the tool needs an id and two hashes for each one. Terraform keeps such data in a state file, which must be stored, locked, backed up and protected.

## Decision

Keep the data on the resource. Drive files carry it in `appProperties`, which only the same OAuth client can read. Trello boards and cards carry it in one marker line of the description. Trello lists cannot hold metadata and are matched by name.

## Consequences

Any machine with the right credentials can run a plan, and the repository never contains real ids. The costs are a slower plan, because each managed document is exported, and a marker line that people can see in Trello and must not delete. Losing it makes the tool treat the item as missing and create a new one.
