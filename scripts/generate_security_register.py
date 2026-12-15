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
    "vendor_severity",
    "vendor_status",
    "fix_availability",
    "runtime_presence",
    "exploit_prerequisites",
    "remediation_options",
    "evidence_source",
    "exposure_assessment",
    "remediation_status",
    "uncertainty",
)


def main() -> None:
    with OUTPUT.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS, lineterminator="\n")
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
                            "vendor_severity": json.dumps(
                                finding.get("VendorSeverity") or {}, sort_keys=True
                            ),
                            "vendor_status": finding.get("Status") or "unrecorded",
                            "fix_availability": (
                                "listed" if finding.get("FixedVersion") else "not listed"
                            ),
                            "runtime_presence": (
                                "Absent from runtime Python import/distribution inventory; "
                                "pip vendor SBOM lists version without bundled code"
                                if setuptools
                                else "Reported in final runtime image; verify individually"
                            ),
                            "exploit_prerequisites": "Advisory-specific review pending",
                            "remediation_options": (
                                "Evaluate supported pip release with corrected vendor SBOM; "
                                "retain finding pending owner review"
                                if setuptools
                                else "Apply supported vendor fix when available; rebuild and rescan"
                            ),
                            "evidence_source": (
                                f"https://security-tracker.debian.org/tracker/"
                                f"{finding['VulnerabilityID']}"
                                if result["Class"] == "os-pkgs"
                                else finding.get("PrimaryURL") or "Trivy image report"
                            ),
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
                                "Pip vendor BOM lists setuptools 70.3.0; no runtime module found"
                                if setuptools
                                else "No individual owner risk decision recorded"
                            ),
                        }
                    )
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
