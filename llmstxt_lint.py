#!/usr/bin/env python3
"""llms.txt linter.

Validates an ``llms.txt`` file against the structure described at
https://llmstxt.org and reports problems as ``line:col level message``.

The expected shape of an ``llms.txt`` file is:

    # Title                     <- exactly one H1, first content line
    > Short summary blockquote  <- optional, right after the title
    Free-text / list details    <- optional, before the first section
    ## Section                  <- zero or more H2 sections...
    - [name](url): notes        <-   ...each a list of links
    ## Optional                 <- a section whose links may be skipped

No third-party dependencies; standard library only.
"""

import argparse
import json
import re
import sys
from types import SimpleNamespace

HEADING_RE = re.compile(r"^(#{1,6})(?:[ \t]+(.*?))?[ \t]*$")
BLOCKQUOTE_RE = re.compile(r"^>[ \t]?(.*)$")
LIST_RE = re.compile(r"^([ \t]*)([-*+])[ \t]+(.*\S)[ \t]*$")
# A link list item: [text](url) optionally followed by ": notes".
LINK_RE = re.compile(r"^\[([^\]]*)\]\([ \t]*([^)]*?)[ \t]*\)[ \t]*(?::[ \t]*(.*\S))?[ \t]*$")

# Section heading text (case-insensitive) that marks the optional section.
OPTIONAL_NAMES = {"optional"}


def _finding(line, col, level, code, message):
    return SimpleNamespace(line=line, col=col, level=level, code=code, message=message)


def _classify(text):
    """Turn raw text into a flat list of typed tokens, one per line."""
    tokens = []
    in_fence = False
    for lineno, raw in enumerate(text.split("\n"), start=1):
        line = raw.rstrip("\n")
        stripped = line.strip()

        # Fenced code blocks: toggle, and treat their bodies as plain text so a
        # "# comment" inside a fence is not mistaken for a heading.
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            tokens.append(SimpleNamespace(line=lineno, type="text", col=1, raw=line))
            continue
        if in_fence:
            tokens.append(SimpleNamespace(line=lineno, type="text", col=1, raw=line))
            continue
        if not stripped:
            tokens.append(SimpleNamespace(line=lineno, type="blank", col=1, raw=line))
            continue

        h = HEADING_RE.match(line)
        if h:
            tokens.append(SimpleNamespace(
                line=lineno, type="heading", col=1, raw=line,
                level=len(h.group(1)), htext=(h.group(2) or "").strip()))
            continue

        bq = BLOCKQUOTE_RE.match(line)
        if bq:
            tokens.append(SimpleNamespace(
                line=lineno, type="blockquote", col=1, raw=line,
                qtext=bq.group(1).strip()))
            continue

        li = LIST_RE.match(line)
        if li:
            content = li.group(3).strip()
            col = len(li.group(1)) + len(li.group(2)) + 2  # start of content (1-based)
            lm = LINK_RE.match(content)
            if lm:
                tokens.append(SimpleNamespace(
                    line=lineno, type="link", col=col, raw=line,
                    name=lm.group(1).strip(), url=(lm.group(2) or "").strip(),
                    notes=(lm.group(3) or "").strip()))
            else:
                malformed = content.startswith("[") or "](" in content
                tokens.append(SimpleNamespace(
                    line=lineno, type="listitem", col=col, raw=line,
                    malformed=malformed))
            continue

        tokens.append(SimpleNamespace(line=lineno, type="text", col=1, raw=line))
    return tokens


def lint(text):
    """Return a list of findings for the given llms.txt text."""
    tokens = _classify(text)
    findings = []

    content = [t for t in tokens if t.type != "blank"]
    headings = [t for t in tokens if t.type == "heading"]
    h1s = [t for t in headings if t.level == 1]

    # --- Title (H1) -------------------------------------------------------
    if not content:
        findings.append(_finding(1, 1, "error", "E001", "file is empty; expected an H1 title"))
        return _sorted(findings)

    if not h1s:
        findings.append(_finding(content[0].line, 1, "error", "E001",
                                 "missing H1 title (a `# Name` line)"))
    else:
        first_h1 = h1s[0]
        if content[0] is not first_h1 and content[0].line < first_h1.line:
            findings.append(_finding(content[0].line, content[0].col, "error", "E002",
                                     "content appears before the H1 title"))
        for extra in h1s[1:]:
            findings.append(_finding(extra.line, 1, "error", "E003",
                                     "multiple H1 titles; only one is allowed"))
        for h in h1s:
            if not h.htext:
                findings.append(_finding(h.line, 1, "error", "E004", "H1 title text is empty"))

    title_line = h1s[0].line if h1s else (content[0].line - 1)

    # --- Summary blockquote ----------------------------------------------
    # The summary is the run of blockquote lines immediately after the title.
    summary_tokens = set()
    after_title = [t for t in tokens if t.line > title_line]
    idx = 0
    while idx < len(after_title) and after_title[idx].type == "blank":
        idx += 1
    if idx < len(after_title) and after_title[idx].type == "blockquote":
        while idx < len(after_title) and after_title[idx].type == "blockquote":
            summary_tokens.add(after_title[idx].line)
            idx += 1
        summary_lines = [t for t in after_title if t.line in summary_tokens]
        if all(not t.qtext for t in summary_lines):
            findings.append(_finding(summary_lines[0].line, 1, "warning", "W001",
                                     "summary blockquote is empty"))

    for t in tokens:
        if t.type == "blockquote" and t.line not in summary_tokens:
            findings.append(_finding(t.line, 1, "warning", "W002",
                                     "blockquote is not the summary (it should sit directly "
                                     "below the title)"))

    # --- Sections and links ----------------------------------------------
    sections = []  # (heading_token, link_count)
    current = None
    for t in tokens:
        if t.type == "heading":
            if t.level == 2:
                if not t.htext:
                    findings.append(_finding(t.line, 1, "error", "E005",
                                             "H2 section heading text is empty"))
                current = SimpleNamespace(head=t, links=0)
                sections.append(current)
            elif t.level >= 3:
                findings.append(_finding(t.line, 1, "warning", "W003",
                                         "heading deeper than H2; the spec uses only H1 and H2"))
            continue

        if t.type == "link":
            _check_link(t, findings)
            if current is not None:
                current.links += 1
            continue

        if t.type == "listitem":
            if t.malformed:
                findings.append(_finding(t.line, t.col, "error", "E007",
                                         "malformed link; expected `- [name](url): optional notes`"))
            elif current is not None:
                findings.append(_finding(t.line, t.col, "warning", "W004",
                                         "list item in a section is not a link"))
            continue

    for s in sections:
        name = s.head.htext.strip().lower()
        if s.links == 0 and name not in OPTIONAL_NAMES:
            findings.append(_finding(s.head.line, 1, "warning", "W006",
                                     "section contains no links"))

    return _sorted(findings)


def _check_link(t, findings):
    if not t.url:
        findings.append(_finding(t.line, t.col, "error", "E006", "link URL is empty"))
    elif re.search(r"\s", t.url):
        findings.append(_finding(t.line, t.col, "warning", "W007", "link URL contains whitespace"))
    if not t.name:
        findings.append(_finding(t.line, t.col, "warning", "W005", "link text is empty"))


def _sorted(findings):
    return sorted(findings, key=lambda f: (f.line, f.col, f.code))


def _apply_strict(findings):
    for f in findings:
        if f.level == "warning":
            f.level = "error"
    return findings


def _format_text(path, findings):
    lines = []
    for f in findings:
        prefix = f"{path}:" if path else ""
        lines.append(f"{prefix}{f.line}:{f.col} {f.level} {f.message} ({f.code})")
    return lines


def _to_dict(path, f):
    return {"file": path, "line": f.line, "col": f.col,
            "level": f.level, "code": f.code, "message": f.message}


def run(paths, strict=False, as_json=False, out=sys.stdout, err=sys.stderr):
    """Lint each path; return process exit code."""
    results = []
    had_error = False
    read_error = False

    for path in paths:
        try:
            if path == "-":
                text = sys.stdin.read()
                label = "<stdin>"
            else:
                with open(path, "r", encoding="utf-8") as fh:
                    text = fh.read()
                label = path
        except OSError as exc:
            print(f"{path}: cannot read file: {exc.strerror or exc}", file=err)
            read_error = True
            continue

        findings = lint(text)
        if strict:
            findings = _apply_strict(findings)
        if any(f.level == "error" for f in findings):
            had_error = True
        results.append((label, findings))

    if as_json:
        payload = {
            "files": [
                {"file": label, "findings": [_to_dict(label, f) for f in findings]}
                for label, findings in results
            ],
            "errors": sum(1 for _, fs in results for f in fs if f.level == "error"),
            "warnings": sum(1 for _, fs in results for f in fs if f.level == "warning"),
        }
        print(json.dumps(payload, indent=2), file=out)
    else:
        total_findings = 0
        for label, findings in results:
            for line in _format_text(label if len(paths) > 1 else "", findings):
                print(line, file=out)
            total_findings += len(findings)
        errors = sum(1 for _, fs in results for f in fs if f.level == "error")
        warnings = sum(1 for _, fs in results for f in fs if f.level == "warning")
        if total_findings == 0:
            print("ok: no problems found", file=err)
        else:
            print(f"{errors} error(s), {warnings} warning(s)", file=err)

    if read_error:
        return 2
    return 1 if had_error else 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate an llms.txt file against the llmstxt.org structure.")
    parser.add_argument("paths", nargs="+", metavar="PATH",
                        help="llms.txt file(s) to lint, or - for stdin")
    parser.add_argument("--strict", action="store_true",
                        help="promote warnings to errors")
    parser.add_argument("--json", action="store_true", dest="as_json",
                        help="emit findings as JSON")
    args = parser.parse_args(argv)
    return run(args.paths, strict=args.strict, as_json=args.as_json)


if __name__ == "__main__":
    sys.exit(main())
