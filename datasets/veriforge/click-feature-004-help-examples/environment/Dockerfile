# Agent environment for a VeriForge task generated from pallets/click.
# Builds the organiser-approved baseline and nothing else: no reference solution and no
# verifier tests are copied into this image (Harbor uploads tests/ only to the separate
# verifier container, after the agent has finished).
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates less \
    && rm -rf /var/lib/apt/lists/*

ARG REPOSITORY_URL=https://github.com/pallets/click
ARG BASE_COMMIT=57d9ac6c2cf793217c7d7b5386281539f17d701c

# Fetch exactly the approved commit (shallow, by SHA), verify it, and drop the remote so
# no later upstream history is present in the image.
RUN git init --quiet /app \
    && git -C /app remote add origin "${REPOSITORY_URL}" \
    && git -C /app fetch --quiet --depth 1 origin "${BASE_COMMIT}" \
    && git -C /app checkout --quiet --detach FETCH_HEAD \
    && test "$(git -C /app rev-parse HEAD)" = "${BASE_COMMIT}" \
    && git -C /app remote remove origin \
    && git config --system --add safe.directory /app

RUN python -m pip install \
        pytest==9.2.0 \
        iniconfig==2.3.1 \
        packaging==26.4 \
        pluggy==1.7.0 \
        Pygments==2.21.0 \
        flit_core==3.12.0 \
    && python -m pip install --no-build-isolation --no-deps -e /app

RUN useradd --create-home --uid 1000 agent \
    && chown -R agent:agent /app

WORKDIR /app
