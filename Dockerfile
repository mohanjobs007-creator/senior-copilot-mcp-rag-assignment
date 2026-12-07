FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/apps/backend:/app/apps/alarm-api:/app/mcp-servers/alarm-management

COPY requirements.txt .

RUN python -m pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /app/data /app/.chroma

EXPOSE 8000 9000 8501

CMD ["python", "-m", "streamlit", "run", "apps/frontend/app.py", "--server.address=0.0.0.0"]
