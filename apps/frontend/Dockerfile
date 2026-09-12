# syntax=docker/dockerfile:1

# --- Development ------------------------------------------------------------
# Installs deps; the source is bind-mounted at runtime for Vite HMR.
# node_modules is kept in a container volume (see compose) so it isn't
# shadowed by the host mount. The stamp records the lockfile the packages
# came from; scripts/dev-container.sh installs again when it changes.
FROM node:24-slim AS dev
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci && sha256sum package-lock.json | cut -d ' ' -f 1 > node_modules/.lockfile-sha256
EXPOSE 5173
CMD ["sh", "scripts/dev-container.sh"]

# --- Build stage ------------------------------------------------------------
FROM node:24-slim AS build
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci
COPY . .
RUN npm run build

# --- Serve stage (production) ----------------------------------------------
FROM nginx:1.27-alpine AS serve
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
