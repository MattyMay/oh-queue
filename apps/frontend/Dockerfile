# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183

# --- Development ------------------------------------------------------------
# Installs deps; the source is bind-mounted at runtime for Vite HMR.
# node_modules is kept in a container volume (see compose) so it isn't
# shadowed by the host mount. The stamp records the lockfile the packages
# came from; scripts/dev-container.sh installs again when it changes.
FROM node:24-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8 AS dev
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci && sha256sum package-lock.json | cut -d ' ' -f 1 > node_modules/.lockfile-sha256
EXPOSE 5173
CMD ["sh", "scripts/dev-container.sh"]

# --- Build stage ------------------------------------------------------------
FROM node:24-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8 AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# --- Serve stage (production) ----------------------------------------------
# Serves the build over HTTPS and proxies /api to the backend. It expects the
# certificate directory at /etc/nginx/tls. TLS_CERT_FILE and TLS_KEY_FILE
# name the files in it.
FROM nginx:1.30-alpine@sha256:f0727776f9401cbf050049551a438f4a5343b007220b14c9432af54a0bb9a849 AS serve
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80 443
