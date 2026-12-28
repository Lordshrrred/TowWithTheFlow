/* Site events in one place. Each event is sent at most once per page view per id, so typing and re-rendering never inflate counts. No typed values are ever sent. */
(function () {
  "use strict";
  var sent = {};
  function once(name, id) {
    var key = name + ":" + id;
    if (sent[key] || typeof window.gtag !== "function") return;
    sent[key] = true;
    window.gtag("event", name, { tool_id: id });
  }
  window.twtf = { once: once };

  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[data-next-step], a[data-commercial]");
    if (!a) return;
    if (a.hasAttribute("data-next-step")) once("next_step_click", a.getAttribute("data-next-step"));
    else once("commercial_click", a.getAttribute("data-commercial"));
  });

  document.addEventListener("DOMContentLoaded", function () {
    var tool = document.querySelector("[data-tool-engine], [data-plan-compare]");
    if (tool) once("tool_view", tool.getAttribute("data-tool-engine") || "roadside-plan-calculator");
  });
})();
