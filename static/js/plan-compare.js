/* Yearly cost of paying per tow against a membership or insurance add-on, from the visitor's own prices. */
(function () {
  "use strict";
  var BASE = 75, PER_MILE = 4.5;

  function costs(v) {
    var list = [{ name: "Paying per tow", cost: v.tows * (BASE + PER_MILE * v.miles) }];
    [["Membership", v.member, v.memberMiles], ["Insurance add-on", v.insurance, v.insuranceMiles]].forEach(function (p) {
      if (p[1] === null) return;
      var extra = p[2] === null ? 0 : Math.max(0, v.miles - p[2]) * PER_MILE;
      list.push({ name: p[0], cost: p[1] + v.tows * extra });
    });
    return list;
  }

  if (typeof module !== "undefined") { module.exports = costs; return; }

  var root = document.querySelector("[data-plan-compare]");
  if (!root) return;
  var sent = false;

  function render(byVisitor) {
    var v = {};
    root.querySelectorAll("[data-in]").forEach(function (el) {
      v[el.getAttribute("data-in")] = el.value === "" ? null : Math.max(0, Number(el.value) || 0);
    });
    v.tows = v.tows || 0;
    v.miles = v.miles || 0;
    var list = costs(v).sort(function (a, b) { return a.cost - b.cost; });
    var out = root.querySelector("[data-out]");
    out.innerHTML = "";
    list.forEach(function (item) {
      var li = document.createElement("li");
      li.textContent = item.name + ": $" + Math.round(item.cost).toLocaleString("en-US");
      out.appendChild(li);
    });
    root.querySelector("[data-verdict]").textContent = list.length === 1
      ? "Add a membership or insurance price to compare."
      : list[0].name + " costs least at this number of tows.";
    if (byVisitor && !sent && list.length > 1 && typeof window.gtag === "function") {
      sent = true;
      window.gtag("event", "plan_compare_complete", { tool_id: "roadside-plan-calculator" });
    }
  }

  root.addEventListener("change", function () { render(true); });
  root.addEventListener("input", function () { render(false); });
  render(false);
})();
