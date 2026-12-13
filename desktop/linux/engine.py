"""One local engine per viewer. All callbacks run on the GTK main thread."""

import json
import os
import subprocess
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from gi.repository import GLib

HERE = Path(__file__).resolve().parent


def companion(filename, source):
    installed = HERE / filename
    return installed if installed.is_file() else HERE.parent / source


EXAMPLE = companion("examples/openebl-mzi.oas", "../tests/fixtures/public_layouts/openebl-mzi.oas")


class Engine:
    def __init__(self):
        self.process = None
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="layouttk")
        self.closed = False
        self.serial = 0
        self.running = False
        self.queue = deque()

    def request(self, op, callback, **params):
        """Only the newest queued frame matters, including during a drag."""
        self.serial += 1
        if op in (
            "frame",
            "open",
            "new",
            "add_cell",
            "draw",
            "transform",
            "duplicate",
            "relayer",
            "layer_boolean",
            "ring",
            "ring_pcell",
            "place",
            "remove_instance",
            "reshape",
            "translate",
            "delete",
            "boolean",
            "move",
            "set_text",
            "undo",
            "redo",
        ):
            self.queue = deque(job for job in self.queue if job[0]["op"] != "frame")
        self.queue.append((dict(id=self.serial, op=op, **params), callback))
        self._next()

    def _next(self):
        if self.closed or self.running or not self.queue:
            return
        request, callback = self.queue.popleft()
        self.running = True
        future = self.pool.submit(self._exchange, request)
        future.add_done_callback(lambda f: GLib.idle_add(self._done, f, callback))

    def _done(self, future, callback):
        self.running = False
        if self.closed:
            return
        try:
            report, error = future.result()
        except (OSError, ValueError, RuntimeError) as exc:
            report, error = None, str(exc)
        try:
            callback(report, error)
        finally:
            self._next()

    def _exchange(self, request):
        if self.process is None:
            binary = os.environ.get("LAYOUTTK_ENGINE") or companion(
                "layouttk-engine", "engine/target/release/layouttk-engine"
            )
            self.process = subprocess.Popen(
                [binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8"
            )
        if self.closed:  # Shutdown may have raced the initial spawn.
            self.process.terminate()
            self.process.wait()
            return None, None
        stream = self.process
        stream.stdin.write(json.dumps(request, separators=(",", ":")) + "\n")
        stream.stdin.flush()
        data = stream.stdout.readline()
        if not data:
            raise RuntimeError("The layout engine closed unexpectedly. Reopen the viewer.")
        reply = json.loads(data)
        if reply.get("id") != request["id"]:
            raise RuntimeError("Unexpected response from layouttk-engine.")
        return reply.get("report"), None if reply["ok"] else reply["error"]

    def close(self):
        self.closed = True
        self.queue.clear()
        self.pool.shutdown(wait=False, cancel_futures=True)
        stream = self.process
        if stream and stream.poll() is None:
            stream.terminate()
            try:
                stream.wait(timeout=1)
            except subprocess.TimeoutExpired:
                stream.kill()
                stream.wait()
