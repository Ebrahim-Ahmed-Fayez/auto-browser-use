# Single image that runs the whole sandbox: a headed Chromium driven by a
# browser-use Agent, exposed through Gradio (7860) and noVNC (6080).
FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive \
	PYTHONUNBUFFERED=1 \
	DISPLAY=:99 \
	PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

# Virtual display + VNC + web VNC + reverse proxy + supervisor + browser fonts.
# (gettext-base provides envsubst, used by start.sh to template the nginx port.)
RUN apt-get update && apt-get install -y --no-install-recommends \
		xvfb \
		x11vnc \
		novnc \
		websockify \
		nginx \
		gettext-base \
		supervisor \
		bash \
		ca-certificates \
		fonts-liberation \
	&& rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Bring in the uv binary for fast, reproducible installs.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

COPY requirements.txt .
# Install python deps (uv, fast), then the Chromium binary (with its system
# libs) into PLAYWRIGHT_BROWSERS_PATH where browser-use discovers it.
RUN uv pip install --system --no-cache -r requirements.txt \
	&& playwright install --with-deps chromium

COPY . /app
RUN chmod +x /app/start.sh

# Single public port: nginx serves the Gradio UI at / and noVNC at /vnc/.
# On Back4App, set the App Settings port to 7860 (or set the PORT env var).
EXPOSE 7860

CMD ["bash", "/app/start.sh"]
