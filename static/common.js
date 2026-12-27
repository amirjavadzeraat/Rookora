// قابلیت‌های مشترک همه‌ی صفحه‌ها
document.getElementById("theme").onclick = () => {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === "light" ? "dark" : "light";
  try { localStorage.setItem("theme", root.dataset.theme); } catch (e) {}
};

document.querySelectorAll("[data-toggle-password]").forEach((b) => (b.onclick = () => {
  const input = document.getElementById("password");
  input.type = input.type === "password" ? "text" : "password";
}));

// نور دنبال‌کننده‌ی نشانگر روی کارت‌ها (Fluent reveal)
document.addEventListener("pointermove", (e) => {
  const card = e.target.closest(".card");
  if (!card) return;
  const box = card.getBoundingClientRect();
  card.style.setProperty("--x", e.clientX - box.left + "px");
  card.style.setProperty("--y", e.clientY - box.top + "px");
});

document.querySelectorAll("[data-filter]").forEach((b) => (b.onclick = () => {
  document.querySelectorAll("[data-filter]").forEach((x) => x.classList.toggle("on", x === b));
  document.querySelectorAll("[data-cat]").forEach((c) => {
    c.hidden = b.dataset.filter !== "all" && c.dataset.cat !== b.dataset.filter;
  });
}));

document.addEventListener("keydown", (e) => {
  const find = document.getElementById("find");
  if (e.key === "/" && find && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) {
    e.preventDefault();
    find.focus();
  }
});

const search = document.getElementById("search");
if (search) {
  search.oninput = () => document.querySelectorAll(".player-row").forEach((row) => {
    row.hidden = !row.dataset.name.includes(search.value.trim().toLowerCase());
  });
  search.oninput();
}

window.toast = (text, link) => {
  const a = document.createElement(link ? "a" : "div");
  a.className = "toast";
  if (link) a.href = link;
  a.textContent = text;
  document.getElementById("toasts").append(a);
  setTimeout(() => a.remove(), 7000);
};

const thread = document.getElementById("thread");
if (thread) thread.scrollTop = thread.scrollHeight;

const banner = document.getElementById("offline");
const loggedIn = !!document.querySelector("header nav");

if (loggedIn && !window.io) {
  banner.textContent = "کتابخانه‌ی ارتباط زنده بارگذاری نشد؛ اتصال اینترنت را بررسی کنید (README).";
  banner.hidden = false;
}

if (loggedIn && window.io) {
  window.socket = io();
  socket.on("connect", () => (banner.hidden = true));
  const lost = () => { banner.textContent = "اتصال قطع شده؛ در حال تلاش دوباره…"; banner.hidden = false; };
  socket.on("disconnect", lost);
  socket.on("connect_error", lost);

  socket.on("notify", ({ text, link, go }) => {
    if (go) { location.href = link; return; }
    if (thread && link.endsWith("/messages/" + thread.dataset.with)) return;
    const badge = document.getElementById("badge");
    badge.textContent = Number(badge.textContent) + 1;
    badge.hidden = false;
    toast(text, link);
  });

  socket.on("pm", ({ from, text }) => {
    if (!thread || String(from) !== thread.dataset.with) return;
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.textContent = text;
    thread.append(bubble);
    thread.scrollTop = thread.scrollHeight;
    socket.emit("pm_read", { from });
  });
}
