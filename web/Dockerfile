FROM node:22-slim AS deps
WORKDIR /srv/web
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-slim AS builder
WORKDIR /srv/web
ENV NEXT_TELEMETRY_DISABLED=1
# Rewrites are baked into the routes manifest at build time, so this has to be a build argument
# rather than a runtime environment variable. Changing it later means rebuilding the image.
ARG API_ORIGIN=http://api.tailor.local:8000
ENV API_ORIGIN=$API_ORIGIN
COPY --from=deps /srv/web/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-slim AS runner
WORKDIR /srv/web
# server.js reads PORT and HOSTNAME; 0.0.0.0 is required for the ALB to reach the task.
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
RUN groupadd --system --gid 1001 nodejs && useradd --system --uid 1001 --gid nodejs nextjs
# standalone's server.js serves neither `public` nor `.next/static` on its own, so both are copied
# in beside it. Order matters: standalone unpacks into the workdir root.
COPY --from=builder --chown=nextjs:nodejs /srv/web/public ./public
COPY --from=builder --chown=nextjs:nodejs /srv/web/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /srv/web/.next/static ./.next/static
USER nextjs
EXPOSE 3000
CMD ["node", "server.js"]
