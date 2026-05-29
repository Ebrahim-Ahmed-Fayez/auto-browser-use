"""Gradio UI to trigger the browser-use task, plus a live noVNC view of the browser.

Everything is served behind a single port by nginx (see nginx.conf.template), so
it works on hosts that expose only one public port (Back4App, Railway, Render,
Hugging Face Spaces, ...). Two paths on the same URL:
  - /            -> this Gradio UI (edit + run the task, watch logs)
  - /vnc/vnc.html -> noVNC, watch the headed browser live

This app itself only listens on an internal port; nginx proxies to it.
"""

from __future__ import annotations

import asyncio
import logging
import os
import queue

import gradio as gr
from dotenv import load_dotenv

from agent_runner import DEFAULT_TASK, run_task

load_dotenv()

# Port this app listens on. Locally that is the URL you open (7860). In Docker
# it is an INTERNAL port (overridden to 7861) that nginx proxies "/" to — the
# public port is nginx's PORT.
GRADIO_PORT = int(os.getenv("GRADIO_PORT", "7860"))


class _QueueLogHandler(logging.Handler):
	"""Pushes browser_use log records onto a queue so the UI can stream them."""

	def __init__(self, sink: "queue.Queue[str]") -> None:
		super().__init__()
		self.sink = sink

	def emit(self, record: logging.LogRecord) -> None:
		try:
			self.sink.put_nowait(self.format(record))
		except Exception:
			pass


async def run(task: str):
	"""Async generator: stream agent logs to the UI, then the final result."""
	sink: "queue.Queue[str]" = queue.Queue()
	handler = _QueueLogHandler(sink)
	handler.setFormatter(logging.Formatter("%(message)s"))
	bu_logger = logging.getLogger("browser_use")
	bu_logger.addHandler(handler)
	prev_level = bu_logger.level
	bu_logger.setLevel(logging.INFO)

	lines: list[str] = ["▶ Running task..."]
	yield "\n".join(lines), ""
	job = asyncio.create_task(run_task(task))
	try:
		while True:
			drained = False
			while not sink.empty():
				lines.append(sink.get_nowait())
				drained = True
			if drained:
				yield "\n".join(lines[-400:]), ""
			if job.done():
				break
			await asyncio.sleep(0.3)
		while not sink.empty():
			lines.append(sink.get_nowait())
		history = await job
		try:
			result = history.final_result() or ""
		except Exception:
			result = str(history)
		lines.append("\n✅ Done.")
		yield "\n".join(lines[-400:]), result
	except Exception as e:  # noqa: BLE001 - surface any failure to the UI
		lines.append(f"\n❌ Error: {e}")
		yield "\n".join(lines[-400:]), f"Error: {e}"
	finally:
		bu_logger.removeHandler(handler)
		bu_logger.setLevel(prev_level)


# Point the embedded noVNC iframe at the SAME origin under /vnc/ (nginx proxies
# it to websockify). Same-origin means it just works over HTTPS — no mixed
# content, no second public port needed.
_NOVNC_JS = (
	"() => {"
	"  const f = document.getElementById('novnc-frame');"
	"  if (f) { f.src = location.origin + '/vnc/vnc.html?autoconnect=true&resize=remote'; }"
	"}"
)


with gr.Blocks(title="browser-use sandbox") as demo:
	gr.Markdown("# browser-use sandbox\nRun your browser automation task and watch it live.")
	with gr.Row():
		with gr.Column(scale=1):
			task_box = gr.Textbox(
				label="Task",
				placeholder=DEFAULT_TASK,
				value="",
				lines=4,
			)
			run_btn = gr.Button("Run task", variant="primary")
			result_box = gr.Textbox(label="Result", lines=4)
			log_box = gr.Textbox(label="Agent logs", lines=18, autoscroll=True)
		with gr.Column(scale=1):
			gr.Markdown("### Live browser (noVNC)")
			gr.HTML(
				'<iframe id="novnc-frame" '
				'style="width:100%;height:70vh;border:1px solid #ddd;border-radius:8px;"></iframe>'
			)

	run_btn.click(run, inputs=task_box, outputs=[log_box, result_box], concurrency_limit=1)
	demo.load(None, None, None, js=_NOVNC_JS)


if __name__ == "__main__":
	# ssr_mode=False -> client-side rendering, so no Node.js is required in the
	# slim image. (SSR is off by default off-Spaces; we force it to be safe.)
	demo.queue(default_concurrency_limit=1).launch(
		server_name="0.0.0.0",
		server_port=GRADIO_PORT,
		ssr_mode=False,
		show_error=True,
	)
