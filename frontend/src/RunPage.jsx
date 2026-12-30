import { useEffect, useState } from "react";
import { API_URL, callBackend } from "./api.js";
import { formatNumber, isWholeNumber } from "./helpers.js";
import RunStatus from "./RunStatus.jsx";
import SelectField, { createChoices } from "./SelectField.jsx";

const EMPTY_FORM = { scenario_name: "", mode: "", limit: "", timeout: "", process_count: "" };

const MODES = [
  { value: "unlimited", label: "BEZ OMEZENÍ" },
  { value: "limit", label: "LIMIT N" },
  { value: "timeout", label: "TIMEOUT X" },
];

function findMissingValues(form, info, scenarioNames, password) {
  const missingValues = [];
  if (!scenarioNames.includes(form.scenario_name)) {
    missingValues.push("situace");
  }
  if (form.mode === "") {
    missingValues.push("režim");
  }
  if (form.mode === "limit" && !isWholeNumber(form.limit, 1, 1000000000000)) {
    missingValues.push("platný počet rozpisů N");
  }
  if (form.mode === "timeout" && !isWholeNumber(form.timeout, 1, 86400)) {
    missingValues.push("platný počet sekund X");
  }
  if (!isWholeNumber(form.process_count, 1, info.core_count)) {
    missingValues.push("platný počet procesů");
  }
  if (password === "") {
    missingValues.push("heslo");
  }
  return missingValues;
}

export default function RunPage({ password }) {
  const [info, setInfo] = useState(null);
  const [status, setStatus] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [isConnected, setIsConnected] = useState(false);
  const [message, setMessage] = useState("");

  async function refresh() {
    try {
      setInfo(await callBackend("GET", "/api/info"));
      setStatus(await callBackend("GET", "/api/status"));
      setIsConnected(true);
    } catch (error) {
      setIsConnected(false);
    }
  }

  function startRefreshing() {
    refresh();
    const timer = setInterval(refresh, 1000);

    function stopRefreshing() {
      clearInterval(timer);
    }

    return stopRefreshing;
  }

  useEffect(startRefreshing, []);

  function changeForm(event) {
    const newForm = { ...form };
    newForm[event.target.name] = event.target.value;
    setForm(newForm);
  }

  async function sendCommand(address, data) {
    setMessage("");
    try {
      await callBackend("POST", address, password, data);
      await refresh();
    } catch (error) {
      setMessage(error.message);
    }
  }

  function start() {
    const parameters = {
      scenario_name: form.scenario_name,
      mode: form.mode,
      process_count: Number(form.process_count),
    };
    if (form.mode !== "unlimited") {
      parameters[form.mode] = Number(form[form.mode]);
    }
    sendCommand("/api/start", parameters);
  }

  function sendButtonCommand(event) {
    sendCommand(event.target.value);
  }

  function shutdown() {
    if (window.confirm("Opravdu ukončit celou aplikaci? Znovu ji půjde spustit jen na serveru.")) {
      sendCommand("/api/shutdown");
    }
  }

  function downloadResults() {
    window.location.href = API_URL + "/api/runs/" + status.run.id + "/csv";
  }

  function downloadLogs() {
    window.location.href = API_URL + "/api/logs";
  }

  if (status === null) {
    return <p className="message">Připojuji se k serveru…</p>;
  }
  if (!isConnected && status.state === "closing") {
    return <p className="message">Aplikace byla ukončena. Znovu se spouští na serveru.</p>;
  }

  const isRunning = status.state === "running";
  const isPaused = status.state === "paused";
  const canStart = ["ready", "finished", "error"].includes(status.state);
  const canControl = isConnected && password !== "";
  const hasResults = canStart && status.run !== null && status.run.saved_count > 0;
  const missingValues = findMissingValues(form, info, status.scenario_names, password);

  const notes = [];
  if (!isConnected) {
    notes.push("Spojení se serverem se přerušilo. Zkouším to znovu.");
  }
  if (canStart && missingValues.length > 0) {
    notes.push("Ke spuštění chybí: " + missingValues.join(", ") + ".");
  }
  if (form.mode === "limit" && Number(form.limit) > info.max_saved_count) {
    notes.push("Uloží se nejvýše " + formatNumber(info.max_saved_count) + " rozpisů.");
  }
  if ((isRunning || isPaused) && status.scenario_changed) {
    notes.push("Situace se změnila. Výpočet používá původní zadání, nové použije tlačítko RESTART.");
  }

  let modeField = null;
  if (form.mode === "limit") {
    modeField = <label className="field">Počet rozpisů N<input type="number" name="limit" value={form.limit} onChange={changeForm} /></label>;
  }
  if (form.mode === "timeout") {
    modeField = <label className="field">Počet sekund X<input type="number" name="timeout" value={form.timeout} onChange={changeForm} /></label>;
  }

  return (
    <section>
      <fieldset disabled={!canStart}>
        <SelectField label="Situace" name="scenario_name" value={form.scenario_name} choices={createChoices(status.scenario_names)} onChange={changeForm} />
        <SelectField label="Režim" name="mode" value={form.mode} choices={MODES} onChange={changeForm} />
        {modeField}
        <label className="field">
          Počet procesů (server má jader: {info.core_count})
          <input type="number" name="process_count" value={form.process_count} onChange={changeForm} />
        </label>
      </fieldset>
      <div className="buttons">
        <button onClick={start} disabled={!canControl || !canStart || missingValues.length > 0}>START</button>
        <button value="/api/pause" onClick={sendButtonCommand} disabled={!canControl || !isRunning}>STOP</button>
        <button value="/api/resume" onClick={sendButtonCommand} disabled={!canControl || !isPaused}>RESUME</button>
        <button value="/api/restart" onClick={sendButtonCommand} disabled={!canControl || (!isRunning && !isPaused)}>RESTART</button>
        <button onClick={downloadResults} disabled={!isConnected || !hasResults}>STÁHNOUT VÝSLEDKY</button>
        <button onClick={downloadLogs} disabled={!isConnected}>STÁHNOUT ZÁZNAMY</button>
        <button onClick={shutdown} disabled={!canControl}>UKONČIT APLIKACI</button>
      </div>
      <p className="message">{notes.join(" ")}</p>
      <p className="message" role="alert">{message}</p>
      <RunStatus status={status} />
    </section>
  );
}
