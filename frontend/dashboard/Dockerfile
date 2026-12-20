FROM node:22-alpine AS builder

WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci

COPY . .
ARG VITE_CODEDNA_API_URL=http://127.0.0.1:8000
ARG VITE_MCP_URL=http://127.0.0.1:8000/mcp/
ENV VITE_CODEDNA_API_URL=${VITE_CODEDNA_API_URL}
ENV VITE_MCP_URL=${VITE_MCP_URL}
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/ || exit 1
