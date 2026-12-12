# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
# oh-queue's backend image, with this photo source added.
#
# BASE is a backend image built from oh-queue's `prod` target, or from `dev`
# for docker-compose.yml. APP_USER is the user that the base image runs as: `app`
# in `prod`, `root` in `dev`. The compose files set both.
ARG BASE=oh-queue-backend:prod
FROM ${BASE}
ARG APP_USER=app

USER root

# Install the dependencies into the backend's venv. A package that the backend
# already has, such as pydantic-settings, keeps the backend's version: oh-queue's
# lock pinned it. Each other package takes the version and the hash in this
# source's uv.lock. `uv pip check` then fails the build when a version does not
# satisfy what another package needs.
COPY pyproject.toml uv.lock /tmp/school-photos/
RUN cd /tmp/school-photos \
    && uv pip freeze --python /opt/venv/bin/python \
        | sed -E 's/[=@ ].*//; s/^/--no-emit-package=/' > installed.args \
    && uv export --quiet --frozen --no-dev --no-emit-project $(cat installed.args) \
        --output-file requirements.txt \
    && uv pip install --python /opt/venv/bin/python --no-cache \
        --require-hashes --no-deps -r requirements.txt \
    && uv pip check --python /opt/venv/bin/python \
    && cd / && rm -rf /tmp/school-photos

# The source is on the path, not installed. An install would build the package
# with a build backend from PyPI that no lock pins.
COPY src /opt/school-photos/src
ENV PYTHONPATH=/opt/school-photos/src

USER ${APP_USER}
