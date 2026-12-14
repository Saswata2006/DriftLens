"""Summarize complete Trivy JSON image reports and fail on critical/high findings."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")


def main(paths: list[str]) -> int:
    if len(paths) != 2:
        print("Expected backend and frontend Trivy JSON reports", file=sys.stderr)
        return 2
    blocked = False
    for name in paths:
        path = Path(name)
        if not path.is_file():
            print(f"Missing image scan report: {name}", file=sys.stderr)
            blocked = True
            continue
        report = json.loads(path.read_text())
        if not report.get("Results") or not report.get("ArtifactID"):
            print(f"Incomplete image scan report: {name}", file=sys.stderr)
            blocked = True
            continue
        findings = [
            item for result in report["Results"] for item in result.get("Vulnerabilities") or []
        ]
        counts = Counter(item["Severity"] for item in findings)
        print(f"{name}: artifact={report['ArtifactID']} scanner={report.get('Trivy')}")
        print("  " + " ".join(f"{level}={counts[level]}" for level in SEVERITIES))
        for item in findings:
            if item["Severity"] in ("CRITICAL", "HIGH"):
                print(
                    f"  {item['Severity']} {item['VulnerabilityID']} "
                    f"{item['PkgName']} {item['InstalledVersion']} "
                    f"fixed={item.get('FixedVersion') or 'unavailable'}"
                )
        blocked |= bool(counts["CRITICAL"] or counts["HIGH"])
    if blocked:
        print("Image release security gate BLOCKED", file=sys.stderr)
        return 1
    print("Image release security gate passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
