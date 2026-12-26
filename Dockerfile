FROM python:3.14-slim

# no .pyc files in the image, and log lines reach docker logs straight away
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml README.md constraints.txt ./
COPY src ./src
# without the constraints a build would take the newest of everything, tested or not
RUN pip install --no-cache-dir -c constraints.txt .

# the app runs as a user that cannot change its own code; its home is where a SQLite file
# would go when no DEPTHMAP_DATABASE_URL is set
RUN useradd --create-home app
USER app
WORKDIR /home/app

EXPOSE 8000
# hosts such as Render pick the port and pass it in PORT. uvicorn would believe an
# X-Forwarded-For header from its own machine; DEPTHMAP_CLIENT_IP_HEADER names the one to use
CMD ["sh", "-c", "uvicorn depthmap.api:app --host 0.0.0.0 --port ${PORT:-8000} --no-proxy-headers"]
