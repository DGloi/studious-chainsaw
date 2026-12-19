FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.17 /uv /bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src/pipelines/loan_reconciliation src/pipelines/loan_reconciliation
COPY data/landing data/landing

# Exact versions from uv.lock. dev group adds pytest, so the image can run the tests.
RUN uv sync --frozen --package loan-reconciliation --group dev
ENV PATH="/app/.venv/bin:$PATH"

CMD ["sh", "-c", "recon ingest && recon run"]
