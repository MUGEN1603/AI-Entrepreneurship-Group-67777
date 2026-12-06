FROM python:3.12-slim
WORKDIR /app
COPY requirements-mcp.txt .
RUN pip install --no-cache-dir -r requirements-mcp.txt
COPY . .
RUN useradd --uid 10001 --create-home claimmate && mkdir -p /data && chown claimmate:claimmate /data
USER claimmate
ENV CLAIMMATE_DATA=/data
EXPOSE 8765
VOLUME ["/data"]
CMD ["python", "-m", "claimmate_e", "mcp", "--host", "0.0.0.0", "--data", "/data", "--access", "/data/access.json"]

