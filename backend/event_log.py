import os
import threading
from datetime import datetime


class EventLog:
    def __init__(self, path, run_id):
        self.path = path
        self.run_id = run_id
        self.lock = threading.Lock()
        path.parent.mkdir(exist_ok=True)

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
            try:
                with open(self.path, "a", encoding="utf-8") as file:
                    file.write(line)
                    file.flush()
                    os.fsync(file.fileno())
            except OSError as error:
                print("Událost se nepodařilo zapsat:", error, flush=True)
