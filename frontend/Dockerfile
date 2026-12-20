# syntax=docker/dockerfile:1
# The build context is the REPOSITORY ROOT (so deploy/nginx.conf can be copied):
#   docker build --target runtime -f frontend/Dockerfile .

# ---- dev: used by docker compose (Angular dev server) ----
FROM node:24-slim AS dev
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ .
EXPOSE 4200
CMD ["npm", "start"]

# ---- build: production bundle ----
FROM node:24-slim AS build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- runtime: unprivileged nginx on 8080 ----
FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime
# The image renders /etc/nginx/templates/*.template with the environment at start
# (API_UPSTREAM, and NGINX_LOCAL_RESOLVERS, which the image fills from /etc/resolv.conf when NGINX_ENTRYPOINT_LOCAL_RESOLVERS is set) into /etc/nginx/conf.d/.
COPY deploy/nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /app/frontend/dist/*/browser /usr/share/nginx/html
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
EXPOSE 8080
