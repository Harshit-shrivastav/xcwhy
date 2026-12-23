"""Turn a log into one ranked diagnosis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .parsers import (
    ErrorRecord,
    PhaseScriptFailure,
    build_failed,
    build_succeeded,
    extract_errors,
    extract_phase_script_failures,
    extract_warnings,
    normalize,
)
from .rules import Match, Rule, find_matches


@dataclass
class Finding:
    rule: Rule
    evidence: List[Match] = field(default_factory=list)
    details: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.rule.id,
            "title": self.rule.title,
            "category": self.rule.category,
            "priority": self.rule.priority,
            "why": self.rule.why,
            "fix": list(self.rule.fix),
            "docs": self.rule.docs,
            "details": dict(self.details),
            "evidence": [{"line": m.lineno, "text": m.text} for m in self.evidence],
        }


@dataclass
class Diagnosis:
    status: str
    line_count: int
    errors: List[ErrorRecord] = field(default_factory=list)
    warnings: List[ErrorRecord] = field(default_factory=list)
    root_cause: Optional[Finding] = None
    also_matched: List[Finding] = field(default_factory=list)
    phase_scripts: List[PhaseScriptFailure] = field(default_factory=list)
    source: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "passed"

    def to_dict(self) -> Dict[str, Any]:
        from . import __version__

        return {
            "tool": "xcwhy",
            "version": __version__,
            "source": self.source,
            "status": self.status,
            "line_count": self.line_count,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "root_cause": self.root_cause.to_dict() if self.root_cause else None,
            "also_matched": [finding.to_dict() for finding in self.also_matched],
            "errors": [
                {
                    "line": record.lineno,
                    "message": record.message,
                    "file": record.file,
                    "source_line": record.line,
                }
                for record in self.errors
            ],
        }


def diagnose_text(text: str, source: str = "") -> Diagnosis:
    """Diagnose a build log held in a string."""
    normalised = normalize(text)
    errors = extract_errors(normalised)
    warnings = extract_warnings(normalised)
    phase_scripts = extract_phase_script_failures(normalised)

    if build_failed(normalised) or errors:
        status = "failed"
    elif build_succeeded(normalised):
        status = "passed"
    else:
        status = "unknown"

    grouped: Dict[str, Finding] = {}
    for match in find_matches(normalised):
        finding = grouped.get(match.rule.id)
        if finding is None:
            finding = Finding(rule=match.rule)
            grouped[match.rule.id] = finding
        finding.evidence.append(match)
        for key, value in match.details.items():
            finding.details.setdefault(key, value)

    findings = sorted(
        grouped.values(),
        key=lambda finding: (-finding.rule.priority, finding.evidence[0].lineno if finding.evidence else 0),
    )

    root_cause = findings[0] if findings else None
    also_matched = findings[1:]

    if root_cause is not None and root_cause.rule.id == "scripts/phase-script-failed" and phase_scripts:
        first = phase_scripts[0]
        root_cause.details.setdefault("script", first.name)
        for offset, line in enumerate(first.output[:5]):
            root_cause.evidence.append(Match(rule=root_cause.rule, lineno=first.lineno, text=line))

    return Diagnosis(
        status=status,
        line_count=len(normalised.splitlines()),
        errors=errors,
        warnings=warnings,
        root_cause=root_cause,
        also_matched=also_matched,
        phase_scripts=phase_scripts,
        source=source,
    )
