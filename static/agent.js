(function () {
  var box = document.getElementById("agent"); if (!box) return;
  var base = "http://127.0.0.1:" + box.dataset.port, tok = box.dataset.token;
  var st = document.getElementById("agent-status"), log = document.getElementById("agent-log");
  var btns = box.querySelectorAll("[data-run]");
  function call(path, body) {
    return fetch(base + path, { method: body ? "POST" : "GET", targetAddressSpace: "local",
      headers: { "X-Agent-Token": tok, "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined
    }).then(function (r) { return r.json().then(function (j) { j._status = r.status; return j; }); });
  }
  function offline() {
    st.textContent = "Agent not running on this computer. Start it (see User manual, Local agent). If it is running, allow this site to access local devices when your browser asks, and use Chrome, Edge or Firefox.";
    btns.forEach(function (b) { b.disabled = true; });
  }
  function poll() {
    call("/status").then(function (s) {
      if (s.error) return offline();
      st.textContent = s.running ? "Running: " + s.running + (s.running === "apply" ? " (review banners appear in the browser window)" : "")
        : "Agent online and idle." + (s.last ? " Last run: " + s.last.cmd + (s.last.ok ? " finished" : " failed") + " at " + s.last.at + "." : "");
      log.textContent = (s.log || []).join("\n");
      btns.forEach(function (b) { b.disabled = !!s.running; });
    }).catch(offline);
  }
  btns.forEach(function (b) {
    b.addEventListener("click", function () {
      var auto = document.getElementById("auto").checked;
      if (auto && b.dataset.run === "apply" && !confirm("Submit applications without asking you first? Wrong answers could be sent to employers.")) return;
      call("/run", { cmd: b.dataset.run, auto: auto }).then(function (r) { if (window.toast) window.toast(r.started ? "Started: " + b.dataset.run + ". Watch the log below." : "The agent is busy with another task.", r.started ? "ok" : "error"); poll(); }).catch(offline);
    });
  });
  poll(); setInterval(poll, 3000);
})();
