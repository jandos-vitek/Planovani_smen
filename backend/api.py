import hmac
import json
import os
import threading
import traceback

from flask import Flask, Response, current_app, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

import storage
from coordinator import get_core_count
from csv_export import build_csv
from manager import ConflictError

MAX_REQUEST_BYTES = 1000000
SHUTDOWN_DELAY_SECONDS = 1

app = Flask(__name__)
app.json.sort_keys = False
app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_BYTES


def get_manager():
    return current_app.config["MANAGER"]


def create_error(text, status_code):
    response = jsonify({"error": text})
    response.status_code = status_code
    return response


@app.before_request
def check_password():
    if request.method in ["GET", "HEAD", "OPTIONS"]:
        return None
    given_password = request.headers.get("X-Password", "")
    correct_password = current_app.config["CONTROL_PASSWORD"]
    if hmac.compare_digest(given_password.encode("latin-1"), correct_password.encode("utf-8")):
        return None
    return create_error("Nesprávné heslo.", 401)


@app.after_request
def add_cors_headers(response):
    origin = request.headers.get("Origin")
    response.headers["Vary"] = "Origin"
    if origin in current_app.config["ALLOWED_ORIGINS"]:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Password"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE"
    return response


@app.errorhandler(ValueError)
def handle_value_error(error):
    return create_error(str(error), 400)


@app.errorhandler(json.JSONDecodeError)
def handle_damaged_file(error):
    return create_error("Soubor na serveru je poškozený.", 500)


@app.errorhandler(FileNotFoundError)
def handle_missing_file(error):
    return create_error("Požadovaná situace nebo výpočet neexistuje.", 404)


@app.errorhandler(ConflictError)
def handle_conflict(error):
    return create_error(str(error), 409)


@app.errorhandler(HTTPException)
def handle_http_error(error):
    return create_error("Požadavek není platný.", error.code)


@app.errorhandler(Exception)
def handle_unknown_error(error):
    traceback.print_exc()
    return create_error("Na serveru nastala neočekávaná chyba.", 500)


@app.get("/api/info")
def get_info():
    return jsonify({"core_count": get_core_count(), "max_saved_count": get_manager().max_saved_count})


@app.get("/api/status")
def get_status():
    status = get_manager().get_status()
    status["scenario_names"] = storage.list_scenario_names()
    return jsonify(status)


@app.post("/api/start")
def start_run():
    parameters = request.get_json()
    get_manager().start(parameters)
    return jsonify({"ok": True})


@app.post("/api/pause")
def pause_run():
    get_manager().pause()
    return jsonify({"ok": True})


@app.post("/api/resume")
def resume_run():
    get_manager().resume()
    return jsonify({"ok": True})


@app.post("/api/restart")
def restart_run():
    get_manager().restart()
    return jsonify({"ok": True})


def exit_process():
    print("Aplikace byla ukončena uživatelem.", flush=True)
    os._exit(0)


@app.post("/api/shutdown")
def shutdown():
    get_manager().shutdown()
    timer = threading.Timer(SHUTDOWN_DELAY_SECONDS, exit_process)
    timer.start()
    return jsonify({"ok": True})


@app.get("/api/scenarios/<name>")
def get_scenario(name):
    return jsonify(storage.load_scenario(name))


@app.post("/api/scenarios")
def create_scenario():
    scenario = request.get_json()
    if storage.scenario_exists(scenario["name"]):
        raise ConflictError("Situace s tímto názvem už existuje.")
    storage.save_scenario(scenario)
    return jsonify({"ok": True})


@app.put("/api/scenarios/<name>")
def update_scenario(name):
    scenario = request.get_json()
    if scenario["name"] != name:
        raise ValueError("Název situace nesouhlasí s adresou.")
    if not storage.scenario_exists(name):
        raise FileNotFoundError()
    storage.save_scenario(scenario)
    return jsonify({"ok": True})


@app.delete("/api/scenarios/<name>")
def delete_scenario(name):
    storage.delete_scenario(name)
    return jsonify({"ok": True})


@app.get("/api/logs")
def download_logs():
    return send_file(storage.LOG_PATH, mimetype="text/plain", as_attachment=True, download_name="events.log")


@app.get("/api/runs/<run_id>/csv")
def download_csv(run_id):
    run = storage.load_run(run_id)
    schedules = storage.load_schedules(run_id)
    csv_data = build_csv(run, schedules)
    response = Response(csv_data, mimetype="text/csv")
    response.headers["Content-Disposition"] = f"attachment; filename={run_id}.csv"
    return response
