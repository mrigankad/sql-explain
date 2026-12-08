<p align="center"><img src="assets/logo.png" width="88" alt="sql-explain logo"></p>
<h1 align="center">sql-explain</h1>
<p align="center">Explains a slow SQL query in plain words, finds why it is slow, and proposes indexes and a rewrite you can verify.</p>
<p align="center"><a href="https://github.com/mrigankad/sql-explain/releases"><img src="https://img.shields.io/github/v/release/mrigankad/sql-explain?color=111111&label=release" alt="release"></a> <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111111" alt="MIT"></a> <img src="https://img.shields.io/badge/python-3.8%2B-111111?logo=python&logoColor=white" alt="python"> <img src="https://img.shields.io/badge/Claude%20Code-skill-111111?logo=anthropic&logoColor=white" alt="Claude Code skill"></p>
<p align="center"><img src="assets/hero.png" alt="sql-explain"></p>
## What it does
Explains a slow SQL query in plain words, finds why it is slow (scans, sorts, N+1, functions on indexed columns, OR chains, SELECT *), and proposes indexes, a rewrite and an EXPLAIN check before and after. Runs a static lint on a .sql file that reports SELECT *, leading-wildcard LIKE, functions on columns, NOT IN with a subquery, ORDER BY without LIMIT and implicit cross joins, with line numbers. Use when someone says "why is this query slow", "explain this query", "EXPLAIN output", "optimise this SQL", "add an index for", "N+1 queries", or pastes a slow query with its schema.

## How it works
1. **Read the query in plain words.** Write one sentence: what it returns, from which tables, filtered by what, in what order, and how many rows come back.
2. **Get the plan.** If the user has EXPLAIN output, use it. If not, ask them to run `EXPLAIN` (not ANALYZE) on the SELECT and paste the result. Use `EXPLAIN ANALYZE` only on a read-only SELECT, on a copy or a replica, when they agree.
3. **Name each node.** For every scan, join, sort and aggregate in the plan, write its row estimate and whether it is expected. Flag the largest estimated cost or the largest actual time.
4. **Match the causes.** Go through the list in `references/anti-patterns.md`. Mark each one present, absent or unknown, with the line that shows it.
5. **Check the N+1 pattern.** If the query is called in a loop by application code, look for the loop in the calling code and count the calls per request.
6. **Propose indexes.** Use the column order rules in `references/index-design.md`. Give at most three indexes. Say what each one costs on writes.
7. **Rewrite the query.** Keep the result the same. Use the rewrite patterns in `references/anti-patterns.md`.
8. **Write the verification.** Give the exact EXPLAIN commands for before and after, what to compare (scan type, rows, sort, time), and the equivalence check.
9. **Check and fix.** Run `python -I scripts/sql_lint.py query.sql` on the original and on the rewrite. Fix every FAIL in the rewrite. Re-run until the rewrite has no FAIL and the lint score is at least 90, or state which WARN is kept and why. Then return the answer.

## Install
```sh
git clone https://github.com/mrigankad/sql-explain ~/.claude/skills/sql-explain
```
Restart Claude Code, then ask for it by name or run `/sql-explain`.

## Check the output
Every run ends with a checker pass. You can also run it yourself, no dependencies:
```sh
python scripts/sql_lint.py scripts/examples/clean_report.sql
```

## The rules (20)
| # | Rule |
|---|---|
| 1 | Say what the query does before saying why it is slow |
| 2 | Read the plan, do not guess from the text |
| 3 | A sequential scan is a suspect, not a verdict |
| 4 | Find the sort and ask whether an index can supply it |
| 5 | A function on an indexed column blocks the index |
| 6 | A leading wildcard cannot use a B-tree index |
| 7 | OR across different columns often forces a scan |
| 8 | SELECT * reads columns the plan did not need |
| 9 | NOT IN with a subquery has two problems |
| 10 | An N+1 pattern is one query per row |
| 11 | Put equality columns first in a composite index |
| 12 | A wide index is a write tax |
| 13 | A rewrite must return the same rows |
| 14 | A large gap between estimated and actual rows means stale statistics |
| 15 | LIMIT changes the result, so ask before adding it |
| 16 | Measure on data that looks like production |
| 17 | Read the lint output, do not paste it |
| 18 | Keep one query to one answer |
| 19 | Name the trade-off of every change |
| 20 | Say expected, not measured |

Full rules with examples are in [SKILL.md](SKILL.md).

## Repo layout
| Path | What |
|---|---|
| `SKILL.md` | the skill Claude loads |
| `references/anti-patterns.md` | anti patterns |
| `references/explain-reading.md` | explain reading |
| `references/index-design.md` | index design |
| `scripts/sql_lint.py` | output checker |

## Part of a set
One of a family of Claude Code skills that ship with a checker and a designed README. See also [humanize](https://github.com/mrigankad/humanize).

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md).

## License
[MIT](LICENSE)
