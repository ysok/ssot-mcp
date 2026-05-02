# syntax=docker/dockerfile:1
# Frontend image only (UBI 9). API and worker use ``deploy/app.Dockerfile`` (UBI 10, Python 3.12).
### Build (UBI 9 Node)
FROM registry.access.redhat.com/ubi9/nodejs-20:latest AS build
USER 0
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend .
ARG VITE_API_BASE=/api
ENV VITE_API_BASE=${VITE_API_BASE}
RUN npm run build

### Runtime (UBI 9 nginx-120)
# Stock image reads server snippets from /opt/app-root/etc/nginx.default.d/ — not /etc/nginx/conf.d/.
# Logs and pid still point at /var/log and /run by default; non-root `nginx` cannot write there.
# Nginx config sources: deploy/nginx/ (see README "Deploy layout").
FROM registry.access.redhat.com/ubi9/nginx-120:latest
USER 0
RUN sed -i 's|error_log /var/log/nginx/error.log;|error_log stderr notice;|' /etc/nginx/nginx.conf \
  && sed -i 's|pid /run/nginx.pid;|pid /tmp/nginx/nginx.pid;|' /etc/nginx/nginx.conf \
  && sed -i 's|access_log  /var/log/nginx/access.log|access_log /dev/stdout|' /etc/nginx/nginx.conf \
  && sed -i '/^worker_processes auto;/a user nginx nginx;' /etc/nginx/nginx.conf

COPY deploy/nginx/nginx-ubi-http-snippet.conf /opt/app-root/etc/nginx.d/00-ssot-mcp-temp-paths.conf
COPY deploy/nginx/nginx-frontend.default.d.conf /opt/app-root/etc/nginx.default.d/ssot-mcp.conf

# UBI default server root is /opt/app-root/src
COPY --from=build /app/dist /opt/app-root/src

RUN mkdir -p /tmp/nginx /tmp/nginx-client-body /tmp/nginx-proxy \
  && chmod 1777 /tmp/nginx-client-body /tmp/nginx-proxy \
  && chown nginx:nginx /tmp/nginx \
  && chmod 755 /tmp/nginx \
  && chown -R nginx:nginx /opt/app-root/src

EXPOSE 8080
# Master must start as root: unprivileged user hits /var/log/nginx/error.log before `error_log stderr` applies.
# Workers use `user nginx nginx` from the stock main config when present; UBI image has no `user` line, so workers run as root too (acceptable for this single-service container).
USER root
CMD ["nginx", "-g", "daemon off;"]
