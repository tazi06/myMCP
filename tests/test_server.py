import json

import pytest

from devsecops_mcp import server


def test_inspect_project(tmp_path, monkeypatch):
    project = tmp_path / "demo-project"
    project.mkdir()
    (project / "Dockerfile").write_text("FROM python:3.11")

    monkeypatch.setattr(server, "WORKSPACE", tmp_path)

    result = server.inspect_project("demo-project")

    assert result["project"] == "demo-project"
    assert "Dockerfile" in result["files"]
    assert "Dockerfile" in result["detected_configurations"]


def test_inspect_project_blocks_path_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "WORKSPACE", tmp_path)

    with pytest.raises(ValueError, match="outside workspace"):
        server.inspect_project("../")


def test_security_scan_rejects_unknown_scanner(tmp_path, monkeypatch):
    project = tmp_path / "demo-project"
    project.mkdir()

    monkeypatch.setattr(server, "WORKSPACE", tmp_path)

    with pytest.raises(ValueError, match="Unsupported scanners"):
        server.security_scan("demo-project", ["unknown-scanner"])


def test_analyze_findings_deduplicates_and_sorts():
    findings = [
        {"scanner": "trivy", "title": "Issue A", "severity": "low"},
        {"scanner": "semgrep", "title": "Issue B", "severity": "critical"},
        {"scanner": "trivy", "title": "Issue A", "severity": "low"},
    ]

    result = server.analyze_findings(findings)

    assert result["total_findings"] == 2
    assert result["findings"][0]["severity"] == "critical"
    assert result["severity_summary"]["low"] == 1


def test_generate_report(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    result = server.generate_report(
        "demo-project",
        [{"scanner": "trivy", "title": "Test issue", "severity": "high"}],
    )

    report_path = tmp_path / "reports" / "security-report.json"
    report = json.loads(report_path.read_text())

    assert result["status"] == "generated"
    assert report["project"] == "demo-project"
    assert report["total_findings"] == 1
    assert report["severity_summary"]["high"] == 1
