import { useEffect, useState } from "react";
import { callBackend } from "./api.js";
import { isWholeNumber } from "./helpers.js";
import RuleForm, { describeRule } from "./RuleForm.jsx";
import SelectField, { createChoices } from "./SelectField.jsx";

const EMPTY_SCENARIO = {
  name: "",
  description: "",
  start_date: "2027-02-01",
  day_count: 7,
  required_doctors: { weekday: { day: 1, night: 1 }, weekend: { day: 1, night: 1 } },
  doctors: [],
  rules: [],
};

const EMPTY_RULE = { type: "", enabled: true };

const COUNT_FIELDS = [
  { dayType: "weekday", shift: "day", label: "Všední den, denní směna" },
  { dayType: "weekday", shift: "night", label: "Všední den, noční směna" },
  { dayType: "weekend", shift: "day", label: "Víkend, denní směna" },
  { dayType: "weekend", shift: "night", label: "Víkend, noční směna" },
];

function prepareForSaving(scenario) {
  const newScenario = structuredClone(scenario);
  if (!isWholeNumber(scenario.day_count, 1, 62)) {
    throw new Error("Počet dní musí být celé číslo od 1 do 62.");
  }
  if (scenario.start_date === "") {
    throw new Error("Vyplňte počáteční datum.");
  }
  newScenario.day_count = Number(scenario.day_count);
  for (const field of COUNT_FIELDS) {
    const count = scenario.required_doctors[field.dayType][field.shift];
    if (!isWholeNumber(count, 0, 100)) {
      throw new Error("Vyplňte počet lékařů: " + field.label);
    }
    newScenario.required_doctors[field.dayType][field.shift] = Number(count);
  }
  return newScenario;
}

function splitQualifications(text) {
  const qualifications = new Set();
  for (const part of text.split(",")) {
    if (part.trim() !== "") {
      qualifications.add(part.trim());
    }
  }
  return [...qualifications];
}

export default function EditorPage({ password }) {
  const [names, setNames] = useState([]);
  const [scenario, setScenario] = useState(null);
  const [isNew, setIsNew] = useState(false);
  const [isChanged, setIsChanged] = useState(false);
  const [doctorName, setDoctorName] = useState("");
  const [qualificationText, setQualificationText] = useState("");
  const [editedRule, setEditedRule] = useState(null);
  const [message, setMessage] = useState("");

  async function loadNames() {
    try {
      const status = await callBackend("GET", "/api/status");
      setNames(status.scenario_names);
    } catch (error) {
      setMessage(error.message);
    }
  }

  function loadNamesAtStart() {
    loadNames();
  }

  useEffect(loadNamesAtStart, []);

  function openScenario(newScenario, isNewScenario) {
    setScenario(newScenario);
    setIsNew(isNewScenario);
    setIsChanged(false);
    setEditedRule(null);
    setMessage("");
  }

  function canLeave() {
    return !isChanged || window.confirm("Neuložené změny se ztratí. Pokračovat?");
  }

  async function selectScenario(event) {
    if (event.target.value === "" || !canLeave()) {
      return;
    }
    try {
      openScenario(await callBackend("GET", "/api/scenarios/" + event.target.value), false);
    } catch (error) {
      setMessage(error.message);
    }
  }

  function createScenario() {
    if (canLeave()) {
      openScenario(EMPTY_SCENARIO, true);
    }
  }

  function copyScenario() {
    openScenario({ ...scenario, name: "" }, true);
    setIsChanged(true);
  }

  async function saveScenario() {
    try {
      const newScenario = prepareForSaving(scenario);
      if (isNew) {
        await callBackend("POST", "/api/scenarios", password, newScenario);
      } else {
        await callBackend("PUT", "/api/scenarios/" + scenario.name, password, newScenario);
      }
      openScenario(newScenario, false);
      setMessage("Situace je uložená.");
      loadNames();
    } catch (error) {
      setMessage(error.message);
    }
  }

  async function deleteScenario() {
    if (!window.confirm("Opravdu smazat situaci " + scenario.name + "? Nejde to vrátit.")) {
      return;
    }
    try {
      await callBackend("DELETE", "/api/scenarios/" + scenario.name, password);
      openScenario(null, false);
      loadNames();
    } catch (error) {
      setMessage(error.message);
    }
  }

  function changeScenario(field, value) {
    const newScenario = { ...scenario };
    newScenario[field] = value;
    setScenario(newScenario);
    setIsChanged(true);
    setMessage("");
  }

  function changeText(event) {
    changeScenario(event.target.name, event.target.value);
  }

  function changeCount(event) {
    const field = COUNT_FIELDS[event.target.name];
    const newRequired = structuredClone(scenario.required_doctors);
    newRequired[field.dayType][field.shift] = event.target.value;
    changeScenario("required_doctors", newRequired);
  }

  function typeDoctorName(event) {
    setDoctorName(event.target.value);
  }

  function typeQualifications(event) {
    setQualificationText(event.target.value);
  }

  function saveDoctor() {
    const newDoctor = { name: doctorName.trim(), qualifications: splitQualifications(qualificationText) };
    const newDoctors = [];
    let isReplaced = false;
    for (const doctor of scenario.doctors) {
      if (doctor.name === newDoctor.name) {
        newDoctors.push(newDoctor);
        isReplaced = true;
      } else {
        newDoctors.push(doctor);
      }
    }
    if (!isReplaced) {
      newDoctors.push(newDoctor);
    }
    changeScenario("doctors", newDoctors);
    setDoctorName("");
    setQualificationText("");
  }

  function editDoctor(event) {
    const doctor = scenario.doctors[event.target.value];
    setDoctorName(doctor.name);
    setQualificationText(doctor.qualifications.join(", "));
  }

  function removeDoctor(event) {
    const name = scenario.doctors[event.target.value].name;
    const rulesText = JSON.stringify(scenario.rules);
    if (rulesText.includes(JSON.stringify(name))) {
      setMessage("Lékaře " + name + " používá některé pravidlo. Nejdřív ho upravte nebo smažte.");
      return;
    }
    const newDoctors = [...scenario.doctors];
    newDoctors.splice(event.target.value, 1);
    changeScenario("doctors", newDoctors);
  }

  function addRule() {
    setEditedRule(scenario.rules.length);
  }

  function editRule(event) {
    setEditedRule(Number(event.target.value));
  }

  function cancelRule() {
    setEditedRule(null);
  }

  function saveRule(rule) {
    const newRules = [...scenario.rules];
    newRules[editedRule] = rule;
    changeScenario("rules", newRules);
    setEditedRule(null);
  }

  function toggleRule(event) {
    const newRules = structuredClone(scenario.rules);
    const rule = newRules[event.target.value];
    rule.enabled = !rule.enabled;
    changeScenario("rules", newRules);
  }

  function removeRule(event) {
    const newRules = [...scenario.rules];
    newRules.splice(event.target.value, 1);
    changeScenario("rules", newRules);
  }

  function createCountInputs() {
    const inputs = [];
    for (let index = 0; index < COUNT_FIELDS.length; index = index + 1) {
      const field = COUNT_FIELDS[index];
      inputs.push(<label key={index} className="field">{field.label}<input type="number" min="0" name={index} value={scenario.required_doctors[field.dayType][field.shift]} onChange={changeCount} /></label>);
    }
    return inputs;
  }

  function createDoctorRows() {
    const rows = [];
    for (let index = 0; index < scenario.doctors.length; index = index + 1) {
      const doctor = scenario.doctors[index];
      rows.push(
        <tr key={index}>
          <td>{doctor.name}</td>
          <td>{doctor.qualifications.join(", ")}</td>
          <td>
            <button value={index} onClick={editDoctor}>Upravit</button>
            <button value={index} onClick={removeDoctor}>Odebrat</button>
          </td>
        </tr>
      );
    }
    return rows;
  }

  function createRuleRows() {
    const rows = [];
    const isEditing = editedRule !== null;
    for (let index = 0; index < scenario.rules.length; index = index + 1) {
      const rule = scenario.rules[index];
      let stateText = "vypnuto";
      if (rule.enabled) {
        stateText = "zapnuto";
      }
      rows.push(
        <tr key={index}>
          <td>{describeRule(rule)}</td>
          <td>{stateText}</td>
          <td>
            <button value={index} onClick={editRule} disabled={isEditing}>Upravit</button>
            <button value={index} onClick={toggleRule} disabled={isEditing}>Zapnout/vypnout</button>
            <button value={index} onClick={removeRule} disabled={isEditing}>Smazat</button>
          </td>
        </tr>
      );
    }
    return rows;
  }

  let selectedName = "";
  let form = null;
  let ruleForm = null;
  if (editedRule !== null) {
    let initialRule = EMPTY_RULE;
    if (editedRule < scenario.rules.length) {
      initialRule = scenario.rules[editedRule];
    }
    ruleForm = <RuleForm initialRule={initialRule} scenario={scenario} saveRule={saveRule} cancel={cancelRule} />;
  }
  if (scenario !== null) {
    if (!isNew) {
      selectedName = scenario.name;
    }
    form = (
      <div>
        <label className="field">Název (bez diakritiky a mezer)<input name="name" value={scenario.name} onChange={changeText} disabled={!isNew} /></label>
        <label className="field">Popis<input name="description" value={scenario.description} onChange={changeText} /></label>
        <label className="field">Počáteční datum<input type="date" name="start_date" value={scenario.start_date} onChange={changeText} /></label>
        <label className="field">Počet dní<input type="number" name="day_count" value={scenario.day_count} onChange={changeText} /></label>
        <h2>Potřebný počet lékařů</h2>
        {createCountInputs()}
        <h2>Lékaři</h2>
        <table><tbody>{createDoctorRows()}</tbody></table>
        <label className="field">Jméno lékaře<input value={doctorName} onChange={typeDoctorName} /></label>
        <label className="field">Kvalifikace oddělené čárkou<input value={qualificationText} onChange={typeQualifications} /></label>
        <button onClick={saveDoctor} disabled={doctorName.trim() === ""}>Přidat nebo změnit lékaře</button>
        <h2>Pravidla</h2>
        <table><tbody>{createRuleRows()}</tbody></table>
        <button onClick={addRule} disabled={editedRule !== null}>Přidat pravidlo</button>
        {ruleForm}
      </div>
    );
  }

  return (
    <section>
      <SelectField label="Upravit situaci" name="scenario" value={selectedName} choices={createChoices(names)} onChange={selectScenario} />
      <div className="buttons">
        <button onClick={createScenario}>NOVÁ SITUACE</button>
        <button onClick={copyScenario} disabled={scenario === null}>KOPÍROVAT</button>
        <button onClick={saveScenario} disabled={scenario === null || password === "" || editedRule !== null}>ULOŽIT</button>
        <button onClick={deleteScenario} disabled={scenario === null || isNew || password === ""}>SMAZAT</button>
      </div>
      <p className="message" role="alert">{message}</p>
      {form}
    </section>
  );
}
