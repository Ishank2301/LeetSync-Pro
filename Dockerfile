FROM node:24-alpine AS client
WORKDIR /client
COPY package*.json ./
RUN npm ci
COPY index.html vite.config.ts tsconfig.json ./
COPY src ./src
COPY public ./public
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd -m dashboard && mkdir /data && chown dashboard /data
COPY backend/app ./backend/app
COPY --from=client /client/dist ./dist
ENV DATA_DIR=/data PORT=8000
USER dashboard
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT"]
