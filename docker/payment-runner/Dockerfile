FROM python:3.12-slim AS dependencies
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv
WORKDIR /build
COPY pyproject.toml uv.lock ./
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never
RUN ["uv", "sync", "--locked", "--no-default-groups", "--group", "test", "--no-install-project"]

FROM python:3.12-slim
COPY --from=dependencies /opt/venv /opt/venv
COPY docker/payment-runner/driver.py /opt/runner/driver.py
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
USER 65532:65532
WORKDIR /workspace
ENTRYPOINT ["/opt/venv/bin/python", "/opt/runner/driver.py"]
