import os
import socket
import sys

from dotenv import load_dotenv
from waitress import serve

import storage
from api import app
from event_log import EventLog
from manager import RunManager

SERVER_THREAD_COUNT = 8


def load_origins():
    origins_text = os.environ.get("ALLOWED_ORIGINS", "")
    origins = []
    for origin in origins_text.split(","):
        clean_origin = origin.strip()
        if clean_origin != "":
            origins.append(clean_origin)
    return origins


def lock_single_instance(port):
    lock_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        lock_socket.bind(("127.0.0.1", port))
    except OSError:
        print("Aplikace už běží, druhou kopii nejde spustit.")
        sys.exit(1)
    return lock_socket


def main():
    load_dotenv(storage.BACKEND_FOLDER / ".env")
    password = os.environ.get("CONTROL_PASSWORD", "")
    if password == "":
        print("V souboru .env chybí heslo CONTROL_PASSWORD.")
        sys.exit(1)
    lock_port = int(os.environ.get("LOCK_PORT", "47891"))
    lock_socket = lock_single_instance(lock_port)
    event_log = EventLog(storage.LOG_PATH, "application")
    event_log.write("application_started")
    event_log.close()
    storage.mark_interrupted_runs()
    max_saved_count = int(os.environ.get("MAX_SAVED_SCHEDULES", "10000"))
    app.config["MANAGER"] = RunManager(max_saved_count)
    app.config["CONTROL_PASSWORD"] = password
    app.config["ALLOWED_ORIGINS"] = load_origins()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5000"))
    print(f"Backend běží na adrese http://{host}:{port}", flush=True)
    serve(app, host=host, port=port, threads=SERVER_THREAD_COUNT)
    lock_socket.close()


if __name__ == "__main__":
    main()
