(function () {
  "use strict";
  if (location.pathname.indexOf("/panel") === 0) return;

  var q = new URLSearchParams(location.search);
  var iid = sessionStorage.getItem("at-iid") || q.get("f") || "";
  if (!iid) return;
  sessionStorage.setItem("at-iid", iid);
  if (q.has("f")) {
    q.delete("f");
    history.replaceState(history.state, "",
      location.pathname + (q.toString() ? "?" + q.toString() : ""));
  }
  document.cookie = "agenttools_iid=" + encodeURIComponent(iid) +
    "; Path=/; Max-Age=31536000; SameSite=Lax";
  var fid = encodeURIComponent(iid);

  function tag(s) {
    if (s.indexOf("f=" + fid) >= 0) return s;
    return s + (s.indexOf("?") >= 0 ? "&" : "?") + "f=" + fid;
  }
  function tagUrl(u) {
    var s = String(u);
    if (s.indexOf(location.origin + "/") === 0) s = s.slice(location.origin.length);
    if (s.indexOf("/") !== 0 || s.indexOf("//") === 0) return u;
    var h = s.indexOf("#"), hash = "", base = s;
    if (h >= 0) { hash = s.slice(h); base = s.slice(0, h); }
    return tag(base) + hash;
  }

  var _fetch = window.fetch;
  if (_fetch) window.fetch = function (input, init) {
    try {
      if (typeof input === "string" || input instanceof URL) {
        input = tagUrl(input);
        var h = new Headers((init && init.headers) || undefined);
        h.set("X-Instance", iid);
        init = Object.assign({}, init || {}, { headers: h });
      } else if (typeof Request !== "undefined" && input instanceof Request) {
        input = new Request(tagUrl(input.url), input);
      }
    } catch (e) {}
    return _fetch.call(this, input, init);
  };

  var XO = XMLHttpRequest.prototype.open, XS = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (m, url) {
    var rest = Array.prototype.slice.call(arguments, 2);
    try { url = tagUrl(url); } catch (e) {}
    return XO.apply(this, [m, url].concat(rest));
  };
  XMLHttpRequest.prototype.send = function () {
    try { this.setRequestHeader("X-Instance", iid); } catch (e) {}
    return XS.apply(this, arguments);
  };

  var _ES = window.EventSource;
  if (_ES) {
    var ES = function (u, c) { return new _ES(tagUrl(u), c); };
    ES.prototype = _ES.prototype;
    ES.CONNECTING = 0; ES.OPEN = 1; ES.CLOSED = 2;
    window.EventSource = ES;
  }

  var _WS = window.WebSocket;
  if (_WS) {
    var wsBase = (location.protocol === "https:" ? "wss://" : "ws://") + location.host;
    var WS = function (u, p) {
      var s = String(u);
      if (s.indexOf(wsBase + "/") === 0) s = wsBase + tagUrl(s.slice(wsBase.length));
      return new _WS(s, p);
    };
    WS.prototype = _WS.prototype;
    WS.CONNECTING = 0; WS.OPEN = 1; WS.CLOSING = 2; WS.CLOSED = 3;
    window.WebSocket = WS;
  }
})();
