from itertools import combinations

import rules


class ScheduleSearch:
    def __init__(self, scenario, limit, max_saved_count):
        self.scenario = scenario
        self.limit = limit
        self.max_saved_count = max_saved_count
        self.slots = rules.build_slots(scenario)
        self.rule_groups = rules.split_rules(scenario)
        self.doctor_names = []
        self.qualifications = {}
        self.worked = {}
        for doctor in scenario["doctors"]:
            name = doctor["name"]
            self.doctor_names.append(name)
            self.qualifications[name] = doctor["qualifications"]
            self.worked[name] = [False] * len(self.slots)
        self.history_rules = rules.group_rules_by_doctor(self.rule_groups["history"], self.doctor_names)
        self.minimum_rules = rules.group_rules_by_doctor(self.rule_groups["minimum"], self.doctor_names)
        self.teams_by_slot = self.build_teams_by_slot()
        self.available = self.build_available()
        self.schedule = []
        self.saved_schedules = []
        self.found_count = 0
        self.checked_count = 0
        self.furthest_index = 0
        self.end_index = len(self.slots)

    def build_teams_by_slot(self):
        teams_by_slot = []
        for slot in self.slots:
            day_type = "weekday"
            if slot["is_weekend"]:
                day_type = "weekend"
            required_count = self.scenario["required_doctors"][day_type][slot["shift"]]
            allowed_teams = []
            for team in combinations(self.doctor_names, required_count):
                if rules.is_team_allowed(self.rule_groups["team"], slot, team, self.qualifications):
                    allowed_teams.append(team)
            teams_by_slot.append(allowed_teams)
        return teams_by_slot

    def build_available(self):
        available = {}
        for doctor in self.doctor_names:
            available[doctor] = [False] * len(self.slots)
        for slot in self.slots:
            for team in self.teams_by_slot[slot["index"]]:
                for doctor in team:
                    available[doctor][slot["index"]] = True
        return available

    def can_add_team(self, slot, team):
        for doctor in team:
            worked = self.worked[doctor]
            for rule in self.history_rules[doctor]:
                check = rules.HISTORY_CHECKS[rule["type"]]
                if not check(rule, slot, worked):
                    return False
        return True

    def add_team(self, slot, team):
        self.schedule.append(team)
        for doctor in team:
            self.worked[doctor][slot["index"]] = True

    def remove_team(self, slot, team):
        self.schedule.pop()
        for doctor in team:
            self.worked[doctor][slot["index"]] = False

    def are_minimums_possible(self, slot):
        for doctor in self.doctor_names:
            for rule in self.minimum_rules[doctor]:
                if not rules.is_minimum_possible(rule, slot, self.worked[doctor], self.available[doctor]):
                    return False
        return True

    def is_limit_reached(self):
        if self.limit is None:
            return False
        return self.found_count >= self.limit

    def should_stop(self):
        return self.is_limit_reached()

    def record_schedule(self):
        self.found_count = self.found_count + 1
        if len(self.saved_schedules) < self.max_saved_count:
            finished_schedule = tuple(self.schedule)
            self.saved_schedules.append(finished_schedule)

    def search_from(self, index):
        if index == self.end_index:
            self.record_schedule()
            return
        if index > self.furthest_index:
            self.furthest_index = index
        slot = self.slots[index]
        for team in self.teams_by_slot[index]:
            if self.should_stop():
                return
            self.checked_count = self.checked_count + 1
            if not self.can_add_team(slot, team):
                continue
            self.add_team(slot, team)
            if self.are_minimums_possible(slot):
                self.search_from(index + 1)
            self.remove_team(slot, team)

    def can_fill_day(self, day_slot, night_slot):
        for day_team in self.teams_by_slot[day_slot["index"]]:
            if not self.can_add_team(day_slot, day_team):
                continue
            self.add_team(day_slot, day_team)
            night_is_possible = False
            for night_team in self.teams_by_slot[night_slot["index"]]:
                if self.can_add_team(night_slot, night_team):
                    night_is_possible = True
                    break
            self.remove_team(day_slot, day_team)
            if night_is_possible:
                return True
        return False

    def find_blocked_slot(self):
        for index in range(0, len(self.slots), 2):
            day_slot = self.slots[index]
            night_slot = self.slots[index + 1]
            if len(self.teams_by_slot[index]) == 0:
                return day_slot
            if not self.can_fill_day(day_slot, night_slot):
                return night_slot
        return None

    def find_blocked_minimum(self):
        for slot in self.slots:
            for doctor in self.doctor_names:
                for rule in self.minimum_rules[doctor]:
                    period_start, period_end = rules.get_period(rule, slot)
                    possible_count = rules.count_shifts(self.available[doctor], period_start, period_end, rule["shift"])
                    if possible_count < rule["count"]:
                        return {"doctor": doctor, "slot": slot, "rule": rule, "possible_count": possible_count}
        return None

    def get_doctor_capacity(self, doctor, start, end, period):
        capacity = rules.count_shifts(self.available[doctor], start, end, "both")
        for rule in self.history_rules[doctor]:
            if rule["type"] != "max_shifts" or rule["shift"] != "both":
                continue
            if rule["period"] == period:
                capacity = min(capacity, rule["count"])
        return capacity

    def find_shortage(self, start, end, period):
        required_count = 0
        for index in range(start, end):
            first_team = self.teams_by_slot[index][0]
            required_count = required_count + len(first_team)
        possible_count = 0
        for doctor in self.doctor_names:
            possible_count = possible_count + self.get_doctor_capacity(doctor, start, end, period)
        if possible_count >= required_count:
            return None
        return {
            "first_date": self.slots[start]["date"],
            "last_date": self.slots[end - 1]["date"],
            "required_count": required_count,
            "possible_count": possible_count,
        }

    def find_blocked_period(self):
        for slot in self.slots:
            if slot["index"] == slot["week_start"]:
                shortage = self.find_shortage(slot["week_start"], slot["week_end"], "week")
                if shortage is not None:
                    return shortage
        return self.find_shortage(0, len(self.slots), "whole")

    def find_problem(self):
        problem = {"blocked_slot": None, "blocked_minimum": None, "blocked_period": None}
        problem["blocked_slot"] = self.find_blocked_slot()
        if problem["blocked_slot"] is not None:
            return problem
        problem["blocked_minimum"] = self.find_blocked_minimum()
        if problem["blocked_minimum"] is not None:
            return problem
        problem["blocked_period"] = self.find_blocked_period()
        if problem["blocked_period"] is not None:
            return problem
        return None

    def run(self):
        problem = self.find_problem()
        if problem is None:
            self.search_from(0)
        status = "complete"
        if self.is_limit_reached():
            status = "limit_reached"
        elif self.found_count == 0:
            status = "no_solution"
        return {
            "status": status,
            "problem": problem,
            "found_count": self.found_count,
            "checked_count": self.checked_count,
            "furthest_slot": self.slots[self.furthest_index],
            "schedules": self.sort_by_preferences(),
        }

    def sort_by_preferences(self):
        ranked_schedules = []
        for position in range(len(self.saved_schedules)):
            schedule = self.saved_schedules[position]
            score = rules.count_fulfilled_preferences(self.rule_groups["preference"], self.slots, schedule)
            ranked_schedules.append((-score, position, schedule))
        ranked_schedules.sort()
        sorted_schedules = []
        for ranked_schedule in ranked_schedules:
            sorted_schedules.append(ranked_schedule[2])
        return sorted_schedules
