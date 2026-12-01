import os
from pathlib import Path

from fastmcp import FastMCP

mcp = FastMCP("DevSecOps Intelligence MCP")

WORKSPACE = Path(
    os.environ.get("MCP_WORKSPACE", "./workspace")
).resolve()

IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".terraform",
    ".pytest_cache",
}

IMPORTANT_FILES = {
    "Dockerfile",
    "docker-compose.yml",
    "compose.yaml",
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "go.mod",
    "Cargo.toml",
    "pom.xml",
    "Makefile",
}


@mcp.tool()
def inspect_project(project_path: str = ".") -> dict:
    """Inspect a project and detect its technologies and CI/CD configuration.

    Only reads files and directories inside the configured workspace.
    Does not execute project code.
    """

    candidate = (WORKSPACE / project_path).resolve()

    if not candidate.is_relative_to(WORKSPACE):
        raise ValueError("Access outside workspace is forbidden")

    if not candidate.is_dir():
        raise ValueError("Project directory does not exist")

    files = []
    directories = []
    technologies = set()

    max_files = 500

    for current, dirs, filenames in os.walk(candidate):
        dirs[:] = sorted(
            d for d in dirs if d not in IGNORED_DIRS
        )

        current_path = Path(current)

        for directory in dirs:
            directories.append(
                str((current_path / directory).relative_to(candidate))
            )

        for filename in filenames:
            relative = str(
                (current_path / filename).relative_to(candidate)
            )

            files.append(relative)

            if filename in IMPORTANT_FILES:
                technologies.add(filename)

            if relative.startswith(".github/workflows/"):
                technologies.add("GitHub Actions")

            if len(files) >= max_files:
                break

        if len(files) >= max_files:
            break

    return {
        "project": candidate.name,
        "files_count": len(files),
        "directories_count": len(directories),
        "files": files,
        "directories": directories[:200],
        "detected_configurations": sorted(technologies),
        "truncated": len(files) >= max_files,
    }



@mcp.tool()
def security_scan(
    project_path: str = ".",
    scanners: list[str] | None = None,
) -> dict:
    """Validate a security scan request and prepare the selected scanners.

    Scanner execution in Kubernetes Sandbox will be added in the next phase.
    """

    candidate = (WORKSPACE / project_path).resolve()

    if not candidate.is_relative_to(WORKSPACE):
        raise ValueError("Access outside workspace is forbidden")

    if not candidate.is_dir():
        raise ValueError("Project directory does not exist")

    available_scanners = {
        "gitleaks",
        "semgrep",
        "trivy",
        "checkov",
        "syft",
        "grype",
    }

    selected = scanners or sorted(available_scanners)
    invalid = set(selected) - available_scanners

    if invalid:
        raise ValueError(f"Unsupported scanners: {sorted(invalid)}")

    return {
        "status": "prepared",
        "project": candidate.name,
        "scanners": selected,
        "execution": "Not implemented yet",
    }


@mcp.tool()
def analyze_findings(findings: list[dict]) -> dict:
    """Normalize security findings and summarize their severity."""

    severity_levels = {
        "critical": 4,
        "high": 3,
        "medium": 2,
        "low": 1,
        "info": 0,
    }

    normalized = []
    seen = set()

    for finding in findings:
        severity = str(finding.get("severity", "info")).lower()

        if severity not in severity_levels:
            severity = "info"

        item = {
            "scanner": str(finding.get("scanner", "unknown")),
            "title": str(finding.get("title", "Untitled finding")),
            "severity": severity,
            "file": str(finding.get("file", "unknown")),
            "description": str(finding.get("description", "")),
        }

        fingerprint = (
            item["scanner"],
            item["title"],
            item["file"],
        )

        if fingerprint in seen:
            continue

        seen.add(fingerprint)
        normalized.append(item)

    normalized.sort(
        key=lambda item: severity_levels[item["severity"]],
        reverse=True,
    )

    summary = {
        severity: sum(
            1 for item in normalized
            if item["severity"] == severity
        )
        for severity in severity_levels
    }

    return {
        "total_findings": len(normalized),
        "severity_summary": summary,
        "findings": normalized,
    }


@mcp.tool()
def generate_report(
    project_name: str,
    findings: list[dict],
) -> dict:
    """Generate a JSON security report inside the reports directory."""

    import json
    from datetime import datetime, timezone

    report_dir = Path("reports").resolve()
    report_dir.mkdir(parents=True, exist_ok=True)

    analyzed = analyze_findings(findings)

    report = {
        "project": project_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_findings": analyzed["total_findings"],
        "severity_summary": analyzed["severity_summary"],
        "findings": analyzed["findings"],
    }

    report_path = report_dir / "security-report.json"

    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    return {
        "status": "generated",
        "report_path": str(report_path),
        "total_findings": report["total_findings"],
    }

if __name__ == "__main__":
    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=8000,
    )
