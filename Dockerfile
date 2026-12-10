FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SHOP_ENV=prod \
    SHOP_DATABASE_URL=sqlite:///./data/shop.db

WORKDIR /app

# 先装依赖再拷代码：改代码不触发依赖层重建
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY static ./static

# 非 root 运行；data/ 留给卷挂载
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8700

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8700/healthz')"

# 生产必须由环境提供 SHOP_SECRET_KEY，缺失时应用会拒绝启动
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8700", "--proxy-headers"]
