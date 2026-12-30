import { formatDate, formatNumber, translate, VALUE_LABELS } from "./helpers.js";

const STATE_LABELS = {
  ready: "připraveno",
  running: "běží",
  paused: "pozastaveno",
  stopping: "dokončuje se",
  finished: "dokončeno",
  error: "chyba",
  closing: "aplikace se ukončuje",
};

const RESULT_LABELS = {
  running: "Výpočet ještě neskončil.",
  complete: "Úplný výsledek, vše bylo prohledáno.",
  no_solution: "Žádný přípustný rozpis neexistuje.",
  limit_reached: "Zastaveno limitem. Další rozpisy mohou existovat.",
  timeout_reached: "Zastaveno časem. Další rozpisy mohou existovat.",
  stopped_by_user: "Zastaveno uživatelem. Další rozpisy mohou existovat.",
  error: "Výpočet skončil chybou. Výsledek není úplný.",
};

const WORKER_LABELS = {
  starting: "spouští se",
  waiting: "čeká na úkol",
  searching: "hledá",
  paused: "pozastaven",
  finished: "skončil",
  failed: "chyba",
};

function describeSlot(slot) {
  return translate(slot.weekday) + " " + formatDate(slot.date) + ", " + translate(slot.shift) + " směna";
}

function describeResult(run) {
  if (run.status === "error") {
    return run.error_text;
  }
  if (run.status === "timeout_reached" && run.found_count === 0) {
    return "Nic se nenašlo, ale neznamená to, že rozpis neexistuje.";
  }
  if (run.status !== "no_solution") {
    return "";
  }
  if (run.problem === null) {
    return "Nejdál se hledání dostalo sem: " + describeSlot(run.furthest_slot);
  }
  if (run.problem.blocked_slot !== null) {
    return "Nejde obsadit: " + describeSlot(run.problem.blocked_slot);
  }
  if (run.problem.blocked_minimum !== null) {
    const minimum = run.problem.blocked_minimum;
    return "Lékař " + minimum.doctor + " má mít alespoň " + minimum.rule.count + " směn " + translate(minimum.rule.period) + ", ale kolem data " + formatDate(minimum.slot.date) + " jich může mít nejvýše " + minimum.possible_count + ".";
  }
  const shortage = run.problem.blocked_period;
  return "Od " + formatDate(shortage.first_date) + " do " + formatDate(shortage.last_date) + " je potřeba obsadit " + shortage.required_count + " míst, lékaři pokryjí nejvýše " + shortage.possible_count + ".";
}

function createWorkerRows(workers) {
  const rows = [];
  for (const worker of workers) {
    rows.push(
      <tr key={worker.number}>
        <td>{worker.number}</td>
        <td>{worker.pid}</td>
        <td>{WORKER_LABELS[worker.state]}</td>
        <td>{worker.task}</td>
        <td>{formatNumber(worker.checked_count)}</td>
        <td>{formatNumber(worker.found_count)}</td>
      </tr>
    );
  }
  return rows;
}

function createDayRows(schedule, startDate) {
  const weekdays = Object.keys(VALUE_LABELS);
  const rows = [];
  for (let index = 0; index < schedule.length; index = index + 2) {
    const day = new Date(startDate);
    day.setUTCDate(day.getUTCDate() + index / 2);
    const weekday = weekdays[(day.getUTCDay() + 6) % 7];
    rows.push(
      <tr key={index}>
        <th>{translate(weekday)} {formatDate(day)}</th>
        <td>{schedule[index].join(", ")}</td>
        <td>{schedule[index + 1].join(", ")}</td>
      </tr>
    );
  }
  return rows;
}

function createScheduleTables(schedules, startDate) {
  const tables = [];
  for (const schedule of schedules) {
    const number = tables.length + 1;
    tables.push(
      <table key={number}>
        <caption>Rozpis {number}</caption>
        <thead>
          <tr><th>Den</th><th>Denní směna</th><th>Noční směna</th></tr>
        </thead>
        <tbody>{createDayRows(schedule, startDate)}</tbody>
      </table>
    );
  }
  return tables;
}

export default function RunStatus({ status }) {
  const run = status.run;
  if (run === null) {
    return <p>Stav: {STATE_LABELS[status.state]}</p>;
  }
  return (
    <section>
      <h2>Stav výpočtu</h2>
      <p className="message">{RESULT_LABELS[run.status]} {describeResult(run)}</p>
      <dl className="summary">
        <dt>Stav</dt><dd>{STATE_LABELS[status.state]}</dd>
        <dt>Situace</dt><dd>{run.scenario.name}</dd>
        <dt>Uplynulý čas</dt><dd>{formatNumber(run.elapsed_seconds)} s</dd>
        <dt>Rozpisy</dt><dd>nalezeno {formatNumber(run.found_count)}, uloženo {formatNumber(run.saved_count)}</dd>
        <dt>Vyzkoušené možnosti</dt><dd>{formatNumber(run.checked_count)}</dd>
        <dt>Úkoly</dt><dd>hotovo {run.finished_task_count}, zbývá {run.task_count - run.finished_task_count}</dd>
      </dl>
      <table>
        <caption>Pracovníci</caption>
        <thead>
          <tr><th>Číslo</th><th>PID</th><th>Co dělá</th><th>Úkol</th><th>Vyzkoušeno</th><th>Nalezeno</th></tr>
        </thead>
        <tbody>{createWorkerRows(run.workers)}</tbody>
      </table>
      {createScheduleTables(status.sample_schedules, run.scenario.start_date)}
    </section>
  );
}
