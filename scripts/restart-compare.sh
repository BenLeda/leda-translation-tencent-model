#!/usr/bin/env bash
# 重建镜像并重启对照页容器。幂等：重复跑不会残留旧容器。
# 端口用 COMPARE_PORT 覆盖，默认 8080（8000 留给原有接口服务）。
set -euo pipefail

cd "$(dirname "$0")/.."

NAME="${CONTAINER_NAME:-wig-compare}"
IMAGE="${IMAGE_NAME:-wig-compare:latest}"
PORT="${COMPARE_PORT:-8080}"
DATA_DIR="${FEEDBACK_DATA_DIR:-$PWD/data}"

if [[ ! -f .env ]]; then
  echo "缺少 .env：先按 .env.example 填好再启动。" >&2
  exit 1
fi

sudo -n docker build -q -t "$IMAGE" .
sudo -n install -d -o 10001 -g 10001 -m 0700 "$DATA_DIR"
sudo -n docker rm -f "$NAME" >/dev/null 2>&1 || true
sudo -n docker run -d --name "$NAME" --restart unless-stopped \
  --env-file .env -e FEEDBACK_DB_PATH=/data/feedback.db \
  -v "${DATA_DIR}:/data" -p "0.0.0.0:${PORT}:8000" "$IMAGE" >/dev/null

for _ in $(seq 1 30); do
  if curl -fsS -m 2 "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
    echo "${NAME} 已就绪：http://0.0.0.0:${PORT}/"
    exit 0
  fi
  sleep 2
done

echo "启动后健康检查没通过，最近日志：" >&2
sudo -n docker logs --tail 60 "$NAME" >&2 || true
exit 1
