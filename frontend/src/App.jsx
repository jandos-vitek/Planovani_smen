import { useState } from "react";
import EditorPage from "./EditorPage.jsx";
import RunPage from "./RunPage.jsx";

export default function App() {
  const [page, setPage] = useState("run");
  const [password, setPassword] = useState("");

  function changePage(event) {
    setPage(event.target.value);
  }

  function changePassword(event) {
    setPassword(event.target.value);
  }

  return (
    <main className="page">
      <h1>Plánování směn lékařů</h1>
      <nav className="navigation">
        <button value="run" onClick={changePage} disabled={page === "run"}>Výpočet</button>
        <button value="editor" onClick={changePage} disabled={page === "editor"}>Editor situací</button>
      </nav>
      <label className="field">
        Heslo k ovládání
        <input type="password" value={password} onChange={changePassword} />
      </label>
      <div hidden={page !== "run"}>
        <RunPage password={password} />
      </div>
      <div hidden={page !== "editor"}>
        <EditorPage password={password} />
      </div>
    </main>
  );
}
