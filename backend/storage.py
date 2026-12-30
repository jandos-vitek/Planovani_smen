import json
import os
import threading
from datetime import datetime
from pathlib import Path

from event_log import EventLog

BACKEND_FOLDER = Path(__file__).parent
SCENARIO_FOLDER = BACKEND_FOLDER / "scenarios"
RUN_FOLDER = BACKEND_FOLDER / "data" / "runs"
LOG_PATH = BACKEND_FOLDER / "data" / "events.log"
ALLOWED_NAME_CHARACTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
FILE_LOCK = threading.Lock()


def check_name(name):
    if type(name) is not str or name == "":
        raise ValueError("Název nesmí být prázdný.")
    for character in name:
        if character not in ALLOWED_NAME_CHARACTERS:
            raise ValueError("Název smí obsahovat jen písmena bez diakritiky, číslice, _ a -.")


def read_json(path):
    with FILE_LOCK:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)


def write_json(path, data):
    temporary_path = path.with_suffix(".tmp")
    with FILE_LOCK:
        with open(temporary_path, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_path, path)


def get_scenario_path(name):
    check_name(name)
    file_name = name + ".json"
    return SCENARIO_FOLDER / file_name


def list_scenario_names():
    names = []
    for path in SCENARIO_FOLDER.glob("*.json"):
        names.append(path.stem)
    names.sort()
    return names


def scenario_exists(name):
    path = get_scenario_path(name)
    return path.exists()


def load_scenario(name):
    path = get_scenario_path(name)
    return read_json(path)


def save_scenario(scenario):
    path = get_scenario_path(scenario["name"])
    write_json(path, scenario)


def delete_scenario(name):
    path = get_scenario_path(name)
    with FILE_LOCK:
        path.unlink()


def get_run_path(run_id):
    check_name(run_id)
    return RUN_FOLDER / run_id


def create_run_folder(scenario_name):
    current_time = datetime.now()
    time_text = current_time.strftime("%Y-%m-%d_%H-%M-%S")
    base_name = time_text + "_" + scenario_name
    run_id = base_name
    number = 1
    while get_run_path(run_id).exists():
        number = number + 1
        run_id = base_name + "_" + str(number)
    path = get_run_path(run_id)
    path.mkdir(parents=True)
    return run_id


def save_run(run):
    path = get_run_path(run["id"])
    write_json(path / "run.json", run)


def load_run(run_id):
    path = get_run_path(run_id)
    return read_json(path / "run.json")


def list_runs():
    runs = []
    for path in RUN_FOLDER.glob("*/run.json"):
        try:
            runs.append(read_json(path))
        except json.JSONDecodeError:
            continue
    return runs


def save_schedules(run_id, schedules):
    path = get_run_path(run_id)
    write_json(path / "schedules.json", schedules)


def load_schedules(run_id):
    path = get_run_path(run_id)
    return read_json(path / "schedules.json")


def mark_interrupted_runs():
    for run in list_runs():
        if run["status"] != "running":
            continue
        run["status"] = "interrupted"
        save_run(run)
        event_log = EventLog(LOG_PATH, run["id"])
        event_log.write("run_interrupted", "application ended during the run")
        event_log.close()
