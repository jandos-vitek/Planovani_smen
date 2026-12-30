from datetime import date, timedelta

WEEKDAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def build_slot(scenario, day_index, shift):
    first_date = date.fromisoformat(scenario["start_date"])
    current_date = first_date + timedelta(days=day_index)
    next_week_date = current_date + timedelta(days=7)
    weekday_index = current_date.weekday()
    monday_index = day_index - weekday_index
    first_day_of_week = max(0, monday_index)
    last_day_of_week = min(scenario["day_count"], monday_index + 7)
    slot = {}
    slot["index"] = day_index * 2
    if shift == "night":
        slot["index"] = day_index * 2 + 1
    slot["shift"] = shift
    slot["date"] = current_date.isoformat()
    slot["weekday"] = WEEKDAY_NAMES[weekday_index]
    slot["is_weekend"] = weekday_index >= 5
    slot["is_last_in_month"] = next_week_date.month != current_date.month
    slot["week_start"] = first_day_of_week * 2
    slot["week_end"] = last_day_of_week * 2
    slot["slot_count"] = scenario["day_count"] * 2
    return slot


def build_slots(scenario):
    slots = []
    for day_index in range(scenario["day_count"]):
        slots.append(build_slot(scenario, day_index, "day"))
        slots.append(build_slot(scenario, day_index, "night"))
    return slots


def shift_matches(rule, slot):
    if rule["shift"] == "both":
        return True
    return rule["shift"] == slot["shift"]


def rule_concerns_team(rule, team):
    if rule["doctor"] is None:
        return len(team) > 0
    return rule["doctor"] in team


def is_in_date_range(rule, slot):
    if rule["first_date"] is not None and slot["date"] < rule["first_date"]:
        return False
    if rule["last_date"] is not None and slot["date"] > rule["last_date"]:
        return False
    return True


def check_unavailable_weekdays(rule, slot, team, qualifications):
    if not rule_concerns_team(rule, team):
        return True
    if slot["weekday"] not in rule["weekdays"]:
        return True
    if not shift_matches(rule, slot):
        return True
    return rule["except_last_in_month"] and slot["is_last_in_month"]


def check_unavailable_dates(rule, slot, team, qualifications):
    if not rule_concerns_team(rule, team):
        return True
    if not shift_matches(rule, slot):
        return True
    return not is_in_date_range(rule, slot)


def check_only_shift(rule, slot, team, qualifications):
    if not rule_concerns_team(rule, team):
        return True
    if not is_in_date_range(rule, slot):
        return True
    return shift_matches(rule, slot)


def check_not_together(rule, slot, team, qualifications):
    if rule["except_weekends"] and slot["is_weekend"]:
        return True
    present_count = 0
    for doctor in rule["doctors"]:
        if doctor in team:
            present_count = present_count + 1
    return present_count <= 1


def check_only_with(rule, slot, team, qualifications):
    if rule["doctor"] not in team:
        return True
    for partner in rule["partners"]:
        if partner in team:
            return True
    return False


def check_min_qualified(rule, slot, team, qualifications):
    if len(team) == 0:
        return True
    if not shift_matches(rule, slot):
        return True
    qualified_count = 0
    for doctor in team:
        if rule["qualification"] in qualifications[doctor]:
            qualified_count = qualified_count + 1
    return qualified_count >= rule["count"]


def check_one_shift_per_day(rule, slot, worked):
    if slot["shift"] == "day":
        return True
    return not worked[slot["index"] - 1]


def check_no_day_after_night(rule, slot, worked):
    if slot["shift"] == "night":
        return True
    if slot["index"] == 0:
        return True
    return not worked[slot["index"] - 1]


def check_no_consecutive_nights(rule, slot, worked):
    if slot["shift"] == "day":
        return True
    if slot["index"] < 2:
        return True
    return not worked[slot["index"] - 2]


def check_max_consecutive_days(rule, slot, worked):
    day_index = slot["index"] // 2
    consecutive_days = 1
    previous_day = day_index - 1
    while previous_day >= 0:
        worked_day = worked[previous_day * 2]
        worked_night = worked[previous_day * 2 + 1]
        if not worked_day and not worked_night:
            break
        consecutive_days = consecutive_days + 1
        previous_day = previous_day - 1
    return consecutive_days <= rule["count"]


def get_period(rule, slot):
    if rule["period"] == "week":
        return slot["week_start"], slot["week_end"]
    return 0, slot["slot_count"]


def count_shifts(values, start, end, shift):
    if shift == "both":
        selected_values = values[start:end]
        return selected_values.count(True)
    first_index = start
    if shift == "day" and start % 2 == 1:
        first_index = start + 1
    if shift == "night" and start % 2 == 0:
        first_index = start + 1
    selected_values = values[first_index:end:2]
    return selected_values.count(True)


def check_max_shifts(rule, slot, worked):
    if not shift_matches(rule, slot):
        return True
    period_start, period_end = get_period(rule, slot)
    previous_count = count_shifts(worked, period_start, slot["index"], rule["shift"])
    return previous_count + 1 <= rule["count"]


def is_minimum_possible(rule, slot, worked, available):
    period_start, period_end = get_period(rule, slot)
    next_index = slot["index"] + 1
    done_count = count_shifts(worked, period_start, next_index, rule["shift"])
    possible_count = count_shifts(available, next_index, period_end, rule["shift"])
    return done_count + possible_count >= rule["count"]


TEAM_CHECKS = {
    "unavailable_weekdays": check_unavailable_weekdays,
    "unavailable_dates": check_unavailable_dates,
    "only_shift": check_only_shift,
    "not_together": check_not_together,
    "only_with": check_only_with,
    "min_qualified": check_min_qualified,
}

HISTORY_CHECKS = {
    "one_shift_per_day": check_one_shift_per_day,
    "no_day_after_night": check_no_day_after_night,
    "no_consecutive_nights": check_no_consecutive_nights,
    "max_consecutive_days": check_max_consecutive_days,
    "max_shifts": check_max_shifts,
}


def split_rules(scenario):
    groups = {"team": [], "history": [], "minimum": [], "preference": []}
    for rule in scenario["rules"]:
        rule_type = rule["type"]
        if not rule["enabled"]:
            continue
        if rule_type in TEAM_CHECKS:
            groups["team"].append(rule)
        elif rule_type in HISTORY_CHECKS:
            groups["history"].append(rule)
        elif rule_type == "min_shifts":
            groups["minimum"].append(rule)
        elif rule_type == "prefers_shift":
            groups["preference"].append(rule)
        else:
            raise ValueError("Neznámý typ pravidla: " + rule_type)
    return groups


def is_team_allowed(team_rules, slot, team, qualifications):
    for rule in team_rules:
        check = TEAM_CHECKS[rule["type"]]
        if not check(rule, slot, team, qualifications):
            return False
    return True


def group_rules_by_doctor(rules, doctor_names):
    rules_by_doctor = {}
    for doctor in doctor_names:
        doctor_rules = []
        for rule in rules:
            if rule["doctor"] is None or rule["doctor"] == doctor:
                doctor_rules.append(rule)
        rules_by_doctor[doctor] = doctor_rules
    return rules_by_doctor


def count_fulfilled_preferences(preference_rules, slots, schedule):
    fulfilled_count = 0
    for slot in slots:
        team = schedule[slot["index"]]
        for rule in preference_rules:
            if rule["doctor"] in team and shift_matches(rule, slot):
                fulfilled_count = fulfilled_count + 1
    return fulfilled_count
