#!/usr/bin/env python3
"""Lint .sql files for patterns that usually make a query slow.

Usage:
    python sql_lint.py query.sql [more.sql ...]

Checks (severity in brackets):
    select_star            [WARN] SELECT * or table.* in a select list
    leading_wildcard_like  [WARN] LIKE '%text': a B-tree index cannot be used
    function_on_column     [FAIL] function wrapped around a column in a predicate
    arithmetic_on_column   [WARN] column +/- constant compared in a predicate
    not_in_subquery        [FAIL] NOT IN (SELECT ...): NULL rules and a slow anti-join
    order_without_limit    [WARN] ORDER BY in a select with no LIMIT, TOP or FETCH
    implicit_cross_join    [FAIL] comma-separated tables in FROM with no join condition

Each check prints OK, WARN or FAIL with line numbers. Score is
(OK + 0.5 * WARN) / 7 * 100 per file. Comments and string contents are
ignored. The exit code is always 0; read the FAIL and WARN lines.
"""
import argparse
import re
import sys

CHECKS = [
    ("select_star", "WARN"),
    ("leading_wildcard_like", "WARN"),
    ("function_on_column", "FAIL"),
    ("arithmetic_on_column", "WARN"),
    ("not_in_subquery", "FAIL"),
    ("order_without_limit", "WARN"),
    ("implicit_cross_join", "FAIL"),
]

FUNCS = (r"LOWER|UPPER|TRIM|LTRIM|RTRIM|SUBSTR|SUBSTRING|CAST|CONVERT|COALESCE|"
         r"IFNULL|DATE|DATE_TRUNC|DATE_FORMAT|TO_CHAR|TO_DATE|YEAR|MONTH|DAY|"
         r"ABS|ROUND|LENGTH|CONCAT|REPLACE|UNIX_TIMESTAMP|FROM_UNIXTIME")
RE_FUNC_COL = re.compile(
    r"\b(?:%s)\s*\(\s*[A-Za-z_][\w.]*\s*(?:,[^()]*)?\)\s*"
    r"(?:=|<>|!=|<=|>=|<|>|\bLIKE\b|\bIN\b|\bBETWEEN\b|\bIS\b)" % FUNCS, re.I)
RE_EXTRACT = re.compile(
    r"\bEXTRACT\s*\([^()]*\bFROM\s+[A-Za-z_][\w.]*\s*\)\s*"
    r"(?:=|<>|!=|<=|>=|<|>|\bIN\b|\bBETWEEN\b)", re.I)
RE_ARITH = re.compile(
    r"\b[A-Za-z_][\w.]*\s*[-+*/]\s*\d+(?:\.\d+)?\s*(?:=|<>|!=|<=|>=|<|>)")
RE_STAR = re.compile(r"\bSELECT\s+(?:DISTINCT\s+)?\*|,\s*[A-Za-z_]\w*\.\*", re.I)
RE_LIKE = re.compile(r"\bI?LIKE\s+'%", re.I)
RE_NOT_IN = re.compile(r"\bNOT\s+IN\s*\(\s*SELECT\b", re.I)
RE_SELECT = re.compile(r"\bSELECT\b", re.I)
RE_ORDER = re.compile(r"\bORDER\s+BY\b", re.I)
RE_LIMIT = re.compile(r"\b(?:LIMIT|TOP|FETCH|ROWNUM|OFFSET)\b", re.I)
RE_FROM = re.compile(r"\bFROM\b", re.I)
RE_FROM_END = re.compile(
    r"\b(?:WHERE|GROUP\s+BY|ORDER\s+BY|HAVING|LIMIT|UNION|INTERSECT|EXCEPT|"
    r"WINDOW|FETCH|OFFSET)\b", re.I)


def strip_comments(text):
    """Blank out -- and /* */ comments, keeping newlines so line numbers hold."""
    out = []
    i, n, quote = 0, len(text), None
    while i < n:
        c = text[i]
        if quote:
            out.append(c)
            if c == quote:
                if i + 1 < n and text[i + 1] == quote:
                    out.append(text[i + 1])
                    i += 2
                    continue
                quote = None
            i += 1
        elif c in ("'", '"'):
            quote = c
            out.append(c)
            i += 1
        elif text.startswith("--", i):
            j = text.find("\n", i)
            j = n if j == -1 else j
            out.append(" " * (j - i))
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j == -1 else j + 2
            out.append(re.sub(r"[^\n]", " ", text[i:j]))
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out)


def blank_strings(text):
    """Blank string literal contents, keeping the quotes and newlines."""
    def repl(m):
        inner = re.sub(r"[^\n]", " ", m.group(0)[1:-1])
        return "'" + inner + "'"
    return re.sub(r"'(?:[^']|'')*'", repl, text)


def depth0_mask(s):
    """Replace everything inside parentheses with spaces, same length as s."""
    out, depth = [], 0
    for ch in s:
        if ch == "(":
            out.append(" ")
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
            out.append(" ")
        else:
            out.append(ch if depth == 0 else " ")
    return "".join(out)


def scope_from(code, start):
    """Text of one SELECT scope: from start until an unmatched ')' or ';'."""
    depth, i = 0, start
    while i < len(code):
        ch = code[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                break
            depth -= 1
        elif ch == ";" and depth == 0:
            break
        i += 1
    return code[start:i]


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def lint(text):
    code = blank_strings(strip_comments(text))
    nocomment = strip_comments(text)
    found = {name: [] for name, _ in CHECKS}

    for m in RE_STAR.finditer(code):
        found["select_star"].append((line_of(code, m.start()),
                                     "SELECT * pulls every column; list the ones used"))

    for m in RE_LIKE.finditer(nocomment):
        found["leading_wildcard_like"].append((line_of(code, m.start()),
                                               "leading % in LIKE; use a trailing wildcard or a search index"))

    for m in list(RE_FUNC_COL.finditer(code)) + list(RE_EXTRACT.finditer(code)):
        found["function_on_column"].append((line_of(code, m.start()),
                                            "function on a column hides it from the index; compare a range instead"))

    for m in RE_ARITH.finditer(code):
        found["arithmetic_on_column"].append((line_of(code, m.start()),
                                              "arithmetic on a column blocks the index; move it to the other side"))

    for m in RE_NOT_IN.finditer(code):
        found["not_in_subquery"].append((line_of(code, m.start()),
                                         "NOT IN (subquery) returns no rows if any value is NULL; use NOT EXISTS"))

    for m in RE_SELECT.finditer(code):
        scope = scope_from(code, m.start())
        mask = depth0_mask(scope)
        if RE_ORDER.search(mask) and not RE_LIMIT.search(mask):
            found["order_without_limit"].append((line_of(code, m.start()),
                                                 "ORDER BY without LIMIT sorts every row; add LIMIT if a page is enough"))
        f = RE_FROM.search(mask)
        if f:
            end = RE_FROM_END.search(mask, f.end())
            seg = mask[f.end(): end.start() if end else len(mask)]
            if "," in seg:
                pos = m.start() + f.end() + seg.index(",")
                found["implicit_cross_join"].append((line_of(code, pos),
                                                     "comma in FROM is a cross join unless WHERE joins them; use JOIN ... ON"))

    return found


def report(path, text):
    print("== %s" % path)
    found = lint(text)
    ok = warn = fail = 0
    for name, sev in CHECKS:
        items = sorted(set(found[name]))
        if not items:
            ok += 1
            print("OK    %s" % name)
            continue
        if sev == "FAIL":
            fail += 1
        else:
            warn += 1
        for line, msg in items:
            print("%-5s %s line %d: %s" % (sev, name, line, msg))
    score = round((ok + 0.5 * warn) / len(CHECKS) * 100)
    print("Summary: %d OK, %d WARN, %d FAIL" % (ok, warn, fail))
    print("Score: %d/100" % score)
    return score


def main(argv=None):
    ap = argparse.ArgumentParser(description="Lint .sql files for slow-query patterns.")
    ap.add_argument("files", nargs="+", help="one or more .sql files")
    args = ap.parse_args(argv)
    for path in args.files:
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError as exc:
            print("FAIL  cannot read %s: %s" % (path, exc))
            print("Score: 0/100")
            continue
        report(path, text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
