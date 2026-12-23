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
        if handle is not None:
            handle.close()
    return code, "".join(collected)


XC_RESULT_ATTEMPTS: Tuple[Tuple[str, ...], ...] = (
    ("xcresulttool", "get", "object", "--legacy", "--path", "{path}", "--format", "json"),
    ("xcresulttool", "get", "--path", "{path}", "--format", "json"),
)


def xcresult_to_text(bundle: str) -> str:
    """Read an .xcresult bundle and return issue lines in log shape."""
    if not os.path.exists(bundle):
        raise RuntimeError("no such .xcresult bundle: %s" % bundle)
    xcrun = xcrun_path()
    last_error = ""
    for attempt in XC_RESULT_ATTEMPTS:
        argv = [xcrun] + [part.format(path=bundle) for part in attempt]
        result = subprocess.run(argv, capture_output=True, text=True, errors="replace")
        if result.returncode != 0:
            last_error = (result.stderr or result.stdout or "").strip()[:400]
            continue
        payload = result.stdout.strip()
        if not payload:
            last_error = "xcresulttool returned no output"
            continue
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            last_error = "xcresulttool output was not JSON"
            continue
        return xcresult_issues_to_text(data)
    raise RuntimeError(
        "could not read %s with xcresulttool (tried the Xcode 16 and older calling conventions): %s"
        % (bundle, last_error or "no detail")
    )
