
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MCP_WORKSPACE=/app/workspace

WORKDIR /app

RUN apt-get update && \
    apt-get upgrade -y && \
    rm -rf /var/lib/apt/lists/*

# Create non-root user and required directories
RUN groupadd --system mcp && \
    useradd --system --gid mcp --create-home mcp && \
    mkdir -p /app/workspace /app/reports && \
    chown -R mcp:mcp /app

# Install Python dependencies and MCP package
COPY pyproject.toml ./
COPY src/ ./src/

RUN python -m pip install --no-cache-dir --upgrade \
        "setuptools>=84.1.0" \
        "wheel>=0.46.2" \
        "jaraco.context>=6.1.0" && \
    python -m pip install --no-cache-dir .

# Run as non-root
USER mcp

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import socket; socket.create_connection(('127.0.0.1', 8000), timeout=2).close()"

CMD ["python", "-m", "devsecops_mcp.server"]
