# MCP Security Platform

A Kubernetes-based platform for running, routing, testing, and securing
multiple Model Context Protocol (MCP) servers. The platform uses
**Agentgateway** as a centralized MCP gateway and integrates a custom
**DevSecOps MCP server** with a security-focused CI/CD pipeline.

> **Project status:** Development and integration project. The
> documentation distinguishes verified results from items that still
> require validation.

## Overview

The platform brings together three MCP servers behind a shared gateway:

-   **GitHub MCP** --- GitHub-related tools.
-   **Kubernetes MCP** --- Kubernetes cluster operations.
-   **DevSecOps MCP** --- custom security and reporting tools.

A LangChain agent running in Kaggle connects to the gateway using the
MCP client, discovers available tools, and invokes tools through the
configured routes.

### Verified project results

  Item                                                 Result
  -------------------------------------------- --------------
  MCP servers connected through Agentgateway                3
  Tools discovered by the LangChain client                 51
  GitHub MCP tools discovered                              27
  Kubernetes MCP tools discovered                          20
  Custom DevSecOps MCP tools discovered                     4
  Custom MCP automated tests                     45/45 passed

Tool discovery confirms that the client can see the tools. It does not,
by itself, prove that every tool has been successfully executed.

## Architecture

``` mermaid
flowchart TB
    A[LangChain Agent<br/>Kaggle + OpenRouter] -->|MCP client| G[Agentgateway]
    I[MCP Inspector] -->|MCP testing| G

    G -->|/github| GH[GitHub MCP]
    G -->|/mcp| K8S[Kubernetes MCP]
    G -->|/devsecops| DS[Custom DevSecOps MCP]

    DS --> S[Security tools]
    S --> R[Findings analysis]
    R --> P[Report generation]

    CI[GitHub Actions] -->|Build, scan and test| DS
    CI -->|Deployment workflow| K[K3s Cluster]
```

### Gateway routes

The configured gateway endpoint used during testing:

``` text
http://16.171.33.45:30253
```

  MCP server             Route
  ---------------------- --------------
  GitHub MCP             `/github`
  Kubernetes MCP         `/mcp`
  Custom DevSecOps MCP   `/devsecops`

The endpoint above is an environment-specific address. Replace it with
your current gateway address when deploying elsewhere.

## MCP Server Inventory

### 1. GitHub MCP

Provides GitHub tools through the `/github` gateway route.

Verified examples: - `get_me` - `search_repositories`

### 2. Kubernetes MCP

Provides Kubernetes tools through the `/mcp` gateway route.

Verified example: - `namespaces_list`

### 3. Custom DevSecOps MCP

A custom MCP server built with **FastMCP** and exposed through
Streamable HTTP.

The server currently exposes four tools:

  -----------------------------------------------------------------------
  Tool                    Purpose                 Required scope
  ----------------------- ----------------------- -----------------------
  `inspect_project`       Inspect a project and   `project:read`
                          its supported inputs    

  `security_scan`         Run configured security `security:scan`
                          scans                   

  `analyze_findings`      Analyze and organize    `findings:analyze`
                          scan findings           

  `generate_report`       Generate a security     `reports:write`
                          report                  
  -----------------------------------------------------------------------

## Custom MCP Server Security

The custom server includes security controls designed to protect tool
execution and project data.

### Authentication

Token-based authentication is used to identify clients connecting to the
MCP server. Tokens are supplied through environment variables and should
not be committed to source control.

Example environment variable names:

``` bash
MCP_AUTH_TOKEN=<strong-token>
MCP_LIMITED_TOKEN=<limited-token>
```

Use secret storage in deployment environments rather than hardcoding
real credentials.

### Authorization

Tool access is controlled through scopes. A client must hold the
required scope before it can invoke the corresponding tool.

``` text
project:read       -> inspect_project
security:scan      -> security_scan
findings:analyze   -> analyze_findings
reports:write      -> generate_report
```

### Input and execution safeguards

The project tests cover controls including:

-   Input validation for tool arguments.
-   Rejection of invalid project paths.
-   Path traversal protection.
-   Validation of scanner inputs and project names.
-   Handling of unknown scanners.
-   Findings deduplication and sorting.
-   Authentication and scope-based tool authorization.
-   MCP initialization, tool discovery, and tool-call behavior.

The exact guarantees depend on the current implementation and
configuration. Review the source code and tests before treating the
server as production-hardened.

## DevSecOps CI/CD Pipeline

The GitHub Actions workflow is designed to validate the MCP server, scan
its code and container artifacts, and deploy it to K3s.

### Pipeline stages

1.  **Gitleaks** --- detect exposed secrets.
2.  **Semgrep** --- static application security testing (SAST).
3.  **pip-audit** --- audit Python dependencies.
4.  **Pytest** --- run automated tests.
5.  **Trivy filesystem scan** --- scan project files and dependencies.
6.  **Checkov** --- inspect supported infrastructure and configuration
    files.
7.  **Cisco MCP Scanner** --- invoke the MCP security scanner through a
    custom shell wrapper.
8.  **Docker build** --- build the container image.
9.  **Container smoke test** --- start the image and check basic runtime
    health.
10. **Trivy image scan** --- scan the built container image.
11. **Syft** --- generate a CycloneDX software bill of materials (SBOM).
12. **Cosign** --- sign the SBOM.
13. **Docker Hub publish** --- publish the container image.
14. **Cosign** --- sign the container image.
15. **K3s deployment** --- update the deployed image and verify rollout
    status.

The actual workflow configuration is the source of truth for job
dependencies, conditions, credentials, and execution order.

### Cisco MCP Scanner status

The pipeline includes a wrapper script:

``` text
scripts/security/cisco_mcp_scan.sh
```

A previous local execution reported:

``` text
ERROR: Required command not found: mcp-scanner
```

This means the scanner CLI was not available in that execution
environment. The integration is present in the workflow design, but a
successful scan must be confirmed after installing the CLI and running
the scanner. No scan findings or successful scan result are claimed
here.

## Automated Tests

The custom MCP server test suite completed successfully:

``` text
45 passed
```

Test distribution:

  Test file                               Tests
  ------------------------------------ --------
  `tests/test_input_validation.py`           22
  `tests/test_mcp_protocol.py`                3
  `tests/test_server.py`                      5
  `tests/test_tool_authorization.py`         15
  **Total**                              **45**

Run the tests locally:

``` bash
pytest -v
```

These results describe the test run shared for this project. Re-run the
suite after code or configuration changes.

## MCP Inspection and Agent Integration

### MCP Inspector

MCP Inspector was used to connect to the MCP endpoints and inspect
available tools. Connections were tested separately for the individual
endpoints.

### LangChain agent in Kaggle

The agent uses LangChain's MCP client to discover tools and an
OpenAI-compatible API endpoint through OpenRouter.

Example model configuration:

``` python
from langchain_openai import ChatOpenAI

llm = ChatOpenAI(
    model="openrouter/free",
    api_key=api_key,
    base_url="https://openrouter.ai/api/v1",
    temperature=0,
)
```

The MCP client is configured to connect to the Agentgateway routes. The
agent then receives the discovered tools and can invoke them through the
gateway.

### Confirmed integration checks

The following operations were confirmed during testing:

-   MCP tool discovery across the three configured servers.
-   GitHub MCP: `get_me` and `search_repositories`.
-   Kubernetes MCP: `namespaces_list`.
-   Discovery of the four custom DevSecOps MCP tools.

Do not interpret tool discovery as proof that all four custom tools or
all 51 tools were successfully executed.

## Deployment and Operations

The platform runs on a K3s cluster. Deployment details such as node
sizing, complete namespace inventory, resource requests and limits,
ingress/network policies, and production-grade availability settings are
environment-specific and should be documented from the actual cluster
manifests.

Useful commands:

``` bash
# List nodes
kubectl get nodes -o wide

# List namespaces
kubectl get namespaces

# List pods across namespaces
kubectl get pods -A -o wide

# List services across namespaces
kubectl get services -A

# Inspect deployments in a namespace
kubectl get deployments -n <namespace>

# Inspect a deployment
kubectl describe deployment <deployment-name> -n <namespace>

# View pod logs
kubectl logs <pod-name> -n <namespace>

# Follow rollout status
kubectl rollout status deployment/<deployment-name> -n <namespace>
```

Replace placeholders with the real namespace and resource names in your
cluster.

## Security and Configuration Notes

-   Never commit access tokens, API keys, kubeconfig files, or private
    certificates.
-   Store secrets in an appropriate secret manager or Kubernetes Secret
    with suitable access controls.
-   Use TLS when exposing MCP endpoints beyond a trusted development
    network.
-   Apply least-privilege scopes to MCP clients.
-   Restrict network access to the gateway and backend MCP services.
-   Pin and review third-party actions, packages, and container base
    images.
-   Keep container images and dependencies updated.
-   Review scan findings and define explicit policies for blocking or
    allowing deployments.
-   Protect signing keys and verify signatures as part of the deployment
    or release process.
-   Treat tool output and external repository content as untrusted
    input.

## Current Limitations and Next Steps

The following items require additional evidence or implementation
details before this README can be considered complete production
documentation:

-   Add the full K3s node, namespace, pod, service, and network
    topology.
-   Add the actual Agentgateway configuration and Kubernetes manifests.
-   Document the custom MCP server's source tree and implementation
    details.
-   Include the complete GitHub Actions workflow and its required
    secrets and variables.
-   Install the Cisco MCP Scanner CLI in the intended runner and capture
    a successful scan result.
-   Add screenshots of the cluster, MCP Inspector, and Kaggle agent
    execution.
-   Document deployment rollback, backup, recovery, and operational
    procedures.
-   Add TLS, network policy, resource limits, and production readiness
    evidence.

## Repository Structure

The following is an illustrative structure based on the components
referenced in this project. Adjust it to match the actual repository:

``` text
.
├── .github/
│   └── workflows/
│       └── security.yml
├── scripts/
│   └── security/
│       └── cisco_mcp_scan.sh
├── tests/
│   ├── test_input_validation.py
│   ├── test_mcp_protocol.py
│   ├── test_server.py
│   └── test_tool_authorization.py
├── Dockerfile
├── requirements.txt
└── README.md
```

## Disclaimer

This README describes the architecture and test results shared for the
project. It is not a security certification or a claim that the platform
is production-ready. Verify the current code, deployment manifests, CI
workflow, scanner installation, and runtime configuration before using
the platform in a production environment.
