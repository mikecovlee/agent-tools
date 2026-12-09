/* Seeds the app's server-connection store BEFORE the bundle boots.
 * The panel backend serves this file with `var SERVERS = [...]` (the
 * instance manifest) prepended, so no request is needed here. Every URL
 * is derived from location.origin, so the same hub works unchanged from
 * the LAN IP, a tunnel domain, or any other entry point. */
(function () {
  "use strict";
  var KEY = "opencode.global.dat:server";
  if (/^\/hub(\/|$)/.test(location.pathname)) return;  // not a console page
  try {
    var servers = (typeof SERVERS !== "undefined" && SERVERS) || [];
    if (!servers.length) return;

    var store = {};
    try { store = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { store = {}; }
    if (!store || typeof store !== "object") return;
    var list = Array.isArray(store.list) ? store.list : [];
    // any /instances/<id>/ connection is ours, regardless of entry host —
    // duplicates from other entry points and deleted-instance leftovers
    // are reclaimed; genuinely foreign user entries are preserved
    var isOurs = function (c) {
      return c && c.http && typeof c.http.url === "string" &&
        /\/instances\/[^/]+/.test(c.http.url);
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
