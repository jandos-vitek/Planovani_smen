import csv
import io

import rules

WEEKDAY_LABELS = {
    "monday": "pondělí",
    "tuesday": "úterý",
    "wednesday": "středa",
    "thursday": "čtvrtek",
    "friday": "pátek",
    "saturday": "sobota",
    "sunday": "neděle",
}

STATUS_LABELS = {
    "running": "výpočet běží",
    "complete": "úplný výsledek, vše bylo prohledáno",
    "no_solution": "žádný přípustný rozpis neexistuje",
    "limit_reached": "zastaveno limitem, další rozpisy mohou existovat",
    "timeout_reached": "zastaveno časem, další rozpisy mohou existovat",
    "stopped_by_user": "zastaveno uživatelem, další rozpisy mohou existovat",
    "interrupted": "přerušeno ukončením aplikace, výsledek není úplný",
    "error": "chyba, výsledek není úplný",
}


def write_schedule(writer, number, schedule, slots):
    for index in range(0, len(slots), 2):
        slot = slots[index]
        weekday = WEEKDAY_LABELS[slot["weekday"]]
        day_team = ", ".join(schedule[index])
        night_team = ", ".join(schedule[index + 1])
        writer.writerow([number, slot["date"], weekday, day_team, night_team])


def build_csv(run, schedules):
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";", lineterminator="\r\n")
    slots = rules.build_slots(run["scenario"])
    writer.writerow(["Situace", run["scenario"]["name"]])
    writer.writerow(["Výsledek", STATUS_LABELS[run["status"]]])
    writer.writerow([f"nalezeno {run['found_count']}, uloženo {run['saved_count']}"])
    writer.writerow([])
    writer.writerow(["Číslo rozpisu", "Datum", "Den", "Denní směna", "Noční směna"])
    number = 0
    for schedule in schedules:
        number = number + 1
        write_schedule(writer, number, schedule, slots)
    csv_text = output.getvalue()
    return csv_text.encode("utf-8-sig")
