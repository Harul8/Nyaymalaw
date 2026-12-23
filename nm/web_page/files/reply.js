// How a reply is laid out (docs/03_design/shared.md, section 9). It takes a reply's words, and gives what is put on the page. Everything is made as
// text: nothing in a reply is ever read as a page's own code. A mark that is not understood is shown as it was written.

const OPENS = "\ue000", CLOSES = "\ue001";   // between them stands the number of a source
const ITEM = /^(\s*)(?:[-*+]|(\d+)[.)])\s+(.*)$/;
const HEADING = /^(#{1,6})\s+(.*)$/;
const ROW = /^\s*\|.*\|\s*$/;
const RULE = /^[\s|:-]+$/;
const APART = /^\s*>\s?/;

const INSIDE = new RegExp([
  `((?:${OPENS}\\d+${CLOSES}[\\s,;]*)*${OPENS}\\d+${CLOSES})`,          // sources, with those that stand beside them
  "(\\[withheld: [^\\[\\]\\n]*\\])",                                     // what code took out, and why
  "\\*\\*(?=\\S)(.+?)(?<=\\S)\\*\\*",                                         // bold
  "(?<![\\w*])\\*(?=[^\\s*])(.+?)(?<=[^\\s*])\\*(?![\\w*])",                  // italics
].join("|"), "gs");

function made(tag, name, ...inside) {
  const one = document.createElement(tag);
  if (name) one.className = name;
  one.append(...inside);
  return one;
}

/** `sources` names what the reply cites, and `open(number, button)` is called when one is pressed. */
export function laidOut(words, sources, open) {
  const lines = words.replace(/\r\n?/g, "\n").split("\n"), whole = document.createDocumentFragment();
  const used = lines.map((line) => line.match(HEADING)?.[1].length).filter(Boolean);
  const levels = [...new Set(used)].sort();
  let at = 0;

  const inline = (text) => {
    const parts = [];
    let from = 0;
    for (const found of text.matchAll(INSIDE)) {
      if (found.index > from) parts.push(text.slice(from, found.index));
      const [all, cited, withheld, bold, italic] = found;
      if (cited) {
        if (/[^\s(\[]/.test(text[found.index - 1] ?? " ")) parts.push(" ");   // a source stands apart from the word before it
        parts.push(citation(cited));
      }
      else if (withheld) parts.push(made("span", "withheld", withheld.slice(1, -1)));
      else parts.push(made(bold ? "strong" : "em", "", ...inline(bold ?? italic)));
      from = found.index + all.length;
    }
    if (from < text.length) parts.push(text.slice(from));
    return parts;
  };

  const citation = (cited) => {
    const group = made("span", "cited", "(");
    for (const [, number] of cited.matchAll(new RegExp(`${OPENS}(\\d+)${CLOSES}`, "g"))) {
      // A browser keeps a real button in one block, so a long name would leave its line. This one runs on with the sentence, and works the same.
      const button = made("span", "source", sources[number - 1] ?? "source");
      button.setAttribute("role", "button");
      button.tabIndex = 0;
      button.addEventListener("click", () => open(Number(number), button));
      button.addEventListener("keydown", (event) => {
        if (event.key !== "Enter" && event.key !== " ") return;
        event.preventDefault();
        open(Number(number), button);
      });
      if (group.childNodes.length > 1) group.append("; ");
      group.append(button);
    }
    group.append(")");
    return group;
  };

  const withBreaks = (some) => some.flatMap((line, place) => place ? [made("br"), "\n", ...inline(line)] : inline(line));
  const take = (fits) => {
    const from = at;
    while (at < lines.length && fits(lines[at])) at++;
    return lines.slice(from, at);
  };

  const list = (items) => {
    // An item further in than the first belongs to the one before it.
    const [, margin, number] = items[0].match(ITEM), one = made(number ? "ol" : "ul");
    if (number && number !== "1") one.start = Number(number);
    for (let place = 0; place < items.length;) {
      const item = made("li", "", ...inline(items[place].match(ITEM)[3])), inner = [];
      for (place++; place < items.length && items[place].match(ITEM)[1].length > margin.length; place++) inner.push(items[place]);
      if (inner.length) item.append(list(inner));
      one.append(item);
    }
    return one;
  };

  const table = (rows) => {
    const cells = (row) => row.trim().slice(1, -1).split("|").map((cell) => inline(cell.trim()));
    const headed = rows.length > 1 && RULE.test(rows[1]), one = made("table");
    if (headed) one.append(made("thead", "", made("tr", "", ...cells(rows[0]).map((cell) => made("th", "", ...cell)))));
    one.append(made("tbody", "", ...rows.slice(headed ? 2 : 0).map((row) => made("tr", "", ...cells(row).map((cell) => made("td", "", ...cell))))));
    const around = made("div", "table", one);
    around.tabIndex = 0;   // so that a wide table can be moved sideways from the keyboard
    return around;
  };

  while (at < lines.length) {
    const line = lines[at], heading = line.match(HEADING);
    if (!line.trim()) at++;
    else if (heading) {
      whole.append(made(`h${Math.min(2 + levels.indexOf(heading[1].length), 6)}`, "", ...inline(heading[2])));
      at++;
    } else if (ITEM.test(line)) whole.append(list(take((one) => ITEM.test(one))));
    else if (ROW.test(line)) whole.append(table(take((one) => ROW.test(one))));
    else if (APART.test(line)) whole.append(made("blockquote", "", ...withBreaks(take((one) => APART.test(one)).map((one) => one.replace(APART, "")))));
    else whole.append(made("p", "", ...withBreaks(take((one) => one.trim() && ![HEADING, ITEM, ROW, APART].some((mark) => mark.test(one))))));
  }
  return whole;
}

/** The words a citation stands for, in its own line of the reply: those in the last quotation marks before it. */
export function quotedBefore(button) {
  const line = button.closest("p, li, td, th, blockquote, h2, h3, h4, h5, h6"), range = document.createRange();
  range.setStart(line, 0);
  range.setEndBefore(button);
  const before = range.toString();
  return [...before.matchAll(/["\u201c]([^"\u201c\u201d]+)["\u201d]/g)].at(-1)?.[1] ?? (line.matches("blockquote") ? before.replace(/\($/, "") : "");
}

/** A passage's words, with those that were relied on marked. They are found as code's own check finds them: whatever their spacing and their marks. */
export function withMarked(words, quoted) {
  const parts = quoted.split(/\.\.\.|\. \. \.|\u2026/).map((one) => one.trim().replace(/[.,;:\s]+$/, "")).filter(Boolean), shown = [];
  let from = 0;
  for (const part of parts) {
    const form = part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/["\u201c\u201d]/g, "[\"\u201c\u201d]").replace(/['\u2018\u2019]/g, "['\u2018\u2019]").replace(/\s+/g, "\\s+");
    const found = words.slice(from).match(new RegExp(form));
    if (!found) break;
    shown.push(words.slice(from, from + found.index), made("mark", "", found[0]));
    from += found.index + found[0].length;
  }
  shown.push(words.slice(from));
  return shown;
}
