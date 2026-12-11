FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home --uid 10001 appuser

COPY app ./app
COPY scripts ./scripts
COPY resources/raw_skill ./resources/raw_skill
# 术语库是仓库里的产物（build_glossary.py 出中英西，merge_de_glossary.py 补德语），
# 构建时不能再重算：重算会把德语那 850 条冲掉。
COPY resources/cleaned/glossary.json ./resources/cleaned/glossary.json
# 人工修正层与不翻译名单：运行时读取，必须进镜像。
COPY resources/cleaned/glossary_overrides.json ./resources/cleaned/glossary_overrides.json
COPY resources/protected_entities.json ./resources/protected_entities.json

RUN chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).read()"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
