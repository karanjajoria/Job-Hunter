(function () {
  function toast(msg, cat) {
    var t = document.createElement("div"); t.className = "toast " + (cat || "ok"); t.textContent = msg; t.setAttribute("role", "status");
    t.onclick = function () { t.remove(); }; document.getElementById("toasts").appendChild(t);
    setTimeout(function () { t.remove(); }, cat === "error" ? 12000 : 5000);
  }
  window.toast = toast;
  var fl = document.getElementById("flashes");
  if (fl) { try { JSON.parse(fl.dataset.flashes).forEach(function (m) { toast(m[1], m[0]); }); } catch (e) {} }
  function saveScroll() { try { sessionStorage.setItem("jp_scroll", JSON.stringify({ path: location.pathname, y: window.scrollY })); } catch (e) {} }
  try { var s = JSON.parse(sessionStorage.getItem("jp_scroll") || "null"); if (s && s.path === location.pathname) window.scrollTo(0, s.y); sessionStorage.removeItem("jp_scroll"); } catch (e) {}
  document.addEventListener("submit", function (e) {
    var f = e.target, sub = e.submitter, ajax = f.hasAttribute("data-ajax") || (sub && sub.hasAttribute("data-ajax"));
    if (!ajax) { saveScroll(); return; }
    e.preventDefault();
    var url = (sub && sub.getAttribute("formaction")) || f.action, fd = new FormData(f);
    if (sub && sub.name) fd.append(sub.name, sub.value);
    var label = sub ? sub.textContent : ""; if (sub) { sub.disabled = true; sub.textContent = "Working..."; }
    fetch(url, { method: "POST", body: fd, headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (j) { toast(j.msg, j.cat);
        if (j.models) { var dl = document.getElementById("model-list"); if (dl) { dl.innerHTML = ""; j.models.forEach(function (m) { var o = document.createElement("option"); o.value = m; dl.appendChild(o); }); } }
        if (j.reload) { saveScroll(); setTimeout(function () { location.reload(); }, 900); } })
      .catch(function () { toast("The request failed. Check your connection and try again.", "error"); })
      .then(function () { if (sub) { sub.disabled = false; sub.textContent = label; } });
  });
  document.querySelectorAll("select[data-auto]").forEach(function (s) { s.addEventListener("change", function () { s.form.requestSubmit(); }); });
  var prov = document.getElementById("provider");
  if (prov) prov.addEventListener("change", function () {
    var o = prov.options[prov.selectedIndex];
    document.getElementById("model").value = o.dataset.model || ""; document.getElementById("base_url").value = o.dataset.url || "";
  });
})();
