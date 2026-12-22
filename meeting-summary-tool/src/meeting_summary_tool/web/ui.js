const paths = {
  plus: "M12 5v14M5 12h14",
  book: "M5 3h14v18H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM7 3v18m4-13h5m-5 4h4",
  check:
    "M5 12l4 4L20 5M20 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9",
  archive: "M3 4h18v4H3zM5 8v12h14V8m-9 4h4",
  lock: "M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3m-4 4v3",
  help: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM9 9a3 3 0 1 1 4.4 2.6q-1.4.8-1.4 2M12 17v.1",
  restore: "M4 10a8.5 8.5 0 1 1 2 8M4 5v5h5m3-3v5l3 2",
  file: "M6 3h8l5 5v13H5V3h1Zm7 0v6h6m-11 4h8m-8 4h6",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  back: "M19 12H5m6-6-6 6 6 6",
  down: "M12 3v12M7 10l5 5 5-5M4 16v4h16v-4",
  pen: "m15 5 4 4m-5-3 3-3 4 4-13 13-5 1 1-5Z",
  close: "M6 6l12 12M18 6 6 18",
  done: "M4 12l5 5L20 6",
  sample: "M8 5v14l11-7Z",
  ref: "M4 5h16v12h-9l-5 4v-4H4zM8 9h8m-8 4h5",
  replay: "M4 11a8 8 0 1 1 2 7M4 5v6h6",
  trash: "M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15m-8 5v6m4-6v6",
};
export const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
export const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
export const icon = (k) =>
  `<svg aria-hidden="true" class="i" viewBox="0 0 24 24"><path d="${paths[k]}"/></svg>`;
export const dateNow = () => {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 10);
};
export const shortDate = (day) => day.replaceAll("-", ". ");
export const stamp = (s) =>
  s == null
    ? ""
    : new Date(Math.floor(s) * 1000)
        .toISOString()
        .slice(11, 19)
        .replace(/^00:/, "");
export const attr = (key, i) => `data-do="${key}" data-i="${i}"`;
export const button = (action, name, ico = "", cls = "", data = "") =>
  `<button type="button" class="${cls}" data-do="${action}" ${data}>${ico ? icon(ico) : ""}${name}</button>`;
export const blank = (title, detail = "", extra = "") =>
  `<section class="empty"><h2>${title}</h2><p>${detail}</p>${extra}</section>`;
