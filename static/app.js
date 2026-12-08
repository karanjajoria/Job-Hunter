document.querySelectorAll("select[data-auto]").forEach(function (s) { s.addEventListener("change", function () { s.form.submit(); }); });
var prov = document.getElementById("provider");
if (prov) prov.addEventListener("change", function () {
  var o = prov.options[prov.selectedIndex];
  document.getElementById("model").value = o.dataset.model || "";
  document.getElementById("base_url").value = o.dataset.url || "";
});
