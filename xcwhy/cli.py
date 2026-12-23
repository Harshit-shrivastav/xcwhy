"""Command line interface."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional, Sequence

from . import __version__
from .diagnose import Diagnosis, diagnose_text
from .parsers import normalize
from .rules import RULES, rule as rule_by_id
from .runner import ToolMissing, run_and_capture, xcodebuild_path, xcresult_to_text

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2


class Style:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        return "\x1b[%sm%s\x1b[0m" % (code, text) if self.enabled else text

    def bold(self, text: str) -> str:
        return self._wrap("1", text)

    def red(self, text: str) -> str:
        return self._wrap("31", text)

    def green(self, text: str) -> str:
        return self._wrap("32", text)

    def yellow(self, text: str) -> str:
        return self._wrap("33", text)

    def dim(self, text: str) -> str:
        return self._wrap("2", text)


def _want_colour(disabled: bool) -> bool:
    if disabled or os.environ.get("NO_COLOR") is not None:
        return False
    return sys.stdout.isatty()


def _plural(count: int, word: str) -> str:
    return "%d %s%s" % (count, word, "" if count == 1 else "s")


def render_text(diagnosis: Diagnosis, style: Style, max_findings: int = 3) -> str:
    lines: List[str] = []
    lines.append(style.bold("xcwhy %s" % __version__) + style.dim("  %s" % (diagnosis.source or "-")))
    lines.append("")

    if diagnosis.status == "passed":
        headline = style.green("BUILD SUCCEEDED")
    elif diagnosis.status == "failed":
        headline = style.red("BUILD FAILED")
    else:
        headline = style.yellow("NO BUILD RESULT IN LOG")
    lines.append(headline)
    lines.append(
        style.dim(
            "  %s, %s, %s"
            % (
                _plural(diagnosis.line_count, "line"),
                _plural(len(diagnosis.errors), "error"),
                _plural(len(diagnosis.warnings), "warning"),
            )
        )
    )
    lines.append("")

    finding = diagnosis.root_cause
    if finding is None:
        lines.append("Nothing in this log matches a known failure signature.")
        lines.append(style.dim("  If the build did fail, run 'xcwhy log --json' and open an issue with the log."))
        return "\n".join(lines)

    lines.append(style.bold("Root cause  ") + style.red(finding.rule.id))
    lines.append("  " + finding.rule.title)
    if finding.details:
        shown = ", ".join("%s=%s" % (k, v) for k, v in sorted(finding.details.items()))
        lines.append(style.dim("  " + shown))
    lines.append("")

    lines.append(style.bold("  Why"))
    for paragraph in _wrap(finding.rule.why, 92, "    "):
        lines.append(paragraph)
    lines.append("")

    if finding.evidence:
        lines.append(style.bold("  Evidence"))
        for match in finding.evidence[:6]:
            lines.append("    " + style.dim("line %d" % match.lineno) + "  " + match.text)
        lines.append("")

    lines.append(style.bold("  Fix"))
    for index, step in enumerate(finding.rule.fix, start=1):
        wrapped = _wrap(step, 92, "       ")
        wrapped[0] = "    %d. %s" % (index, wrapped[0].strip())
        lines.extend(wrapped)
    lines.append("")

    if finding.rule.docs:
        lines.append(style.bold("  Docs"))
        lines.append("    " + finding.rule.docs)
        lines.append("")

    others = diagnosis.also_matched[:max_findings]
    if others:
        lines.append(style.bold("Also matched"))
        for other in others:
            where = "line %d" % other.evidence[0].lineno if other.evidence else ""
            lines.append("  %-38s %s  %s" % (other.rule.id, style.dim(where), other.evidence[0].text[:80] if other.evidence else ""))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _wrap(text: str, width: int, indent: str) -> List[str]:
    words = text.split()
    lines: List[str] = []
    current = indent
    for word in words:
        candidate = current + (" " if current.strip() else "") + word
        if len(candidate) > width and current.strip():
            lines.append(current)
            current = indent + word
        else:
            current = candidate
    if current.strip():
        lines.append(current)
    return lines or [indent]


def _emit(diagnosis: Diagnosis, args: argparse.Namespace) -> int:
    if getattr(args, "json", False):
        print(json.dumps(diagnosis.to_dict(), indent=2))
    else:
        sys.stdout.write(render_text(diagnosis, Style(_want_colour(getattr(args, "no_color", False))), args.max_findings))
    if diagnosis.status == "failed":
        return EXIT_FAILED
    return EXIT_OK


def _read_source(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="xcwhy",
        description="Explain why an Xcode build failed, in one screen.",
    )
    parser.add_argument("--version", action="version", version="xcwhy %s" % __version__)
    sub = parser.add_subparsers(dest="command")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine readable output")
    common.add_argument("--no-color", action="store_true", help="never colourise output")
    common.add_argument("--max", type=int, default=3, dest="max_findings", help="how many other findings to list (default 3)")

    run = sub.add_parser("run", parents=[common], help="run xcodebuild and diagnose the result (macOS)")
    run.add_argument("--log", default="xcodebuild.log", help="where to write the raw log (default: xcodebuild.log)")
    run.add_argument("--cwd", default=None, help="directory to run in")
    run.add_argument("--quiet", action="store_true", help="do not echo xcodebuild output")
    run.add_argument("xcodebuild_args", nargs=argparse.REMAINDER, help="arguments for xcodebuild, after --")

    log = sub.add_parser("log", parents=[common], help="diagnose an existing build log (any OS)")
    log.add_argument("path", help="log file, or - for stdin")

    xcresult = sub.add_parser("xcresult", parents=[common], help="diagnose a build from an .xcresult bundle (macOS)")
    xcresult.add_argument("path", help="path to the .xcresult bundle")

    rules = sub.add_parser("rules", help="list the failure signatures xcwhy knows")
    rules.add_argument("--json", action="store_true")
    rules.add_argument("--category", default=None, help="only this category")

    explain = sub.add_parser("explain", help="show one rule in full")
    explain.add_argument("rule_id")
    explain.add_argument("--json", action="store_true")
    return parser


def _cmd_rules(args: argparse.Namespace) -> int:
    rules = [r for r in RULES if args.category is None or r.category == args.category]
    if args.json:
        print(
            json.dumps(
                [
                    {
                        "id": r.id,
                        "title": r.title,
                        "category": r.category,
                        "priority": r.priority,
                        "docs": r.docs,
                    }
                    for r in rules
                ],
                indent=2,
            )
        )
        return EXIT_OK
    style = Style(sys.stdout.isatty())
    print(style.bold("%d rules" % len(rules)))
    current = None
    for r in rules:
        if r.category != current:
            current = r.category
            print("")
            print(style.dim(current))
        print("  %-38s %s" % (r.id, r.title))
    return EXIT_OK


def _cmd_explain(args: argparse.Namespace) -> int:
    found = rule_by_id(args.rule_id)
    if found is None:
        print("xcwhy: no rule with id %r. Run 'xcwhy rules' to see them." % args.rule_id, file=sys.stderr)
        return EXIT_USAGE
    if args.json:
        print(
            json.dumps(
                {
                    "id": found.id,
                    "title": found.title,
                    "category": found.category,
                    "priority": found.priority,
                    "why": found.why,
                    "fix": list(found.fix),
                    "docs": found.docs,
                    "patterns": list(found.patterns),
                },
                indent=2,
            )
        )
        return EXIT_OK
    style = Style(sys.stdout.isatty())
    print(style.bold(found.id) + "  " + style.dim("(%s, priority %d)" % (found.category, found.priority)))
    print(found.title)
    print("")
    for paragraph in _wrap(found.why, 92, ""):
        print(paragraph)
    print("")
    for index, step in enumerate(found.fix, start=1):
        wrapped = _wrap(step, 92, "   ")
        wrapped[0] = "%d. %s" % (index, wrapped[0].strip())
        print("\n".join(wrapped))
    print("")
    print(style.bold("Matches"))
    for pattern in found.patterns:
        print("  " + pattern)
    if found.docs:
        print("")
        print(found.docs)
    return EXIT_OK


def _cmd_log(args: argparse.Namespace) -> int:
    text = _read_source(args.path)
    source = "stdin" if args.path == "-" else args.path
    return _emit(diagnose_text(text, source=source), args)


def _cmd_xcresult(args: argparse.Namespace) -> int:
    text = xcresult_to_text(args.path)
    return _emit(diagnose_text(text, source=args.path), args)


def _cmd_run(args: argparse.Namespace) -> int:
    argv: Sequence[str] = list(args.xcodebuild_args)
    if argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        print("xcwhy: nothing to run. Put the xcodebuild arguments after --.", file=sys.stderr)
        print("  example: xcwhy run -- -workspace App.xcworkspace -scheme App -destination 'generic/platform=iOS Simulator'", file=sys.stderr)
        return EXIT_USAGE
    build_tool = xcodebuild_path()
    code, text = run_and_capture([build_tool] + list(argv), cwd=args.cwd, log_path=args.log, echo=not args.quiet)
    diagnosis = diagnose_text(text, source=args.log)
    if not args.quiet:
        print("")
    if args.json:
        print(json.dumps(diagnosis.to_dict(), indent=2))
    else:
        sys.stdout.write(render_text(diagnosis, Style(_want_colour(args.no_color)), args.max_findings))
    if code != 0 or diagnosis.status == "failed":
        return EXIT_FAILED
    return EXIT_OK


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return EXIT_USAGE
    try:
        if args.command == "rules":
            return _cmd_rules(args)
        if args.command == "explain":
            return _cmd_explain(args)
        if args.command == "log":
            return _cmd_log(args)
        if args.command == "xcresult":
            return _cmd_xcresult(args)
        if args.command == "run":
            return _cmd_run(args)
    except ToolMissing as exc:
        print("xcwhy: %s" % exc, file=sys.stderr)
        return EXIT_USAGE
    except (OSError, RuntimeError) as exc:
        print("xcwhy: %s" % exc, file=sys.stderr)
        return EXIT_USAGE
    return EXIT_USAGE
