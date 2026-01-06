# MCP Athena Analytics Server - Docker Image
# Security-isolated container for AWS Athena access

FROM python:3.13-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN useradd -m -u 1000 -s /bin/bash mcp

# Set working directory
WORKDIR /app

# Copy only requirements first for layer caching
COPY app/requirements.txt /app/app/requirements.txt
COPY mcp_athena_analytics/requirements.txt /app/mcp_athena_analytics/requirements.txt

# Install Python dependencies
RUN pip install --no-cache-dir -r app/requirements.txt && \
    pip install --no-cache-dir -r mcp_athena_analytics/requirements.txt

# Copy application code
COPY app/ /app/app/
COPY mcp_athena_analytics/ /app/mcp_athena_analytics/

# Create tmp directory for logs
RUN mkdir -p /app/tmp && chown mcp:mcp /app/tmp

# Switch to non-root user
USER mcp

# Expose HTTP port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Run server
CMD ["python", "mcp_athena_analytics/server_http.py"]
