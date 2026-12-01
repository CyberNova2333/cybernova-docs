// SPDX-License-Identifier: MIT
const input = document.querySelector("#query");
const entries = Array.from(document.querySelectorAll(".entry"));
const groups = Array.from(document.querySelectorAll(".catalog section"));
const empty = document.querySelector("#no-results");
if (input) {
  function filter() {
    const words = input.value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    for (const entry of entries) entry.hidden = !words.every(w => entry.textContent.toLocaleLowerCase().includes(w));
    for (const group of groups) group.hidden = !Array.from(group.querySelectorAll(".entry")).some(entry => !entry.hidden);
    empty.hidden = entries.some(entry => !entry.hidden);
  }
  input.addEventListener("input", filter);
  filter();
}
