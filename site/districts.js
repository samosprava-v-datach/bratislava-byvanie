// Search and sorting of the 17-district table. Without JavaScript all 17 districts are shown.
const form = document.getElementById("casti");
const body = document.getElementById("zoznam");
const count = document.getElementById("pocet");
const fold = (text) => text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().trim();
const parseNum = (cell) => Number(cell.dataset.v ?? cell.textContent.replace(/[^\d.,-]/g, "").replace(",", "."));
const rows = [...body.rows].map((row) => ({
  row,
  name: row.dataset.name || row.cells[0].textContent.trim(),
  text: fold(row.cells[0].textContent),
  values: [...row.cells].map(parseNum),
}));
const collator = new Intl.Collator("sk");

function show() {
  const query = fold(form.elements.q.value);
  const column = Number(form.elements.zoradit.value);
  const found = rows
    .filter((r) => r.text.includes(query))
    .sort((a, b) => (column ? b.values[column] - a.values[column] : 0) || collator.compare(a.name, b.name));
  body.replaceChildren(...found.map((r) => r.row));
  const n = found.length;
  count.textContent = n
    ? `${n} ${n === 1 ? "mestská časť" : n < 5 ? "mestské časti" : "mestských častí"}`
    : "Žiadna mestská časť nevyhovuje.";
}

form.addEventListener("input", show);
form.addEventListener("submit", (event) => event.preventDefault());
show();
