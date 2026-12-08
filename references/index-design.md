# Index design for slow queries

An index is proposed only after the plan shows a scan or a sort that it would remove. Write the query first, then the index that serves it, then the write cost.

## Column order rules

For `WHERE a = ? AND b = ? AND c > ? ORDER BY d`:

1. Equality columns first, in any order among themselves: `(a, b)`.
2. The range column next: `(a, b, c)`.
3. Sort columns last, with the direction the ORDER BY uses: `(a, b, c, d)`. If the range column comes before the sort, the engine cannot use the index for the sort. In that case the sort column goes right after the equality columns, and the range becomes a filter: `(a, b, d)`.
4. Columns in SELECT that are not in the filter or sort can go in an INCLUDE clause (PostgreSQL, SQL Server) to make the index covering without widening the key.

Example:
```sql
-- Query
SELECT id, status, total FROM orders
WHERE customer_id = ? AND status = 'open'
ORDER BY created_at DESC
LIMIT 20;

-- Proposed (PostgreSQL)
CREATE INDEX CONCURRENTLY idx_orders_customer_status_created
  ON orders (customer_id, status, created_at DESC)
  INCLUDE (id, total);
```
`CONCURRENTLY` avoids locking writes while the index builds. It cannot run inside a transaction block.

## Selectivity

An index helps when the predicate keeps a small share of rows. An index on a boolean column with 50 percent true rarely helps. A partial index covers the small share:

```sql
CREATE INDEX idx_orders_open ON orders (customer_id, created_at)
  WHERE status = 'open';
```
The query must repeat the same predicate (`status = 'open'`) for the planner to use it.

## Functional indexes

Use an expression index only when the query cannot be rewritten to a range or a stored column:
```sql
CREATE INDEX idx_users_email_lower ON users (LOWER(email));
```
Then the query must use `LOWER(email) = ?` exactly. A different expression does not match.

## Covering indexes

A covering index holds every column the query reads, so the engine does not visit the table. Check the plan for "Index Only Scan" (PostgreSQL) or `Using index` (MySQL). Index-only scans need the visibility map to be up to date, so run VACUUM on heavily updated tables.

## Write cost checklist

Before proposing an index, state:
- Which writes touch the indexed columns (INSERT always does; UPDATE only when the key changes).
- Expected write rate (rows per minute) if known. Ask if not.
- Size: estimate with the table size and the number of key columns. Name the order of magnitude.
- Whether an existing index already covers the same leading columns. If so, extend it or drop the old one after checking other queries.

Rule of thumb for the answer: one new index per slow query, at most three for one query, and a note when the table is write-heavy.

## Duplicates and unused indexes

Look for these before adding:
- An index whose columns are a prefix of another index. The longer one can replace it.
- An index no query uses. PostgreSQL: `pg_stat_user_indexes` with `idx_scan = 0` over a long window. MySQL: `sys.schema_unused_indexes`. Only suggest a drop after the window is long enough to include month-end jobs.

## Statistics before indexes

If the plan estimate is far from the actual row count, the planner may ignore a good index. Run ANALYZE (PostgreSQL), ANALYZE TABLE (MySQL), or the statistics update in the engine, then re-run EXPLAIN. Raise the statistics target on a skewed column only after the simpler fix fails.

## Verification after creating an index

1. Run `EXPLAIN` on the same query and parameters. The index name should appear.
2. Run `EXPLAIN (ANALYZE, BUFFERS)` on a copy with production-sized data, read-only SELECT only.
3. Compare rows read and wall time over three runs.
4. Check `pg_stat_user_indexes` (or the engine's equivalent) a day later to confirm the index is used.
