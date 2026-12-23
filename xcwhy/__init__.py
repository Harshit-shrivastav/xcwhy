"""xcwhy: explain why an Xcode build failed, in one screen."""

from .diagnose import Diagnosis, Finding, diagnose_text
from .rules import RULES, Rule, find_matches

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "Diagnosis",
    "Finding",
    "diagnose_text",
    "RULES",
    "Rule",
    "find_matches",
]
