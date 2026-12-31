import json
import os
import threading
from pathlib import Path

BACKEND_FOLDER = Path(__file__).parent
SCENARIO_FOLDER = BACKEND_FOLDER / "scenarios"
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
