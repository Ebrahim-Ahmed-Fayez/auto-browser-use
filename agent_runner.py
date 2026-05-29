"""Run a browser-use Agent with a *headed* browser for a configurable task.

Inside the Docker container the browser renders onto a virtual X display
(DISPLAY=:99) which is streamed over noVNC, so you can watch every step live.
Run this locally (with a real display) and it opens a normal Chrome window.

All configuration comes from environment variables (loaded from .env):
  LLM_BASE_URL  - OpenAI-compatible base URL (blank = api.openai.com)
  LLM_API_KEY   - API key for that endpoint
  LLM_MODEL     - model name, e.g. gpt-4o-mini or openai/gpt-4o-mini
  TASK          - default task description (editable from the UI per-run)
"""

from __future__ import annotations

import os

from browser_use import Agent, BrowserProfile, ChatOpenAI

# The task baked in by `browser-use sandbox`. Override per-run from the Gradio
# UI, or by changing TASK in your .env file.
DEFAULT_TASK = os.getenv("TASK") or "Open https://browser-use.com and summarise what the project does."


def build_llm() -> ChatOpenAI:
	"""OpenAI-compatible client. Works with OpenAI, OpenRouter, vLLM, Ollama, etc."""
	model = os.getenv("LLM_MODEL")
	if not model:
		raise RuntimeError("LLM_MODEL is not set — check your .env file or container env.")
	return ChatOpenAI(
		model=model,
		base_url=os.getenv("LLM_BASE_URL") or None,
		api_key=os.getenv("LLM_API_KEY") or None,
		# Some OpenAI-compatible providers (e.g. Gemini's OpenAI endpoint) reject
		# unknown fields like frequency_penalty, so omit it for broad compatibility.
		frequency_penalty=None,
	)


def build_browser_profile() -> BrowserProfile:
	"""A headed browser so you can watch it work over noVNC."""
	return BrowserProfile(
		headless=False,  # headed: render to the X display / a real window
		chromium_sandbox=False,  # required to run Chrome as root inside Docker
		window_size={"width": 1280, "height": 1024},
	)


def build_agent(task: str) -> Agent:
	return Agent(task=task, llm=build_llm(), browser_profile=build_browser_profile())


async def run_task(task: str | None = None):
	"""Run the agent once and return its AgentHistoryList."""
	resolved = (task or "").strip() or DEFAULT_TASK
	agent = build_agent(resolved)
	return await agent.run()
