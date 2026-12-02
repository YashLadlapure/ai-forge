"""Detects credentials committed to text. Pattern based: it finds well-known shapes, not every secret.

A hit never carries the secret itself, only a short prefix and the length, so reports and findings
cannot become a second leak.
"""

import hashlib
import math
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    key: str
    title: str
    severity: str
    pattern: re.Pattern[str]


def _r(key: str, title: str, severity: str, pattern: str) -> Rule:
    return Rule(key, title, severity, re.compile(pattern))


RULES = (
    _r("aws-access-key", "AWS access key id", "high", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    _r(
        "github-token",
        "GitHub token",
        "critical",
        r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})\b",
    ),
    _r(
        "private-key",
        "Private key",
        "critical",
        r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY",
    ),
    _r("slack-token", "Slack token", "high", r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    _r("openai-style-key", "API key (sk- prefix)", "high", r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    _r("google-api-key", "Google API key", "high", r"\bAIza[0-9A-Za-z_-]{35}\b"),
    _r(
        "jwt",
        "JSON Web Token",
        "medium",
        r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b",
    ),
)
_ASSIGNED = re.compile(
    r"""(?ix)\b(?:password|passwd|secret|token|api[_-]?key|private[_-]?key)\w*\s*[:=]\s*["']?([A-Za-z0-9/+_=.\-]{16,})"""
)
_PLACEHOLDER = re.compile(
    r"(?i)change|example|placeholder|your[-_]|xxxx|dummy|sample|\*{4}|<|\$\{|todo"
)


@dataclass(frozen=True)
class SecretHit:
    rule: str
    title: str
    severity: str
    line: int
    preview: str  # first four characters and the length, never the value
    digest: str  # stable id of the value for de-duplication


def _entropy(s: str) -> float:
    return -sum((s.count(c) / len(s)) * math.log2(s.count(c) / len(s)) for c in set(s))


def _hit(rule: Rule | None, value: str, line: int) -> SecretHit:
    key, title, sev = (
        (rule.key, rule.title, rule.severity)
        if rule
        else ("assigned-secret", "Hard-coded credential", "medium")
    )
    return SecretHit(
        key,
        title,
        sev,
        line,
        f"{value[:4]}… ({len(value)} characters)",
        hashlib.sha256(value.encode()).hexdigest()[:16],
    )


def scan_text(text: str) -> list[SecretHit]:
    hits: list[SecretHit] = []
    seen: set[tuple[str, int]] = set()
    for n, line in enumerate(text.splitlines(), 1):
        if len(line) > 2000:
            line = line[:2000]
        for rule in RULES:
            for m in rule.pattern.finditer(line):
                if (rule.key, n) not in seen:
                    seen.add((rule.key, n))
                    hits.append(_hit(rule, m.group(0), n))
        for m in _ASSIGNED.finditer(line):
            value = m.group(1)
            if _PLACEHOLDER.search(value) or _entropy(value) < 3.2:
                continue
            if not any(c.isdigit() for c in value) or "." in value:
                continue  # code such as `token = result.tokens_out`, or a plain passphrase
            if not any(h.line == n for h in hits):
                hits.append(_hit(None, value, n))
    return hits
