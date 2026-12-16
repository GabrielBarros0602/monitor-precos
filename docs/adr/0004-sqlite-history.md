# ADR-0004: Keep the price history in a single SQLite file

**Status:** Accepted
**Date:** 2026-12-15
**Deciders:** Gabriel Barros

## Context

Seeing what changed needs the previous collection, so each run must be stored.
The user is a non-technical shop owner on a Windows PC; whatever holds the
data has to need no installation and no server.

## Decision

Store history in SQLite with two tables: coletas (one row per run, with its
timestamp) and precos (one row per product per run, keyed by collection and
URL). The file lives under dados/ and is ignored by Git.

## Options Considered

### Option A: CSV or JSON file per run

**Pros:** Human readable; no schema.

**Cons:** Finding the previous run means listing and parsing files; no integrity guarantees.

### Option B: SQLite

**Pros:** In the standard library, one file, real keys and transactions.

**Cons:** Not human readable without a tool; schema changes need care.

### Option C: PostgreSQL

**Pros:** Scales and supports concurrent writers.

**Cons:** A server to install and maintain for a tool that runs once a day.

## Trade-off Analysis

A daily single-writer job on one machine is exactly what SQLite is for. The
composite key makes a half-written collection impossible to confuse with a
complete one, because each save is one transaction.

## Consequences

**Easier:**

- Zero setup; the history is one file that can be copied or backed up.
- Each collection is saved atomically.

**Harder:**

- There are no migrations yet; changing the schema means a new ADR and a conversion step.
