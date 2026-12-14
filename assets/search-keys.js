// Keyboard use of search: Down arrow moves from the box into the results,
// arrows move between them, Enter opens the top result, and Escape closes.

import { assert } from "./assert.js";
import { LIMIT } from "./search-rank.js";

export function wireKeys(input, results, close) {
  assert(input instanceof HTMLInputElement && results instanceof HTMLElement, `keyboard search needs the box and results list, got ${input} and ${results}`);
  assert(typeof close === "function", `Escape closes search through close(), got ${typeof close}`);

  const links = () => {
    const all = [...results.querySelectorAll("a")];
    assert(all.length <= LIMIT, `each of at most ${LIMIT} results has one link, found ${all.length}`);
    assert(all.every((link) => results.contains(link)), "a result link sits outside the results list");
    return all;
  };

  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      close();
      input.blur();
    } else if (event.key === "ArrowDown" && links().length) {
      event.preventDefault();
      links()[0].focus();
    } else if (event.key === "Enter" && links().length) {
      event.preventDefault();
      links()[0].click();
    }
  });
  results.addEventListener("keydown", (event) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step) {
      event.preventDefault();
      const all = links();
      const next = all.indexOf(document.activeElement) + step;
      if (next < 0) input.focus();
      else all[Math.min(next, all.length - 1)].focus();
    } else if (event.key === "Escape") {
      close();
      input.focus();
    }
  });
}
