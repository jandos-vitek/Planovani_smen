import multiprocessing
import os
import signal
import threading
import traceback

from search import ScheduleSearch

PROGRESS_INTERVAL = 20000
SCHEDULE_BATCH_SIZE = 100


def reserve_place(counter, maximum):
    with counter.get_lock():
        if counter.value >= maximum:
            return False
        counter.value = counter.value + 1
        return True


class WorkerSearch(ScheduleSearch):
    def __init__(self, worker_number, settings, shared):
        super().__init__(settings["scenario"], settings["limit"], settings["max_saved_count"])
        self.worker_number = worker_number
        self.message_queue = shared["message_queue"]
        self.stop_event = shared["stop_event"]
        self.resume_event = shared["resume_event"]
        self.found_counter = shared["found_counter"]
        self.saved_counter = shared["saved_counter"]
        self.is_stopped = False
        self.is_saving = True

    def should_stop(self):
        if self.checked_count >= PROGRESS_INTERVAL:
            self.send_progress()
            self.wait_if_paused()
            if self.stop_event.is_set():
                self.is_stopped = True
        return self.is_stopped

    def wait_if_paused(self):
        if self.resume_event.is_set():
            return
        self.send_message("worker_paused", None)
        self.resume_event.wait()
        self.send_message("worker_resumed", None)

    def record_schedule(self):
        if self.limit is not None:
            if not reserve_place(self.found_counter, self.limit):
                self.is_stopped = True
                return
        self.found_count = self.found_count + 1
        if self.is_saving:
            self.save_schedule()

    def save_schedule(self):
        if not reserve_place(self.saved_counter, self.max_saved_count):
            self.is_saving = False
            return
        finished_schedule = tuple(self.schedule)
        self.saved_schedules.append(finished_schedule)
        if len(self.saved_schedules) >= SCHEDULE_BATCH_SIZE:
            self.send_progress()

    def send_message(self, message_type, content):
        message = {"type": message_type, "worker": self.worker_number, "content": content}
        self.message_queue.put(message)

    def send_progress(self):
        content = {
            "checked_count": self.checked_count,
            "found_count": self.found_count,
            "furthest_index": self.furthest_index,
            "schedules": self.saved_schedules,
        }
        self.send_message("progress", content)
        self.checked_count = 0
        self.found_count = 0
        self.saved_schedules = []

    def search_task(self, start):
        self.checked_count = self.checked_count + 1
        for index in range(len(start)):
            self.add_team(self.slots[index], start[index])
        self.search_from(len(start))
        for index in range(len(start) - 1, -1, -1):
            self.remove_team(self.slots[index], start[index])

    def process_tasks(self, task_queue):
        while True:
            task = task_queue.get()
            if task is None:
                break
            self.wait_if_paused()
            if self.is_stopped or self.stop_event.is_set():
                continue
            self.send_message("task_started", task["number"])
            self.search_task(task["start"])
            self.send_progress()
            if not self.is_stopped:
                self.send_message("task_finished", task["number"])


def exit_after_parent():
    parent = multiprocessing.parent_process()
    parent.join()
    os._exit(1)


def run_worker(worker_number, settings, shared):
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    parent_watcher = threading.Thread(target=exit_after_parent, daemon=True)
    parent_watcher.start()
    try:
        search = WorkerSearch(worker_number, settings, shared)
        search.process_tasks(shared["task_queue"])
        message = {"type": "worker_finished", "worker": worker_number, "content": None}
    except Exception:
        error_text = traceback.format_exc()
        message = {"type": "worker_failed", "worker": worker_number, "content": error_text}
    shared["message_queue"].put(message)
