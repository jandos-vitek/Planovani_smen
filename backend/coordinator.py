import multiprocessing
import os
import queue
import threading
import time
import traceback

from search import ScheduleSearch
from worker import run_worker

TASKS_PER_PROCESS = 20
MESSAGE_QUEUE_SIZE = 100
MESSAGE_TIMEOUT_SECONDS = 0.2
STOP_TIMEOUT_SECONDS = 3
PROGRESS_EVENT_SECONDS = 10


def get_core_count():
    if hasattr(os, "sched_getaffinity"):
        available_cores = os.sched_getaffinity(0)
        return len(available_cores)
    return os.cpu_count()


def get_last_line(text):
    clean_text = text.strip()
    lines = clean_text.splitlines()
    return lines[-1]


class Coordinator:
    def __init__(self, scenario, limit, max_saved_count, process_count, timeout=None, event_log=None):
        self.settings = {"scenario": scenario, "limit": limit, "max_saved_count": max_saved_count}
        self.limit = limit
        self.timeout = timeout
        self.event_log = event_log
        self.process_count = process_count
        self.search = ScheduleSearch(scenario, None, 0)
        self.slots = self.search.slots
        self.processes = {}
        self.finished_workers = []
        self.schedules = []
        self.task_count = 0
        self.finished_task_count = 0
        self.found_count = 0
        self.checked_count = 0
        self.furthest_index = 0
        self.prepare_control()
        self.create_worker_states()
        self.create_shared_objects()

    def prepare_control(self):
        self.lock = threading.Lock()
        self.state = "running"
        self.start_time = time.monotonic()
        self.pause_time = None
        self.end_time = None
        self.paused_seconds = 0
        self.last_progress_time = self.start_time
        self.error_text = None
        self.has_crashed_worker = False
        self.is_interrupted = False
        self.is_timed_out = False
        self.are_tasks_ready = False

    def create_worker_states(self):
        self.worker_states = {}
        for number in range(1, self.process_count + 1):
            self.worker_states[number] = {
                "number": number,
                "pid": None,
                "state": "starting",
                "task": None,
                "checked_count": 0,
                "found_count": 0,
            }

    def create_shared_objects(self):
        self.context = multiprocessing.get_context("spawn")
        self.shared = {
            "task_queue": self.context.Queue(),
            "message_queue": self.context.Queue(MESSAGE_QUEUE_SIZE),
            "stop_event": self.context.Event(),
            "resume_event": self.context.Event(),
            "found_counter": self.context.Value("q", 0),
            "saved_counter": self.context.Value("q", 0),
        }
        self.shared["resume_event"].set()

    def write_event(self, event, detail="", worker=None):
        if self.event_log is None:
            return
        pid = os.getpid()
        if worker is not None:
            pid = self.worker_states[worker]["pid"]
        self.event_log.write(event, detail, worker, pid)

    def get_elapsed_seconds(self):
        with self.lock:
            current_time = time.monotonic()
            if self.pause_time is not None:
                current_time = self.pause_time
            if self.end_time is not None:
                current_time = self.end_time
            return current_time - self.start_time - self.paused_seconds

    def pause(self):
        with self.lock:
            if self.state != "running":
                return False
            self.state = "paused"
            self.pause_time = time.monotonic()
            self.shared["resume_event"].clear()
        self.write_event("run_paused")
        return True

    def end_pause(self):
        if self.pause_time is not None:
            paused_seconds = time.monotonic() - self.pause_time
            self.paused_seconds = self.paused_seconds + paused_seconds
            self.pause_time = None

    def resume(self):
        with self.lock:
            if self.state != "paused":
                return False
            self.state = "running"
            self.end_pause()
            self.shared["resume_event"].set()
        self.write_event("run_resumed")
        return True

    def begin_stop(self):
        with self.lock:
            if self.state == "stopping":
                return
            self.state = "stopping"
            self.end_pause()
            if not self.has_crashed_worker:
                self.shared["stop_event"].set()
                self.shared["resume_event"].set()

    def interrupt(self):
        self.is_interrupted = True
        self.write_event("stop_requested")
        self.begin_stop()

    def find_starts(self, length):
        scenario = self.settings["scenario"]
        start_search = ScheduleSearch(scenario, None, float("inf"))
        start_search.end_index = length
        start_search.search_from(0)
        self.furthest_index = start_search.furthest_index
        return start_search.saved_schedules

    def build_starts(self):
        wanted_count = self.process_count * TASKS_PER_PROCESS
        length = 1
        starts = self.find_starts(length)
        while 0 < len(starts) < wanted_count and length < len(self.slots):
            length = length + 1
            starts = self.find_starts(length)
        return starts

    def add_tasks(self, starts):
        self.task_count = len(starts)
        task_number = 0
        for start in starts:
            task_number = task_number + 1
            self.shared["task_queue"].put({"number": task_number, "start": start})
        for index in range(self.process_count):
            self.shared["task_queue"].put(None)

    def start_workers(self):
        for number in range(1, self.process_count + 1):
            process = self.context.Process(target=run_worker, args=(number, self.settings, self.shared), daemon=True)
            process.start()
            self.processes[number] = process
            self.worker_states[number]["pid"] = process.pid
            self.worker_states[number]["state"] = "waiting"
            self.write_event("worker_started", "", number)

    def process_message(self, message):
        message_type = message["type"]
        content = message["content"]
        number = message["worker"]
        worker_state = self.worker_states[number]
        if message_type == "progress":
            self.add_progress(worker_state, content)
        elif message_type == "task_started":
            worker_state["state"] = "searching"
            worker_state["task"] = content
            self.write_event("task_started", f"task {content}", number)
        elif message_type == "task_finished":
            worker_state["state"] = "waiting"
            worker_state["task"] = None
            self.finished_task_count = self.finished_task_count + 1
            self.write_event("task_finished", f"task {content}", number)
        else:
            self.process_worker_change(message_type, content, number)

    def process_worker_change(self, message_type, content, number):
        worker_state = self.worker_states[number]
        detail = ""
        if content is not None:
            detail = content
        self.write_event(message_type, detail, number)
        if message_type == "worker_paused":
            worker_state["state"] = "paused"
        elif message_type == "worker_resumed":
            worker_state["state"] = "waiting"
            if worker_state["task"] is not None:
                worker_state["state"] = "searching"
        elif message_type == "worker_finished":
            worker_state["state"] = "finished"
            self.finished_workers.append(number)
        elif message_type == "worker_failed":
            worker_state["state"] = "failed"
            self.error_text = get_last_line(content)

    def add_progress(self, worker_state, content):
        worker_state["checked_count"] = worker_state["checked_count"] + content["checked_count"]
        worker_state["found_count"] = worker_state["found_count"] + content["found_count"]
        self.checked_count = self.checked_count + content["checked_count"]
        self.found_count = self.found_count + content["found_count"]
        self.furthest_index = max(self.furthest_index, content["furthest_index"])
        self.schedules.extend(content["schedules"])
        if self.is_limit_reached():
            self.begin_stop()

    def is_limit_reached(self):
        if self.limit is None:
            return False
        return self.found_count >= self.limit

    def check_crashed_workers(self):
        for number in self.processes:
            exit_code = self.processes[number].exitcode
            if exit_code is not None and exit_code != 0:
                self.worker_states[number]["state"] = "failed"
                self.has_crashed_worker = True
                self.error_text = f"Pracovník {number} neočekávaně skončil s kódem {exit_code}."
                self.write_event("worker_crashed", f"exit code {exit_code}", number)

    def check_timeout(self):
        if self.timeout is None or self.is_timed_out:
            return
        if self.get_elapsed_seconds() >= self.timeout:
            self.is_timed_out = True
            self.write_event("timeout_reached", f"{self.timeout} seconds")
            self.begin_stop()

    def write_progress_event(self):
        current_time = time.monotonic()
        if self.state != "running":
            return
        if current_time - self.last_progress_time >= PROGRESS_EVENT_SECONDS:
            self.last_progress_time = current_time
            self.write_event("progress", f"found {self.found_count}, checked {self.checked_count}")

    def receive_message(self):
        try:
            message = self.shared["message_queue"].get(timeout=MESSAGE_TIMEOUT_SECONDS)
        except queue.Empty:
            return False
        self.process_message(message)
        return True

    def collect_messages(self):
        while len(self.finished_workers) < self.process_count:
            self.check_crashed_workers()
            self.check_timeout()
            if self.error_text is not None or self.state == "stopping":
                return
            self.write_progress_event()
            self.receive_message()

    def has_running_worker(self):
        for process in self.processes.values():
            if process.is_alive():
                return True
        return False

    def empty_message_queue(self):
        deadline = time.monotonic() + STOP_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            was_running = self.has_running_worker()
            was_received = self.receive_message()
            if not was_running and not was_received:
                return

    def finish_workers(self):
        self.begin_stop()
        if not self.has_crashed_worker:
            self.empty_message_queue()
        for process in self.processes.values():
            if process.is_alive():
                process.terminate()
            process.join()
        self.shared["task_queue"].cancel_join_thread()
        self.shared["task_queue"].close()
        self.shared["message_queue"].close()

    def execute(self):
        try:
            starts = self.build_starts()
            self.add_tasks(starts)
            self.are_tasks_ready = True
            self.start_workers()
            self.collect_messages()
        except KeyboardInterrupt:
            self.is_interrupted = True
        except Exception:
            error_details = traceback.format_exc()
            self.write_event("coordinator_failed", error_details)
            self.error_text = get_last_line(error_details)
        finally:
            self.finish_workers()

    def get_status(self, problem):
        if self.error_text is not None:
            return "error"
        if self.is_limit_reached():
            return "limit_reached"
        is_everything_searched = self.are_tasks_ready and self.finished_task_count == self.task_count
        if problem is not None or is_everything_searched:
            if self.found_count == 0:
                return "no_solution"
            return "complete"
        if self.is_timed_out:
            return "timeout_reached"
        if self.is_interrupted:
            return "stopped_by_user"
        self.error_text = "Některé úkoly nebyly dokončeny."
        return "error"

    def get_summary(self):
        return {
            "found_count": self.found_count,
            "saved_count": len(self.schedules),
            "checked_count": self.checked_count,
            "task_count": self.task_count,
            "finished_task_count": self.finished_task_count,
            "elapsed_seconds": round(self.get_elapsed_seconds(), 1),
            "furthest_slot": self.slots[self.furthest_index],
            "error_text": self.error_text,
            "workers": list(self.worker_states.values()),
        }

    def run(self):
        self.write_event("run_started", f"{self.process_count} processes")
        problem = self.search.find_problem()
        if problem is None:
            self.execute()
        self.begin_stop()
        self.end_time = time.monotonic()
        self.search.saved_schedules = self.schedules
        self.schedules = self.search.sort_by_preferences()
        result = {"status": self.get_status(problem), "problem": problem, "schedules": self.schedules}
        result.update(self.get_summary())
        self.write_event("run_finished", f"{result['status']}, found {self.found_count}")
        return result
