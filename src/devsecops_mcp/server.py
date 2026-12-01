
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from fastmcp import FastMCP
from fastmcp.server.auth import StaticTokenVerifier, require_scopes


# --------------------------------------------------
# AUTHENTICATION & AUTHORIZATION
# --------------------------------------------------

AUTH_TOKEN = (
    os.environ.get("MCP_AUTH_TOKEN")
    or os.environ.get("MCP_CI_AUTH_TOKEN")
)
LIMITED_TOKEN = os.environ.get("MCP_LIMITED_TOKEN")
CI_TOKEN = os.environ.get("MCP_CI_AUTH_TOKEN")

ALL_TOOL_SCOPES = [
    "project:read",
    "security:scan",
    "findings:analyze",
    "reports:write",
]

tokens = {}

if AUTH_TOKEN:
    tokens[AUTH_TOKEN] = {
        "sub": "devsecops-client",
        "client_id": "devsecops-client",
        "scopes": ["mcp:access", *ALL_TOOL_SCOPES],
    }

if LIMITED_TOKEN:
    tokens[LIMITED_TOKEN] = {
        "sub": "limited-client",
        "client_id": "limited-client",
        "scopes": ["mcp:access"],
    }

if CI_TOKEN:
    if len(CI_TOKEN) < 32:
        raise RuntimeError(
            "MCP_CI_AUTH_TOKEN must contain at least 32 characters"
        )

    tokens[CI_TOKEN] = {
        "sub": "github-actions-cisco-scanner",
        "client_id": "github-actions-cisco-scanner",
        "scopes": ["mcp:access", *ALL_TOOL_SCOPES],
    }

auth = StaticTokenVerifier(tokens=tokens)

mcp = FastMCP(
    "DevSecOps Intelligence MCP",
    auth=auth,
)


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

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

AVAILABLE_SCANNERS = {
    "gitleaks",
    "semgrep",
    "trivy",
    "checkov",
    "syft",
    "grype",
}

SEVERITY_LEVELS = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "low": 1,
    "info": 0,
}


# --------------------------------------------------
# INPUT VALIDATION
# --------------------------------------------------

def validate_project_path(project_path: str) -> None:
    if not isinstance(project_path, str) or not project_path.strip():
        raise ValueError("project_path must be a non-empty string")


def resolve_project_path(project_path: str) -> Path:
    validate_project_path(project_path)

    candidate = (WORKSPACE / project_path).resolve()

    if not candidate.is_relative_to(WORKSPACE):
        raise ValueError("Access outside workspace is forbidden")

    if not candidate.is_dir():
        raise ValueError("Project directory does not exist")

    return candidate


def validate_scanners(scanners: list[str] | None) -> list[str]:
    if scanners is None:
        return sorted(AVAILABLE_SCANNERS)

    if not isinstance(scanners, list):
        raise ValueError("scanners must be a list")

    if any(
        not isinstance(scanner, str) or not scanner.strip()
        for scanner in scanners
    ):
        raise ValueError("Every scanner must be a non-empty string")

    invalid = set(scanners) - AVAILABLE_SCANNERS

    if invalid:
        raise ValueError(f"Unsupported scanners: {sorted(invalid)}")

    if len(scanners) != len(set(scanners)):
        raise ValueError("Duplicate scanners are not allowed")

    return scanners


def validate_findings(findings: list[dict]) -> None:
    if not isinstance(findings, list):
        raise ValueError("findings must be a list")

    if any(not isinstance(finding, dict) for finding in findings):
        raise ValueError("Every finding must be a dictionary")


def validate_project_name(project_name: str) -> None:
    if not isinstance(project_name, str) or not project_name.strip():
        raise ValueError("project_name must be a non-empty string")


# --------------------------------------------------
# PROJECT INSPECTION
# --------------------------------------------------

@mcp.tool(auth=require_scopes("project:read"))
def inspect_project(project_path: str = ".") -> dict:
    """Inspect a project and detect technologies and CI/CD configuration."""

    candidate = resolve_project_path(project_path)

    files = []
    directories = []
    technologies = set()

    max_files = 500

    for current, dirs, filenames in os.walk(candidate):
        dirs[:] = sorted(
            directory
            for directory in dirs
            if directory not in IGNORED_DIRS
        )

        current_path = Path(current)

        for directory in dirs:
            directories.append(
                str((current_path / directory).relative_to(candidate))
            )

        for filename in sorted(filenames):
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


# --------------------------------------------------
# SECURITY SCAN REQUEST VALIDATION
# --------------------------------------------------

@mcp.tool(auth=require_scopes("security:scan"))
def security_scan(
    project_path: str = ".",
    scanners: list[str] | None = None,
) -> dict:
    """Validate a security scan request and prepare selected scanners.

    Scanner execution in Kubernetes Sandbox will be added
    in the next phase.
    """

    candidate = resolve_project_path(project_path)
    selected = validate_scanners(scanners)

    return {
        "status": "prepared",
        "project": candidate.name,
        "scanners": selected,
        "execution": "Not implemented yet",
    }


# --------------------------------------------------
# FINDINGS ANALYSIS
# --------------------------------------------------

@mcp.tool(auth=require_scopes("findings:analyze"))
def analyze_findings(findings: list[dict]) -> dict:
    """Normalize security findings and summarize their severity."""

    validate_findings(findings)

    normalized = []
    seen = set()

    for finding in findings:
        severity = str(
            finding.get("severity", "info")
        ).lower()

        if severity not in SEVERITY_LEVELS:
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
        key=lambda item: SEVERITY_LEVELS[item["severity"]],
        reverse=True,
    )

    summary = {
        severity: sum(
            1
            for item in normalized
            if item["severity"] == severity
        )
        for severity in SEVERITY_LEVELS
    }

    return {
        "total_findings": len(normalized),
        "severity_summary": summary,
        "findings": normalized,
    }


# --------------------------------------------------
# SECURITY REPORT GENERATION
# --------------------------------------------------

@mcp.tool(auth=require_scopes("reports:write"))
def generate_report(
    project_name: str,
    findings: list[dict],
) -> dict:
    """Generate a JSON security report inside the reports directory."""

    validate_project_name(project_name)
    validate_findings(findings)

    analyzed = analyze_findings(findings)

    report = {
        "project": project_name.strip(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_findings": analyzed["total_findings"],
        "severity_summary": analyzed["severity_summary"],
        "findings": analyzed["findings"],
    }

    report_dir = Path("reports").resolve()
    report_dir.mkdir(parents=True, exist_ok=True)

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


# --------------------------------------------------
# SERVER ENTRYPOINT
# --------------------------------------------------

if __name__ == "__main__":
    if not AUTH_TOKEN or len(AUTH_TOKEN) < 32:
        raise RuntimeError(
            "MCP_AUTH_TOKEN must be configured "
            "with at least 32 characters"
        )

    if LIMITED_TOKEN and len(LIMITED_TOKEN) < 32:
        raise RuntimeError(
            "MCP_LIMITED_TOKEN must contain at least 32 characters"
        )

    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=8000,
    )
