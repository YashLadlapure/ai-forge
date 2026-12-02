"""Reads dependency manifests and asks OSV (osv.dev) which pinned versions have known advisories.

Only package names and versions are sent. Requirements files must pin with `==`; package.json
versions are read as written, ignoring a leading ^ or ~, and flagged as approximate.
"""

import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

_REQ = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?\s*==\s*([A-Za-z0-9.!+_-]+)")
_SEMVER = re.compile(r"^[\^~]?(\d+\.\d+\.\d+(?:[-+][\w.]+)?)$")


@dataclass(frozen=True)
class Dependency:
    ecosystem: str  # PyPI or npm
    name: str
    version: str
    approximate: bool = False


class ManifestError(ValueError):
    pass


class ScanUnavailable(Exception):
    """OSV could not be reached or answered with an error. Safe to show to users."""


def parse_manifest(filename: str, content: str) -> tuple[list[Dependency], int]:
    """Return (dependencies with a usable version, count of entries that could not be read)."""
    name = filename.lower().rsplit("/", 1)[-1]
    deps: list[Dependency] = []
    skipped = 0
    if name.endswith(".txt"):
        for line in content.splitlines():
            line = line.split("#", 1)[0].strip()
            if not line or line.startswith("-"):
                continue
            m = _REQ.match(line)
            if m:
                deps.append(Dependency("PyPI", m.group(1).lower(), m.group(2)))
            else:
                skipped += 1
    elif name == "package.json":
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            raise ManifestError("package.json is not valid JSON") from None
        for section in ("dependencies", "devDependencies"):
            for pkg, ver in (data.get(section) or {}).items():
                m = _SEMVER.match(str(ver).strip())
                if m:
                    deps.append(Dependency("npm", pkg, m.group(1), approximate=ver[0] in "^~"))
                else:
                    skipped += 1
    else:
        raise ManifestError("Supported files: requirements.txt (or any .txt) and package.json")
    return deps[:500], skipped


@dataclass(frozen=True)
class Advisory:
    dep: Dependency
    id: str
    summary: str
    severity: str


_SEVERITY = {
    "LOW": "low",
    "MODERATE": "medium",
    "MEDIUM": "medium",
    "HIGH": "high",
    "CRITICAL": "critical",
}


def lookup(
    deps: list[Dependency], base_url: str, transport: httpx.BaseTransport | None = None
) -> list[Advisory]:
    if not deps:
        return []
    out: list[Advisory] = []
    try:
        with httpx.Client(base_url=base_url.rstrip("/"), timeout=20, transport=transport) as http:
            r = http.post(
                "/v1/querybatch",
                json={
                    "queries": [
                        {
                            "package": {"name": d.name, "ecosystem": d.ecosystem},
                            "version": d.version,
                        }
                        for d in deps
                    ]
                },
            )
            r.raise_for_status()
            results: list[dict[str, Any]] = r.json().get("results", [])
            found = [
                (d, v["id"])
                for d, res in zip(deps, results, strict=False)
                for v in res.get("vulns", [])
            ]
            detail: dict[str, dict[str, Any]] = {}
            for vid in sorted({v for _, v in found})[:60]:
                dr = http.get(f"/v1/vulns/{vid}")
                if dr.status_code == 200:
                    detail[vid] = dr.json()
    except (httpx.HTTPError, ValueError):
        raise ScanUnavailable("The advisory service (OSV) could not be reached.") from None
    for d, vid in found:
        info = detail.get(vid, {})
        sev = str((info.get("database_specific") or {}).get("severity", "")).upper()
        out.append(
            Advisory(
                d,
                vid,
                str(info.get("summary") or info.get("details", ""))[:300],
                _SEVERITY.get(sev, "medium"),
            )
        )
    return out
