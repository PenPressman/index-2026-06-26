# Idea

**Name:** llms.txt Linter
**One-line description:** A zero-dependency CLI that validates an `llms.txt` file against the llmstxt.org spec and reports structural problems with line numbers.
**Why it's interesting:** `llms.txt` — a curated, LLM-friendly index file that sites publish at their root so models can find the right content — has rapidly become a de-facto standard, and projects are adding them without any way to check the format is correct; a tiny linter fills that gap.
**Track:** serious
**Suggested stack:** Python CLI (stdlib only, single file)
**Latin word:** index
**Latin meaning:** index / pointer

## Scope notes (for the build session)

Parse a Markdown `llms.txt` and check the spec's required shape:
- Exactly one H1 title (`# Name`) as the first content line.
- An optional blockquote summary (`> ...`) immediately after the title.
- Zero or more free-text/list detail lines before the first section.
- `##` section headers, each containing a list of links in the
  `- [name](url): optional notes` form.
- A recognized optional `## Optional` section (links there may be skipped
  by consumers).

Emit findings as `line:col level message` (errors vs. warnings), exit
non-zero on any error. Add `--strict` to promote warnings to errors and a
`--json` output mode. Keep it well under a few hundred lines.
