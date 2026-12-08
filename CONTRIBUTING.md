# Contributing

## Adding a lint check
1. Add the check name and severity to `CHECKS` in `scripts/sql_lint.py`.
2. Write a regex or a scope-aware test in `lint()`. Run it on comment-stripped, string-blanked text so comments and literals do not match.
3. Add one line for it to the rules in `SKILL.md` and, if it is a new cause, to `references/anti-patterns.md` with a before and after.
4. Check the sample files still give the expected score:
   ```sh
   python -I scripts/sql_lint.py scripts/examples/slow_report.sql
   python -I scripts/sql_lint.py scripts/examples/clean_report.sql
   ```
   The clean sample must score 100. The slow sample must keep its FAIL lines.

## Known limits
- The lint is text-based. It does not parse every dialect, so a false positive is possible on unusual syntax. Report it with the smallest query that shows it.
- Scope detection uses parentheses, not a full parser.

## Style
Plain words. No em or en dashes. Examples use illustrative table names, never client schemas.
