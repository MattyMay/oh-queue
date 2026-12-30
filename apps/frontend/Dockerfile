# --- Development ------------------------------------------------------------
# Installs deps; the source is bind-mounted at runtime for Vite HMR.
# node_modules is kept in a container volume (see compose) so it isn't
# shadowed by the host mount. The stamp records the lockfile the packages
# came from; scripts/dev-container.sh installs again when it changes.
FROM node:24.24.0-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS dev
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci && sha256sum package-lock.json | cut -d ' ' -f 1 > node_modules/.lockfile-sha256
EXPOSE 5173
CMD ["sh", "scripts/dev-container.sh"]

# --- Build stage ------------------------------------------------------------
FROM node:24.24.0-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci
COPY . .
RUN npm run build

# --- Serve stage (production) ----------------------------------------------
# Serves the build over HTTPS and proxies /api to the backend. It expects the
# certificate directory at /etc/nginx/tls. TLS_CERT_FILE and TLS_KEY_FILE
# name the files in it.
FROM nginx:1.31.11-alpine@sha256:25a0ee122bb000ec1286aa01f6dd34c8e01fb1a2c730e723398c513093cdc2c8 AS serve
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80 443
