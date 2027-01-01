# 1. Managed and seeded documents

**Status:** accepted

## Context

Infrastructure tools assume that the repository owns everything it creates. Shared memory is different: its value is the content that people and agents add every day. A tool that resets a journal to its template destroys the thing it was meant to support.

## Decision

Every document has a mode.

- `managed`: the protocol and procedures. The repository owns the content, and a manual edit is drift.
- `seed`: journals, inboxes, indexes. Created once from a template. Afterwards only the name is compared.

The Trello board, lists and guide card are always seeded.

## Consequences

Rule changes get a diff and a review, and living content is safe. Improving a seeded template does not reach documents that already exist; those need a manual migration.
