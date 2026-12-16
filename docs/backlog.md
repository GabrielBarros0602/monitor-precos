# Backlog

Ordered by value. Done items are removed, not ticked: the commit history is the record.

## Next

- [ ] **Unit-test FonteHttp** with a fake session: robots.txt disallow, retry on 503, pause between
      requests, UTF-8 decoding. Today it is covered only by a live run (see ADR-0003).
- [ ] **Price alerts**: flag a change above a configurable percentage, so the daily report can lead
      with what matters. Needs a small ADR for where the threshold lives.
- [ ] **CSV export** next to Excel, for clients who feed the data into another tool.

## Later

- [ ] **Compare any two dates**, and a price-history chart per product (ADR-0005 left room for it).
- [ ] **Second source** (a different shop) behind the same Fonte interface, to prove the interface
      holds beyond the demo site.
- [ ] **Scheduling helper**: a script that registers the daily run in Windows Task Scheduler.

## Known limitations

- If robots.txt cannot be fetched, collection proceeds as if everything is allowed (ADR-0002).
- No schema migrations: the first schema change needs an ADR and a conversion step (ADR-0004).
