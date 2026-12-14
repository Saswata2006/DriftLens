"""Build a review register from complete local Trivy image JSON reports."""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "docs" / "security"
OUTPUT = ROOT / "findings-register.csv"
FIELDS = (
    "image",
    "advisory",
    "package",
    "severity",
    "installed_version",
    "fixed_version",
    "component_class",
    "exposure_assessment",
    "remediation_status",
    "uncertainty",
)


def main() -> None:
    with OUTPUT.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        for image in ("backend", "frontend"):
            report = json.loads((ROOT / f"trivy-{image}.json").read_text())
            for result in report["Results"]:
                for finding in result.get("Vulnerabilities") or []:
                    setuptools = image == "backend" and finding["PkgName"] == "setuptools"
                    writer.writerow(
                        {
                            "image": image,
                            "advisory": finding["VulnerabilityID"],
                            "package": finding["PkgName"],
                            "severity": finding["Severity"],
                            "installed_version": finding["InstalledVersion"],
                            "fixed_version": finding.get("FixedVersion") or "",
                            "component_class": result["Class"],
                            "exposure_assessment": (
                                "Runtime package absent; base SBOM layer reported"
                                if setuptools
                                else "Local-only container; applicability requires review"
                            ),
                            "remediation_status": (
                                "Scanner discrepancy under investigation"
                                if setuptools
                                else "Open; review vendor fix or supported base update"
                            ),
                            "uncertainty": (
                                "Trivy layer metadata disagrees with runtime pip inventory"
                                if setuptools
                                else "No individual owner risk decision recorded"
                            ),
                        }
                    )
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
