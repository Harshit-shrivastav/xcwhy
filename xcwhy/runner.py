"""Talking to Apple's own tools. This is the part that needs macOS."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from typing import List, Optional, Sequence, Tuple

from .parsers import xcresult_issues_to_text


class ToolMissing(RuntimeError):
    """A tool that only exists on macOS with Xcode installed is not here."""


def xcodebuild_path() -> str:
    found = shutil.which("xcodebuild")
    if not found:
        raise ToolMissing(
            "xcodebuild was not found on PATH. 'xcwhy run' builds with Apple's toolchain, "
            "so it needs macOS with Xcode installed. On Linux or Windows, save the log and use "
            "'xcwhy log <file>' instead."
        )
    return found


def xcrun_path() -> str:
    found = shutil.which("xcrun")
    if not found:
        raise ToolMissing(
            "xcrun was not found on PATH. Reading an .xcresult bundle needs macOS with Xcode installed. "
            "Export the build log instead and use 'xcwhy log <file>'."
        )
    return found


def xcodebuild_version() -> str:
    path = xcodebuild_path()
    result = subprocess.run([path, "-version"], capture_output=True, text=True, errors="replace")
    first = (result.stdout or "").strip().splitlines()
    return first[0] if first else ""


def run_and_capture(
    argv: Sequence[str],
    cwd: Optional[str] = None,
    log_path: Optional[str] = None,
    echo: bool = True,
) -> Tuple[int, str]:
    """Run a command, echo and tee its combined output, return (code, text)."""
    process = subprocess.Popen(
        list(argv),
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        bufsize=1,
    )
    collected: List[str] = []
    handle = open(log_path, "w", encoding="utf-8") if log_path else None
    try:
        assert process.stdout is not None
        for line in process.stdout:
            collected.append(line)
            if handle is not None:
                handle.write(line)
            if echo:
                sys.stdout.write(line)
                sys.stdout.flush()
        code = process.wait()
    finally:
        if process.stdout is not None:
            process.stdout.close()
        if handle is not None:
            handle.close()
    return code, "".join(collected)


# Reading a result bundle has to cope with Apple moving the furniture. Xcode 16
# and later can hand back the build log itself, which is the format xcwhy already
# understands; older versions only offer a JSON object tree. Try the log first,
# then the JSON shapes, and only report failure when every route comes back empty.
XC_RESULT_LOG_ATTEMPTS: Tuple[Tuple[str, ...], ...] = (
    ("get", "log", "--type", "build", "--path", "{path}"),
    ("get", "log", "--path", "{path}"),
)

XC_RESULT_JSON_ATTEMPTS: Tuple[Tuple[str, ...], ...] = (
    ("get", "build-results", "--path", "{path}"),
    ("get", "object", "--legacy", "--path", "{path}", "--format", "json"),
    ("get", "--path", "{path}", "--format", "json"),
)


def _run_xcrun(parts: Sequence[str], bundle: str) -> Tuple[int, str, str]:
    argv = [xcrun_path(), "xcresulttool"] + [part.format(path=bundle) for part in parts]
    result = subprocess.run(argv, capture_output=True, text=True, errors="replace")
    return result.returncode, result.stdout or "", result.stderr or ""


def _looks_like_json(text: str) -> bool:
    stripped = text.lstrip()
    return stripped.startswith("{") or stripped.startswith("[")


def _is_useful_log(text: str) -> bool:
    return "error:" in text or "** BUILD" in text or "warning:" in text


def xcresult_to_text(bundle: str) -> str:
    """Read an .xcresult bundle and return issue lines in log shape."""
    if not os.path.exists(bundle):
        raise RuntimeError("no such .xcresult bundle: %s" % bundle)

    problems = []
    best_log = ""

    for parts in XC_RESULT_LOG_ATTEMPTS:
        code, out, err = _run_xcrun(parts, bundle)
        if code != 0 or not out.strip():
            problems.append("xcresulttool %s: %s" % (" ".join(parts[:2]), (err or out).strip()[:200]))
            continue
        text = out
        if _looks_like_json(text):
            try:
                text = xcresult_issues_to_text(json.loads(text))
            except json.JSONDecodeError:
                problems.append("xcresulttool %s returned unreadable JSON" % " ".join(parts[:2]))
                continue
        if _is_useful_log(text):
            return text
        if not best_log:
            best_log = text

    for parts in XC_RESULT_JSON_ATTEMPTS:
        code, out, err = _run_xcrun(parts, bundle)
        if code != 0 or not out.strip():
            problems.append("xcresulttool %s: %s" % (" ".join(parts[:2]), (err or out).strip()[:200]))
            continue
        try:
            payload = json.loads(out)
        except json.JSONDecodeError:
            problems.append("xcresulttool %s returned unreadable JSON" % " ".join(parts[:2]))
            continue
        text = xcresult_issues_to_text(payload)
        if text.strip():
            return text
        problems.append("xcresulttool %s returned no issue records" % " ".join(parts[:2]))

    if best_log.strip():
        return best_log

    raise RuntimeError(
        "could not read any build issues from %s. Tried the build log and the JSON object "
        "routes; this usually means this Xcode's xcresulttool changed shape. Details: %s"
        % (bundle, "; ".join(problems[:3]) or "no detail")
    )
