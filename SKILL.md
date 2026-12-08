---
name: sql-explain
description: |
  Explains a slow SQL query in plain words, finds why it is slow (scans, sorts, N+1, functions on indexed columns, OR chains, SELECT *), and proposes indexes, a rewrite and an EXPLAIN check before and after.
  Runs a static lint on a .sql file that reports SELECT *, leading-wildcard LIKE, functions on columns, NOT IN with a subquery, ORDER BY without LIMIT and implicit cross joins, with line numbers.
  Use when someone says "why is this query slow", "explain this query", "EXPLAIN output", "optimise this SQL", "add an index for", "N+1 queries", or pastes a slow query with its schema.
metadata:
  version: "1.0.0"
---

# SQL explain

## Why it exists
Most slow queries are slow for one of a few reasons that show up in the plan: a full scan where a seek was expected, a sort over every row, a join run once per row of another query, or a predicate the index cannot use. Guessing from the SQL text sends people to add indexes that never get used. This skill reads the plan first, names the reason in plain words, proposes the smallest change that the plan supports, and tells the reader how to prove it worked.

Most of the work is reading, not writing. The reader already has a slow query and wants the reason. A good answer names that reason in the first screen, then gives the fix and the way to check it.

Two things separate a useful answer from a list of tips:
- **The plan decides.** A claim such as "this scans 2.1 million rows" is backed by an EXPLAIN line, or it is marked as a guess that needs one.
- **Before and after are measured.** A rewrite is only done when the same EXPLAIN is run on both versions and the rows returned are the same.

## Working rules
- This skill never executes writes. It does not run INSERT, UPDATE, DELETE, MERGE, DROP, ALTER or TRUNCATE, and it does not run EXPLAIN ANALYZE on any statement that writes. Read-only SELECT plans are the only thing it asks the reader to run.
- Ask for the engine and version (PostgreSQL, MySQL, SQLite, SQL Server, Oracle). Plan output and index syntax differ by engine.
- Ask for the schema for the tables involved: columns, types, existing indexes, row counts. Without it, index proposals are marked as conditional.
- Ask for the parameter values used in the slow run, or a typical set. A query can be fast for one value and slow for another, and the plan depends on that.
- Plain words first. The first paragraph says what the query returns, in the order a non-specialist would say it.
- Every cause is tied to a line of the query or a line of the plan. No generic tips.
- Proposed indexes are written as CREATE INDEX statements for the named engine, marked "proposed", with the reason and the write cost.
- A rewrite must return the same rows. State the check that proves it (row count and a checksum or EXCEPT query on a copy).
- Run `scripts/sql_lint.py` on the file before writing the answer. Cite its line numbers.
- Do not claim a speedup. Say "expected to" and give the measurement the reader should take.
- Name the table and the columns in every index proposal. "Add an index on the slow column" is not a proposal.
- When the plan is missing, label each conclusion as a guess and say which EXPLAIN output would confirm or reject it.
- Match the answer to the query. A ten-line query gets a short answer; a long report query gets one section per problem.
- Keep the engine's own words for plan nodes. Do not translate "Seq Scan" into "table scan" in the table, because the reader will search for the real name.
- Do not suggest a hint, a planner setting or a query cache as the first fix. Those hide the cause. Use them only after the plan is understood.
- Keep the answer in the reader's language level. Explain what a sort or a scan costs in one clause, then move on.

## How to work
1. **Read the query in plain words.** Write one sentence: what it returns, from which tables, filtered by what, in what order, and how many rows come back.
2. **Get the plan.** If the user has EXPLAIN output, use it. If not, ask them to run `EXPLAIN` (not ANALYZE) on the SELECT and paste the result. Use `EXPLAIN ANALYZE` only on a read-only SELECT, on a copy or a replica, when they agree.
3. **Name each node.** For every scan, join, sort and aggregate in the plan, write its row estimate and whether it is expected. Flag the largest estimated cost or the largest actual time.
4. **Match the causes.** Go through the list in `references/anti-patterns.md`. Mark each one present, absent or unknown, with the line that shows it.
5. **Check the N+1 pattern.** If the query is called in a loop by application code, look for the loop in the calling code and count the calls per request.
6. **Propose indexes.** Use the column order rules in `references/index-design.md`. Give at most three indexes. Say what each one costs on writes.
7. **Rewrite the query.** Keep the result the same. Use the rewrite patterns in `references/anti-patterns.md`.
8. **Write the verification.** Give the exact EXPLAIN commands for before and after, what to compare (scan type, rows, sort, time), and the equivalence check.
9. **Check and fix.** Run `python -I scripts/sql_lint.py query.sql` on the original and on the rewrite. Fix every FAIL in the rewrite. Re-run until the rewrite has no FAIL and the lint score is at least 90, or state which WARN is kept and why. Then return the answer.

## Output spec
A markdown answer with these sections, in this order:
- **What it does**: one or two plain sentences.
- **Why it is slow**: a table with columns finding, where (line or plan node), evidence, and effect. Only the findings that hold.
- **Proposed indexes**: CREATE INDEX statements for the engine, each with a one-line reason and its write cost. Mark "proposed, check first".
- **Rewritten query**: the full SQL, formatted, with a one-line note for each change.
- **Verify**: the before and after EXPLAIN commands, the rows to compare, and the equivalence check.
- **Lint**: the checker score for the original and the rewrite, and any WARN kept with its reason.

Keep each section short. The findings table has one row per cause. If there are no causes, say so in one line and give the lint result instead of inventing one.

## 1. Say what the query does before saying why it is slow
Before: "Add an index on orders.created_at."
After: "This returns the last 100 orders for one customer, newest first. The slow part is the sort, not the filter."

## 2. Read the plan, do not guess from the text
Before: "The join is probably the problem."
After: "The plan shows a Seq Scan on orders (2.1M rows estimated, 1.9M actual) feeding a Hash Join. The filter on customer_id removes 99.9 percent of rows after the scan."

## 3. A sequential scan is a suspect, not a verdict
A scan of a small table is often the fastest plan. Only call a scan a problem when the table is large and the filter removes most rows. Name the rows removed by the filter (the Rows Removed by Filter line in PostgreSQL) before proposing an index.

## 4. Find the sort and ask whether an index can supply it
A Sort node over the full result is expensive when there is no LIMIT. An index in the same order as the ORDER BY lets the engine stop after the first rows. Propose the index only when the sort is the cost.

## 5. A function on an indexed column blocks the index
Before: `WHERE YEAR(created_at) = 2026`
After: `WHERE created_at >= '2026-01-01' AND created_at < '2027-01-01'`
The range form uses an index on created_at. The function form cannot, because the index stores the raw value.

## 6. A leading wildcard cannot use a B-tree index
Before: `WHERE name LIKE '%soap'`
After: `WHERE name LIKE 'soap%'` when the search allows it, or a full-text or trigram index when the search really needs the middle of the string.

## 7. OR across different columns often forces a scan
Before: `WHERE email = ? OR phone = ?`
After: `SELECT ... WHERE email = ? UNION SELECT ... WHERE phone = ?` (UNION removes the duplicate row a match on both columns would give). Each branch then uses its own index. Check the plan on each branch.

## 8. SELECT * reads columns the plan did not need
It pulls wide columns (text, JSON, blobs) across the network and stops index-only scans, because the index does not hold every column. List the columns the caller reads.

## 9. NOT IN with a subquery has two problems
If the subquery can return NULL, NOT IN returns no rows at all. It is also often planned as a nested loop. Use NOT EXISTS, which has the right NULL behaviour and an anti-join plan.

## 10. An N+1 pattern is one query per row
Before: the application loads 200 orders, then runs `SELECT * FROM customers WHERE id = ?` 200 times.
After: one query with `JOIN customers` or `WHERE id IN (...)` with the 200 ids, and the application groups the rows in memory.
Count the calls per request in the logs. Fix the loop, not the query.

## 11. Put equality columns first in a composite index
For `WHERE customer_id = ? AND status = ? ORDER BY created_at DESC`, the index is `(customer_id, status, created_at)`. Range columns go after equality columns. A sort column can go last if it matches the ORDER BY direction.

## 12. A wide index is a write tax
Each index slows every INSERT, UPDATE and DELETE on that table, and takes space. Propose one index per real query. Check the existing indexes first. Do not add an index that duplicates the prefix of one that exists.

## 13. A rewrite must return the same rows
State the check before the user runs the new query. Compare row counts, then a checksum of an ordered key column, or run `EXCEPT` both ways on a copy. A faster query that returns different rows is a bug.

## 14. A large gap between estimated and actual rows means stale statistics
If the plan estimates 40 rows and returns 900,000, the planner picked the wrong join or scan. Run the engine's ANALYZE (or its statistics refresh) on the table, then re-read the plan. Do not add a hint until the statistics are fixed.

## 15. LIMIT changes the result, so ask before adding it
Adding LIMIT to a query with ORDER BY is safe only if the caller wants a page or the top N. If the caller needs every row, a LIMIT silently drops data. Ask, then add it with a comment saying why.

## 16. Measure on data that looks like production
A query on 1,000 rows runs fast on any plan. Compare the plan on a copy with production-sized row counts, or on the replica, with the same parameters. Use three runs and the median.

## 17. Read the lint output, do not paste it
The checker finds patterns. It cannot see the plan. Use its findings to point at lines, then confirm each one against the plan before saying it is a cause.

## 18. Keep one query to one answer
If the user pastes three slow queries, answer each one with its own section, then the order to fix them. Do not merge them into one rewrite.

## 19. Name the trade-off of every change
A new index costs writes and space. A rewrite can change a join type or a null result. A statistics refresh can change plans for other queries. Write the trade-off in the same line as the change.

## 20. Say expected, not measured
Until the reader has run the verification step, the speedup is a prediction. Write "expected to cut the scan from 2.1M rows to about 300 rows" and never "this is 10 times faster".

## When not to act
- The statement is a write (INSERT, UPDATE, DELETE, MERGE, DDL). Analyse the SELECT part only, if there is one, and say that the write path needs a separate review.
- There is no plan and no way to get one (no database access, no EXPLAIN output). Give the lint result and the causes that can be seen in the text, and ask for the plan before proposing indexes.
- The query is an analytics or reporting job that is meant to scan a whole table once a day. Say so and check only the join and sort shape.
- The engine is not known and the query uses engine-specific syntax. Ask which engine before rewriting.
- The index belongs to a DBA who owns the schema. Write the proposal for their review and do not claim it is ready to run.
- The user asks for a schema redesign to fix one query. Propose the smallest index or rewrite first, and list the redesign as a separate option with its cost.

## What to return
- The answer in the output spec order.
- The lint score for the original and for the rewrite, for example "Lint: 29/100 before, 100/100 after".
- The exact EXPLAIN commands to run, and what to compare.
- One line naming the main cause, with the plan node or line that shows it.
- The list of checks that could not be made without the plan or the schema, and the exact input that would make them.
- Any statement the user should not run against production, with the reason.

## References
- `references/anti-patterns.md`: the full list of query patterns that cause slow plans, each with a before and after rewrite.
- `references/explain-reading.md`: how to read EXPLAIN output for PostgreSQL, MySQL and SQLite, and what the common nodes mean.
- `references/index-design.md`: column order rules, covering indexes, partial indexes and the write cost checklist.
- `scripts/sql_lint.py`: dependency-free static lint. Run `python -I scripts/sql_lint.py query.sql`. Samples are in `scripts/examples/`.
