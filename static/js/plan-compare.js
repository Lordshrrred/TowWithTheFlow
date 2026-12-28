/* Yearly cost of paying per tow against a membership or insurance add-on, from the visitor's own prices. */
(function () {
  "use strict";
  var BASE = 75, PER_MILE = 4.5;

  // Keep absurd entries from printing absurd totals.
  function clean(raw, max) {
    if (raw === "" || raw === null || isNaN(Number(raw))) return null;
    return Math.min(max, Math.max(0, Number(raw)));
  }
  var MAX = { tows: 12, miles: 500, member: 5000, memberMiles: 1000, insurance: 5000, insuranceMiles: 1000 };

  function costs(v) {
    var list = [{ name: "Paying per tow", cost: v.tows * (BASE + PER_MILE * v.miles) }];
    [["Membership", v.member, v.memberMiles], ["Insurance add-on", v.insurance, v.insuranceMiles]].forEach(function (p) {
      if (p[1] === null) return;
      var extra = p[2] === null ? 0 : Math.max(0, v.miles - p[2]) * PER_MILE;
      list.push({ name: p[0], cost: p[1] + v.tows * extra });
    });
    return list;
  }

  if (typeof module !== "undefined") { costs.clean = clean; module.exports = costs; return; }

  var root = document.querySelector("[data-plan-compare]");
  if (!root) return;
  var timer = null;

  function render(byVisitor) {
    var v = {}, capped = false;
    root.querySelectorAll("[data-in]").forEach(function (el) {
      var id = el.getAttribute("data-in");
      v[id] = clean(el.value, MAX[id]);
      if (v[id] !== null && v[id] !== Number(el.value)) capped = true;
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
    var verdict = list.length === 1
      ? "Add a membership or insurance price to compare."
      : Math.round(list[0].cost) === Math.round(list[1].cost)
        ? list[0].name + " and " + list[1].name.toLowerCase() + " cost about the same here."
        : list[0].name + " costs least on these numbers.";
    var unknown = [["member", "memberMiles", "membership"], ["insurance", "insuranceMiles", "add-on"]]
      .filter(function (p) { return v[p[0]] !== null && v[p[1]] === null; })
      .map(function (p) { return p[2]; });
    if (unknown.length) verdict += " Included miles are blank for the " + unknown.join(" and ") + ", so every mile is treated as covered. Check that before relying on it.";
    if (capped) verdict += " Some entries were outside what this tool covers and were capped.";
    root.querySelector("[data-verdict]").textContent = verdict;

    if (!byVisitor || !window.twtf) return;
    var id = "roadside-plan-calculator";
    window.twtf.once("tool_start", id);
    clearTimeout(timer);
    if (list.length > 1) timer = setTimeout(function () {
      window.twtf.once("tool_result", id);
      window.twtf.once("tool_complete", id);
      window.twtf.once("plan_compare_complete", id);
    }, 2000);
  }

  root.addEventListener("input", function () { render(true); });
  render(false);
})();
