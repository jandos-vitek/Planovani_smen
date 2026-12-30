export default function SelectField({ label, name, value, choices, onChange }) {
  const options = [];
  for (const choice of choices) {
    options.push(<option key={choice.value} value={choice.value}>{choice.label}</option>);
  }
  return (
    <label className="field">
      {label}
      <select name={name} value={value} onChange={onChange}>
        <option value="">vyberte</option>
        {options}
      </select>
    </label>
  );
}

export function createChoices(names) {
  const choices = [];
  for (const name of names) {
    choices.push({ value: name, label: name });
  }
  return choices;
}
