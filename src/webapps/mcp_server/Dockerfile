FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.17 /uv /bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src/webapps/mcp_server src/webapps/mcp_server

# dev group adds pytest, so the image can run the tests.
RUN uv sync --frozen --package mcp-server --group dev
ENV PATH="/app/.venv/bin:$PATH"

USER nobody
CMD ["warehouse-mcp"]
