# ADR-0002: Collect politely: robots.txt, pauses, identity, bounded retries

**Status:** Accepted
**Date:** 2026-12-15
**Deciders:** Gabriel Barros

## Context

A scraper is a guest on someone else's server. A tool that hammers a site,
hides who it is, or ignores the owner's stated limits gets blocked and, for a
freelancer, reflects badly on whoever delivered it. The demo target is a site
built for scraping practice, but the behaviour has to be right for real
targets too.

## Decision

Read robots.txt once per origin and refuse disallowed paths with
PermissionError. Wait at least one second between requests (configurable with
--atraso). Identify the tool with a descriptive User-Agent. Retry up to three
times with backoff on 429 and 5xx responses, then give up with the error.

## Options Considered

### Option A: No precautions

**Pros:** Fastest and least code.

**Cons:** Can overload or get the user blocked; ignores the site owner's rules.

### Option B: Polite defaults

**Pros:** Respects robots.txt and rate; failures are bounded and visible.

**Cons:** About one page per second, so a large crawl takes minutes, not seconds.

### Option C: Use an official feed or API only

**Pros:** Most respectful and most stable.

**Cons:** The demo site has none, and clients' competitors rarely offer one.

## Trade-off Analysis

Speed is worth little here because prices change daily, not by the second.
Politeness costs nothing the use case needs and removes the main way the tool
could cause harm.

## Consequences

**Easier:**

- The tool can be pointed at a real shop without a second thought.
- A blocked path fails loudly with the reason.

**Harder:**

- A crawl is slow by design.
- If robots.txt cannot be fetched the tool proceeds as if everything is allowed (fail-open); a stricter stance would need its own record.
