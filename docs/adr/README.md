# Architecture Decision Records: monitor-precos

Decisions that shaped the price monitor. Each record states the context, the
choice, the options that were weighed and what the choice makes easier or
harder.

An ADR is immutable once accepted. If a decision changes, write a new ADR that supersedes
the old one and update the status of the old one; never rewrite history.

| ADR | Title | Status |
|-----|-------|--------|
| [0001](0001-decimal-prices.md) | Hold prices as Decimal in code and TEXT in SQLite | Accepted |
| [0002](0002-polite-collection.md) | Collect politely: robots.txt, pauses, identity, bounded retries | Accepted |
| [0003](0003-page-source-interface.md) | Put page fetching behind a small Fonte interface | Accepted |
| [0004](0004-sqlite-history.md) | Keep the price history in a single SQLite file | Accepted |
| [0005](0005-compare-latest-two.md) | Compare only the two most recent collections | Accepted |
| [0006](0006-empty-collection-is-an-error.md) | Treat an empty collection as an error, not as data | Accepted |
