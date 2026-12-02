# ================================================================
# Dockerfile - AI Repository Doctor Frontend
# Multi-stage, optimized Node.js build + Nginx Alpine runtime
# ================================================================

# --- Stage 1: Build the React + Vite application ---
FROM node:20-alpine AS builder

WORKDIR /app

# Enable caching of dependency layers
COPY package.json package-lock.json ./

RUN npm ci

# Copy application source files
COPY . .

# Build argument for API base URL (defaults to relative /api or direct)
ARG VITE_API_BASE=""
ENV VITE_API_BASE=${VITE_API_BASE}

RUN npm run build


# --- Stage 2: Production Nginx Server ---
FROM nginx:alpine-slim AS runtime

# Remove default nginx static assets
RUN rm -rf /usr/share/nginx/html/*

# Copy built static assets from builder stage
COPY --from=builder /app/dist /usr/share/nginx/html

# Copy custom Nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Add non-root permissions for Nginx run paths
RUN touch /var/run/nginx.pid && \
    chown -R nginx:nginx /var/run/nginx.pid /var/cache/nginx /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://localhost/health || exit 1

CMD ["nginx", "-g", "daemon off;"]
