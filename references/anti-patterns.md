# Query anti-patterns and rewrites

Each entry gives the symptom in the plan, the pattern in the SQL, and a rewrite that returns the same rows. Check the engine before copying syntax.

## 1. Function on an indexed column in a predicate

Symptom: a Seq Scan or Full Scan on a table that has an index on the filtered column.

Before:
```sql
SELECT id, total FROM orders WHERE DATE(created_at) = '2026-03-14';
```
After:
```sql
SELECT id, total FROM orders
WHERE created_at >= '2026-03-14' AND created_at < '2026-03-15';
```
Notes: the range must match the column type. For timestamps with time zones, compare in the zone the business uses. Expression indexes (PostgreSQL `CREATE INDEX ON orders ((DATE(created_at)))`) are an alternative when the rewrite is not possible, but they still cost writes.

Common offenders: `LOWER(email) = ?` (use a case-insensitive collation or store the lower-case value), `CAST(id AS TEXT) = ?` (compare with the typed value), `YEAR(col)`, `MONTH(col)`, `TRIM(col)`, `COALESCE(col, 0) = ?` (write `col = ? OR (col IS NULL AND ? = 0)` only if the NULL case matters).

## 2. Arithmetic on a column

Before: `WHERE price * 1.2 > 500`
After: `WHERE price > 500 / 1.2`

The rewrite moves the arithmetic to the constant side. Check the rounding: integer division can change the result. Cast the constant to the column type.

## 3. Leading wildcard in LIKE

Before: `WHERE title LIKE '%invoice%'`

Options, in order of preference:
1. If the search is for a prefix, use `LIKE 'invoice%'`.
2. Use a full-text index (PostgreSQL `tsvector` with GIN, MySQL `FULLTEXT`, SQL Server full-text catalog).
3. Use a trigram index (PostgreSQL `pg_trgm` with a GIN or GiST index) for substring search with typos.

A trigram index makes `LIKE '%x%'` indexable, but it is large and slows writes. Say so.

## 4. OR across different columns

Before:
```sql
SELECT id FROM users WHERE email = ? OR phone = ?;
```
After:
```sql
SELECT id FROM users WHERE email = ?
UNION
SELECT id FROM users WHERE phone = ?;
```
Notes: UNION removes the row returned by both branches. If the two columns cannot match the same row, UNION ALL is faster. OR on the same column (`status = 'a' OR status = 'b'`) becomes `IN ('a', 'b')`, which the engine handles without a rewrite.

## 5. SELECT *

Symptom: the plan shows an index scan followed by a heap fetch for every row, or the index-only scan is missing.

Before: `SELECT * FROM orders WHERE customer_id = ?`
After: `SELECT id, status, total, created_at FROM orders WHERE customer_id = ?`

With a covering index on `(customer_id) INCLUDE (id, status, total, created_at)` (PostgreSQL) or `(customer_id, id, status, total, created_at)` (MySQL InnoDB, where the primary key is already included), the engine can answer from the index alone.

## 6. NOT IN with a subquery

Before:
```sql
SELECT id FROM orders WHERE customer_id NOT IN (SELECT id FROM blocked_customers);
```
After:
```sql
SELECT o.id FROM orders o
WHERE NOT EXISTS (SELECT 1 FROM blocked_customers b WHERE b.id = o.customer_id);
```
Notes: if `blocked_customers.id` can be NULL, the NOT IN form returns no rows. The NOT EXISTS form does not have this problem. Confirm the column is NOT NULL before saying the results are equal, or say they differ on NULL.

## 7. Implicit cross join

Before: `FROM orders o, customers c WHERE o.customer_id = c.id`
After: `FROM orders o JOIN customers c ON c.id = o.customer_id`

The result is the same. The explicit JOIN makes the condition visible, and a missing condition becomes a syntax-level problem instead of a silent Cartesian product.

## 8. ORDER BY without LIMIT on a page

Symptom: a Sort node over all matching rows, with the application showing the first 20.

Before: `SELECT id, created_at FROM events WHERE tenant_id = ? ORDER BY created_at DESC`
After: `SELECT id, created_at FROM events WHERE tenant_id = ? ORDER BY created_at DESC LIMIT 20`
Plus an index `(tenant_id, created_at DESC)` so the engine reads the newest rows first and stops.

For paging past the first page, use keyset paging (`WHERE created_at < ? ORDER BY created_at DESC LIMIT 20`) rather than OFFSET, which still reads every skipped row.

## 9. N+1 queries from application code

Symptom: the same query runs many times per request, with only a parameter changing. The database is fast per call and slow in total.

Before (pseudo-code):
```
orders = query("SELECT id, customer_id FROM orders WHERE day = ?", day)
for o in orders:
    c = query("SELECT name FROM customers WHERE id = ?", o.customer_id)
```
After:
```
orders = query("SELECT id, customer_id FROM orders WHERE day = ?", day)
ids = unique(o.customer_id for o in orders)
names = query("SELECT id, name FROM customers WHERE id IN (...)", ids)
```
Or one join: `SELECT o.id, c.name FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.day = ?`.

Check the ORM setting for eager loading (`select_related`, `include`, `joinedload`, `Include`) before writing raw SQL.

## 10. DISTINCT used to hide a bad join

Symptom: DISTINCT on a large result, usually after a join that multiplies rows.

Fix the join. Find the one-to-many relation that multiplies the rows, then filter it with EXISTS or aggregate it first. DISTINCT on the final result only hides the duplication and costs a sort or hash.

## 11. Correlated subquery in the SELECT list

Symptom: a SubPlan or a nested loop that runs once per output row.

Before: `SELECT o.id, (SELECT COUNT(*) FROM items i WHERE i.order_id = o.id) FROM orders o`
After: `SELECT o.id, COALESCE(x.n, 0) FROM orders o LEFT JOIN (SELECT order_id, COUNT(*) AS n FROM items GROUP BY order_id) x ON x.order_id = o.id`

The grouped derived table is computed once. Check the plan: the join should be a hash or merge join on large inputs.

## 12. Large OFFSET for deep paging

Symptom: each later page is slower than the first.

Use keyset paging on a unique, indexed sort key. Return the last key of the page, and ask for rows after it.

## 13. Implicit type conversion on the filter

Symptom: an index on a text or integer column is not used because the parameter type differs.

Before: `WHERE account_no = 12345` when `account_no` is VARCHAR (MySQL converts the column for each row).
After: `WHERE account_no = '12345'`

Check the parameter type in the driver. A mismatch is often invisible in the SQL text.

## 14. Unbounded IN lists

Symptom: a plan with a huge list in the IN clause, or a parse time that dominates.

Use a temporary table or a join to a VALUES list for more than a few hundred values. Check the engine's limit on parameters.

## 15. Missing index on a foreign key used for joins

Symptom: a join on a child table with a Seq Scan on the child, even though the parent lookup is indexed.

Add an index on the foreign key column of the child. Most engines do not index foreign keys automatically (PostgreSQL does not, MySQL InnoDB does).
