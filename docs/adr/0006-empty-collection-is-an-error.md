# ADR-0006: Treat an empty collection as an error, not as data

**Status:** Accepted
**Date:** 2026-12-15
**Deciders:** Gabriel Barros

## Context

When a site changes its layout, the CSS selectors stop matching and the parser
returns zero products without raising anything. If that empty result were
saved, the next comparison would report every product as removed, and the
following one as new.

## Decision

The coletar command refuses to save a collection with no products. It prints a
message that the site layout may have changed, writes nothing and exits with
status 1.

## Options Considered

### Option A: Save whatever was found

**Pros:** No special case.

**Cons:** One layout change poisons the history and produces a wall of false alarms.

### Option B: Error and save nothing

**Pros:** The failure is visible the day it happens and the history stays clean.

**Cons:** A genuinely empty catalogue also errors, which is rare enough to accept.

## Trade-off Analysis

Silent bad data is worse than a loud failure: a daily job that errors is
noticed, while a history full of false removals is not.

## Consequences

**Easier:**

- A scheduled run that breaks is visible in its exit status.
- The history never contains an empty snapshot.

**Harder:**

- The user must update the selectors when a site changes; the README says where.
