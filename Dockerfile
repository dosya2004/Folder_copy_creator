# Folder Sync engine (command-line). The drag & drop window (gui.py) runs natively on macOS.
ARG PYTHON_VERSION=3.13
FROM python:${PYTHON_VERSION}-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY thecode.py test_sync.py ./

# Run as a normal user, not root.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /data/source /data/replica /data/logs \
    && chown -R app:app /data
USER app

# Ctrl+C / `docker stop` both end the run cleanly ("Stopped by user" in the log).
STOPSIGNAL SIGINT

ENTRYPOINT ["python", "/app/thecode.py"]
# Defaults: sync every 10 seconds, 3 times. Override by passing your own arguments.
CMD ["/data/source", "/data/replica", "10", "3", "/data/logs/sync.log"]
