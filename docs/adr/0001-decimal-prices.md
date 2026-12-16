# ADR-0001: Hold prices as Decimal in code and TEXT in SQLite

**Status:** Accepted
**Date:** 2026-12-15
**Deciders:** Gabriel Barros

## Context

The whole point of the tool is to notice that a price changed, so two prices
that look equal must compare equal and two that differ by one pence must not.
Binary floats cannot represent most decimal prices exactly, so 51.77 read from
a page and 51.77 read back from a database can end up unequal, and a
percentage change can come out as 9.999999.

## Decision

Parse every price into decimal.Decimal as soon as it leaves the HTML, keep it
a Decimal through comparison, and store it in SQLite as TEXT so the exact
digits survive. Convert to float only at the last step, when writing the Excel
report, because spreadsheet cells are doubles anyway.

## Options Considered

### Option A: float everywhere

**Pros:** Simplest code; SQLite REAL and openpyxl accept it directly.

**Cons:** Equality on money is unreliable, and the error shows up as phantom price changes.

### Option B: Decimal in code, TEXT in SQLite

**Pros:** Exact equality and exact percentages; the database holds what the page said.

**Cons:** SQL cannot sum or order the column numerically without CAST; one conversion at the Excel boundary.

### Option C: Integer minor units (pence)

**Pros:** Exact and SQL-friendly.

**Cons:** The site shows a symbol and two decimals; converting at every boundary adds code and makes the currency symbol a hidden assumption.

## Trade-off Analysis

Comparisons happen in Python, never in SQL, so the one thing the TEXT column
cannot do (numeric ordering in a query) is a capability this tool does not
need. Exactness is the property that matters, and Decimal gives it without the
unit conversions of integer pence.

## Consequences

**Easier:**

- Deciding whether a price changed is plain equality.
- Percent changes are exact to one decimal place.

**Harder:**

- Any future SQL report needs CAST(preco AS NUMERIC).
- Excel receives floats, so very large prices would round.
