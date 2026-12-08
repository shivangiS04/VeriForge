# VeriForge read-only public demo.
#
# Serves the dashboard (/harbor and /) over the committed evidence. It never runs Docker,
# Harbor, generated code or a target repository's tests: VERIFORGE_PUBLIC_DEMO=1 makes
# every code-executing endpoint answer 403.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    VERIFORGE_PUBLIC_DEMO=1 \
    PORT=8000

WORKDIR /app

COPY requirements-deploy.txt .
RUN pip install --no-deps -r requirements-deploy.txt

# Application code and the evidence it displays (see .dockerignore for what is excluded).
COPY veriforge ./veriforge
COPY web ./web
COPY runs ./runs
COPY datasets ./datasets
COPY fixtures ./fixtures
COPY demo ./demo
COPY docs ./docs
COPY readme.md LICENSE third_party_notices.md ./

# Run as an unprivileged user; the code and evidence stay read-only to it.
RUN useradd --create-home --uid 10001 veriforge \
 && chmod -R a-w /app
USER veriforge

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.environ.get('PORT','8000'), timeout=4)" || exit 1

# --proxy-headers: the platform terminates HTTPS and forwards the original scheme.
CMD ["sh", "-c", "exec uvicorn web.server:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*' --no-server-header --log-level info"]
