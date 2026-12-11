# syntax=docker/dockerfile:1
# oh-queue's backend image, with this photo source installed.
#
# BASE is a backend image built from oh-queue's `prod` target, or from `dev`
# for docker-compose.yml. APP_USER is the user that the base image runs as: `app`
# in `prod`, `root` in `dev`. The compose files set both.
ARG BASE=oh-queue-backend:prod
FROM ${BASE}
ARG APP_USER=app

USER root
COPY . /tmp/school-photos
RUN uv pip install --python /opt/venv/bin/python --no-cache /tmp/school-photos \
    && rm -rf /tmp/school-photos
USER ${APP_USER}
