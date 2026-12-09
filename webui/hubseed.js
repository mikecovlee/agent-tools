/* Seeds the app's server-connection store from /instances/manifest.json
 * BEFORE the bundle boots. The manifest carries ids/names only; every URL
 * is derived from location.origin, so the same hub works unchanged from
 * the LAN IP, a tunnel domain, or any other entry point.
 *
 * The fetch is a synchronous XHR on purpose: seeding must finish before
 * the app bundle runs, and this one tiny same-origin request is the
 * simplest way to guarantee that. (Deprecated API, but universally
 * supported; async alternatives would need SSI or a dynamic script.) */
(function () {
  "use strict";
  if (location.pathname.indexOf("/panel") === 0) return;
  var KEY = "opencode.global.dat:server";
  try {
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
    var want = servers.map(function (s) {
      return { type: "http",
               http: { url: location.origin + "/instances/" + s.iid + "/" },
               displayName: s.displayName || s.iid };
    });
    var merged = want.concat(list.filter(function (c) { return !isOurs(c); }));
    var hidden = (store.hidden && typeof store.hidden === "object") ? store.hidden : {};
    var localUrl = location.origin;
    var needHide = hidden[localUrl] !== true;

    var sig = function (l) {
      return l.map(function (c) { return (c.http && c.http.url) || ""; }).join("|");
    };
    if (sig(merged) === sig(list) && !needHide) return;

    store.list = merged;
    hidden[localUrl] = true;
    store.hidden = hidden;
    localStorage.setItem(KEY, JSON.stringify(store));
  } catch (e) { /* best-effort; the hub still works unseeded */ }
})();
