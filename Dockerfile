# Image worker render: Node + ffmpeg + unzip.
# Untuk gaya v4 tambahkan HyperFrames + chrome-headless-shell di tahap deploy
# (lihat README bagian "Memasang HyperFrames").
FROM node:22-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg unzip ca-certificates fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY package.json ./
COPY src ./src
ENV PORT=8080 WORKER_HOME=/data
VOLUME ["/data"]
EXPOSE 8080
CMD ["node", "src/worker.js", "serve"]
