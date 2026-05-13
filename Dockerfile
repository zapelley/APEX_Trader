# Start from a slim Python 3.12 base image
# "slim" = minimal Debian + Python, much smaller than the default
FROM python:3.12-slim

# All subsequent commands run in /app inside the container
WORKDIR /app

# Copy the project metadata and source code
# pyproject.toml first so we get dependency caching
COPY pyproject.toml ./
COPY apex_mcp/ ./apex_mcp/

# Install the project (non-editable; we don't need to edit code inside the container)
RUN pip install --no-cache-dir .

# Environment variables for HTTP server mode
# These can be overridden at runtime with `-e` flags or fly secrets
ENV MCP_TRANSPORT=streamable-http
ENV MCP_HOST=0.0.0.0
ENV PORT=8000

# Document which port the container listens on
# (EXPOSE is informational; actual port publishing is via `docker run -p`)
EXPOSE 8000

# What to execute when a container starts from this image
CMD ["python", "-m", "apex_mcp.server"]
