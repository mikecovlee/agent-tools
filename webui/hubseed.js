(function () {
  "use strict";
  if (location.pathname.indexOf("/panel") === 0) return;
  var KEY = "opencode.global.dat:server";
  try {
    var selfId = sessionStorage.getItem("at-iid") ||
      new URLSearchParams(location.search).get("f") ||
      (document.cookie.match(/agenttools_iid=([^;]+)/) || [])[1] || "";
    if (selfId) { try { selfId = decodeURIComponent(selfId); } catch (e) {} }

    var x = new XMLHttpRequest();
    x.open("GET", "/instances/manifest.json", false);
    x.send();
    if (x.status !== 200) return;
    var servers = JSON.parse(x.responseText).servers || [];

    var store = {};
    try { store = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { store = {}; }
    if (!store || typeof store !== "object") return;
    var list = Array.isArray(store.list) ? store.list : [];
    var isOurs = function (c) {
      return c && c.http && typeof c.http.url === "string" &&
        c.http.url.indexOf("/instances/") >= 0 &&
        c.http.url.indexOf(location.host) >= 0;
    };
    var want = servers
      .filter(function (s) { return s.iid !== selfId; })
      .map(function (s) {
        return { type: "http", http: { url: s.url }, displayName: s.displayName || s.iid };
      });
    var merged = want.concat(list.filter(function (c) { return !isOurs(c); }));

    var stable = function (l) {
      return l.map(function (c) { return (c.http && c.http.url) || ""; }).join("|");
    };
    if (stable(merged) === stable(list)) return;

    store.list = merged;
    localStorage.setItem(KEY, JSON.stringify(store));
  } catch (e) { /* seeding is best-effort; the app works without it */ }
})();
