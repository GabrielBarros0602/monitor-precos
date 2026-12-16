# ADR-0005: Compare only the two most recent collections

**Status:** Accepted
**Date:** 2026-12-15
**Deciders:** Gabriel Barros

## Context

The question the owner asks each morning is what changed since the last time.
A comparison needs a baseline, and the history can hold many runs.

## Decision

comparar looks at the two latest collections and reports increases, decreases,
new products and removed products between them. It fails with a clear message
when fewer than two exist.

## Options Considered

### Option A: Against the first collection ever

**Pros:** Shows total drift.

**Cons:** Says little about today; the list grows stale.

### Option B: Any pair the user picks

**Pros:** Most flexible.

**Cons:** More options and more input to validate for a daily check.

### Option C: The two latest

**Pros:** Matches the daily question and needs no arguments.

**Cons:** Older history is stored but not yet used.

## Trade-off Analysis

The daily question is the only one a client has asked for, so the simplest
answer wins. Because the history is kept, a richer comparison can be added
later without a data change.

## Consequences

**Easier:**

- No arguments to remember; the command is the same every day.
- Easy to test with two fixture days.

**Harder:**

- Trend charts and a custom date range are future work (see the backlog).
