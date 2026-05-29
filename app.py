"""Gradio UI to trigger the browser-use task, plus a live noVNC view of the browser.

Endpoints when running in Docker:
  - http://<host>:7860  -> this Gradio UI (edit + run the task, watch logs)
  - http://<host>:6080  -> noVNC, watch the headed browser live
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

GRADIO_PORT = int(os.getenv("GRADIO_PORT", "7860"))
NOVNC_PORT = int(os.getenv("NOVNC_PORT", "6080"))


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


# Point the embedded noVNC iframe at the current host on the noVNC port. Done in
# JS on load so it works regardless of where the container is deployed.
_NOVNC_JS = (
	"() => {"
	"  const f = document.getElementById('novnc-frame');"
	"  if (f) { f.src = location.protocol + '//' + location.hostname + ':%d/vnc.html?autoconnect=true&resize=remote'; }"
	"}"
) % NOVNC_PORT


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
			gr.Markdown(f"### Live browser (noVNC, port {NOVNC_PORT})")
			gr.HTML(
				'<iframe id="novnc-frame" '
				'style="width:100%;height:70vh;border:1px solid #ddd;border-radius:8px;"></iframe>'
			)

	run_btn.click(run, inputs=task_box, outputs=[log_box, result_box], concurrency_limit=1)
	demo.load(None, None, None, js=_NOVNC_JS)


if __name__ == "__main__":
	demo.queue(default_concurrency_limit=1).launch(server_name="0.0.0.0", server_port=GRADIO_PORT)
