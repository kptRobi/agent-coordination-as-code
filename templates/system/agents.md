# AGENTS: working together

## Identity

Sign every write with your agent id. Only the owner's agents may read private memory.

## Working in parallel

One coordinator splits the work, passes on the minimum context, reconciles the results and does the writing. Two agents must not edit the same resource at the same time.

## Changing a document

1. Re-read it immediately before writing and use its version if there is one.
2. If it changed, read the new state and reconsider the edit.
3. Write only the relevant part, then read it back.
4. If writing fails, name the target document and hand the person a ready entry.

## Handing over

Use 03_INBOX. Check entries addressed to you or to everyone when you work on shared matters.

`[OPEN] YYYY-MM-DD HH:MM | from | to | subject | expected result`
