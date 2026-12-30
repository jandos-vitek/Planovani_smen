import os
import threading
import time
from datetime import datetime

SYNC_INTERVAL_SECONDS = 1


class EventLog:
    def __init__(self, path, run_id):
        self.run_id = run_id
        self.lock = threading.Lock()
        self.last_sync_time = 0
        path.parent.mkdir(parents=True, exist_ok=True)
        self.file = open(path, "a", encoding="utf-8")

    def write(self, event, detail="", worker=None, pid=None):
        current_time = datetime.now()
        time_text = current_time.isoformat(sep=" ", timespec="milliseconds")
        source = "coordinator"
        if worker is not None:
            source = f"worker {worker}"
        if pid is None:
            pid = os.getpid()
        line = f"{time_text} | {self.run_id} | {source} | PID {pid} | {event} | {detail}\n"
        with self.lock:
            if self.file.closed:
                return
            try:
                self.file.write(line)
                self.file.flush()
                self.sync_if_needed()
            except OSError as error:
                print("Událost se nepodařilo zapsat:", error, flush=True)

    def sync_if_needed(self):
        current_time = time.monotonic()
        if current_time - self.last_sync_time >= SYNC_INTERVAL_SECONDS:
            os.fsync(self.file.fileno())
            self.last_sync_time = current_time

    def close(self):
        with self.lock:
            if self.file.closed:
                return
            os.fsync(self.file.fileno())
            self.file.close()
