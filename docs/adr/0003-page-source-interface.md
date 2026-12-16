# ADR-0003: Put page fetching behind a small Fonte interface

**Status:** Accepted
**Date:** 2026-12-15
**Deciders:** Gabriel Barros

## Context

The collector needs pages from the internet in production but must run in
tests, in CI and in a demo without any network. Calling requests directly
inside the page-walking loop would make every test either hit the network or
patch it.

## Decision

Define a Fonte protocol with one method, obter(url) -> str. FonteHttp
implements it with a session, robots.txt, pauses and retries; FonteArquivo
implements it by reading saved HTML from a folder. The CLI picks one with
--fonte-local.

## Options Considered

### Option A: requests called directly

**Pros:** No abstraction.

**Cons:** Tests need the network or patching of a library.

### Option B: Patch requests in tests

**Pros:** Production code stays direct.

**Cons:** Tests are coupled to the HTTP library's internals; no offline demo for a client.

### Option C: A one-method interface

**Pros:** Offline tests, offline demo, easy to add a source such as a saved crawl.

**Cons:** One extra concept to read.

## Trade-off Analysis

The interface is one method and the second implementation is useful on its own
(the offline demo), so it earns its place rather than being speculative
structure.

## Consequences

**Easier:**

- The full pipeline is tested end to end with saved pages.
- A client can try the tool without internet.

**Harder:**

- FonteHttp itself is not exercised by unit tests; it was validated by a live run and the gap is recorded in the backlog.
