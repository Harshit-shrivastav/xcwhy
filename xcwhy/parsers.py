"""Turn raw xcodebuild output into facts the rule engine can reason about.

Everything in this module is pure text handling, so it runs on any operating
system. Nothing here shells out to Apple's tools; that lives in ``runner``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def strip_ansi(text: str) -> str:
    """Remove ANSI colour escapes so matching works on piped or coloured logs."""
    return ANSI_RE.sub("", text)


def normalize(text: str) -> str:
    """Normalise newlines and drop colour codes."""
    text = strip_ansi(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text and not text.endswith("\n"):
        text += "\n"
    return text


def split_lines(text: str) -> List[str]:
    return normalize(text).splitlines()


@dataclass(frozen=True)
class ErrorRecord:
    """One diagnostic line, with its position in the log."""

    message: str
    lineno: int
    file: Optional[str] = None
    line: Optional[int] = None
    column: Optional[int] = None
    raw: str = ""


def _severity_patterns(severity: str) -> Tuple["re.Pattern[str]", "re.Pattern[str]"]:
    with_location = re.compile(
        r"^(?P<file>[^:\n][^:\n]*?):(?P<line>\d+):(?:(?P<col>\d+):)?\s*"
        + severity
        + r":\s*(?P<message>.+)$"
    )
    bare = re.compile(r"(?:^|\s)" + severity + r":\s*(?P<message>.+)$")
    return with_location, bare


_ERROR_LOCATED, _ERROR_BARE = _severity_patterns("error")
_WARNING_LOCATED, _WARNING_BARE = _severity_patterns("warning")


def _extract(text: str, located: "re.Pattern[str]", bare: "re.Pattern[str]") -> List[ErrorRecord]:
    found: List[ErrorRecord] = []
    for index, line in enumerate(split_lines(text), start=1):
        match = located.match(line)
        if match:
            found.append(
                ErrorRecord(
                    message=match.group("message").strip(),
                    lineno=index,
                    file=match.group("file").strip(),
                    line=int(match.group("line")),
                    column=int(match.group("col")) if match.group("col") else None,
                    raw=line.strip(),
                )
            )
            continue
        match = bare.search(line)
        if match:
            message = match.group("message").strip()
            if message:
                found.append(ErrorRecord(message=message, lineno=index, raw=line.strip()))
    seen = set()
    unique: List[ErrorRecord] = []
    for record in found:
        key = (record.file, record.line, record.message)
        if key in seen:
            continue
        seen.add(key)
        unique.append(record)
    return unique


def extract_errors(text: str) -> List[ErrorRecord]:
    return _extract(text, _ERROR_LOCATED, _ERROR_BARE)


def extract_warnings(text: str) -> List[ErrorRecord]:
    return _extract(text, _WARNING_LOCATED, _WARNING_BARE)


FAILURE_MARKERS = ("** BUILD FAILED **", "** TEST FAILED **", "** ARCHIVE FAILED **")
SUCCESS_MARKERS = ("** BUILD SUCCEEDED **", "** TEST SUCCEEDED **", "** ARCHIVE SUCCEEDED **")


def build_failed(text: str) -> bool:
    normalised = normalize(text)
    return any(marker in normalised for marker in FAILURE_MARKERS)


def build_succeeded(text: str) -> bool:
    normalised = normalize(text)
    return any(marker in normalised for marker in SUCCESS_MARKERS)


@dataclass(frozen=True)
class PhaseScriptFailure:
    """A Run Script build phase that exited non-zero, with its own output."""

    name: str
    lineno: int
    output: Tuple[str, ...] = ()


_PHASE_START = re.compile(r"^\s*PhaseScriptExecution (?P<name>.+?)\s+/\S")
_PHASE_FAILED = re.compile(r"Command PhaseScriptExecution failed with a nonzero exit code")


def extract_phase_script_failures(text: str) -> List[PhaseScriptFailure]:
    lines = split_lines(text)
    failures: List[PhaseScriptFailure] = []
    for index, line in enumerate(lines):
        start = _PHASE_START.match(line)
        if not start:
            continue
        body: List[str] = []
        for offset in range(index + 1, min(index + 120, len(lines))):
            current = lines[offset]
            if _PHASE_FAILED.search(current):
                failures.append(
                    PhaseScriptFailure(
                        name=start.group("name").replace("\\ ", " ").strip(),
                        lineno=index + 1,
                        output=tuple(body[:20]),
                    )
                )
                break
            if _PHASE_START.match(current):
                break
            if current.strip():
                body.append(current.rstrip()[:300])
    return failures


def _issue_location(node: Dict[str, Any]) -> str:
    for key in ("documentLocationInCreatingWorkspace", "documentLocationInWorkspace", "location"):
        location = node.get(key)
        if isinstance(location, dict):
            for field in ("url", "filePath", "path"):
                value = location.get(field)
                if isinstance(value, str) and value.strip():
                    return value.strip()
    return ""


def xcresult_issues_to_text(payload: Any) -> str:
    """Flatten an ``xcresulttool`` JSON tree into log-shaped error lines.

    The tree layout changes between Xcode releases, so instead of reading fixed
    paths this walks everything and collects the objects that carry an issue
    message. That keeps working when Apple moves a key.
    """
    lines: List[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            message = node.get("message")
            if not isinstance(message, str) or not message.strip():
                # Some schema revisions label the same field "title" or "detail".
                # Only trust those when the object also says it is an issue.
                marker = str(node.get("issueType", node.get("severity", node.get("category", "")))).lower()
                if marker and any(word in marker for word in ("error", "warning", "issue")):
                    for key in ("title", "detail", "description"):
                        candidate = node.get(key)
                        if isinstance(candidate, str) and candidate.strip():
                            message = candidate
                            break
            if isinstance(message, str) and message.strip():
                kind = str(node.get("issueType", node.get("severity", node.get("type", "")))).lower()
                severity = "warning" if "warning" in kind else "error"
                text = "%s: %s" % (severity, message.strip())
                location = _issue_location(node)
                if location:
                    text += " (%s)" % location
                lines.append(text)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(payload)
    seen = set()
    unique: List[str] = []
    for line in lines:
        if line in seen:
            continue
        seen.add(line)
        unique.append(line)
    if not unique:
        return ""
    return "\n".join(unique) + "\n"


def load_xcresult_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return json.load(handle)
