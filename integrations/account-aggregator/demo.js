"use strict";
const by = (id) => document.getElementById(id);
const money = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
});
const time = (iso) => new Date(iso).toLocaleTimeString();
const element = (tag, text) => {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
};
let session = "";
let grant = null;
let timer;
let pending = false;
let sequence = 0;
function status(text, error = false) {
  by("notice").classList.toggle("error", error);
  by("notice").textContent = text;
}
function action(label, handler) {
  const button = element("button", label);
  button.className = "secondary";
  button.onclick = handler;
  return button;
}
function clearResults() {
  clearTimeout(timer);
  grant = null;
  by("rows").replaceChildren();
  by("scope").textContent = "";
  by("narrow").replaceChildren();
  by("active").hidden = true;
  by("choices").hidden = false;
}
function render(data) {
  clearResults();
  grant = data.grant;
  by("state").textContent = data.state;
  by("retry").hidden = true;
  by("approve").disabled = false;
  by("choices").hidden = !!grant;
  by("active").hidden = !grant;
  by("history").replaceChildren(
    ...data.history
      .slice()
      .reverse()
      .map((item) => element("li", time(item.at) + " · " + item.action)),
  );
  if (!grant) {
    status(
      data.state === "No consent"
        ? "Waiting for approval."
        : "Access ended. Results cleared.",
    );
    return;
  }
  const { accounts, start, end, expires } = grant;
  by("scope").textContent =
    "Accounts " +
    accounts.join(", ") +
    " · " +
    start +
    " to " +
    end +
    ". Expires at " +
    time(expires) +
    ". Used " +
    data.uses +
    " of " +
    data.limit +
    " requests.";
  by("refresh").disabled = data.uses >= data.limit;
  if (accounts.length > 1) {
    accounts.forEach((id) =>
      by("narrow").append(
        action("Remove account " + id, () =>
          send("withdraw", { "X-Account": id }),
        ),
      ),
    );
  }
  timer = setTimeout(
    () => {
      clearResults();
      by("state").textContent = "Expired";
      status("Access ended. Results cleared.");
    },
    Math.max(0, Date.parse(expires) - Date.now()),
  );
  const matches = data.rows.filter((item) =>
    ["Match", "Reviewed"].includes(item.status),
  ).length;
  status(
    data.rows.length
      ? matches +
          " matched · " +
          (data.rows.length - matches) +
          " exceptions. Review each match."
      : "Access approved. Refresh to compare the sample deposits.",
  );
  for (const item of data.rows) {
    const card = document.createElement("article");
    const line = document.createElement("div");
    line.className = "row";
    const name = element(
      "b",
      "Account " + item.account + " · " + item.reference,
    );
    const state = element("strong", item.status);
    if (!["Match", "Reviewed"].includes(item.status))
      state.className = "warning";
    line.append(name, state);
    card.append(
      line,
      element(
        "p",
        "Deposit " +
          money.format(item.amount / 100) +
          (item.expected === null
            ? ""
            : " · Expected " + money.format(item.expected / 100)),
      ),
    );
    if (item.status === "Match") {
      card.append(
        action("Mark " + item.reference + " reviewed", () =>
          send("confirm", {
            "X-Account": item.account,
            "X-Reference": item.reference,
          }),
        ),
      );
    }
    by("rows").append(card);
  }
}
async function send(command, extra = {}) {
  if (pending && command !== "withdraw") return;
  if (!navigator.onLine && command === "refresh") {
    status("Offline. Refresh is unavailable.", true);
    return;
  }
  const current = ++sequence;
  pending = true;
  status("Checking…");
  try {
    const headers = {
      "X-Demo-Session": session,
      "X-Grant": grant?.id || "",
      ...extra,
    };
    const response = await fetch(
      "/api/review" + (command ? "/" + command : ""),
      {
        method: command ? "POST" : "GET",
        headers,
        cache: "no-store",
      },
    );
    const data = await response.json();
    if (current !== sequence) return;
    if (!response.ok) {
      if (data.current) render(data.current);
      else clearResults();
      status(data.detail, true);
    } else {
      render(data);
      if (command === "withdraw" && !grant) {
        by("a").checked = by("b").checked = false;
      }
    }
    if (command) by("notice").focus();
  } catch {
    if (current !== sequence) return;
    if (command === "withdraw") {
      clearResults();
      by("state").textContent = "Withdrawal unconfirmed";
      by("approve").disabled = true;
      by("retry").hidden = false;
    }
    status(
      "Connection interrupted. Check the current access state before continuing.",
      true,
    );
  } finally {
    if (current === sequence) pending = false;
  }
}
by("approve").onclick = () => {
  const accounts = (by("a").checked ? "A" : "") + (by("b").checked ? "B" : "");
  if (!accounts) {
    status("Choose at least one demo account.", true);
    by("a").focus();
    return;
  }
  send("approve", { "X-Account": accounts, "X-Window": by("window").value });
};
by("retry").onclick = () => send("");
by("withdraw").onclick = () => send("withdraw");
by("refresh").onclick = () => send("refresh");
async function start() {
  try {
    const response = await fetch("/api/session", { method: "POST" });
    const data = await response.json();
    if (!response.ok) return status(data.detail, true);
    session = data.session;
    await send("");
  } catch {
    status("Local demo unavailable. Reload to retry.", true);
  }
}
start();
