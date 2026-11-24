# syntax=docker/dockerfile:1
# Monitor: stdlib HTTP server + pymongo + kafka-python (read-only probes). Build context = services/monitor/
FROM python:3.10-slim-bookworm
RUN pip install --no-cache-dir kafka-python==2.0.2 pymongo==3.11.4 \
 && useradd --system --uid 10001 --home /app app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY monitor.py /app/monitor.py
USER app
EXPOSE 9100
HEALTHCHECK --interval=15s --timeout=3s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:9100/health', timeout=2).status==200 else 1)"
CMD ["python", "monitor.py"]
