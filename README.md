# DevSecOps Intelligence MCP

An authenticated Model Context Protocol (MCP) server for inspecting a project
workspace, preparing security-scan requests, analyzing supplied findings, and
writing JSON security reports.

> **Current scope:** `security_scan` validates the project and requested scanner
> names, then returns a prepared request. It does **not** execute those scanners.
> Scanner execution in a Kubernetes sandbox is not implemented yet.

## Features

- MCP over HTTP, served on port `8000` at `/mcp`.
- Static bearer-token authentication with per-tool scopes.
- Workspace-bounded project inspection with path traversal protection.
- Scanner-name validation for `gitleaks`, `semgrep`, `trivy`, `checkov`,
  `syft`, and `grype`.
- Finding normalization, deduplication, and severity summaries.
- JSON report generation.
- Docker image health check and non-root runtime.
- GitHub Actions checks, image scanning, SBOM generation, signing, publishing,
  and K3s deployment.

## MCP tools

| Tool | Required scope | Behavior |
| --- | --- | --- |
| `inspect_project` | `project:read` | Lists project files and directories and detects selected project/configuration files. It scans at most 500 files, omits configured ignored directories, and returns at most 200 directory entries. |
| `security_scan` | `security:scan` | Validates the project path and selected scanners, then returns a `prepared` result. It does not run scans. If `scanners` is omitted, all supported scanner names are returned. |
| `analyze_findings` | `findings:analyze` | Normalizes findings, removes duplicates by scanner/title/file, sorts by severity, and returns a severity summary. Unknown severities are treated as `info`. |
| `generate_report` | `reports:write` | Analyzes supplied findings and writes `reports/security-report.json` relative to the server's current working directory. |

`inspect_project` and `security_scan` accept a `project_path` relative to the
configured workspace. Paths that resolve outside the workspace are rejected.
Findings are supplied to `analyze_findings` and `generate_report`; they are not
retrieved from scanners by this server.

### Finding format

Each finding is a JSON object. The server recognizes these fields:

```json
{
  "scanner": "trivy",
  "title": "Example finding",
  "severity": "high",
  "file": "pyproject.toml",
  "description": "Example description"
}In this project, I built a Kubernetes-based infrastructure to deploy and manage multiple MCP servers through a centralized gateway using Agentgateway.

The architecture connects three MCP servers: GitHub MCP, Kubernetes MCP, and a custom DevSecOps MCP server.

The custom MCP server integrates security tools including Gitleaks, Semgrep, Trivy, Checkov, pip-audit, and Cisco MCP Scanner, alongside Docker, Syft, and Cosign for container security, SBOM generation, and image signing.

Security was also implemented at the MCP server level, with token-based authentication, scope-based authorization, input validation, and path traversal protection.

I wrote automated tests covering input validation, MCP protocol communication, server functionality, and access control. All 45 tests passed.

I also used MCP Inspector to inspect and test the MCP servers.

Finally, I connected all three MCP servers through Agentgateway to a LangChain agent running in Kaggle, powered by OpenRouter. The agent successfully discovered and executed tools from the connected MCP servers.

This project brings together Kubernetes, MCP infrastructure, DevSecOps, security automation, and AI agents in one integrated environment.
```

Missing fields receive defaults. Supported severities are `critical`, `high`,
`medium`, `low`, and `info`. Duplicate findings with the same scanner, title,
and file are reduced to one entry.

## Requirements

- Python `3.11` or newer.
- Docker, if building or running the container.
- For the Cisco MCP scan: `mcp-scanner`, `jq`, and a valid
  `MCP_CI_AUTH_TOKEN`.
- For the GitHub Actions deployment: a configured production environment, SSH
  access to the target VM, and a pre-existing K3s Deployment.

## Local setup

From the repository root:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[test]"
```

Set an authentication token of at least 32 characters and start the server:

```bash
export MCP_AUTH_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m devsecops_mcp.server
```

The server listens on `0.0.0.0:8000`; the MCP HTTP endpoint is
`http://localhost:8000/mcp`. MCP requests use a bearer token in the
`Authorization` header.

To allow a separate CI client token, set `MCP_CI_AUTH_TOKEN`. The server also
accepts it as the primary token when `MCP_AUTH_TOKEN` is not set. Both tokens
must be at least 32 characters. `MCP_LIMITED_TOKEN` is optional and receives
only `mcp:access`, so it cannot call the four tools unless more scopes are
explicitly assigned to that token in the server configuration.

### Environment variables

| Variable | Required | Description |
| --- | --- | --- |
| `MCP_AUTH_TOKEN` | Yes when running the server, unless `MCP_CI_AUTH_TOKEN` is set | Primary static bearer token. Must contain at least 32 characters. Receives access to all four tool scopes. |
| `MCP_CI_AUTH_TOKEN` | Optional locally; required by the Cisco scan workflow | CI token. Must contain at least 32 characters and receives access to all four tool scopes. If `MCP_AUTH_TOKEN` is unset, it also serves as the server's primary token. |
| `MCP_LIMITED_TOKEN` | No | Optional token with only `mcp:access`; it has no tool-specific scopes. Must contain at least 32 characters if set. |
| `MCP_WORKSPACE` | No | Root directory available to project-inspection and scan-preparation tools. Defaults to `./workspace`. |

Do not commit real tokens, private keys, kubeconfigs, or Docker Hub credentials.

## Run tests

Install the test extra, then run:

```bash
python -m pytest -v
```

The tests cover input validation, workspace path protections, findings/report
behavior, MCP initialization and tool discovery, and token/scope authorization.

## Docker

Build and run the image:

```bash
docker build --pull -t devsecops-mcp:local .
docker run --rm \
  -p 8000:8000 \
  -e MCP_AUTH_TOKEN="$MCP_AUTH_TOKEN" \
  -v "$PWD/workspace:/app/workspace" \
  -v "$PWD/reports:/app/reports" \
  devsecops-mcp:local
```

The image is based on `python:3.11-slim`, installs the package, runs as the
non-root `mcp` user, and declares a Docker health check that tests whether port
`8000` accepts TCP connections. The container uses `/app/workspace` as its
workspace by default. Mount `/app/reports` if generated reports need to persist
outside the container.

## Cisco MCP static scan

The repository script `scripts/security/cisco_mcp_scan.sh`:

1. Checks for `python`, `mcp-scanner`, and `jq`.
2. Runs `scripts/generate_mcp_tools.py` to query the local MCP app and write
   the discovered tool definitions to `reports/tools.json`.
3. Runs Cisco MCP Scanner's YARA static analyzer.
4. Checks that every discovered tool has a completed, safe result.

Set `MCP_CI_AUTH_TOKEN` before running the script. It must be at least 32
characters:

```bash
export MCP_CI_AUTH_TOKEN="<your-token>"
python -m pip install -e .
python -m pip install cisco-ai-mcp-scanner
# Install jq using your operating system's package manager.
bash scripts/security/cisco_mcp_scan.sh
```

The scan output is written to `reports/cisco-mcp-scan.json`. This script scans
the MCP tool definitions; it is separate from the `security_scan` MCP tool.

## Reports and generated files

- `reports/security-report.json`: output from the `generate_report` MCP tool.
- `reports/tools.json`: MCP tool snapshot generated for the Cisco scan.
- `reports/cisco-mcp-scan.json`: Cisco scanner output generated in CI.
- A local `reports/security-report.json` may contain sample/demo data; it is not
  evidence of a current scan of the repository.

Generated reports are ignored by Git except for files explicitly tracked by the
repository.

## GitHub Actions pipeline

`.github/workflows/pr-security.yml` runs for pull requests targeting `main` and
pushes to `main`.

| Job | Purpose |
| --- | --- |
| `gitleaks` | Detects secrets in repository history. |
| `semgrep` | Runs Semgrep's Python rules against `src` and `tests`. |
| `dependency-audit` | Installs the project and runs `pip-audit`. |
| `python-tests` | Compiles source/tests and runs pytest. |
| `trivy-fs` | Scans the repository filesystem for vulnerabilities, misconfiguration, and secrets. |
| `checkov` | Scans the Dockerfile. |
| `cisco-mcp-scanner` | Generates a tool snapshot, runs the Cisco YARA scanner, and enforces its results. This job is skipped for pull requests from forks because those runs do not receive repository secrets. |
| `docker-build` | Builds and smoke-tests the image, scans it with Trivy, generates an SBOM with Syft, and on pushes to `main` signs the SBOM, publishes the image, and signs the image with Cosign. |
| `deploy` | On a successful push to `main`, SSHes to the configured VM, updates the K3s Deployment image to the commit-SHA tag, and waits for rollout. |

The Docker Hub image is published as `testsonar21/mcp:<commit-sha>` and
`testsonar21/mcp:latest`. Publication and K3s deployment occur only on pushes
to `main`, after required checks pass.

### GitHub Actions configuration

Configure these values in the repository's `production` environment:

| Name | Type | Purpose |
| --- | --- | --- |
| `DEPLOY_SSH_KEY` | Secret | Private SSH key for the `deploy` account on the K3s VM. The matching public key must be in that account's `authorized_keys`. |
| `DEPLOY_KNOWN_HOSTS` | Secret | Verified SSH host-key entry for the deployment VM. |
| `DOCKER_USER` | Secret | Docker Hub username used to publish the image. |
| `DOCKER_PASSWORD` | Secret | Docker Hub access token/password. Prefer a scoped access token. |
| `MCP_CI_AUTH_TOKEN` | Secret | Token used by the Cisco scan and Docker smoke test. |

The deployment host is currently set to `` in the workflow. The
deploy job expects:

- SSH user `deploy` with the key above.
- `/home/deploy/.kube/config` configured to use the restricted deployment
  ServiceAccount.
- Namespace `mcp-system` and an existing Deployment named `mcp-server`.
- Exactly one container in that Deployment.
- RBAC allowing the deploy ServiceAccount to get, patch, and watch the named
  Deployment.
- If `testsonar21/mcp` is private, an image pull secret configured in the
  namespace and referenced by the Deployment.

The workflow updates the existing Deployment; it does not apply Kubernetes
manifests. The files under `k8s/` are currently empty placeholders. Configure
the application token as a Kubernetes Secret and reference it from the
Deployment; do not put its value in a manifest committed to Git.

## Repository layout

```text
.
├── .github/workflows/pr-security.yml  # CI, image publishing, and K3s deployment
├── config/                            # Empty configuration placeholder
├── k8s/                               # Empty Kubernetes manifest placeholders
├── reports/                           # Sample and generated scan/report data
├── scripts/
│   ├── deploy/k3s_deploy.sh           # Restricted K3s image rollout
│   ├── generate_mcp_tools.py          # Export MCP tool definitions
│   └── security/cisco_mcp_scan.sh     # Cisco scanner and result gate
├── src/devsecops_mcp/
│   ├── server.py                      # MCP server, tools, auth, validation
│   ├── core/                          # Package placeholder
│   ├── scanners/                      # Package placeholder
│   ├── security/                      # Package placeholder
│   └── tools/                         # Package placeholder
├── tests/                             # Unit, protocol, and authorization tests
├── workspace/demo-project/            # Example project used as workspace content
├── Dockerfile
└── pyproject.toml
```

## Security notes

- Tokens are static environment-configured credentials. Use long random values,
  keep them in a secret manager, and rotate them when exposed.
- The `MCP_LIMITED_TOKEN` currently has no tool-specific access.
- The `security_scan` MCP tool does not launch external scanner processes.
- The Docker health check verifies that the server port accepts connections;
  it does not authenticate to or exercise an MCP method.
- Review workflow permissions, third-party actions, and deployment RBAC before
  using this pipeline in a production environment.
