# syntax=docker/dockerfile:1
# Admin React app (CRA, react-scripts 5). Build context: admin/   Extra context "cfg": docker/admin/
# package.json has "homepage": "/admin" and the router uses basename="/admin",
# so the build is served under /admin/ (left exactly as the app expects).

FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund --legacy-peer-deps
COPY . .

ARG REACT_APP_API_BASE_URL
ENV REACT_APP_API_BASE_URL=$REACT_APP_API_BASE_URL \
    CI=false \
    GENERATE_SOURCEMAP=false \
    NODE_OPTIONS=--max-old-space-size=4096
RUN npm run build


FROM nginx:1.27-alpine
COPY --from=cfg nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/build /usr/share/nginx/html/admin
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD wget -q --spider http://127.0.0.1/admin/ || exit 1
