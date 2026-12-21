"""Verification report: pass/fail lines, JSON and plain text."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Check:
    group: str            # "golden" or "physics"
    name: str
    measured: float
    expected: float
    limit: float          # allowed |measured - expected|, or the bound itself for one-sided checks
    unit: str
    rule: str = "within"  # "within", "at_most" or "at_least"
    note: str = ""

    @property
    def passed(self) -> bool:
        if not math.isfinite(self.measured):
            return False
        if self.rule == "at_most":
            return self.measured <= self.limit
        if self.rule == "at_least":
            return self.measured >= self.limit
        return abs(self.measured - self.expected) <= self.limit

    def line(self) -> str:
        mark = "PASS" if self.passed else "FAIL"
        m = f"{self.measured:.4g}"
        if self.rule == "at_most":
            what = f"{m} {self.unit} (at most {self.limit:g})"
        elif self.rule == "at_least":
            what = f"{m} {self.unit} (at least {self.limit:g})"
        else:
            what = f"{m} {self.unit}, expected {self.expected:.4g} +- {self.limit:g}"
        return f"{mark}  {self.name}: {what}" + (f"  [{self.note}]" if self.note else "")


@dataclass
class VerificationReport:
    checks: list[Check] = field(default_factory=list)
    info: dict = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(c.passed for c in self.checks)

    def to_text(self) -> str:
        out = []
        for group in dict.fromkeys(c.group for c in self.checks):
            out.append(f"{group.capitalize()} checks")
            out += ["  " + c.line() for c in self.checks if c.group == group]
        bad = sum(not c.passed for c in self.checks)
        out.append(f"{len(self.checks) - bad} of {len(self.checks)} checks passed")
        return "\n".join(out)

    def to_dict(self) -> dict:
        rows = [{**asdict(c), "passed": c.passed} for c in self.checks]
        return {"passed": self.passed, "checks": rows, "info": self.info}

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(_clean(self.to_dict()), indent=2), encoding="utf-8")
        return path


def _clean(x):
    """Strict JSON has no NaN or infinity."""
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if hasattr(x, "item"):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x
