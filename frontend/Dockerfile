# Stage 1: Build React application
FROM node:22-alpine AS build

WORKDIR /app

# Optional corporate root CA(s): drop PEM *.crt files into frontend/certs/. Works with no files.
COPY certs/ /tmp/certs/
RUN mkdir -p /usr/local/share/ca-extra && \
    (cat /tmp/certs/*.crt > /usr/local/share/ca-extra/extra.pem 2>/dev/null || true)
ENV NODE_EXTRA_CA_CERTS=/usr/local/share/ca-extra/extra.pem

COPY package*.json ./
RUN npm ci

COPY . .

ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL

RUN npm run build

# Stage 2: Production Nginx Server
FROM nginx:alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
