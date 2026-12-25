(function () {
  var KEY = "css_entry_queue", CH = "css_entry_choices";
  var $ = function (id) { return document.getElementById(id); };
  function load(k, d) { try { return JSON.parse(localStorage.getItem(k)) || d; } catch (e) { return d; } }
  function queue() { return load(KEY, []); }
  function setQueue(q) { localStorage.setItem(KEY, JSON.stringify(q)); render(); }
  function uid() { return (crypto.randomUUID ? crypto.randomUUID() : Date.now() + "-" + Math.random().toString(16).slice(2)); }
  function stamp(d) { var p = function (n) { return String(n).padStart(2, "0"); };
    return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds()); }
  function say(t, kind) { $("msg").textContent = t; $("msg").className = kind || ""; }
  function removeEntry(id) { setQueue(queue().filter(function (e) { return e.client_id !== id; })); say("Entry removed from this phone.", "ok"); }
  function render() {
    var q = queue(); $("count").textContent = q.length;
    $("queue").innerHTML = "";
    if (!q.length) { var none = document.createElement("li"); none.className = "empty"; none.textContent = "Nothing waiting."; $("queue").appendChild(none); }
    q.forEach(function (e) { var li = document.createElement("li"), w = document.createElement("span"); w.className = "what";
      w.textContent = e.entry_type + " · " + new Date(e.entered_at).toLocaleString(); li.appendChild(w);
      if (e.error) { var er = document.createElement("span"); er.className = "err"; er.textContent = "Not accepted: " + e.error; w.appendChild(er);
        var b = document.createElement("button"); b.type = "button"; b.className = "remove"; b.textContent = "Remove";
        b.setAttribute("aria-label", "Remove this entry from the phone"); b.addEventListener("click", function () { removeEntry(e.client_id); }); li.appendChild(b); }
      $("queue").appendChild(li); });
    var on = navigator.onLine; $("net").textContent = on ? "online" : "offline"; $("net").className = "pill" + (on ? "" : " off");
  }
  function fillChoices(c) {
    $("type").innerHTML = ""; c.entry_types.forEach(function (t) { var o = document.createElement("option"); o.textContent = t; $("type").appendChild(o); });
    $("reason").innerHTML = ""; c.downtime_reasons.forEach(function (r) { var o = document.createElement("option"); o.value = r.name; o.textContent = r.category + " – " + r.name; $("reason").appendChild(o); });
    toggle();
  }
  function toggle() {
    var t = $("type").value;
    $("reasonWrap").hidden = $("runWrap").hidden = t !== "Downtime";
    $("minWrap").hidden = t !== "Downtime" && t !== "Attendance";
    $("empWrap").hidden = t !== "Attendance";
  }
  var token = localStorage.getItem("css_entry_csrf") || "";
  function csrf() { return token; }
  function call(method, args) {
    return fetch("/api/method/" + method, { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-Frappe-CSRF-Token": csrf() }, body: JSON.stringify(args) })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); });
  }
  function refreshChoices() {
    var cached = load(CH, null); if (cached) fillChoices(cached);
    if (!navigator.onLine) return;
    call("css_group_core.offline_entry.get_entry_choices", {}).then(function (j) { localStorage.setItem(CH, JSON.stringify(j.message)); fillChoices(j.message); }).catch(function () {});
  }
  var syncing = false;
  function sync() {
    var q = queue(); if (!q.length) return say("Nothing waiting.", "ok");
    if (!navigator.onLine) return say("No connection. Entries are kept on this phone.", "bad");
    if (syncing) return;
    syncing = true;
    call("css_group_core.offline_entry.submit_offline_entries", { entries: q }).then(function (j) {
      var by = {}; j.message.forEach(function (r) { by[r.client_id] = r; });
      // Re-read the queue now: entries saved or removed while we waited must not be lost or resurrected.
      var keep = queue().filter(function (e) { var r = by[e.client_id]; if (!r) return true;
        if (r.status === "error") { e.error = r.message; return true; } return false; });
      setQueue(keep); say(keep.length ? "Sent, but " + keep.length + " entry(ies) need fixing. See the list below." : "Sent. All entries were received.", keep.length ? "bad" : "ok");
      syncing = false;
      // Something was saved while this request was in flight: send it now (once; no loop on failure).
      if (keep.some(function (e) { return !e.error && !by[e.client_id]; })) sync();
    }).catch(function () { syncing = false; say("Could not reach the server. Entries are kept on this phone and will be sent again.", "bad"); });
  }
  $("type").addEventListener("change", toggle);
  $("save").addEventListener("click", function () {
    var details = $("details").value.trim(); if (!details) return say("Write the details first.", "bad");
    var t = $("type").value, p = { details: details };
    if (t === "Downtime") { p.reason = $("reason").value; p.run = $("run").value.trim(); p.minutes = $("minutes").value; }
    if (t === "Attendance") { p.employee = $("employee").value.trim(); p.minutes = $("minutes").value; }
    if (t === "Downtime" && (!p.run || !p.minutes)) return say("Enter the run code and the minutes lost.", "bad");
    if (t === "Attendance" && (!p.employee || !p.minutes)) return say("Enter the employee and the minutes present.", "bad");
    var q = queue(); q.push({ client_id: uid(), entry_type: $("type").value, entered_at: new Date().toISOString(), payload: p });
    setQueue(q); $("details").value = $("run").value = $("minutes").value = $("employee").value = ""; say(navigator.onLine ? "Saved. Sending…" : "Saved on this phone. Will send when online."); sync();
  });
  $("sync").addEventListener("click", sync);
  window.addEventListener("online", function () { render(); sync(); refreshChoices(); });
  window.addEventListener("offline", render);
  fillChoices({ entry_types: ["Downtime", "Output", "Attendance", "Note"], downtime_reasons: [] });
  function start() {
    render();
    if (!navigator.onLine) { refreshChoices(); return; }
    fetch("/api/method/css_group_core.offline_entry.get_session_info", { credentials: "same-origin" })
      .then(function (r) { if (r.status === 401 || r.status === 403) throw new Error("auth"); return r.json(); })
      .then(function (j) { token = j.message.csrf_token || ""; localStorage.setItem("css_entry_csrf", token); refreshChoices(); sync(); })
      .catch(function (e) { if (e.message === "auth") { $("signin").hidden = false; document.querySelector("main").hidden = true; } else { refreshChoices(); } });
  }
  start();
})();
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/css-entry-sw.js", { scope: "/css-entry" }).catch(function () {});
}
