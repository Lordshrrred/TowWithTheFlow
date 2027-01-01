/* Google Analytics with consent, for every site in the portfolio. Canonical copy: EarthStarCommand lib/websites/assets/consent.js.
   Where the law asks first (EEA, UK, Switzerland, Quebec's time zones, or an unknown zone) nothing from Google loads
   until Accept. Elsewhere it loads and "Privacy choices" turns it off. Global Privacy Control counts as Reject.
   Usage, first script in <head>, not deferred:  <script src="/js/consent.js" data-ga-id="G-XXXXXXX"></script> */
(function () {
  "use strict";
  var ID = document.currentScript.getAttribute("data-ga-id");
  var KEY = "consent.analytics", VERSION = 1, MAX_AGE = 365 * 86400000;
  var active = false;

  // Site code calls gtag() freely; events are dropped unless analytics is accepted.
  window.dataLayer = window.dataLayer || [];
  function push() { window.dataLayer.push(arguments); }
  window.gtag = function () { if (active) push.apply(null, arguments); };

  function read() {
    try {
      var c = JSON.parse(localStorage.getItem(KEY));
      return c && c.v === VERSION && Date.now() - c.at < MAX_AGE ? c.choice : null;
    } catch (e) { return null; }
  }
  function save(choice) {
    try { localStorage.setItem(KEY, JSON.stringify({ v: VERSION, choice: choice, at: Date.now() })); } catch (e) {}
  }

  // Time zone, not IP address: nothing is looked up or stored to decide who is asked.
  function mustAsk() {
    var tz = "";
    try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) {}
    return !tz || /^(Europe\/|Arctic\/|Etc\/|UTC$|Atlantic\/(Canary|Madeira|Azores|Reykjavik|Faroe)|Asia\/(Nicosia|Famagusta)|Africa\/Ceuta|Indian\/(Reunion|Mayotte)|America\/(Toronto|Montreal|Martinique|Guadeloupe|Cayenne))/.test(tz);
  }
  // Which links earn money or send a buyer on, counted as one event without any visitor detail.
  var MERCHANT = /(^|\.)(amazon\.[a-z.]+|amzn\.to|ebay\.com|walmart\.com|gumroad\.com|shopify\.com|redbubble\.com|etsy\.com)$/;
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[href^='http']");
    if (!a || !(/\bsponsored\b/.test(a.rel) || MERCHANT.test(a.hostname))) return;
    window.gtag("event", "affiliate_click", { link_domain: a.hostname, page_path: location.pathname });
  }, true);

  function start() {
    if (active || !ID) return;
    active = true;
    window["ga-disable-" + ID] = false;
    push("consent", "default", { ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied", analytics_storage: "denied" });
    push("consent", "update", { analytics_storage: "granted" });
    push("js", new Date());
    push("config", ID, { allow_google_signals: false, allow_ad_personalization_signals: false });
    var s = document.createElement("script");
    s.async = true;
    s.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(ID);
    document.head.appendChild(s);
  }

  function dropCookies() {
    var parts = location.hostname.split("."), domains = [""];
    for (var i = 0; i < parts.length - 1; i++) domains.push("; domain=." + parts.slice(i).join("."));
    document.cookie.split(";").forEach(function (c) {
      var name = c.split("=")[0].trim();
      if (!/^_ga(_|$)|^_gid$|^_gat/.test(name)) return;
      domains.forEach(function (d) { document.cookie = name + "=; Max-Age=0; path=/" + d; });
    });
  }

  function choose(choice) {
    save(choice);
    hide();
    if (choice === "accept") return start();
    var wasActive = active;
    if (active) push("consent", "update", { analytics_storage: "denied" });
    active = false;
    window["ga-disable-" + ID] = true;
    dropCookies();
    if (wasActive) location.reload(); // the only way to unload a tag that already ran
  }

  var box;
  function hide() { if (box) { box.remove(); box = null; } }
  function show() {
    if (box) return;
    box = document.createElement("div");
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", "Analytics choice");
    box.style.cssText = "position:fixed;left:12px;right:12px;bottom:12px;z-index:9000;max-width:26rem;margin:0 auto;padding:10px 12px;background:#fff;color:#111;border:1px solid #888;border-radius:10px;box-shadow:0 8px 30px rgba(0,0,0,.4);font:14px/1.4 system-ui,sans-serif;text-align:left";
    var p = document.createElement("p");
    p.style.cssText = "margin:0 0 8px;color:#111;font:inherit";
    p.appendChild(document.createTextNode("Allow Google Analytics? It sets cookies to count visits. "));
    var a = document.createElement("a");
    a.href = "/privacy/";
    a.textContent = "Privacy policy";
    a.style.cssText = "color:#0645ad;text-decoration:underline";
    p.appendChild(a);
    box.appendChild(p);
    [["Reject", "reject"], ["Accept", "accept"]].forEach(function (o) {
      var b = document.createElement("button");
      b.type = "button";
      b.textContent = o[0];
      b.style.cssText = "cursor:pointer;width:calc(50% - 6px);margin:0 3px;padding:8px;border:1px solid #111;border-radius:6px;background:#111;color:#fff;font:600 15px system-ui,sans-serif";
      b.addEventListener("click", function () { choose(o[1]); });
      box.appendChild(b);
    });
    document.body.appendChild(box);
  }

  function ready() {
    if (!document.querySelector("[data-consent-open]")) {
      var link = document.createElement("button");
      link.type = "button";
      link.textContent = "Privacy choices";
      link.setAttribute("data-consent-open", "");
      link.style.cssText = "cursor:pointer;position:fixed;left:8px;bottom:8px;z-index:8999;padding:4px 8px;border:1px solid #888;border-radius:6px;background:#fff;color:#111;font:12px system-ui,sans-serif";
      document.body.appendChild(link);
    }
    document.addEventListener("click", function (e) {
      var t = e.target.closest && e.target.closest("[data-consent-open]");
      if (t) { e.preventDefault(); show(); }
    });
    if (!read() && !navigator.globalPrivacyControl && mustAsk()) show();
  }

  var stored = read();
  if (stored === "accept" || (!stored && !navigator.globalPrivacyControl && !mustAsk())) start();
  else { window["ga-disable-" + ID] = true; dropCookies(); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ready);
  else ready();
})();
