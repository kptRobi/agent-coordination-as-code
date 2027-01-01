# 3. Manual changes win

**Status:** accepted

## Context

People edit shared documents directly, often to fix something quickly. Overwriting that silently would teach them not to trust the system.

## Decision

The tool compares three versions: the configuration, the last apply and the live resource.

| Config changed | Live changed | Result |
| --- | --- | --- |
| No | No | No-op |
| Yes | No | Update |
| No | Yes | Drift: reported and kept |
| Yes | Yes | Conflict: reported and kept |

Archived and trashed resources count as drift and are not recreated. `--overwrite-drift` is the explicit way to replace manual changes. Resources removed from the configuration are reported as orphans. Backends have no delete operation at all.

## Consequences

A manual fix survives until someone moves it into the template or decides to drop it. Cleaning up orphans is manual.
