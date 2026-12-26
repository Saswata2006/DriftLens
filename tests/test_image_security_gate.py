"""Deterministic regression checks for exact image security exceptions."""

import base64
import copy
import io
import json
import subprocess
import tempfile
from datetime import date
from functools import cache
from pathlib import Path

import pytest
from scripts import check_image_security as gate

IMAGE = "sha256:" + "a" * 64
OTHER_IMAGE = "sha256:" + "b" * 64
CVE = "CVE-2026-9538"
TODAY = date(2026, 12, 26)


@cache
def _test_keys():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        private = base / "owner.pem"
        public = base / "owner.der"
        subprocess.run(
            ["openssl", "genpkey", "-algorithm", "Ed25519", "-out", str(private)],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                "openssl",
                "pkey",
                "-in",
                str(private),
                "-pubout",
                "-outform",
                "DER",
                "-out",
                str(public),
            ],
            check=True,
            capture_output=True,
        )
        return private.read_bytes(), public.read_bytes()


def _sign(entry):
    private_key, _ = _test_keys()
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        (base / "owner.pem").write_bytes(private_key)
        (base / "payload.json").write_bytes(gate.approval_payload(entry))
        subprocess.run(
            [
                "openssl",
                "pkeyutl",
                "-sign",
                "-inkey",
                str(base / "owner.pem"),
                "-rawin",
                "-in",
                str(base / "payload.json"),
                "-out",
                str(base / "signature.bin"),
            ],
            check=True,
            capture_output=True,
        )
        entry["approval_signature"] = base64.b64encode(
            (base / "signature.bin").read_bytes()
        ).decode()


def _report(image=IMAGE, high=True):
    return {
        "SchemaVersion": 2,
        "ArtifactType": "container_image",
        "Trivy": {"Version": "0.77.0"},
        "ArtifactID": image,
        "ArtifactName": image,
        "Metadata": {"OS": {"Family": "debian", "Name": "13.8"}},
        "Results": [
            {
                "Class": "os-pkgs",
                "Type": "debian",
                "Packages": [
                    {
                        "ID": "perl-base@5.40.1-6+deb13u1",
                        "Name": "perl-base",
                        "SrcName": "perl",
                    }
                ],
                "Vulnerabilities": [
                    {
                        "Severity": "HIGH",
                        "VulnerabilityID": CVE,
                        "PkgName": "perl-base",
                        "PkgID": "perl-base@5.40.1-6+deb13u1",
                        "InstalledVersion": "5.40.1-6+deb13u1",
                        "Status": "fix_deferred",
                    }
                ]
                if high
                else [],
            },
            {
                "Class": "lang-pkgs",
                "Type": "python-pkg",
                "Packages": [{"ID": "safe-package@1.0", "Name": "safe-package", "Version": "1.0"}],
                "Vulnerabilities": [],
            },
        ],
    }


def _entry():
    return {
        "status": "approved",
        "image": IMAGE,
        "cve": CVE,
        "binary_package": "perl-base",
        "source_package": "perl",
        "installed_version": "5.40.1-6+deb13u1",
        "distribution": "debian:13.8",
        "review_recommendation": "conditional_local_only",
        "severity": "HIGH",
        "fixed_version": None,
        "vendor_status": "open",
        "vendor_trixie_version": "5.40.1-6+deb13u1",
        "advisory_url": f"https://security-tracker.debian.org/tracker/{CVE}",
        "scanner_status": "fix_deferred",
        "approved_by": "Test owner",
        "approved_at": "2026-12-26",
        "risk_rationale": "Module absent; residual OS package finding remains",
        "vendor_reason": "Minor issue; wait for regressions upstream sorted out",
        "vendor_reason_code": "postponed",
        "review_date": "2026-12-26",
        "expires_on": "2027-01-25",
        "exploit_prerequisites": "Crafted tar",
        "application_reachability": "No Perl tar route",
        "existing_mitigations": "Module absent",
        "remaining_uncertainty": "Operator use",
    }


def _tracker():
    return {
        "perl": {
            CVE: {
                "releases": {
                    "trixie": {
                        "status": "open",
                        "repositories": {"trixie": "5.40.1-6+deb13u1"},
                        "nodsa": "Minor issue; wait for regressions upstream sorted out",
                        "nodsa_reason": "postponed",
                    }
                }
            }
        }
    }


def _evaluate(
    tmp_path,
    backend=None,
    entry=None,
    tracker=None,
    frontend=None,
    sign=True,
    owner_key=True,
):
    backend = copy.deepcopy(_report() if backend is None else backend)
    frontend = copy.deepcopy(_report(OTHER_IMAGE, high=False) if frontend is None else frontend)
    entry = _entry() if entry is None else entry
    if entry["status"] == "approved" and sign:
        _sign(entry)
    policy = {"schema_version": 1, "exceptions": [entry]}
    paths = [tmp_path / "backend.json", tmp_path / "frontend.json"]
    paths[0].write_text(json.dumps(backend))
    paths[1].write_text(json.dumps(frontend))
    policy_path = tmp_path / "policy.json"
    policy_path.write_text(json.dumps(policy))
    return gate.evaluate(
        list(zip(paths, [IMAGE, OTHER_IMAGE], strict=True)),
        policy_path,
        _tracker() if tracker is None else tracker,
        TODAY,
        owner_public_key=_test_keys()[1] if owner_key else None,
    )


def test_approved_exact_finding_passes(tmp_path):
    blocked, accepted = _evaluate(tmp_path)
    assert blocked == []
    assert len(accepted) == 1
    assert "ACCEPTED RESIDUAL HIGH" in accepted[0]


def test_approval_fields_without_signature_cannot_activate(tmp_path):
    with pytest.raises(gate.GateError, match="approval_signature"):
        _evaluate(tmp_path, sign=False)


def test_approved_entry_without_trusted_key_cannot_activate(tmp_path):
    with pytest.raises(gate.GateError, match="trusted owner public key"):
        _evaluate(tmp_path, owner_key=False)


def test_forged_or_stale_signature_cannot_activate(tmp_path):
    entry = _entry()
    _sign(entry)
    entry["risk_rationale"] = "Changed after owner signature"
    with pytest.raises(gate.GateError, match="signature invalid"):
        _evaluate(tmp_path, entry=entry, sign=False)


def test_malformed_trusted_owner_key_blocks():
    with pytest.raises(gate.GateError, match="Malformed trusted owner public key"):
        gate.trusted_owner_key("not base64")
    with pytest.raises(gate.GateError, match="Ed25519 DER"):
        gate.trusted_owner_key(base64.b64encode(b"not a key").decode())


def test_available_fix_blocks_even_approved(tmp_path):
    report = _report()
    report["Results"][0]["Vulnerabilities"][0]["FixedVersion"] = "5.40.1-6+deb13u2"
    blocked, accepted = _evaluate(tmp_path, backend=report)
    assert "Fix available" in blocked[0]
    assert accepted == []


def test_unknown_high_blocks_independently(tmp_path):
    report = _report()
    extra = copy.deepcopy(report["Results"][0]["Vulnerabilities"][0])
    extra["VulnerabilityID"] = "CVE-2026-999999"
    report["Results"][0]["Vulnerabilities"].append(extra)
    blocked, accepted = _evaluate(tmp_path, backend=report)
    assert len(blocked) == 1
    assert "Unapproved HIGH" in blocked[0]
    assert len(accepted) == 1


def test_critical_blocks_independently(tmp_path):
    report = _report()
    extra = copy.deepcopy(report["Results"][0]["Vulnerabilities"][0])
    extra["Severity"] = "CRITICAL"
    report["Results"][0]["Vulnerabilities"].append(extra)
    blocked, accepted = _evaluate(tmp_path, backend=report)
    assert len(blocked) == 1 and "CRITICAL" in blocked[0]
    assert len(accepted) == 1


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("expires_on", "2026-12-26", "expiry"),
        ("expires_on", "2027-01-26", "expiry"),
        ("approved_by", "", "approved_by"),
        ("risk_rationale", "", "risk_rationale"),
        ("vendor_reason", "", "vendor_reason"),
        ("review_date", "garbage", "date"),
        ("review_date", "20261226", "review_date"),
        ("distribution", "debian:12", "distribution"),
        ("image", OTHER_IMAGE, "Unapproved HIGH"),
        ("cve", "CVE-2026-12345", "Unapproved HIGH"),
        ("binary_package", "perl-modules", "Unapproved HIGH"),
        ("source_package", "other", "Unapproved HIGH"),
        ("installed_version", "5.40.1-6", "Unapproved HIGH"),
        ("scanner_status", "affected", "Scanner status changed"),
        ("severity", "LOW", "unfixed HIGH"),
        ("fixed_version", "5.40.1-7", "unfixed HIGH"),
        ("vendor_status", "resolved", "fix/status"),
        ("vendor_trixie_version", "5.40.1-7", "package evidence"),
        ("review_recommendation", "defer_insufficient_evidence", "conditional owner-review"),
    ],
)
def test_exception_rejection(tmp_path, field, value, error):
    entry = _entry()
    entry[field] = value
    if field == "cve":
        entry["advisory_url"] = f"https://security-tracker.debian.org/tracker/{value}"
    if error in ("Unapproved HIGH", "Scanner status changed", "fix/status", "package evidence"):
        blocked, _ = _evaluate(tmp_path, entry=entry)
        assert error in blocked[0]
    else:
        with pytest.raises(gate.GateError, match=error):
            _evaluate(tmp_path, entry=entry)


def test_candidate_never_approves(tmp_path):
    entry = _entry()
    entry.update(status="candidate", approved_by="", approved_at="")
    blocked, accepted = _evaluate(tmp_path, entry=entry)
    assert "Unapproved HIGH" in blocked[0] and accepted == []


def test_candidate_cannot_claim_approval(tmp_path):
    entry = _entry()
    entry["status"] = "candidate"
    with pytest.raises(gate.GateError, match="Candidate must not"):
        _evaluate(tmp_path, entry=entry)


def test_duplicate_exception_is_malformed(tmp_path):
    entry = _entry()
    _sign(entry)
    policy_path = tmp_path / "policy.json"
    policy_path.write_text(json.dumps({"schema_version": 1, "exceptions": [entry, entry]}))
    with pytest.raises(gate.GateError, match="Duplicate"):
        gate.evaluate([], policy_path, _tracker(), TODAY, owner_public_key=_test_keys()[1])


def test_missing_policy_blocks(tmp_path):
    with pytest.raises(gate.GateError, match="Missing or invalid exception policy"):
        gate.evaluate([], tmp_path / "absent.json", _tracker(), TODAY)


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda t: t["perl"][CVE]["releases"]["trixie"].update(status="resolved"), "fix/status"),
        (
            lambda t: t["perl"][CVE]["releases"]["trixie"].update(fixed_version="5.40.1-7"),
            "fix/status",
        ),
        (
            lambda t: t["perl"][CVE]["releases"]["trixie"].update(nodsa="Different"),
            "reason changed",
        ),
        (
            lambda t: t["perl"][CVE]["releases"]["trixie"].update(nodsa_reason="other"),
            "classification changed",
        ),
        (
            lambda t: t["perl"][CVE]["releases"]["trixie"].update(repositories={}),
            "package evidence",
        ),
        (lambda t: t["perl"][CVE]["releases"]["trixie"].pop("nodsa"), "reason changed"),
        (
            lambda t: t["perl"][CVE]["releases"]["trixie"].update(repositories={"trixie": None}),
            "package evidence",
        ),
        (lambda t: t.clear(), "Missing Debian tracker evidence"),
    ],
)
def test_vendor_change_or_missing_evidence_blocks(tmp_path, mutation, message):
    tracker = _tracker()
    mutation(tracker)
    blocked, accepted = _evaluate(tmp_path, tracker=tracker)
    assert message in blocked[0] and accepted == []


def test_application_dependency_high_blocks(tmp_path):
    report = _report()
    report["Results"][1]["Vulnerabilities"].append(
        {
            "Severity": "HIGH",
            "VulnerabilityID": CVE,
            "PkgName": "perl-base",
            "InstalledVersion": "5.40.1-6+deb13u1",
            "Status": "affected",
            "SrcName": "perl",
        }
    )
    blocked, accepted = _evaluate(tmp_path, backend=report)
    assert "Application dependency HIGH" in blocked[0] and len(accepted) == 1


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda r: r.update(ArtifactID=OTHER_IMAGE), "Image ID mismatch"),
        (lambda r: r.pop("ArtifactName"), "scanned image reference"),
        (lambda r: r.pop("Trivy"), "Trivy report metadata"),
        (lambda r: r["Metadata"]["OS"].update(Name="12"), "distribution"),
        (lambda r: r.pop("Results"), "scan results"),
        (lambda r: r["Results"].pop(), "dependency scan"),
        (lambda r: r["Results"][0].pop("Vulnerabilities"), "OS vulnerability inventory"),
        (
            lambda r: r["Results"][0].update(Vulnerabilities="invalid"),
            "Malformed scan result",
        ),
    ],
)
def test_invalid_report_blocks(tmp_path, change, message):
    report = _report()
    change(report)
    with pytest.raises(gate.GateError, match=message):
        _evaluate(tmp_path, backend=report)


def test_missing_report_blocks(tmp_path):
    with pytest.raises(gate.GateError, match="Missing or invalid"):
        gate.load_report(tmp_path / "absent.json", IMAGE)


def test_built_image_reference_mismatch_blocks(tmp_path):
    path = tmp_path / "report.json"
    path.write_text(json.dumps(_report()))
    with pytest.raises(gate.GateError, match="Built image reference mismatch"):
        gate.load_report(path, IMAGE, OTHER_IMAGE)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            lambda r: r["Results"][0]["Vulnerabilities"][0].update(PkgID="perl-base@5.40.1-6"),
            "OS package identity mismatch",
        ),
        (
            lambda r: (
                r["Results"][0]["Packages"][0].update(SrcName="other-source"),
                r["Results"][0]["Vulnerabilities"][0].update(SrcName="perl"),
            ),
            "OS source package mismatch",
        ),
        (
            lambda r: r["Results"][0]["Packages"].append(
                copy.deepcopy(r["Results"][0]["Packages"][0])
            ),
            "Duplicate package identity",
        ),
    ],
)
def test_ambiguous_os_package_inventory_blocks(tmp_path, change, message):
    report = _report()
    change(report)
    with pytest.raises(gate.GateError, match=message):
        _evaluate(tmp_path, backend=report)


def test_unavailable_vendor_endpoint_blocks_main(monkeypatch, capsys):
    def unavailable():
        raise OSError("network unavailable")

    monkeypatch.setattr(gate, "load_tracker", unavailable)
    result = gate.main(
        [
            "backend.json",
            "frontend.json",
            "--backend-image",
            IMAGE,
            "--frontend-image",
            OTHER_IMAGE,
            "--backend-ref",
            IMAGE,
            "--frontend-ref",
            OTHER_IMAGE,
        ]
    )
    assert result == 1
    assert "network unavailable" in capsys.readouterr().err


def test_invalid_live_tracker_schema_blocks(monkeypatch):
    class Response(io.BytesIO):
        status = 200

    headers = {}

    def respond(request, timeout):
        headers["cache"] = request.get_header("Cache-control")
        headers["pragma"] = request.get_header("Pragma")
        return Response(b"{}")

    monkeypatch.setattr(gate, "urlopen", respond)
    with pytest.raises(gate.GateError, match="Invalid Debian tracker schema"):
        gate.load_tracker()
    assert headers == {"cache": "no-cache", "pragma": "no-cache"}


def test_tracker_schema_fixture_is_compatible():
    entry = _entry()
    gate.check_vendor(entry, _tracker())
    assert gate.TRACKER_URL == "https://security-tracker.debian.org/tracker/data/json"
