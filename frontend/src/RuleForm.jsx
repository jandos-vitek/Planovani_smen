import { useState } from "react";
import { formatDate, isWholeNumber, translate } from "./helpers.js";
import SelectField, { createChoices } from "./SelectField.jsx";

const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

const RULES = {
  unavailable_weekdays: { label: "Lékař nemůže v určité dny v týdnu", fields: ["doctor", "weekdays", "shift", "except_last_in_month"] },
  unavailable_dates: { label: "Lékař nemůže v rozsahu dní", fields: ["doctor", "first_date", "last_date", "shift"] },
  only_shift: { label: "Lékař slouží jen denní nebo jen noční", fields: ["doctor", "shift", "first_date", "last_date"] },
  max_shifts: { label: "Nejvyšší počet směn", fields: ["doctor", "count", "period", "shift"] },
  min_shifts: { label: "Nejnižší počet směn", fields: ["doctor", "count", "period", "shift"] },
  one_shift_per_day: { label: "Nejvýše jedna směna denně", fields: ["doctor"] },
  no_day_after_night: { label: "Po noční nesmí být další den denní", fields: ["doctor"] },
  no_consecutive_nights: { label: "Zákaz dvou nočních po sobě", fields: ["doctor"] },
  max_consecutive_days: { label: "Nejvyšší počet pracovních dní za sebou", fields: ["doctor", "count"] },
  not_together: { label: "Dva lékaři nesmí sloužit společně", fields: ["doctors", "except_weekends"] },
  only_with: { label: "Lékař smí sloužit jen s někým z uvedených", fields: ["doctor", "partners"] },
  min_qualified: { label: "Nejnižší počet lékařů s kvalifikací", fields: ["qualification", "count", "shift"] },
  prefers_shift: { label: "Preference: lékař raději slouží", fields: ["doctor", "shift"] },
};

const RULES_FOR_EVERYONE = ["max_shifts", "min_shifts", "one_shift_per_day", "no_day_after_night", "no_consecutive_nights", "max_consecutive_days"];

const FIELDS = {
  doctor: { label: "Lékař", kind: "select", empty: "" },
  qualification: { label: "Kvalifikace", kind: "select", empty: "" },
  shift: { label: "Směna", kind: "select", empty: "" },
  period: { label: "Období", kind: "select", empty: "" },
  count: { label: "Počet", kind: "number", empty: "" },
  first_date: { label: "První den", kind: "date", empty: "" },
  last_date: { label: "Poslední den", kind: "date", empty: "" },
  weekdays: { label: "Dny v týdnu", kind: "list", empty: [] },
  doctors: { label: "Dva lékaři", kind: "list", empty: [] },
  partners: { label: "Povolení kolegové", kind: "list", empty: [] },
  except_last_in_month: { label: "kromě posledního takového dne v měsíci", kind: "checkbox", empty: false },
  except_weekends: { label: "kromě víkendů", kind: "checkbox", empty: false },
};

export function describeRule(rule) {
  const parts = [];
  for (const field of RULES[rule.type].fields) {
    const value = rule[field];
    const kind = FIELDS[field].kind;
    if (field === "doctor" && value === null) {
      parts.push("všichni lékaři");
    } else if (kind === "select") {
      parts.push(translate(value));
    } else if (kind === "number") {
      parts.push("počet " + value);
    } else if (kind === "date" && value !== null) {
      parts.push(FIELDS[field].label.toLowerCase() + " " + formatDate(value));
    } else if (kind === "list") {
      const labels = [];
      for (const item of value) {
        labels.push(translate(item));
      }
      parts.push(labels.join(", "));
    } else if (value === true) {
      parts.push(FIELDS[field].label);
    }
  }
  return RULES[rule.type].label + " – " + parts.join("; ");
}

function createChoicesForField(field, type, scenario) {
  const names = [];
  if (field === "shift") {
    names.push("day", "night");
    if (type !== "only_shift" && type !== "prefers_shift") {
      names.push("both");
    }
  } else if (field === "period") {
    names.push("week", "whole");
  } else if (field === "weekdays") {
    names.push(...WEEKDAYS);
  } else {
    for (const doctor of scenario.doctors) {
      if (field === "qualification") {
        names.push(...doctor.qualifications);
      } else {
        names.push(doctor.name);
      }
    }
  }
  const choices = createChoices(new Set(names));
  for (const choice of choices) {
    choice.label = translate(choice.value);
  }
  if (field === "doctor" && RULES_FOR_EVERYONE.includes(type)) {
    choices.unshift({ value: "all", label: "všichni lékaři" });
  }
  return choices;
}

function findRuleError(rule) {
  for (const field of RULES[rule.type].fields) {
    const isOptional = rule.type === "only_shift" && FIELDS[field].kind === "date";
    if (rule[field].length === 0 && !isOptional) {
      return "Vyplňte: " + FIELDS[field].label;
    }
  }
  if (rule.count !== undefined && !isWholeNumber(rule.count, 0, 1000)) {
    return "Počet musí být celé číslo.";
  }
  if (rule.doctors !== undefined && rule.doctors.length !== 2) {
    return "Vyberte přesně dva lékaře.";
  }
  if (rule.partners !== undefined && rule.partners.includes(rule.doctor)) {
    return "Lékař nemůže být sám sobě kolegou.";
  }
  if (rule.first_date && rule.last_date && rule.first_date > rule.last_date) {
    return "První den je později než poslední.";
  }
  return "";
}

function prepareForForm(rule) {
  const newRule = { ...rule };
  if (rule.doctor === null) {
    newRule.doctor = "all";
  }
  for (const field of ["first_date", "last_date"]) {
    if (rule[field] === null) {
      newRule[field] = "";
    }
  }
  return newRule;
}

function prepareForSaving(rule) {
  const newRule = { ...rule };
  if (rule.doctor === "all") {
    newRule.doctor = null;
  }
  if (rule.count !== undefined) {
    newRule.count = Number(rule.count);
  }
  for (const field of ["first_date", "last_date"]) {
    if (rule[field] === "") {
      newRule[field] = null;
    }
  }
  return newRule;
}

export default function RuleForm({ initialRule, scenario, saveRule, cancel }) {
  const [rule, setRule] = useState(prepareForForm(initialRule));
  const [message, setMessage] = useState("");

  function changeType(event) {
    const newRule = { type: event.target.value, enabled: true };
    if (newRule.type !== "") {
      for (const field of RULES[newRule.type].fields) {
        newRule[field] = FIELDS[field].empty;
      }
    }
    setRule(newRule);
    setMessage("");
  }

  function changeField(event) {
    const { name, value, type, checked } = event.target;
    const newRule = { ...rule };
    if (type !== "checkbox") {
      newRule[name] = value;
    } else if (FIELDS[name].kind === "checkbox") {
      newRule[name] = checked;
    } else {
      const selectedValues = new Set(rule[name]);
      if (checked) {
        selectedValues.add(value);
      } else {
        selectedValues.delete(value);
      }
      newRule[name] = [...selectedValues];
    }
    setRule(newRule);
  }

  function save() {
    const error = findRuleError(rule);
    setMessage(error);
    if (error === "") {
      saveRule(prepareForSaving(rule));
    }
  }

  function createField(field) {
    const { label, kind } = FIELDS[field];
    if (kind === "select") {
      return <SelectField key={field} label={label} name={field} value={rule[field]} choices={createChoicesForField(field, rule.type, scenario)} onChange={changeField} />;
    }
    if (kind === "checkbox") {
      return <label key={field} className="checkbox"><input type="checkbox" name={field} checked={rule[field]} onChange={changeField} /> {label}</label>;
    }
    if (kind === "list") {
      const checkboxes = [];
      for (const choice of createChoicesForField(field, rule.type, scenario)) {
        checkboxes.push(<label key={choice.value} className="checkbox"><input type="checkbox" name={field} value={choice.value} checked={rule[field].includes(choice.value)} onChange={changeField} /> {choice.label}</label>);
      }
      return <fieldset key={field}><legend>{label}</legend>{checkboxes}</fieldset>;
    }
    return <label key={field} className="field">{label}<input type={kind} name={field} value={rule[field]} onChange={changeField} /></label>;
  }

  const typeChoices = [];
  for (const type of Object.keys(RULES)) {
    typeChoices.push({ value: type, label: RULES[type].label });
  }
  const fields = [];
  if (rule.type !== "") {
    for (const field of RULES[rule.type].fields) {
      fields.push(createField(field));
    }
  }
  return (
    <fieldset>
      <legend>Pravidlo</legend>
      <SelectField label="Typ pravidla" name="type" value={rule.type} choices={typeChoices} onChange={changeType} />
      {fields}
      <p className="message" role="alert">{message}</p>
      <button onClick={save} disabled={rule.type === ""}>Použít pravidlo</button>
      <button onClick={cancel}>Zrušit</button>
    </fieldset>
  );
}
