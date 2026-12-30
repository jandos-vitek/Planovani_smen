export const VALUE_LABELS = {
  monday: "pondělí",
  tuesday: "úterý",
  wednesday: "středa",
  thursday: "čtvrtek",
  friday: "pátek",
  saturday: "sobota",
  sunday: "neděle",
  day: "denní",
  night: "noční",
  both: "denní i noční",
  week: "za týden",
  whole: "za celé období",
};

export function translate(value) {
  if (value in VALUE_LABELS) {
    return VALUE_LABELS[value];
  }
  return value;
}

export function formatDate(dateText) {
  const date = new Date(dateText);
  return date.toLocaleDateString("cs-CZ", { timeZone: "UTC" });
}

export function formatNumber(number) {
  return number.toLocaleString("cs-CZ");
}

export function isWholeNumber(value, minimum, maximum) {
  if (value === "") {
    return false;
  }
  const number = Number(value);
  return Number.isInteger(number) && number >= minimum && number <= maximum;
}
