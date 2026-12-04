document.querySelectorAll("select[data-auto]").forEach(function(s){s.addEventListener("change",function(){s.form.submit()})});
