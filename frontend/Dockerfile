# CausalTrace frontend: build with Node, serve with nginx (proxies /api to the backend).
# NOTE: written but not built/tested locally (Docker not installed on the dev machine).
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
