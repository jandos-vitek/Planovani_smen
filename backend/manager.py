import json
import threading
import traceback
from datetime import datetime

import storage
from coordinator import Coordinator
from event_log import EventLog

SAMPLE_COUNT = 5


class ConflictError(Exception):
    pass


def get_time_text():
    current_time = datetime.now()
    return current_time.isoformat(timespec="seconds")


class RunManager:
    def __init__(self, max_saved_count):
        self.max_saved_count = max_saved_count
        self.command_lock = threading.Lock()
        self.run = None
        self.coordinator = None
        self.event_log = None
        self.thread = None
        self.is_closing = False

    def is_running(self):
        return self.run is not None and self.run["status"] == "running"

    def check_is_open(self):
        if self.is_closing:
            raise ConflictError("Aplikace se právě ukončuje.")

    def start(self, parameters):
        with self.command_lock:
            self.check_is_open()
            if self.is_running():
                raise ConflictError("Výpočet už běží.")
            self.start_run(parameters)

    def start_run(self, parameters):
        scenario = storage.load_scenario(parameters["scenario_name"])
        run = self.create_run(parameters, scenario)
        event_log = EventLog(storage.LOG_PATH, run["id"])
        coordinator = Coordinator(
            scenario,
            run["limit"],
            self.max_saved_count,
            run["process_count"],
            run["timeout"],
            event_log,
        )
        self.event_log = event_log
        self.coordinator = coordinator
        self.run = run
        self.thread = threading.Thread(target=self.execute_run, args=(run, coordinator, event_log))
        self.thread.start()

    def create_run(self, parameters, scenario):
        run = {
            "id": storage.create_run_folder(scenario["name"]),
            "status": "running",
            "started_at": get_time_text(),
            "finished_at": None,
            "problem": None,
            "scenario": scenario,
            "scenario_name": parameters["scenario_name"],
            "mode": parameters["mode"],
            "process_count": parameters["process_count"],
            "limit": parameters.get("limit"),
            "timeout": parameters.get("timeout"),
        }
        storage.save_run(run)
        return run

    def execute_run(self, run, coordinator, event_log):
        finished_run = dict(run)
        try:
            result = coordinator.run()
            schedules = result.pop("schedules")
            finished_run.update(result)
            finished_run["finished_at"] = get_time_text()
            storage.save_schedules(run["id"], schedules)
            storage.save_run(finished_run)
        except Exception:
            event_log.write("saving_failed", traceback.format_exc())
            finished_run.update(coordinator.get_summary())
            finished_run["status"] = "error"
            finished_run["error_text"] = "Výsledek se nepodařilo uložit."
        finally:
            event_log.close()
            run.update(finished_run)

    def pause(self):
        with self.command_lock:
            if not self.is_running() or not self.coordinator.pause():
                raise ConflictError("Pozastavit jde jen běžící výpočet.")

    def resume(self):
        with self.command_lock:
            if not self.is_running() or not self.coordinator.resume():
                raise ConflictError("Obnovit jde jen pozastavený výpočet.")

    def stop_current_run(self):
        if self.thread is None:
            return
        if self.is_running():
            self.coordinator.interrupt()
        self.thread.join()

    def restart(self):
        with self.command_lock:
            self.check_is_open()
            if not self.is_running():
                raise ConflictError("Restartovat jde jen běžící nebo pozastavený výpočet.")
            old_run = self.run
            storage.load_scenario(old_run["scenario_name"])
            self.stop_current_run()
            self.start_run(old_run)

    def shutdown(self):
        with self.command_lock:
            self.is_closing = True
            self.stop_current_run()

    def is_scenario_changed(self):
        try:
            current_scenario = storage.load_scenario(self.run["scenario_name"])
        except (OSError, json.JSONDecodeError):
            return True
        return current_scenario != self.run["scenario"]

    def get_state(self):
        if self.is_closing:
            return "closing"
        if self.run is None:
            return "ready"
        if self.is_running():
            return self.coordinator.state
        if self.run["status"] == "error":
            return "error"
        return "finished"

    def get_status(self):
        status = {"state": self.get_state(), "run": None, "sample_schedules": []}
        if self.run is None:
            return status
        run = dict(self.run)
        if run["status"] == "running":
            run.update(self.coordinator.get_summary())
        status["run"] = run
        status["sample_schedules"] = self.coordinator.schedules[:SAMPLE_COUNT]
        status["scenario_changed"] = self.is_scenario_changed()
        return status
