# Single image that runs the whole sandbox: a headed Chromium driven by a
# browser-use Agent, exposed through Gradio (7860) and noVNC (6080).
FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive \
	PYTHONUNBUFFERED=1 \
	DISPLAY=:99 \
	PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

# Virtual display + VNC + web VNC + process supervisor + common browser fonts.
RUN apt-get update && apt-get install -y --no-install-recommends \
		xvfb \
		x11vnc \
		novnc \
		websockify \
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

# 7860 = Gradio UI, 6080 = noVNC live browser view.
EXPOSE 7860 6080

CMD ["supervisord", "-c", "/app/supervisord.conf"]
