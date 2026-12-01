
import pytest

import devsecops_mcp.server as server


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    project = tmp_path / "test-project"
    project.mkdir()

    monkeypatch.setattr(server, "WORKSPACE", tmp_path)
    return project


@pytest.mark.parametrize("invalid_path", [None, 123, [], ""])
def test_inspect_project_rejects_invalid_path(workspace, invalid_path):
    with pytest.raises(ValueError):
        server.inspect_project(invalid_path)


@pytest.mark.parametrize("invalid_path", [None, 123, [], ""])
def test_security_scan_rejects_invalid_path(workspace, invalid_path):
    with pytest.raises(ValueError):
        server.security_scan(invalid_path)


@pytest.mark.parametrize(
    "invalid_scanners",
    ["gitleaks", {}, [123], [None]],
)
def test_security_scan_rejects_invalid_scanners(
    workspace, invalid_scanners
):
    with pytest.raises(ValueError):
        server.security_scan(scanners=invalid_scanners)


@pytest.mark.parametrize(
    "invalid_findings",
    [None, {}, "invalid", [None], [123]],
)
def test_analyze_findings_rejects_invalid_input(invalid_findings):
    with pytest.raises(ValueError):
        server.analyze_findings(invalid_findings)


@pytest.mark.parametrize(
    "invalid_name",
    [None, "", "   ", 123],
)
def test_generate_report_rejects_invalid_project_name(
    tmp_path, monkeypatch, invalid_name
):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValueError):
        server.generate_report(invalid_name, [])

    assert not (tmp_path / "reports").exists()


def test_generate_report_rejects_invalid_findings(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValueError):
        server.generate_report("test-project", [None])

    assert not (tmp_path / "reports").exists()
