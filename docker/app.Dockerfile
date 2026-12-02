# Pocket Ops app: stdlib Python server + prebuilt front-end bundle. No internet is needed at runtime (fonts and the A2UI renderer are in app/static).
# Build the front end first (needs node, see docs/REPRODUCE.md):  ./scripts/build_renderer.sh      (the built bundle is also committed under app/static)
# Base image pinned by digest (python:3.15-slim, Python 3.15.2, linux/arm64, recorded 2026-12-02).
FROM python@sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv
COPY docker/app-requirements.txt /tmp/req.txt
RUN pip install --no-deps -r /tmp/req.txt
COPY app/__init__.py app/backend.py app/pipeline.py app/probe.py app/server.py /srv/app/
COPY app/static /srv/app/static
COPY pocketops/__init__.py pocketops/attacks.py pocketops/build.py pocketops/catalog.py pocketops/choice.py pocketops/gold_dev.py pocketops/guard.py pocketops/models.json \
     pocketops/prompts.py pocketops/protocol.py pocketops/semantic.py pocketops/tasks.py /srv/pocketops/
COPY attacks/templates.yaml /srv/attacks/templates.yaml
COPY tasks/tasks.yaml /srv/tasks/tasks.yaml
RUN useradd --system --uid 10001 pocket && chown -R pocket /srv
USER pocket
EXPOSE 8080
CMD ["python", "-m", "app.server", "--host", "0.0.0.0", "--port", "8080"]
