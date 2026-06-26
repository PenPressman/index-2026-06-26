# llms.txt Linter

A zero-dependency command-line tool that checks an [`llms.txt`](https://llmstxt.org)
file for structural problems and reports them as `line:col level message`.

`llms.txt` is a Markdown index file that sites publish at their root so language
models can find the right documentation. The format is simple but unforgiving:
one H1 title, an optional summary blockquote, then `##` sections of `- [name](url)`
links. This linter catches the mistakes people make when writing one by hand —
missing or duplicate titles, content before the title, malformed links, empty
URLs, sections with no links, and headings deeper than the spec allows.

## What it checks

| Code | Level | Meaning |
|------|-------|---------|
| E001 | error | Missing H1 title (or empty file) |
| E002 | error | Content appears before the H1 title |
| E003 | error | More than one H1 title |
| E004 | error | H1 title text is empty |
| E005 | error | An `##` section heading has no text |
| E006 | error | A link has an empty URL |
| E007 | error | A list item looks like a link but is malformed |
| W001 | warning | The summary blockquote is empty |
| W002 | warning | A blockquote is not the summary directly under the title |
| W003 | warning | A heading is deeper than `##` |
| W004 | warning | A list item inside a section is not a link |
| W005 | warning | A link has empty text |
| W006 | warning | A section contains no links (the `Optional` section is exempt) |
| W007 | warning | A link URL contains whitespace |

## Requirements

Python 3.7+ (standard library only — nothing to install).

## How to run

Lint a file:

```sh
python3 llmstxt_lint.py example.llms.txt
```

Lint the file you are publishing at your site root:

```sh
python3 llmstxt_lint.py path/to/llms.txt
```

Read from standard input:

```sh
curl -s https://example.com/llms.txt | python3 llmstxt_lint.py -
```

Useful flags:

- `--strict` — treat every warning as an error (exit non-zero if any warning).
- `--json` — emit findings as JSON for editors and CI.

Multiple files can be passed at once; the filename is then prefixed to each
finding.

## What "working correctly" looks like

- Linting the bundled `example.llms.txt` prints `ok: no problems found` and
  exits `0`.
- Linting a file with a structural error prints one `line:col level message`
  line per problem and exits `1` (exit `2` if a file cannot be read).
- `--strict` makes a file that only has warnings exit `1` instead of `0`.

Concrete check:

```sh
python3 llmstxt_lint.py example.llms.txt; echo "exit $?"
# -> ok: no problems found
# -> exit 0
```

## Tests

```sh
python3 -m unittest test_llmstxt_lint -v
```

All 27 tests should pass. They cover each finding code, the `--strict` and
`--json` modes, stdin handling, and the CLI exit codes.
