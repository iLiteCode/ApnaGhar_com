# syntax=docker/dockerfile:1
# Customer React app (CRA, react-scripts 5). Build context: ApnaGhar-Customer/   Extra context "cfg": docker/customer/

FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund --legacy-peer-deps
COPY . .

# REACT_APP_* values are compiled into the bundle at build time.
ARG REACT_APP_API_URL
ARG REACT_APP_GOOGLE_MAPS_API_KEY
ARG REACT_APP_OPENAI_API_KEY
ENV REACT_APP_API_URL=$REACT_APP_API_URL \
    REACT_APP_GOOGLE_MAPS_API_KEY=$REACT_APP_GOOGLE_MAPS_API_KEY \
    REACT_APP_OPENAI_API_KEY=$REACT_APP_OPENAI_API_KEY \
    CI=false \
    GENERATE_SOURCEMAP=false \
    DISABLE_ESLINT_PLUGIN=true \
    NODE_OPTIONS=--max-old-space-size=2560
RUN npm run build


FROM nginx:1.27-alpine
COPY --from=cfg nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/build /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD wget -q --spider http://127.0.0.1/ || exit 1
