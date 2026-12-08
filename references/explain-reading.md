# Reading EXPLAIN output

Use plain `EXPLAIN` first. Use `ANALYZE` only on a read-only SELECT, on a copy or replica, because it runs the statement and reports real timings and row counts.

## Commands by engine

| Engine | Plan only | Plan with run-time numbers | Machine-readable |
|---|---|---|---|
| PostgreSQL | `EXPLAIN SELECT ...` | `EXPLAIN (ANALYZE, BUFFERS) SELECT ...` | `EXPLAIN (FORMAT JSON) ...` |
| MySQL 8 | `EXPLAIN SELECT ...` | `EXPLAIN ANALYZE SELECT ...` | `EXPLAIN FORMAT=JSON SELECT ...` |
| SQLite | `EXPLAIN QUERY PLAN SELECT ...` | none (time it outside) | none |
| SQL Server | `SET SHOWPLAN_XML ON` then run | `SET STATISTICS IO, TIME ON` | the XML plan |

For a write, `EXPLAIN` without ANALYZE is safe, because the engine does not run it. Do not run `EXPLAIN ANALYZE` on a write. Some engines run it.

## PostgreSQL node names

| Node | Meaning | When it is a problem |
|---|---|---|
| Seq Scan | reads the whole table | large table, filter keeps few rows |
| Index Scan | seeks the index, then fetches each row from the table | many rows fetched in random order |
| Index Only Scan | answers from the index | good; if Heap Fetches is high, run VACUUM |
| Bitmap Heap Scan | collects matching pages, then reads them | fine for medium result sets |
| Filter / Rows Removed by Filter | predicate applied after the scan | high removed count means the index does not cover the filter |
| Sort (with Sort Method) | sorts rows | "external merge" means it spilled to disk |
| Incremental Sort | sorts only the tail when the index gives the head | usually fine |
| Nested Loop | for each outer row, run the inner side | fine for small outer side; bad when the outer side is large |
| Hash Join | build a hash table of one side | fine; watch Batches above 1 (memory spill) |
| Merge Join | walk two sorted inputs | fine when both sides are sorted or indexed |
| HashAggregate / GroupAggregate | GROUP BY | large input with no index on the group key |
| SubPlan | a correlated subquery run per row | often a rewrite target (see anti-patterns) |
| Limit | stops after N rows | good, when the input is sorted by an index |

With ANALYZE, compare `rows=` (the estimate) with `actual rows=`. A factor of 10 or more means the statistics are stale or the predicate is correlated across columns. Run ANALYZE on the table first.

`loops=` on an inner node multiplies the cost. An inner Index Scan with `loops=200000` is the N+1 pattern seen in the database.

## MySQL node names

- `type`: `ALL` is a full table scan; `index` is a full index scan; `range`, `ref`, `eq_ref`, `const` are seeks. `ALL` on a large table is the first suspect.
- `key`: the index chosen. NULL means no index.
- `rows`: estimated rows read. Multiply by the number of loops in a join.
- `Extra`: `Using filesort` means a sort, `Using temporary` means a temporary table, `Using where` means a filter after the read, `Using index` means a covering index (good).

## SQLite

`EXPLAIN QUERY PLAN` prints lines such as `SCAN orders` (a full scan) and `SEARCH orders USING INDEX idx_orders_customer (customer_id=?)` (a seek). `USE TEMP B-TREE FOR ORDER BY` means a sort. Run `ANALYZE` after large data changes so the planner has counts.

## Reading the plan in order

1. Find the most expensive node: the largest actual time, or the largest estimated cost.
2. Check whether its rows match the estimate.
3. Ask what the node is reading and what filter it applies.
4. Ask whether an index could seek instead of scan, or supply the sort.
5. Check for nodes that run many times (loops, or SubPlan).
6. Write the finding with the node name and the number, not the feeling.

## Before and after evidence to record

- Plan node names for the slow step, before and after.
- Rows read and rows returned, before and after.
- Sort method and whether it spilled, before and after.
- Wall time over three runs (median), on the same data size and the same parameters.
- Buffers or logical reads, when the engine reports them.

A change that cuts rows read but leaves the time flat is still worth noting. The time may be dominated by a network round trip or by the application loop.
