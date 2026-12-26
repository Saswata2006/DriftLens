"""Fail closed on image findings unless an exact, current owner exception exists."""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

TRACKER_URL = "https://security-tracker.debian.org/tracker/data/json"
SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")
CVE_RE = re.compile(r"CVE-\d{4}-\d{4,}")
IMAGE_RE = re.compile(r"sha256:[0-9a-f]{64}")
KEY_FIELDS = (
    "image",
    "cve",
    "binary_package",
    "source_package",
    "installed_version",
    "distribution",
)
OWNER_KEY_ENV = "DRIFTLENS_OWNER_APPROVAL_PUBLIC_KEY_B64"
ED25519_DER_PREFIX = bytes.fromhex("302a300506032b6570032100")


class GateError(ValueError):
    """Invalid evidence or security policy."""


def approval_payload(entry: dict) -> bytes:
    """Canonical, domain-separated bytes the owner must sign."""
    unsigned = {key: value for key, value in entry.items() if key != "approval_signature"}
    return b"DriftLens image exception v1\n" + json.dumps(
        unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def trusted_owner_key(encoded: str | None) -> bytes | None:
    if not encoded:
        return None
    try:
        key = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise GateError("Malformed trusted owner public key") from exc
    if len(key) != 44 or not key.startswith(ED25519_DER_PREFIX):
        raise GateError("Trusted owner public key must be Ed25519 DER")
    return key


def verify_owner_approval(entry: dict, public_key: bytes | None) -> None:
    if public_key is None:
        raise GateError("Approved exception requires a trusted owner public key")
    try:
        signature = base64.b64decode(entry["approval_signature"], validate=True)
    except (ValueError, binascii.Error) as exc:
        raise GateError("Malformed owner approval signature") from exc
    if len(signature) != 64:
        raise GateError("Malformed owner approval signature")
    with tempfile.TemporaryDirectory(prefix="driftlens-approval-") as directory:
        base = Path(directory)
        (base / "owner.der").write_bytes(public_key)
        (base / "signature.bin").write_bytes(signature)
        (base / "payload.json").write_bytes(approval_payload(entry))
        try:
            result = subprocess.run(
                [
                    "openssl",
                    "pkeyutl",
                    "-verify",
                    "-pubin",
                    "-keyform",
                    "DER",
                    "-inkey",
                    str(base / "owner.der"),
                    "-rawin",
                    "-in",
                    str(base / "payload.json"),
                    "-sigfile",
                    str(base / "signature.bin"),
                ],
                capture_output=True,
                check=False,
            )
        except OSError as exc:
            raise GateError(f"Owner signature verification unavailable: {exc}") from exc
    if result.returncode != 0:
        raise GateError("Owner approval signature invalid")


def load_tracker() -> dict:
    request = Request(
        TRACKER_URL,
        headers={
            "User-Agent": "DriftLens-image-security-gate/1",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    with urlopen(request, timeout=90) as response:
        if response.status != 200:
            raise GateError(f"Debian tracker returned HTTP {response.status}")
        data = json.load(response)
    if not isinstance(data, dict) or "perl" not in data:
        raise GateError("Invalid Debian tracker schema")
    return data


def load_report(
    path: Path, expected_image: str, expected_reference: str | None = None
) -> tuple[dict, list[dict]]:
    if not IMAGE_RE.fullmatch(expected_image):
        raise GateError(f"Invalid expected image ID: {expected_image}")
    try:
        report = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise GateError(f"Missing or invalid vulnerability report {path}: {exc}") from exc
    if not isinstance(report, dict) or report.get("ArtifactID") != expected_image:
        raise GateError(f"Image ID mismatch in {path}")
    if not IMAGE_RE.fullmatch(report.get("ArtifactName", "")):
        raise GateError(f"Missing exact scanned image reference in {path}")
    if expected_reference is not None and report["ArtifactName"] != expected_reference:
        raise GateError(f"Built image reference mismatch in {path}")
    if (
        report.get("SchemaVersion") != 2
        or report.get("ArtifactType") != "container_image"
        or not report.get("Trivy", {}).get("Version")
    ):
        raise GateError(f"Missing or invalid Trivy report metadata in {path}")
    os_info = report.get("Metadata", {}).get("OS", {})
    if os_info.get("Family") != "debian" or not re.fullmatch(r"13\.\d+", os_info.get("Name", "")):
        raise GateError(f"Unsupported or missing Debian distribution in {path}")
    results = report.get("Results")
    if not isinstance(results, list) or not results:
        raise GateError(f"Missing scan results in {path}")
    if not any(r.get("Class") == "os-pkgs" and r.get("Type") == "debian" for r in results):
        raise GateError(f"Missing Debian OS package scan in {path}")
    if not any(r.get("Class") == "lang-pkgs" for r in results):
        raise GateError(f"Missing application dependency scan in {path}")
    findings = []
    for result in results:
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("Packages"), list)
            or not result["Packages"]
            or not isinstance(result.get("Vulnerabilities", []), list)
        ):
            raise GateError(f"Malformed scan result in {path}")
        if result.get("Class") == "os-pkgs" and "Vulnerabilities" not in result:
            raise GateError(f"Missing OS vulnerability inventory in {path}")
        packages = {}
        is_os = result.get("Class") == "os-pkgs"
        for package in result["Packages"]:
            if not isinstance(package, dict) or not package.get("Name"):
                raise GateError(f"Malformed package inventory in {path}")
            if not is_os:
                continue
            if not package.get("ID"):
                raise GateError(f"Malformed OS package identity in {path}")
            if package["ID"] in packages:
                raise GateError(f"Duplicate package identity in {path}")
            packages[package["ID"]] = package
        for finding in result.get("Vulnerabilities", []):
            if not isinstance(finding, dict) or finding.get("Severity") not in SEVERITIES:
                raise GateError(f"Malformed finding in {path}")
            for field in ("VulnerabilityID", "PkgName", "InstalledVersion", "Status"):
                if not isinstance(finding.get(field), str) or not finding[field]:
                    raise GateError(f"Missing {field} in {path}")
            if finding["Severity"] == "HIGH":
                package_id = f"{finding['PkgName']}@{finding['InstalledVersion']}"
                package = packages.get(package_id)
                if is_os and (
                    finding.get("PkgID") != package_id
                    or package is None
                    or package["Name"] != finding["PkgName"]
                ):
                    raise GateError(f"OS package identity mismatch in {path}")
                source = finding.get("SrcName") or (
                    package.get("SrcName") or package["Name"] if package else None
                )
                if (
                    package
                    and finding.get("SrcName")
                    and finding["SrcName"] != (package.get("SrcName") or package["Name"])
                ):
                    raise GateError(f"OS source package mismatch in {path}")
                if not source:
                    raise GateError(f"Missing source package for {finding['VulnerabilityID']}")
                finding = {**finding, "_source": source, "_class": result.get("Class")}
            findings.append(finding)
    return report, findings


def validate_exception(entry: dict, today: date) -> None:
    if not isinstance(entry, dict) or entry.get("status") not in ("candidate", "approved"):
        raise GateError("Malformed exception entry or status")
    for field in KEY_FIELDS:
        if not isinstance(entry.get(field), str) or not entry[field].strip():
            raise GateError(f"Missing exception {field}")
    if not IMAGE_RE.fullmatch(entry["image"]) or not CVE_RE.fullmatch(entry["cve"]):
        raise GateError("Malformed exception image or CVE")
    if entry["distribution"] != "debian:13.8":
        raise GateError("Exception distribution must be exact Debian 13.8")
    for field in ("approved_at", "review_date", "expires_on"):
        if entry.get(field) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry[field]):
            raise GateError(f"Malformed exception {field}")
    if entry.get("advisory_url") != f"https://security-tracker.debian.org/tracker/{entry['cve']}":
        raise GateError("Invalid Debian advisory URL")
    if entry.get("severity") != "HIGH" or entry.get("fixed_version") is not None:
        raise GateError("Exception must describe an unfixed HIGH finding")
    if entry["status"] == "candidate":
        if entry.get("approved_by") or entry.get("approved_at") or entry.get("approval_signature"):
            raise GateError("Candidate must not contain owner approval")
        return
    if entry.get("review_recommendation") != "conditional_local_only":
        raise GateError("Approved exception lacks a conditional owner-review recommendation")
    required = (
        "approved_by",
        "approved_at",
        "risk_rationale",
        "vendor_reason",
        "vendor_reason_code",
        "review_date",
        "expires_on",
        "exploit_prerequisites",
        "application_reachability",
        "existing_mitigations",
        "remaining_uncertainty",
        "approval_signature",
    )
    for field in required:
        if not isinstance(entry.get(field), str) or not entry[field].strip():
            raise GateError(f"Approved exception missing {field}")
    try:
        approved = date.fromisoformat(entry["approved_at"])
        reviewed = date.fromisoformat(entry["review_date"])
        expires = date.fromisoformat(entry["expires_on"])
    except ValueError as exc:
        raise GateError("Malformed exception date") from exc
    if (
        approved > today
        or reviewed > today
        or expires <= today
        or expires > reviewed + timedelta(days=30)
    ):
        raise GateError("Exception approval, review, or expiry date invalid")
    if approved < reviewed:
        raise GateError("Approval predates review")


def check_vendor(entry: dict, tracker: dict) -> None:
    source, cve = entry["source_package"], entry["cve"]
    try:
        release = tracker[source][cve]["releases"]["trixie"]
    except (KeyError, TypeError) as exc:
        raise GateError(f"Missing Debian tracker evidence for {source} {cve}") from exc
    if (
        release.get("status") != "open"
        or release.get("status") != entry.get("vendor_status")
        or release.get("fixed_version")
    ):
        raise GateError(f"Debian fix/status changed for {source} {cve}")
    if not release.get("nodsa") or release["nodsa"] != entry["vendor_reason"]:
        raise GateError(f"Debian no-DSA reason changed for {source} {cve}")
    if (release.get("nodsa_reason") or "none") != entry["vendor_reason_code"]:
        raise GateError(f"Debian no-DSA classification changed for {source} {cve}")
    trixie_version = release.get("repositories", {}).get("trixie")
    if not trixie_version or trixie_version != entry.get("vendor_trixie_version"):
        raise GateError(f"Missing or changed Trixie package evidence for {source} {cve}")


def evaluate(
    reports: list[tuple[Path, str]],
    policy_path: Path,
    tracker: dict,
    today: date,
    references: list[str] | None = None,
    owner_public_key: bytes | None = None,
) -> tuple[list[str], list[str]]:
    try:
        policy = json.loads(policy_path.read_text())
    except (OSError, ValueError) as exc:
        raise GateError(f"Missing or invalid exception policy: {exc}") from exc
    if (
        not isinstance(policy, dict)
        or policy.get("schema_version") != 1
        or not isinstance(policy.get("exceptions"), list)
    ):
        raise GateError("Malformed exception policy")
    keys = set()
    for entry in policy["exceptions"]:
        validate_exception(entry, today)
        key = tuple(entry[field] for field in KEY_FIELDS)
        if key in keys:
            raise GateError("Duplicate exception tuple")
        keys.add(key)
        if entry["status"] == "approved":
            verify_owner_approval(entry, owner_public_key)
    approved = {
        tuple(e[field] for field in KEY_FIELDS): e
        for e in policy["exceptions"]
        if e["status"] == "approved"
    }
    blocked, accepted = [], []
    for index, (path, image) in enumerate(reports):
        reference = references[index] if references is not None else None
        report, findings = load_report(path, image, reference)
        counts = Counter(f["Severity"] for f in findings)
        print(
            f"{path}: image={image} distribution={report['Metadata']['OS']['Name']} "
            + " ".join(f"{s}={counts[s]}" for s in SEVERITIES)
        )
        for f in findings:
            if f["Severity"] == "CRITICAL":
                blocked.append(f"CRITICAL {image} {f['VulnerabilityID']} {f['PkgName']}")
            if f["Severity"] != "HIGH":
                continue
            descriptor = f"{image} {f['VulnerabilityID']} {f['PkgName']} {f['InstalledVersion']}"
            if f.get("FixedVersion"):
                blocked.append(f"Fix available: {descriptor} -> {f['FixedVersion']}")
                continue
            if f.get("_class") != "os-pkgs":
                blocked.append(f"Application dependency HIGH: {descriptor}")
                continue
            key = (
                image,
                f["VulnerabilityID"],
                f["PkgName"],
                f["_source"],
                f["InstalledVersion"],
                "debian:" + report["Metadata"]["OS"]["Name"],
            )
            entry = approved.get(key)
            if not entry:
                blocked.append(f"Unapproved HIGH: {descriptor} source={f['_source']}")
                continue
            if f["Status"] != entry.get("scanner_status"):
                blocked.append(f"Scanner status changed: {descriptor}")
                continue
            try:
                check_vendor(entry, tracker)
            except GateError as exc:
                blocked.append(f"{descriptor}: {exc}")
                continue
            accepted.append(
                f"ACCEPTED RESIDUAL HIGH {descriptor} "
                f"source={f['_source']} expires={entry['expires_on']}"
            )
    return blocked, accepted


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("backend_report", type=Path)
    parser.add_argument("frontend_report", type=Path)
    parser.add_argument("--backend-image", required=True)
    parser.add_argument("--frontend-image", required=True)
    parser.add_argument("--backend-ref", required=True)
    parser.add_argument("--frontend-ref", required=True)
    parser.add_argument(
        "--exceptions", type=Path, default=Path("docs/security/cve-exceptions.json")
    )
    args = parser.parse_args(argv)
    try:
        tracker = load_tracker()
        blocked, accepted = evaluate(
            [
                (args.backend_report, args.backend_image),
                (args.frontend_report, args.frontend_image),
            ],
            args.exceptions,
            tracker,
            datetime.now(UTC).date(),
            [args.backend_ref, args.frontend_ref],
            trusted_owner_key(os.environ.get(OWNER_KEY_ENV)),
        )
    except (GateError, OSError, ValueError) as exc:
        print(f"Image security gate BLOCKED: {exc}", file=sys.stderr)
        return 1
    for item in accepted:
        print(item)
    for item in blocked:
        print(item, file=sys.stderr)
    result = "BLOCKED" if blocked else "passed"
    print(
        f"Image security gate {result}: {len(accepted)} accepted residual HIGH, "
        f"{len(blocked)} blocked"
    )
    return int(bool(blocked))


if __name__ == "__main__":
    sys.exit(main())
