// Show kickoffs in the visitor's own time, and never let an old page look current.
const now = Date.now();
const next = new Date(document.body.dataset.next);
const due = next > now ? `result due ${next.toLocaleDateString("en-US", { month: "long", day: "numeric", timeZone: "UTC" })}` : "result pending";
for (const el of document.querySelectorAll("time[data-kickoff]")) {
  const start = new Date(el.dateTime);
  el.textContent = start.toLocaleString([], { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
  if (start < now) el.textContent += ` (${now - start > 2 * 36e5 ? "played" : "started"}, ${due})`;
}
const updated = document.body.dataset.updated;
if (updated && now - new Date(updated) > 5 * 864e5) document.getElementById("stale").hidden = false;

const tip = document.getElementById("tip");
function show(event) {
  const mark = event.target.closest?.("[data-tip]");
  tip.hidden = !mark;
  if (!mark) return;
  tip.textContent = mark.dataset.tip;
  const box = mark.getBoundingClientRect();
  const left = Math.min(box.left + box.width / 2, innerWidth - tip.offsetWidth - 10);
  tip.style.left = `${Math.max(10, left)}px`;
  tip.style.top = `${box.top > 60 ? box.top - tip.offsetHeight - 8 : box.bottom + 8}px`;
}
for (const type of ["mouseover", "focusin", "click"]) document.addEventListener(type, show);
addEventListener("scroll", () => { tip.hidden = true; }, { passive: true });
