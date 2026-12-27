// What Qt's JavaScript engine does not have yet.
var globalThis = this, window = undefined;
function _have(o, n, f) { if (!o[n]) Object.defineProperty(o, n, { value: f, writable: true, configurable: true }); }
_have(Array.prototype,'flat',function(d){d=d===undefined?1:d;var o=[];this.forEach(function(x){if(Array.isArray(x)&&d>0)o.push.apply(o,x.flat(d-1));else o.push(x)});return o});
_have(Array.prototype,'flatMap',function(f,t){return this.map(f,t).flat()});
_have(Array.prototype,'at',function(i){return this[i<0?this.length+i:i]});
_have(Array.prototype,'findLast',function(f){for(var i=this.length-1;i>=0;i--)if(f(this[i],i,this))return this[i]});
_have(Array.prototype,'findLastIndex',function(f){for(var i=this.length-1;i>=0;i--)if(f(this[i],i,this))return i;return -1});
_have(Array.prototype,'toSorted',function(f){return this.slice().sort(f)});
_have(Object,'fromEntries',function(it){var o={};for(var e of it)o[e[0]]=e[1];return o});
_have(Object,'hasOwn',function(o,k){return Object.prototype.hasOwnProperty.call(o,k)});
_have(String.prototype,'replaceAll',function(a,b){return a instanceof RegExp?this.replace(a,b):this.split(a).join(b)});
_have(String.prototype,'matchAll',function(r){var o=[],m;r=new RegExp(r.source,r.flags);while((m=r.exec(this))){o.push(m);if(m[0]==='')r.lastIndex++}return o});
_have(String.prototype,'trimStart',function(){return this.replace(/^\s+/,'')});_have(String.prototype,'trimEnd',function(){return this.replace(/\s+$/,'')});
_have(globalThis,'structuredClone',function(o){return JSON.parse(JSON.stringify(o))});
_have(globalThis,'queueMicrotask',function(f){f()});
var civil = (() => {
  var __defProp = Object.defineProperty;
  var __defProps = Object.defineProperties;
  var __getOwnPropDesc = Object.getOwnPropertyDescriptor;
  var __getOwnPropDescs = Object.getOwnPropertyDescriptors;
  var __getOwnPropNames = Object.getOwnPropertyNames;
  var __getOwnPropSymbols = Object.getOwnPropertySymbols;
  var __hasOwnProp = Object.prototype.hasOwnProperty;
  var __propIsEnum = Object.prototype.propertyIsEnumerable;
  var __pow = Math.pow;
  var __defNormalProp = (obj, key, value) => key in obj ? __defProp(obj, key, { enumerable: true, configurable: true, writable: true, value }) : obj[key] = value;
  var __spreadValues = (a, b) => {
    for (var prop in b || (b = {}))
      if (__hasOwnProp.call(b, prop))
        __defNormalProp(a, prop, b[prop]);
    if (__getOwnPropSymbols)
      for (var prop of __getOwnPropSymbols(b)) {
        if (__propIsEnum.call(b, prop))
          __defNormalProp(a, prop, b[prop]);
      }
    return a;
  };
  var __spreadProps = (a, b) => __defProps(a, __getOwnPropDescs(b));
  var __objRest = (source, exclude) => {
    var target = {};
    for (var prop in source)
      if (__hasOwnProp.call(source, prop) && exclude.indexOf(prop) < 0)
        target[prop] = source[prop];
    if (source != null && __getOwnPropSymbols)
      for (var prop of __getOwnPropSymbols(source)) {
        if (exclude.indexOf(prop) < 0 && __propIsEnum.call(source, prop))
          target[prop] = source[prop];
      }
    return target;
  };
  var __export = (target, all) => {
    for (var name in all)
      __defProp(target, name, { get: all[name], enumerable: true });
  };
  var __copyProps = (to, from, except, desc) => {
    if (from && typeof from === "object" || typeof from === "function") {
      for (let key of __getOwnPropNames(from))
        if (!__hasOwnProp.call(to, key) && key !== except)
          __defProp(to, key, { get: () => from[key], enumerable: !(desc = __getOwnPropDesc(from, key)) || desc.enumerable });
    }
    return to;
  };
  var __toCommonJS = (mod) => __copyProps(__defProp({}, "__esModule", { value: true }), mod);
  var __async = (__this, __arguments, generator) => {
    return new Promise((resolve, reject) => {
      var fulfilled = (value) => {
        try {
          step(generator.next(value));
        } catch (e) {
          reject(e);
        }
      };
      var rejected = (value) => {
        try {
          step(generator.throw(value));
        } catch (e) {
          reject(e);
        }
      };
      var step = (x) => x.done ? resolve(x.value) : Promise.resolve(x.value).then(fulfilled, rejected);
      step((generator = generator.apply(__this, __arguments)).next());
    });
  };

  // vendor/civilcraft/host.js
  var host_exports = {};
  __export(host_exports, {
    call: () => call
  });

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/i18n.js
  var FILL_RE = /\{\{|\}\}|\{([A-Za-z_][A-Za-z0-9_]*)\}/g;
  var DEFAULT_LOCALE = "en";
  var RTL = /* @__PURE__ */ new Set(["ar", "arc", "ckb", "dv", "fa", "ha", "he", "khw", "ks", "ku", "ps", "sd", "ug", "ur", "yi"]);
  var isRtl = (loc = locale()) => RTL.has(String(loc).split("-")[0]);
  var state = null;
  var missingKeys = /* @__PURE__ */ new Set();
  var pluralCache = /* @__PURE__ */ new Map();
  function init({ locale: locale2 = DEFAULT_LOCALE, chain: chain3 = null, strings = {}, deferred = null, loader = null } = {}) {
    state = { locale: locale2, chain: chain3 || [locale2], strings: strings || {}, deferred: deferred && typeof deferred === "object" && Object.keys(deferred).length ? __spreadValues({}, deferred) : null, loaded: /* @__PURE__ */ new Set(), loader, syncLoads: 0 };
    missingKeys.clear();
    if (typeof document !== "undefined" && document.documentElement) {
      if (document.documentElement.lang !== locale2) document.documentElement.lang = locale2;
      const dir = RTL.has(locale2.split("-")[0]) ? "rtl" : "ltr";
      if (document.documentElement.dir !== dir) document.documentElement.dir = dir;
    }
    return state;
  }
  function boot() {
    if (state) return state;
    let data = null;
    try {
      const tag = typeof document !== "undefined" ? document.getElementById("cc-lang") : null;
      if (tag) data = JSON.parse(tag.textContent || "null");
    } catch (e) {
      data = null;
    }
    if (!data || typeof data !== "object" || typeof data.strings !== "object") data = { locale: DEFAULT_LOCALE, strings: {} };
    return init(data);
  }
  var groupOf = (key) => {
    const i = String(key).indexOf(".");
    return i > 0 ? key.slice(0, i) : null;
  };
  function lay(s, group, data) {
    s.loaded.add(group);
    if (!data || typeof data !== "object") return;
    for (const k of Object.keys(data)) if (!Object.prototype.hasOwnProperty.call(s.strings, k)) s.strings[k] = data[k];
  }
  function layFile(s, url, group, data) {
    lay(s, group, data);
    for (const g of Object.keys(s.deferred)) if (s.deferred[g] === url) s.loaded.add(g);
  }
  function loadGroup(s, group) {
    if (s.loaded.has(group)) return;
    const url = s.deferred[group];
    let data = null;
    try {
      if (s.loader) data = s.loader(url, group);
      else if (typeof XMLHttpRequest !== "undefined") {
        const x = new XMLHttpRequest();
        x.open("GET", url, false);
        x.send(null);
        if (x.status === 200) data = JSON.parse(x.responseText);
      }
    } catch (e) {
      data = null;
    }
    s.syncLoads++;
    layFile(s, url, group, data);
  }
  function need(s, key) {
    if (!s.deferred || Object.prototype.hasOwnProperty.call(s.strings, key)) return;
    const g = groupOf(key);
    if (g !== null && s.deferred[g] !== void 0 && !s.loaded.has(g)) loadGroup(s, g);
  }
  function pending() {
    const s = boot();
    return s.deferred ? Object.keys(s.deferred).filter((g) => !s.loaded.has(g)) : [];
  }
  function loadStats() {
    const s = boot();
    return { groups: s.deferred ? Object.keys(s.deferred).length : 0, loaded: s.loaded.size, syncLoads: s.syncLoads };
  }
  function preload(groups) {
    const s = boot();
    const want = (Array.isArray(groups) ? groups : [groups]).filter((g) => s.deferred && s.deferred[g] !== void 0 && !s.loaded.has(g));
    return Promise.all(want.map((g) => __async(null, null, function* () {
      try {
        const r = s.loader ? yield s.loader(s.deferred[g], g) : yield fetch(s.deferred[g], { credentials: "same-origin" }).then((x) => x.ok ? x.json() : null);
        layFile(s, s.deferred[g], g, r);
      } catch (e) {
        layFile(s, s.deferred[g], g, null);
      }
    }))).then(() => void 0);
  }
  function locale() {
    return boot().locale;
  }
  function has(key) {
    const s = boot();
    need(s, key);
    return Object.prototype.hasOwnProperty.call(s.strings, key);
  }
  function catalog() {
    const s = boot();
    if (s.deferred) for (const g of Object.keys(s.deferred)) loadGroup(s, g);
    return { locale: s.locale, chain: [...s.chain], strings: s.strings };
  }
  function lazyStrings() {
    const s = boot();
    if (!s.deferred) return s.strings;
    return new Proxy(s.strings, {
      get(t2, k) {
        if (typeof k === "string") need(s, k);
        return t2[k];
      },
      has(t2, k) {
        if (typeof k === "string") need(s, k);
        return k in t2;
      }
    });
  }
  function missing() {
    return [...missingKeys];
  }
  function pluralCategory(n, loc = locale()) {
    let pr = pluralCache.get(loc);
    if (!pr) {
      try {
        pr = new Intl.PluralRules(loc);
      } catch (e) {
        pr = { select: () => "other" };
      }
      pluralCache.set(loc, pr);
    }
    const x = Number(n);
    return Number.isFinite(x) ? pr.select(x) : "other";
  }
  function choosePlural(forms, n, loc = locale()) {
    if (n !== void 0 && n !== null && Object.prototype.hasOwnProperty.call(forms, "=" + n)) return forms["=" + n];
    const cat3 = n === void 0 || n === null ? "other" : pluralCategory(n, loc);
    return typeof forms[cat3] === "string" ? forms[cat3] : forms.other;
  }
  function fill(text, vars = {}) {
    return String(text).replace(FILL_RE, (m, name) => {
      if (m === "{{") return "{";
      if (m === "}}") return "}";
      return Object.prototype.hasOwnProperty.call(vars, name) && vars[name] !== void 0 && vars[name] !== null ? String(vars[name]) : m;
    });
  }
  function t(key, vars = {}) {
    const s = boot();
    let v2 = s.strings[key];
    if (v2 === void 0 && s.deferred) {
      need(s, key);
      v2 = s.strings[key];
    }
    if (v2 === void 0) {
      missingKeys.add(key);
      return key;
    }
    const text = typeof v2 === "string" ? v2 : choosePlural(v2, vars.n, s.locale);
    return fill(text != null ? text : key, vars);
  }
  function setLocale(loc) {
    if (typeof document === "undefined") return;
    const v2 = loc ? encodeURIComponent(loc) : "";
    document.cookie = "cc_lang=" + v2 + "; path=/; SameSite=Lax; max-age=" + (loc ? 31536e3 : 0);
  }
  var api = { t, has, locale, missing, init, setLocale, fill, choosePlural, pluralCategory, catalog, isRtl, preload, pending, loadStats, lazyStrings };
  if (typeof globalThis !== "undefined" && !globalThis.ccI18n) globalThis.ccI18n = api;

  // ../Users/Peterson/Cerebro/temp/civilcraft/libs/node_modules/robust-predicates/esm/util.js
  var epsilon = 11102230246251565e-32;
  var splitter = 134217729;
  var resulterrbound = (3 + 8 * epsilon) * epsilon;
  function sum(elen, e, flen, f, h) {
    let Q, Qnew, hh, bvirt;
    let enow = e[0];
    let fnow = f[0];
    let eindex = 0;
    let findex = 0;
    if (fnow > enow === fnow > -enow) {
      Q = enow;
      enow = e[++eindex];
    } else {
      Q = fnow;
      fnow = f[++findex];
    }
    let hindex = 0;
    if (eindex < elen && findex < flen) {
      if (fnow > enow === fnow > -enow) {
        Qnew = enow + Q;
        hh = Q - (Qnew - enow);
        enow = e[++eindex];
      } else {
        Qnew = fnow + Q;
        hh = Q - (Qnew - fnow);
        fnow = f[++findex];
      }
      Q = Qnew;
      if (hh !== 0) {
        h[hindex++] = hh;
      }
      while (eindex < elen && findex < flen) {
        if (fnow > enow === fnow > -enow) {
          Qnew = Q + enow;
          bvirt = Qnew - Q;
          hh = Q - (Qnew - bvirt) + (enow - bvirt);
          enow = e[++eindex];
        } else {
          Qnew = Q + fnow;
          bvirt = Qnew - Q;
          hh = Q - (Qnew - bvirt) + (fnow - bvirt);
          fnow = f[++findex];
        }
        Q = Qnew;
        if (hh !== 0) {
          h[hindex++] = hh;
        }
      }
    }
    while (eindex < elen) {
      Qnew = Q + enow;
      bvirt = Qnew - Q;
      hh = Q - (Qnew - bvirt) + (enow - bvirt);
      enow = e[++eindex];
      Q = Qnew;
      if (hh !== 0) {
        h[hindex++] = hh;
      }
    }
    while (findex < flen) {
      Qnew = Q + fnow;
      bvirt = Qnew - Q;
      hh = Q - (Qnew - bvirt) + (fnow - bvirt);
      fnow = f[++findex];
      Q = Qnew;
      if (hh !== 0) {
        h[hindex++] = hh;
      }
    }
    if (Q !== 0 || hindex === 0) {
      h[hindex++] = Q;
    }
    return hindex;
  }
  function sum_three(alen, a, blen, b, clen, c, tmp, out) {
    return sum(sum(alen, a, blen, b, tmp), tmp, clen, c, out);
  }
  function scale(elen, e, b, h) {
    let Q, sum2, hh, product1, product0;
    let bvirt, c, ahi, alo, bhi, blo;
    c = splitter * b;
    bhi = c - (c - b);
    blo = b - bhi;
    let enow = e[0];
    Q = enow * b;
    c = splitter * enow;
    ahi = c - (c - enow);
    alo = enow - ahi;
    hh = alo * blo - (Q - ahi * bhi - alo * bhi - ahi * blo);
    let hindex = 0;
    if (hh !== 0) {
      h[hindex++] = hh;
    }
    for (let i = 1; i < elen; i++) {
      enow = e[i];
      product1 = enow * b;
      c = splitter * enow;
      ahi = c - (c - enow);
      alo = enow - ahi;
      product0 = alo * blo - (product1 - ahi * bhi - alo * bhi - ahi * blo);
      sum2 = Q + product0;
      bvirt = sum2 - Q;
      hh = Q - (sum2 - bvirt) + (product0 - bvirt);
      if (hh !== 0) {
        h[hindex++] = hh;
      }
      Q = product1 + sum2;
      hh = sum2 - (Q - product1);
      if (hh !== 0) {
        h[hindex++] = hh;
      }
    }
    if (Q !== 0 || hindex === 0) {
      h[hindex++] = Q;
    }
    return hindex;
  }
  function estimate(elen, e) {
    let Q = e[0];
    for (let i = 1; i < elen; i++) Q += e[i];
    return Q;
  }
  function vec(n) {
    return new Float64Array(n);
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/libs/node_modules/robust-predicates/esm/orient2d.js
  var ccwerrboundA = (3 + 16 * epsilon) * epsilon;
  var ccwerrboundB = (2 + 12 * epsilon) * epsilon;
  var ccwerrboundC = (9 + 64 * epsilon) * epsilon * epsilon;
  var B = vec(4);
  var C1 = vec(8);
  var C2 = vec(12);
  var D = vec(16);
  var u = vec(4);
  function orient2dadapt(ax, ay, bx, by, cx, cy, detsum) {
    let acxtail, acytail, bcxtail, bcytail;
    let bvirt, c, ahi, alo, bhi, blo, _i, _j, _0, s1, s0, t1, t0, u32;
    const acx = ax - cx;
    const bcx = bx - cx;
    const acy = ay - cy;
    const bcy = by - cy;
    s1 = acx * bcy;
    c = splitter * acx;
    ahi = c - (c - acx);
    alo = acx - ahi;
    c = splitter * bcy;
    bhi = c - (c - bcy);
    blo = bcy - bhi;
    s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
    t1 = acy * bcx;
    c = splitter * acy;
    ahi = c - (c - acy);
    alo = acy - ahi;
    c = splitter * bcx;
    bhi = c - (c - bcx);
    blo = bcx - bhi;
    t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
    _i = s0 - t0;
    bvirt = s0 - _i;
    B[0] = s0 - (_i + bvirt) + (bvirt - t0);
    _j = s1 + _i;
    bvirt = _j - s1;
    _0 = s1 - (_j - bvirt) + (_i - bvirt);
    _i = _0 - t1;
    bvirt = _0 - _i;
    B[1] = _0 - (_i + bvirt) + (bvirt - t1);
    u32 = _j + _i;
    bvirt = u32 - _j;
    B[2] = _j - (u32 - bvirt) + (_i - bvirt);
    B[3] = u32;
    let det = estimate(4, B);
    let errbound = ccwerrboundB * detsum;
    if (det >= errbound || -det >= errbound) {
      return det;
    }
    bvirt = ax - acx;
    acxtail = ax - (acx + bvirt) + (bvirt - cx);
    bvirt = bx - bcx;
    bcxtail = bx - (bcx + bvirt) + (bvirt - cx);
    bvirt = ay - acy;
    acytail = ay - (acy + bvirt) + (bvirt - cy);
    bvirt = by - bcy;
    bcytail = by - (bcy + bvirt) + (bvirt - cy);
    if (acxtail === 0 && acytail === 0 && bcxtail === 0 && bcytail === 0) {
      return det;
    }
    errbound = ccwerrboundC * detsum + resulterrbound * Math.abs(det);
    det += acx * bcytail + bcy * acxtail - (acy * bcxtail + bcx * acytail);
    if (det >= errbound || -det >= errbound) return det;
    s1 = acxtail * bcy;
    c = splitter * acxtail;
    ahi = c - (c - acxtail);
    alo = acxtail - ahi;
    c = splitter * bcy;
    bhi = c - (c - bcy);
    blo = bcy - bhi;
    s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
    t1 = acytail * bcx;
    c = splitter * acytail;
    ahi = c - (c - acytail);
    alo = acytail - ahi;
    c = splitter * bcx;
    bhi = c - (c - bcx);
    blo = bcx - bhi;
    t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
    _i = s0 - t0;
    bvirt = s0 - _i;
    u[0] = s0 - (_i + bvirt) + (bvirt - t0);
    _j = s1 + _i;
    bvirt = _j - s1;
    _0 = s1 - (_j - bvirt) + (_i - bvirt);
    _i = _0 - t1;
    bvirt = _0 - _i;
    u[1] = _0 - (_i + bvirt) + (bvirt - t1);
    u32 = _j + _i;
    bvirt = u32 - _j;
    u[2] = _j - (u32 - bvirt) + (_i - bvirt);
    u[3] = u32;
    const C1len = sum(4, B, 4, u, C1);
    s1 = acx * bcytail;
    c = splitter * acx;
    ahi = c - (c - acx);
    alo = acx - ahi;
    c = splitter * bcytail;
    bhi = c - (c - bcytail);
    blo = bcytail - bhi;
    s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
    t1 = acy * bcxtail;
    c = splitter * acy;
    ahi = c - (c - acy);
    alo = acy - ahi;
    c = splitter * bcxtail;
    bhi = c - (c - bcxtail);
    blo = bcxtail - bhi;
    t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
    _i = s0 - t0;
    bvirt = s0 - _i;
    u[0] = s0 - (_i + bvirt) + (bvirt - t0);
    _j = s1 + _i;
    bvirt = _j - s1;
    _0 = s1 - (_j - bvirt) + (_i - bvirt);
    _i = _0 - t1;
    bvirt = _0 - _i;
    u[1] = _0 - (_i + bvirt) + (bvirt - t1);
    u32 = _j + _i;
    bvirt = u32 - _j;
    u[2] = _j - (u32 - bvirt) + (_i - bvirt);
    u[3] = u32;
    const C2len = sum(C1len, C1, 4, u, C2);
    s1 = acxtail * bcytail;
    c = splitter * acxtail;
    ahi = c - (c - acxtail);
    alo = acxtail - ahi;
    c = splitter * bcytail;
    bhi = c - (c - bcytail);
    blo = bcytail - bhi;
    s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
    t1 = acytail * bcxtail;
    c = splitter * acytail;
    ahi = c - (c - acytail);
    alo = acytail - ahi;
    c = splitter * bcxtail;
    bhi = c - (c - bcxtail);
    blo = bcxtail - bhi;
    t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
    _i = s0 - t0;
    bvirt = s0 - _i;
    u[0] = s0 - (_i + bvirt) + (bvirt - t0);
    _j = s1 + _i;
    bvirt = _j - s1;
    _0 = s1 - (_j - bvirt) + (_i - bvirt);
    _i = _0 - t1;
    bvirt = _0 - _i;
    u[1] = _0 - (_i + bvirt) + (bvirt - t1);
    u32 = _j + _i;
    bvirt = u32 - _j;
    u[2] = _j - (u32 - bvirt) + (_i - bvirt);
    u[3] = u32;
    const Dlen = sum(C2len, C2, 4, u, D);
    return D[Dlen - 1];
  }
  function orient2d(ax, ay, bx, by, cx, cy) {
    const detleft = (ay - cy) * (bx - cx);
    const detright = (ax - cx) * (by - cy);
    const det = detleft - detright;
    const detsum = Math.abs(detleft + detright);
    if (Math.abs(det) >= ccwerrboundA * detsum) return det;
    return -orient2dadapt(ax, ay, bx, by, cx, cy, detsum);
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/libs/node_modules/robust-predicates/esm/orient3d.js
  var o3derrboundA = (7 + 56 * epsilon) * epsilon;
  var o3derrboundB = (3 + 28 * epsilon) * epsilon;
  var o3derrboundC = (26 + 288 * epsilon) * epsilon * epsilon;
  var bc = vec(4);
  var ca = vec(4);
  var ab = vec(4);
  var at_b = vec(4);
  var at_c = vec(4);
  var bt_c = vec(4);
  var bt_a = vec(4);
  var ct_a = vec(4);
  var ct_b = vec(4);
  var bct = vec(8);
  var cat = vec(8);
  var abt = vec(8);
  var u2 = vec(4);
  var _8 = vec(8);
  var _8b = vec(8);
  var _16 = vec(16);
  var _12 = vec(12);
  var fin = vec(192);
  var fin2 = vec(192);

  // ../Users/Peterson/Cerebro/temp/civilcraft/libs/node_modules/robust-predicates/esm/incircle.js
  var iccerrboundA = (10 + 96 * epsilon) * epsilon;
  var iccerrboundB = (4 + 48 * epsilon) * epsilon;
  var iccerrboundC = (44 + 576 * epsilon) * epsilon * epsilon;
  var bc2 = vec(4);
  var ca2 = vec(4);
  var ab2 = vec(4);
  var aa = vec(4);
  var bb = vec(4);
  var cc = vec(4);
  var u3 = vec(4);
  var v = vec(4);
  var axtbc = vec(8);
  var aytbc = vec(8);
  var bxtca = vec(8);
  var bytca = vec(8);
  var cxtab = vec(8);
  var cytab = vec(8);
  var abt2 = vec(8);
  var bct2 = vec(8);
  var cat2 = vec(8);
  var abtt = vec(4);
  var bctt = vec(4);
  var catt = vec(4);
  var _82 = vec(8);
  var _162 = vec(16);
  var _16b = vec(16);
  var _16c = vec(16);
  var _32 = vec(32);
  var _32b = vec(32);
  var _48 = vec(48);
  var _64 = vec(64);
  var fin3 = vec(1152);
  var fin22 = vec(1152);
  function finadd(finlen, a, alen) {
    finlen = sum(finlen, fin3, a, alen, fin22);
    const tmp = fin3;
    fin3 = fin22;
    fin22 = tmp;
    return finlen;
  }
  function incircleadapt(ax, ay, bx, by, cx, cy, dx, dy, permanent) {
    let finlen;
    let adxtail, bdxtail, cdxtail, adytail, bdytail, cdytail;
    let axtbclen, aytbclen, bxtcalen, bytcalen, cxtablen, cytablen;
    let abtlen, bctlen, catlen;
    let abttlen, bcttlen, cattlen;
    let n1, n0;
    let bvirt, c, ahi, alo, bhi, blo, _i, _j, _0, s1, s0, t1, t0, u32;
    const adx = ax - dx;
    const bdx = bx - dx;
    const cdx = cx - dx;
    const ady = ay - dy;
    const bdy = by - dy;
    const cdy = cy - dy;
    s1 = bdx * cdy;
    c = splitter * bdx;
    ahi = c - (c - bdx);
    alo = bdx - ahi;
    c = splitter * cdy;
    bhi = c - (c - cdy);
    blo = cdy - bhi;
    s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
    t1 = cdx * bdy;
    c = splitter * cdx;
    ahi = c - (c - cdx);
    alo = cdx - ahi;
    c = splitter * bdy;
    bhi = c - (c - bdy);
    blo = bdy - bhi;
    t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
    _i = s0 - t0;
    bvirt = s0 - _i;
    bc2[0] = s0 - (_i + bvirt) + (bvirt - t0);
    _j = s1 + _i;
    bvirt = _j - s1;
    _0 = s1 - (_j - bvirt) + (_i - bvirt);
    _i = _0 - t1;
    bvirt = _0 - _i;
    bc2[1] = _0 - (_i + bvirt) + (bvirt - t1);
    u32 = _j + _i;
    bvirt = u32 - _j;
    bc2[2] = _j - (u32 - bvirt) + (_i - bvirt);
    bc2[3] = u32;
    s1 = cdx * ady;
    c = splitter * cdx;
    ahi = c - (c - cdx);
    alo = cdx - ahi;
    c = splitter * ady;
    bhi = c - (c - ady);
    blo = ady - bhi;
    s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
    t1 = adx * cdy;
    c = splitter * adx;
    ahi = c - (c - adx);
    alo = adx - ahi;
    c = splitter * cdy;
    bhi = c - (c - cdy);
    blo = cdy - bhi;
    t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
    _i = s0 - t0;
    bvirt = s0 - _i;
    ca2[0] = s0 - (_i + bvirt) + (bvirt - t0);
    _j = s1 + _i;
    bvirt = _j - s1;
    _0 = s1 - (_j - bvirt) + (_i - bvirt);
    _i = _0 - t1;
    bvirt = _0 - _i;
    ca2[1] = _0 - (_i + bvirt) + (bvirt - t1);
    u32 = _j + _i;
    bvirt = u32 - _j;
    ca2[2] = _j - (u32 - bvirt) + (_i - bvirt);
    ca2[3] = u32;
    s1 = adx * bdy;
    c = splitter * adx;
    ahi = c - (c - adx);
    alo = adx - ahi;
    c = splitter * bdy;
    bhi = c - (c - bdy);
    blo = bdy - bhi;
    s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
    t1 = bdx * ady;
    c = splitter * bdx;
    ahi = c - (c - bdx);
    alo = bdx - ahi;
    c = splitter * ady;
    bhi = c - (c - ady);
    blo = ady - bhi;
    t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
    _i = s0 - t0;
    bvirt = s0 - _i;
    ab2[0] = s0 - (_i + bvirt) + (bvirt - t0);
    _j = s1 + _i;
    bvirt = _j - s1;
    _0 = s1 - (_j - bvirt) + (_i - bvirt);
    _i = _0 - t1;
    bvirt = _0 - _i;
    ab2[1] = _0 - (_i + bvirt) + (bvirt - t1);
    u32 = _j + _i;
    bvirt = u32 - _j;
    ab2[2] = _j - (u32 - bvirt) + (_i - bvirt);
    ab2[3] = u32;
    finlen = sum(
      sum(
        sum(
          scale(scale(4, bc2, adx, _82), _82, adx, _162),
          _162,
          scale(scale(4, bc2, ady, _82), _82, ady, _16b),
          _16b,
          _32
        ),
        _32,
        sum(
          scale(scale(4, ca2, bdx, _82), _82, bdx, _162),
          _162,
          scale(scale(4, ca2, bdy, _82), _82, bdy, _16b),
          _16b,
          _32b
        ),
        _32b,
        _64
      ),
      _64,
      sum(
        scale(scale(4, ab2, cdx, _82), _82, cdx, _162),
        _162,
        scale(scale(4, ab2, cdy, _82), _82, cdy, _16b),
        _16b,
        _32
      ),
      _32,
      fin3
    );
    let det = estimate(finlen, fin3);
    let errbound = iccerrboundB * permanent;
    if (det >= errbound || -det >= errbound) {
      return det;
    }
    bvirt = ax - adx;
    adxtail = ax - (adx + bvirt) + (bvirt - dx);
    bvirt = ay - ady;
    adytail = ay - (ady + bvirt) + (bvirt - dy);
    bvirt = bx - bdx;
    bdxtail = bx - (bdx + bvirt) + (bvirt - dx);
    bvirt = by - bdy;
    bdytail = by - (bdy + bvirt) + (bvirt - dy);
    bvirt = cx - cdx;
    cdxtail = cx - (cdx + bvirt) + (bvirt - dx);
    bvirt = cy - cdy;
    cdytail = cy - (cdy + bvirt) + (bvirt - dy);
    if (adxtail === 0 && bdxtail === 0 && cdxtail === 0 && adytail === 0 && bdytail === 0 && cdytail === 0) {
      return det;
    }
    errbound = iccerrboundC * permanent + resulterrbound * Math.abs(det);
    det += (adx * adx + ady * ady) * (bdx * cdytail + cdy * bdxtail - (bdy * cdxtail + cdx * bdytail)) + 2 * (adx * adxtail + ady * adytail) * (bdx * cdy - bdy * cdx) + ((bdx * bdx + bdy * bdy) * (cdx * adytail + ady * cdxtail - (cdy * adxtail + adx * cdytail)) + 2 * (bdx * bdxtail + bdy * bdytail) * (cdx * ady - cdy * adx)) + ((cdx * cdx + cdy * cdy) * (adx * bdytail + bdy * adxtail - (ady * bdxtail + bdx * adytail)) + 2 * (cdx * cdxtail + cdy * cdytail) * (adx * bdy - ady * bdx));
    if (det >= errbound || -det >= errbound) {
      return det;
    }
    if (bdxtail !== 0 || bdytail !== 0 || cdxtail !== 0 || cdytail !== 0) {
      s1 = adx * adx;
      c = splitter * adx;
      ahi = c - (c - adx);
      alo = adx - ahi;
      s0 = alo * alo - (s1 - ahi * ahi - (ahi + ahi) * alo);
      t1 = ady * ady;
      c = splitter * ady;
      ahi = c - (c - ady);
      alo = ady - ahi;
      t0 = alo * alo - (t1 - ahi * ahi - (ahi + ahi) * alo);
      _i = s0 + t0;
      bvirt = _i - s0;
      aa[0] = s0 - (_i - bvirt) + (t0 - bvirt);
      _j = s1 + _i;
      bvirt = _j - s1;
      _0 = s1 - (_j - bvirt) + (_i - bvirt);
      _i = _0 + t1;
      bvirt = _i - _0;
      aa[1] = _0 - (_i - bvirt) + (t1 - bvirt);
      u32 = _j + _i;
      bvirt = u32 - _j;
      aa[2] = _j - (u32 - bvirt) + (_i - bvirt);
      aa[3] = u32;
    }
    if (cdxtail !== 0 || cdytail !== 0 || adxtail !== 0 || adytail !== 0) {
      s1 = bdx * bdx;
      c = splitter * bdx;
      ahi = c - (c - bdx);
      alo = bdx - ahi;
      s0 = alo * alo - (s1 - ahi * ahi - (ahi + ahi) * alo);
      t1 = bdy * bdy;
      c = splitter * bdy;
      ahi = c - (c - bdy);
      alo = bdy - ahi;
      t0 = alo * alo - (t1 - ahi * ahi - (ahi + ahi) * alo);
      _i = s0 + t0;
      bvirt = _i - s0;
      bb[0] = s0 - (_i - bvirt) + (t0 - bvirt);
      _j = s1 + _i;
      bvirt = _j - s1;
      _0 = s1 - (_j - bvirt) + (_i - bvirt);
      _i = _0 + t1;
      bvirt = _i - _0;
      bb[1] = _0 - (_i - bvirt) + (t1 - bvirt);
      u32 = _j + _i;
      bvirt = u32 - _j;
      bb[2] = _j - (u32 - bvirt) + (_i - bvirt);
      bb[3] = u32;
    }
    if (adxtail !== 0 || adytail !== 0 || bdxtail !== 0 || bdytail !== 0) {
      s1 = cdx * cdx;
      c = splitter * cdx;
      ahi = c - (c - cdx);
      alo = cdx - ahi;
      s0 = alo * alo - (s1 - ahi * ahi - (ahi + ahi) * alo);
      t1 = cdy * cdy;
      c = splitter * cdy;
      ahi = c - (c - cdy);
      alo = cdy - ahi;
      t0 = alo * alo - (t1 - ahi * ahi - (ahi + ahi) * alo);
      _i = s0 + t0;
      bvirt = _i - s0;
      cc[0] = s0 - (_i - bvirt) + (t0 - bvirt);
      _j = s1 + _i;
      bvirt = _j - s1;
      _0 = s1 - (_j - bvirt) + (_i - bvirt);
      _i = _0 + t1;
      bvirt = _i - _0;
      cc[1] = _0 - (_i - bvirt) + (t1 - bvirt);
      u32 = _j + _i;
      bvirt = u32 - _j;
      cc[2] = _j - (u32 - bvirt) + (_i - bvirt);
      cc[3] = u32;
    }
    if (adxtail !== 0) {
      axtbclen = scale(4, bc2, adxtail, axtbc);
      finlen = finadd(finlen, sum_three(
        scale(axtbclen, axtbc, 2 * adx, _162),
        _162,
        scale(scale(4, cc, adxtail, _82), _82, bdy, _16b),
        _16b,
        scale(scale(4, bb, adxtail, _82), _82, -cdy, _16c),
        _16c,
        _32,
        _48
      ), _48);
    }
    if (adytail !== 0) {
      aytbclen = scale(4, bc2, adytail, aytbc);
      finlen = finadd(finlen, sum_three(
        scale(aytbclen, aytbc, 2 * ady, _162),
        _162,
        scale(scale(4, bb, adytail, _82), _82, cdx, _16b),
        _16b,
        scale(scale(4, cc, adytail, _82), _82, -bdx, _16c),
        _16c,
        _32,
        _48
      ), _48);
    }
    if (bdxtail !== 0) {
      bxtcalen = scale(4, ca2, bdxtail, bxtca);
      finlen = finadd(finlen, sum_three(
        scale(bxtcalen, bxtca, 2 * bdx, _162),
        _162,
        scale(scale(4, aa, bdxtail, _82), _82, cdy, _16b),
        _16b,
        scale(scale(4, cc, bdxtail, _82), _82, -ady, _16c),
        _16c,
        _32,
        _48
      ), _48);
    }
    if (bdytail !== 0) {
      bytcalen = scale(4, ca2, bdytail, bytca);
      finlen = finadd(finlen, sum_three(
        scale(bytcalen, bytca, 2 * bdy, _162),
        _162,
        scale(scale(4, cc, bdytail, _82), _82, adx, _16b),
        _16b,
        scale(scale(4, aa, bdytail, _82), _82, -cdx, _16c),
        _16c,
        _32,
        _48
      ), _48);
    }
    if (cdxtail !== 0) {
      cxtablen = scale(4, ab2, cdxtail, cxtab);
      finlen = finadd(finlen, sum_three(
        scale(cxtablen, cxtab, 2 * cdx, _162),
        _162,
        scale(scale(4, bb, cdxtail, _82), _82, ady, _16b),
        _16b,
        scale(scale(4, aa, cdxtail, _82), _82, -bdy, _16c),
        _16c,
        _32,
        _48
      ), _48);
    }
    if (cdytail !== 0) {
      cytablen = scale(4, ab2, cdytail, cytab);
      finlen = finadd(finlen, sum_three(
        scale(cytablen, cytab, 2 * cdy, _162),
        _162,
        scale(scale(4, aa, cdytail, _82), _82, bdx, _16b),
        _16b,
        scale(scale(4, bb, cdytail, _82), _82, -adx, _16c),
        _16c,
        _32,
        _48
      ), _48);
    }
    if (adxtail !== 0 || adytail !== 0) {
      if (bdxtail !== 0 || bdytail !== 0 || cdxtail !== 0 || cdytail !== 0) {
        s1 = bdxtail * cdy;
        c = splitter * bdxtail;
        ahi = c - (c - bdxtail);
        alo = bdxtail - ahi;
        c = splitter * cdy;
        bhi = c - (c - cdy);
        blo = cdy - bhi;
        s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
        t1 = bdx * cdytail;
        c = splitter * bdx;
        ahi = c - (c - bdx);
        alo = bdx - ahi;
        c = splitter * cdytail;
        bhi = c - (c - cdytail);
        blo = cdytail - bhi;
        t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
        _i = s0 + t0;
        bvirt = _i - s0;
        u3[0] = s0 - (_i - bvirt) + (t0 - bvirt);
        _j = s1 + _i;
        bvirt = _j - s1;
        _0 = s1 - (_j - bvirt) + (_i - bvirt);
        _i = _0 + t1;
        bvirt = _i - _0;
        u3[1] = _0 - (_i - bvirt) + (t1 - bvirt);
        u32 = _j + _i;
        bvirt = u32 - _j;
        u3[2] = _j - (u32 - bvirt) + (_i - bvirt);
        u3[3] = u32;
        s1 = cdxtail * -bdy;
        c = splitter * cdxtail;
        ahi = c - (c - cdxtail);
        alo = cdxtail - ahi;
        c = splitter * -bdy;
        bhi = c - (c - -bdy);
        blo = -bdy - bhi;
        s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
        t1 = cdx * -bdytail;
        c = splitter * cdx;
        ahi = c - (c - cdx);
        alo = cdx - ahi;
        c = splitter * -bdytail;
        bhi = c - (c - -bdytail);
        blo = -bdytail - bhi;
        t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
        _i = s0 + t0;
        bvirt = _i - s0;
        v[0] = s0 - (_i - bvirt) + (t0 - bvirt);
        _j = s1 + _i;
        bvirt = _j - s1;
        _0 = s1 - (_j - bvirt) + (_i - bvirt);
        _i = _0 + t1;
        bvirt = _i - _0;
        v[1] = _0 - (_i - bvirt) + (t1 - bvirt);
        u32 = _j + _i;
        bvirt = u32 - _j;
        v[2] = _j - (u32 - bvirt) + (_i - bvirt);
        v[3] = u32;
        bctlen = sum(4, u3, 4, v, bct2);
        s1 = bdxtail * cdytail;
        c = splitter * bdxtail;
        ahi = c - (c - bdxtail);
        alo = bdxtail - ahi;
        c = splitter * cdytail;
        bhi = c - (c - cdytail);
        blo = cdytail - bhi;
        s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
        t1 = cdxtail * bdytail;
        c = splitter * cdxtail;
        ahi = c - (c - cdxtail);
        alo = cdxtail - ahi;
        c = splitter * bdytail;
        bhi = c - (c - bdytail);
        blo = bdytail - bhi;
        t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
        _i = s0 - t0;
        bvirt = s0 - _i;
        bctt[0] = s0 - (_i + bvirt) + (bvirt - t0);
        _j = s1 + _i;
        bvirt = _j - s1;
        _0 = s1 - (_j - bvirt) + (_i - bvirt);
        _i = _0 - t1;
        bvirt = _0 - _i;
        bctt[1] = _0 - (_i + bvirt) + (bvirt - t1);
        u32 = _j + _i;
        bvirt = u32 - _j;
        bctt[2] = _j - (u32 - bvirt) + (_i - bvirt);
        bctt[3] = u32;
        bcttlen = 4;
      } else {
        bct2[0] = 0;
        bctlen = 1;
        bctt[0] = 0;
        bcttlen = 1;
      }
      if (adxtail !== 0) {
        const len2 = scale(bctlen, bct2, adxtail, _16c);
        finlen = finadd(finlen, sum(
          scale(axtbclen, axtbc, adxtail, _162),
          _162,
          scale(len2, _16c, 2 * adx, _32),
          _32,
          _48
        ), _48);
        const len22 = scale(bcttlen, bctt, adxtail, _82);
        finlen = finadd(finlen, sum_three(
          scale(len22, _82, 2 * adx, _162),
          _162,
          scale(len22, _82, adxtail, _16b),
          _16b,
          scale(len2, _16c, adxtail, _32),
          _32,
          _32b,
          _64
        ), _64);
        if (bdytail !== 0) {
          finlen = finadd(finlen, scale(scale(4, cc, adxtail, _82), _82, bdytail, _162), _162);
        }
        if (cdytail !== 0) {
          finlen = finadd(finlen, scale(scale(4, bb, -adxtail, _82), _82, cdytail, _162), _162);
        }
      }
      if (adytail !== 0) {
        const len2 = scale(bctlen, bct2, adytail, _16c);
        finlen = finadd(finlen, sum(
          scale(aytbclen, aytbc, adytail, _162),
          _162,
          scale(len2, _16c, 2 * ady, _32),
          _32,
          _48
        ), _48);
        const len22 = scale(bcttlen, bctt, adytail, _82);
        finlen = finadd(finlen, sum_three(
          scale(len22, _82, 2 * ady, _162),
          _162,
          scale(len22, _82, adytail, _16b),
          _16b,
          scale(len2, _16c, adytail, _32),
          _32,
          _32b,
          _64
        ), _64);
      }
    }
    if (bdxtail !== 0 || bdytail !== 0) {
      if (cdxtail !== 0 || cdytail !== 0 || adxtail !== 0 || adytail !== 0) {
        s1 = cdxtail * ady;
        c = splitter * cdxtail;
        ahi = c - (c - cdxtail);
        alo = cdxtail - ahi;
        c = splitter * ady;
        bhi = c - (c - ady);
        blo = ady - bhi;
        s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
        t1 = cdx * adytail;
        c = splitter * cdx;
        ahi = c - (c - cdx);
        alo = cdx - ahi;
        c = splitter * adytail;
        bhi = c - (c - adytail);
        blo = adytail - bhi;
        t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
        _i = s0 + t0;
        bvirt = _i - s0;
        u3[0] = s0 - (_i - bvirt) + (t0 - bvirt);
        _j = s1 + _i;
        bvirt = _j - s1;
        _0 = s1 - (_j - bvirt) + (_i - bvirt);
        _i = _0 + t1;
        bvirt = _i - _0;
        u3[1] = _0 - (_i - bvirt) + (t1 - bvirt);
        u32 = _j + _i;
        bvirt = u32 - _j;
        u3[2] = _j - (u32 - bvirt) + (_i - bvirt);
        u3[3] = u32;
        n1 = -cdy;
        n0 = -cdytail;
        s1 = adxtail * n1;
        c = splitter * adxtail;
        ahi = c - (c - adxtail);
        alo = adxtail - ahi;
        c = splitter * n1;
        bhi = c - (c - n1);
        blo = n1 - bhi;
        s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
        t1 = adx * n0;
        c = splitter * adx;
        ahi = c - (c - adx);
        alo = adx - ahi;
        c = splitter * n0;
        bhi = c - (c - n0);
        blo = n0 - bhi;
        t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
        _i = s0 + t0;
        bvirt = _i - s0;
        v[0] = s0 - (_i - bvirt) + (t0 - bvirt);
        _j = s1 + _i;
        bvirt = _j - s1;
        _0 = s1 - (_j - bvirt) + (_i - bvirt);
        _i = _0 + t1;
        bvirt = _i - _0;
        v[1] = _0 - (_i - bvirt) + (t1 - bvirt);
        u32 = _j + _i;
        bvirt = u32 - _j;
        v[2] = _j - (u32 - bvirt) + (_i - bvirt);
        v[3] = u32;
        catlen = sum(4, u3, 4, v, cat2);
        s1 = cdxtail * adytail;
        c = splitter * cdxtail;
        ahi = c - (c - cdxtail);
        alo = cdxtail - ahi;
        c = splitter * adytail;
        bhi = c - (c - adytail);
        blo = adytail - bhi;
        s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
        t1 = adxtail * cdytail;
        c = splitter * adxtail;
        ahi = c - (c - adxtail);
        alo = adxtail - ahi;
        c = splitter * cdytail;
        bhi = c - (c - cdytail);
        blo = cdytail - bhi;
        t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
        _i = s0 - t0;
        bvirt = s0 - _i;
        catt[0] = s0 - (_i + bvirt) + (bvirt - t0);
        _j = s1 + _i;
        bvirt = _j - s1;
        _0 = s1 - (_j - bvirt) + (_i - bvirt);
        _i = _0 - t1;
        bvirt = _0 - _i;
        catt[1] = _0 - (_i + bvirt) + (bvirt - t1);
        u32 = _j + _i;
        bvirt = u32 - _j;
        catt[2] = _j - (u32 - bvirt) + (_i - bvirt);
        catt[3] = u32;
        cattlen = 4;
      } else {
        cat2[0] = 0;
        catlen = 1;
        catt[0] = 0;
        cattlen = 1;
      }
      if (bdxtail !== 0) {
        const len2 = scale(catlen, cat2, bdxtail, _16c);
        finlen = finadd(finlen, sum(
          scale(bxtcalen, bxtca, bdxtail, _162),
          _162,
          scale(len2, _16c, 2 * bdx, _32),
          _32,
          _48
        ), _48);
        const len22 = scale(cattlen, catt, bdxtail, _82);
        finlen = finadd(finlen, sum_three(
          scale(len22, _82, 2 * bdx, _162),
          _162,
          scale(len22, _82, bdxtail, _16b),
          _16b,
          scale(len2, _16c, bdxtail, _32),
          _32,
          _32b,
          _64
        ), _64);
        if (cdytail !== 0) {
          finlen = finadd(finlen, scale(scale(4, aa, bdxtail, _82), _82, cdytail, _162), _162);
        }
        if (adytail !== 0) {
          finlen = finadd(finlen, scale(scale(4, cc, -bdxtail, _82), _82, adytail, _162), _162);
        }
      }
      if (bdytail !== 0) {
        const len2 = scale(catlen, cat2, bdytail, _16c);
        finlen = finadd(finlen, sum(
          scale(bytcalen, bytca, bdytail, _162),
          _162,
          scale(len2, _16c, 2 * bdy, _32),
          _32,
          _48
        ), _48);
        const len22 = scale(cattlen, catt, bdytail, _82);
        finlen = finadd(finlen, sum_three(
          scale(len22, _82, 2 * bdy, _162),
          _162,
          scale(len22, _82, bdytail, _16b),
          _16b,
          scale(len2, _16c, bdytail, _32),
          _32,
          _32b,
          _64
        ), _64);
      }
    }
    if (cdxtail !== 0 || cdytail !== 0) {
      if (adxtail !== 0 || adytail !== 0 || bdxtail !== 0 || bdytail !== 0) {
        s1 = adxtail * bdy;
        c = splitter * adxtail;
        ahi = c - (c - adxtail);
        alo = adxtail - ahi;
        c = splitter * bdy;
        bhi = c - (c - bdy);
        blo = bdy - bhi;
        s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
        t1 = adx * bdytail;
        c = splitter * adx;
        ahi = c - (c - adx);
        alo = adx - ahi;
        c = splitter * bdytail;
        bhi = c - (c - bdytail);
        blo = bdytail - bhi;
        t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
        _i = s0 + t0;
        bvirt = _i - s0;
        u3[0] = s0 - (_i - bvirt) + (t0 - bvirt);
        _j = s1 + _i;
        bvirt = _j - s1;
        _0 = s1 - (_j - bvirt) + (_i - bvirt);
        _i = _0 + t1;
        bvirt = _i - _0;
        u3[1] = _0 - (_i - bvirt) + (t1 - bvirt);
        u32 = _j + _i;
        bvirt = u32 - _j;
        u3[2] = _j - (u32 - bvirt) + (_i - bvirt);
        u3[3] = u32;
        n1 = -ady;
        n0 = -adytail;
        s1 = bdxtail * n1;
        c = splitter * bdxtail;
        ahi = c - (c - bdxtail);
        alo = bdxtail - ahi;
        c = splitter * n1;
        bhi = c - (c - n1);
        blo = n1 - bhi;
        s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
        t1 = bdx * n0;
        c = splitter * bdx;
        ahi = c - (c - bdx);
        alo = bdx - ahi;
        c = splitter * n0;
        bhi = c - (c - n0);
        blo = n0 - bhi;
        t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
        _i = s0 + t0;
        bvirt = _i - s0;
        v[0] = s0 - (_i - bvirt) + (t0 - bvirt);
        _j = s1 + _i;
        bvirt = _j - s1;
        _0 = s1 - (_j - bvirt) + (_i - bvirt);
        _i = _0 + t1;
        bvirt = _i - _0;
        v[1] = _0 - (_i - bvirt) + (t1 - bvirt);
        u32 = _j + _i;
        bvirt = u32 - _j;
        v[2] = _j - (u32 - bvirt) + (_i - bvirt);
        v[3] = u32;
        abtlen = sum(4, u3, 4, v, abt2);
        s1 = adxtail * bdytail;
        c = splitter * adxtail;
        ahi = c - (c - adxtail);
        alo = adxtail - ahi;
        c = splitter * bdytail;
        bhi = c - (c - bdytail);
        blo = bdytail - bhi;
        s0 = alo * blo - (s1 - ahi * bhi - alo * bhi - ahi * blo);
        t1 = bdxtail * adytail;
        c = splitter * bdxtail;
        ahi = c - (c - bdxtail);
        alo = bdxtail - ahi;
        c = splitter * adytail;
        bhi = c - (c - adytail);
        blo = adytail - bhi;
        t0 = alo * blo - (t1 - ahi * bhi - alo * bhi - ahi * blo);
        _i = s0 - t0;
        bvirt = s0 - _i;
        abtt[0] = s0 - (_i + bvirt) + (bvirt - t0);
        _j = s1 + _i;
        bvirt = _j - s1;
        _0 = s1 - (_j - bvirt) + (_i - bvirt);
        _i = _0 - t1;
        bvirt = _0 - _i;
        abtt[1] = _0 - (_i + bvirt) + (bvirt - t1);
        u32 = _j + _i;
        bvirt = u32 - _j;
        abtt[2] = _j - (u32 - bvirt) + (_i - bvirt);
        abtt[3] = u32;
        abttlen = 4;
      } else {
        abt2[0] = 0;
        abtlen = 1;
        abtt[0] = 0;
        abttlen = 1;
      }
      if (cdxtail !== 0) {
        const len2 = scale(abtlen, abt2, cdxtail, _16c);
        finlen = finadd(finlen, sum(
          scale(cxtablen, cxtab, cdxtail, _162),
          _162,
          scale(len2, _16c, 2 * cdx, _32),
          _32,
          _48
        ), _48);
        const len22 = scale(abttlen, abtt, cdxtail, _82);
        finlen = finadd(finlen, sum_three(
          scale(len22, _82, 2 * cdx, _162),
          _162,
          scale(len22, _82, cdxtail, _16b),
          _16b,
          scale(len2, _16c, cdxtail, _32),
          _32,
          _32b,
          _64
        ), _64);
        if (adytail !== 0) {
          finlen = finadd(finlen, scale(scale(4, bb, cdxtail, _82), _82, adytail, _162), _162);
        }
        if (bdytail !== 0) {
          finlen = finadd(finlen, scale(scale(4, aa, -cdxtail, _82), _82, bdytail, _162), _162);
        }
      }
      if (cdytail !== 0) {
        const len2 = scale(abtlen, abt2, cdytail, _16c);
        finlen = finadd(finlen, sum(
          scale(cytablen, cytab, cdytail, _162),
          _162,
          scale(len2, _16c, 2 * cdy, _32),
          _32,
          _48
        ), _48);
        const len22 = scale(abttlen, abtt, cdytail, _82);
        finlen = finadd(finlen, sum_three(
          scale(len22, _82, 2 * cdy, _162),
          _162,
          scale(len22, _82, cdytail, _16b),
          _16b,
          scale(len2, _16c, cdytail, _32),
          _32,
          _32b,
          _64
        ), _64);
      }
    }
    return fin3[finlen - 1];
  }
  function incircle(ax, ay, bx, by, cx, cy, dx, dy) {
    const adx = ax - dx;
    const bdx = bx - dx;
    const cdx = cx - dx;
    const ady = ay - dy;
    const bdy = by - dy;
    const cdy = cy - dy;
    const bdxcdy = bdx * cdy;
    const cdxbdy = cdx * bdy;
    const alift = adx * adx + ady * ady;
    const cdxady = cdx * ady;
    const adxcdy = adx * cdy;
    const blift = bdx * bdx + bdy * bdy;
    const adxbdy = adx * bdy;
    const bdxady = bdx * ady;
    const clift = cdx * cdx + cdy * cdy;
    const det = alift * (bdxcdy - cdxbdy) + blift * (cdxady - adxcdy) + clift * (adxbdy - bdxady);
    const permanent = (Math.abs(bdxcdy) + Math.abs(cdxbdy)) * alift + (Math.abs(cdxady) + Math.abs(adxcdy)) * blift + (Math.abs(adxbdy) + Math.abs(bdxady)) * clift;
    const errbound = iccerrboundA * permanent;
    if (det > errbound || -det > errbound) {
      return det;
    }
    return incircleadapt(ax, ay, bx, by, cx, cy, dx, dy, permanent);
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/libs/node_modules/robust-predicates/esm/insphere.js
  var isperrboundA = (16 + 224 * epsilon) * epsilon;
  var isperrboundB = (5 + 72 * epsilon) * epsilon;
  var isperrboundC = (71 + 1408 * epsilon) * epsilon * epsilon;
  var ab3 = vec(4);
  var bc3 = vec(4);
  var cd = vec(4);
  var de = vec(4);
  var ea = vec(4);
  var ac = vec(4);
  var bd = vec(4);
  var ce = vec(4);
  var da = vec(4);
  var eb = vec(4);
  var abc = vec(24);
  var bcd = vec(24);
  var cde = vec(24);
  var dea = vec(24);
  var eab = vec(24);
  var abd = vec(24);
  var bce = vec(24);
  var cda = vec(24);
  var deb = vec(24);
  var eac = vec(24);
  var adet = vec(1152);
  var bdet = vec(1152);
  var cdet = vec(1152);
  var ddet = vec(1152);
  var edet = vec(1152);
  var abdet = vec(2304);
  var cddet = vec(2304);
  var cdedet = vec(3456);
  var deter = vec(5760);
  var _83 = vec(8);
  var _8b2 = vec(8);
  var _8c = vec(8);
  var _163 = vec(16);
  var _24 = vec(24);
  var _482 = vec(48);
  var _48b = vec(48);
  var _96 = vec(96);
  var _192 = vec(192);
  var _384x = vec(384);
  var _384y = vec(384);
  var _384z = vec(384);
  var _768 = vec(768);
  var xdet = vec(96);
  var ydet = vec(96);
  var zdet = vec(96);
  var fin4 = vec(1152);

  // ../Users/Peterson/Cerebro/temp/civilcraft/libs/node_modules/delaunator/index.js
  var EPSILON = Math.pow(2, -52);
  var EDGE_STACK = new Uint32Array(512);
  var Delaunator = class _Delaunator {
    /**
     * Constructs a delaunay triangulation object given an array of points (`[x, y]` by default).
     * `getX` and `getY` are optional functions of the form `(point) => value` for custom point formats.
     *
     * @template P
     * @param {P[]} points
     * @param {(p: P) => number} [getX]
     * @param {(p: P) => number} [getY]
     */
    // @ts-expect-error TS2322
    static from(points, getX = defaultGetX, getY = defaultGetY) {
      const n = points.length;
      const coords = new Float64Array(n * 2);
      for (let i = 0; i < n; i++) {
        const p = points[i];
        coords[2 * i] = getX(p);
        coords[2 * i + 1] = getY(p);
      }
      return new _Delaunator(coords);
    }
    /**
     * Constructs a delaunay triangulation object given an array of point coordinates of the form:
     * `[x0, y0, x1, y1, ...]` (use a typed array for best performance). Duplicate points are skipped.
     *
     * @param {T} coords
     */
    constructor(coords) {
      const n = coords.length >> 1;
      if (n > 0 && typeof coords[0] !== "number") throw new Error("Expected coords to contain numbers.");
      this.coords = coords;
      const maxTriangles = Math.max(2 * n - 5, 0);
      this._triangles = new Uint32Array(maxTriangles * 3);
      this._halfedges = new Int32Array(maxTriangles * 3);
      this._hashSize = Math.ceil(Math.sqrt(n));
      this._hullPrev = new Uint32Array(n);
      this._hullNext = new Uint32Array(n);
      this._hullTri = new Uint32Array(n);
      this._hullHash = new Int32Array(this._hashSize);
      this._ids = new Uint32Array(n);
      this._dists = new Float64Array(n);
      this.trianglesLen = 0;
      this._cx = 0;
      this._cy = 0;
      this._hullStart = 0;
      this.hull = this._triangles;
      this.triangles = this._triangles;
      this.halfedges = this._halfedges;
      this.update();
    }
    /**
     * Updates the triangulation if you modified `delaunay.coords` values in place, avoiding expensive memory allocations.
     * Useful for iterative relaxation algorithms such as Lloyd's.
     */
    update() {
      const { coords, _hullPrev: hullPrev, _hullNext: hullNext, _hullTri: hullTri, _hullHash: hullHash } = this;
      const n = coords.length >> 1;
      let minX = Infinity;
      let minY = Infinity;
      let maxX = -Infinity;
      let maxY = -Infinity;
      for (let i = 0; i < n; i++) {
        const x = coords[2 * i];
        const y = coords[2 * i + 1];
        if (x < minX) minX = x;
        if (y < minY) minY = y;
        if (x > maxX) maxX = x;
        if (y > maxY) maxY = y;
        this._ids[i] = i;
      }
      const cx = (minX + maxX) / 2;
      const cy = (minY + maxY) / 2;
      let i0 = 0, i1 = 0, i2 = 0;
      for (let i = 0, minDist = Infinity; i < n; i++) {
        const d = dist(cx, cy, coords[2 * i], coords[2 * i + 1]);
        if (d < minDist) {
          i0 = i;
          minDist = d;
        }
      }
      const i0x = coords[2 * i0];
      const i0y = coords[2 * i0 + 1];
      for (let i = 0, minDist = Infinity; i < n; i++) {
        if (i === i0) continue;
        const d = dist(i0x, i0y, coords[2 * i], coords[2 * i + 1]);
        if (d < minDist && d > 0) {
          i1 = i;
          minDist = d;
        }
      }
      let i1x = coords[2 * i1];
      let i1y = coords[2 * i1 + 1];
      let minRadius = Infinity;
      for (let i = 0; i < n; i++) {
        if (i === i0 || i === i1) continue;
        const r = circumradius(i0x, i0y, i1x, i1y, coords[2 * i], coords[2 * i + 1]);
        if (r < minRadius) {
          i2 = i;
          minRadius = r;
        }
      }
      let i2x = coords[2 * i2];
      let i2y = coords[2 * i2 + 1];
      if (minRadius === Infinity) {
        for (let i = 0; i < n; i++) {
          this._dists[i] = coords[2 * i] - coords[0] || coords[2 * i + 1] - coords[1];
        }
        quicksort(this._ids, this._dists, 0, n - 1);
        const hull = new Uint32Array(n);
        let j = 0;
        for (let i = 0, d0 = -Infinity; i < n; i++) {
          const id = this._ids[i];
          const d = this._dists[id];
          if (d > d0) {
            hull[j++] = id;
            d0 = d;
          }
        }
        this.hull = hull.subarray(0, j);
        this.triangles = new Uint32Array(0);
        this.halfedges = new Int32Array(0);
        return;
      }
      if (orient2d(i0x, i0y, i1x, i1y, i2x, i2y) < 0) {
        const i = i1;
        const x = i1x;
        const y = i1y;
        i1 = i2;
        i1x = i2x;
        i1y = i2y;
        i2 = i;
        i2x = x;
        i2y = y;
      }
      const center = circumcenter(i0x, i0y, i1x, i1y, i2x, i2y);
      this._cx = center.x;
      this._cy = center.y;
      for (let i = 0; i < n; i++) {
        this._dists[i] = dist(coords[2 * i], coords[2 * i + 1], center.x, center.y);
      }
      quicksort(this._ids, this._dists, 0, n - 1);
      this._hullStart = i0;
      let hullSize = 3;
      hullNext[i0] = hullPrev[i2] = i1;
      hullNext[i1] = hullPrev[i0] = i2;
      hullNext[i2] = hullPrev[i1] = i0;
      hullTri[i0] = 0;
      hullTri[i1] = 1;
      hullTri[i2] = 2;
      hullHash.fill(-1);
      hullHash[this._hashKey(i0x, i0y)] = i0;
      hullHash[this._hashKey(i1x, i1y)] = i1;
      hullHash[this._hashKey(i2x, i2y)] = i2;
      this.trianglesLen = 0;
      this._addTriangle(i0, i1, i2, -1, -1, -1);
      for (let k = 0, xp = 0, yp = 0; k < this._ids.length; k++) {
        const i = this._ids[k];
        const x = coords[2 * i];
        const y = coords[2 * i + 1];
        if (k > 0 && Math.abs(x - xp) <= EPSILON && Math.abs(y - yp) <= EPSILON) continue;
        xp = x;
        yp = y;
        if (i === i0 || i === i1 || i === i2) continue;
        let start = 0;
        for (let j = 0, key = this._hashKey(x, y); j < this._hashSize; j++) {
          start = hullHash[(key + j) % this._hashSize];
          if (start !== -1 && start !== hullNext[start]) break;
        }
        start = hullPrev[start];
        let e = start, q;
        while (q = hullNext[e], orient2d(x, y, coords[2 * e], coords[2 * e + 1], coords[2 * q], coords[2 * q + 1]) >= 0) {
          e = q;
          if (e === start) {
            e = -1;
            break;
          }
        }
        if (e === -1) continue;
        let t2 = this._addTriangle(e, i, hullNext[e], -1, -1, hullTri[e]);
        hullTri[i] = this._legalize(t2 + 2);
        hullTri[e] = t2;
        hullSize++;
        let n2 = hullNext[e];
        while (q = hullNext[n2], orient2d(x, y, coords[2 * n2], coords[2 * n2 + 1], coords[2 * q], coords[2 * q + 1]) < 0) {
          t2 = this._addTriangle(n2, i, q, hullTri[i], -1, hullTri[n2]);
          hullTri[i] = this._legalize(t2 + 2);
          hullNext[n2] = n2;
          hullSize--;
          n2 = q;
        }
        if (e === start) {
          while (q = hullPrev[e], orient2d(x, y, coords[2 * q], coords[2 * q + 1], coords[2 * e], coords[2 * e + 1]) < 0) {
            t2 = this._addTriangle(q, i, e, -1, hullTri[e], hullTri[q]);
            this._legalize(t2 + 2);
            hullTri[q] = t2;
            hullNext[e] = e;
            hullSize--;
            e = q;
          }
        }
        this._hullStart = hullPrev[i] = e;
        hullNext[e] = hullPrev[n2] = i;
        hullNext[i] = n2;
        hullHash[this._hashKey(x, y)] = i;
        hullHash[this._hashKey(coords[2 * e], coords[2 * e + 1])] = e;
      }
      this.hull = new Uint32Array(hullSize);
      for (let i = 0, e = this._hullStart; i < hullSize; i++) {
        this.hull[i] = e;
        e = hullNext[e];
      }
      this.triangles = this._triangles.subarray(0, this.trianglesLen);
      this.halfedges = this._halfedges.subarray(0, this.trianglesLen);
    }
    /**
     * Calculate an angle-based key for the edge hash used for advancing convex hull.
     *
     * @param {number} x
     * @param {number} y
     * @private
     */
    _hashKey(x, y) {
      return Math.floor(pseudoAngle(x - this._cx, y - this._cy) * this._hashSize) % this._hashSize;
    }
    /**
     * Flip an edge in a pair of triangles if it doesn't satisfy the Delaunay condition.
     *
     * @param {number} a
     * @private
     */
    _legalize(a) {
      const { _triangles: triangles, _halfedges: halfedges, coords } = this;
      let i = 0;
      let ar = 0;
      while (true) {
        const b = halfedges[a];
        const a0 = a - a % 3;
        ar = a0 + (a + 2) % 3;
        if (b === -1) {
          if (i === 0) break;
          a = EDGE_STACK[--i];
          continue;
        }
        const b0 = b - b % 3;
        const al = a0 + (a + 1) % 3;
        const bl = b0 + (b + 2) % 3;
        const p0 = triangles[ar];
        const pr = triangles[a];
        const pl = triangles[al];
        const p1 = triangles[bl];
        const illegal = inCircle(
          coords[2 * p0],
          coords[2 * p0 + 1],
          coords[2 * pr],
          coords[2 * pr + 1],
          coords[2 * pl],
          coords[2 * pl + 1],
          coords[2 * p1],
          coords[2 * p1 + 1]
        );
        if (illegal) {
          triangles[a] = p1;
          triangles[b] = p0;
          const hbl = halfedges[bl];
          if (hbl === -1) {
            let e = this._hullStart;
            do {
              if (this._hullTri[e] === bl) {
                this._hullTri[e] = a;
                break;
              }
              e = this._hullPrev[e];
            } while (e !== this._hullStart);
          }
          this._link(a, hbl);
          this._link(b, halfedges[ar]);
          this._link(ar, bl);
          const br = b0 + (b + 1) % 3;
          if (i < EDGE_STACK.length) {
            EDGE_STACK[i++] = br;
          }
        } else {
          if (i === 0) break;
          a = EDGE_STACK[--i];
        }
      }
      return ar;
    }
    /**
     * Link two half-edges to each other.
     * @param {number} a
     * @param {number} b
     * @private
     */
    _link(a, b) {
      this._halfedges[a] = b;
      if (b !== -1) this._halfedges[b] = a;
    }
    /**
     * Add a new triangle given vertex indices and adjacent half-edge ids.
     *
     * @param {number} i0
     * @param {number} i1
     * @param {number} i2
     * @param {number} a
     * @param {number} b
     * @param {number} c
     * @private
     */
    _addTriangle(i0, i1, i2, a, b, c) {
      const t2 = this.trianglesLen;
      this._triangles[t2] = i0;
      this._triangles[t2 + 1] = i1;
      this._triangles[t2 + 2] = i2;
      this._link(t2, a);
      this._link(t2 + 1, b);
      this._link(t2 + 2, c);
      this.trianglesLen += 3;
      return t2;
    }
  };
  function pseudoAngle(dx, dy) {
    const p = dx / (Math.abs(dx) + Math.abs(dy));
    return (dy > 0 ? 3 - p : 1 + p) / 4;
  }
  function dist(ax, ay, bx, by) {
    const dx = ax - bx;
    const dy = ay - by;
    return dx * dx + dy * dy;
  }
  function inCircle(ax, ay, bx, by, cx, cy, px, py) {
    const dx = ax - px;
    const dy = ay - py;
    const ex = bx - px;
    const ey = by - py;
    const fx = cx - px;
    const fy = cy - py;
    const ap = dx * dx + dy * dy;
    const bp = ex * ex + ey * ey;
    const cp = fx * fx + fy * fy;
    return dx * (ey * cp - bp * fy) - dy * (ex * cp - bp * fx) + ap * (ex * fy - ey * fx) < 0;
  }
  function circumradius(ax, ay, bx, by, cx, cy) {
    const dx = bx - ax;
    const dy = by - ay;
    const ex = cx - ax;
    const ey = cy - ay;
    const bl = dx * dx + dy * dy;
    const cl = ex * ex + ey * ey;
    const d = 0.5 / (dx * ey - dy * ex);
    const x = (ey * bl - dy * cl) * d;
    const y = (dx * cl - ex * bl) * d;
    return x * x + y * y;
  }
  function circumcenter(ax, ay, bx, by, cx, cy) {
    const dx = bx - ax;
    const dy = by - ay;
    const ex = cx - ax;
    const ey = cy - ay;
    const bl = dx * dx + dy * dy;
    const cl = ex * ex + ey * ey;
    const d = 0.5 / (dx * ey - dy * ex);
    const x = ax + (ey * bl - dy * cl) * d;
    const y = ay + (dx * cl - ex * bl) * d;
    return { x, y };
  }
  function quicksort(ids, dists, left, right) {
    if (right - left <= 20) {
      for (let i = left + 1; i <= right; i++) {
        const temp = ids[i];
        const tempDist = dists[temp];
        let j = i - 1;
        while (j >= left && dists[ids[j]] > tempDist) ids[j + 1] = ids[j--];
        ids[j + 1] = temp;
      }
    } else {
      const median = left + right >> 1;
      let i = left + 1;
      let j = right;
      swap(ids, median, i);
      if (dists[ids[left]] > dists[ids[right]]) swap(ids, left, right);
      if (dists[ids[i]] > dists[ids[right]]) swap(ids, i, right);
      if (dists[ids[left]] > dists[ids[i]]) swap(ids, left, i);
      const temp = ids[i];
      const tempDist = dists[temp];
      while (true) {
        do
          i++;
        while (dists[ids[i]] < tempDist);
        do
          j--;
        while (dists[ids[j]] > tempDist);
        if (j < i) break;
        swap(ids, i, j);
      }
      ids[left + 1] = ids[j];
      ids[j] = temp;
      if (right - i + 1 >= j - left) {
        quicksort(ids, dists, i, right);
        quicksort(ids, dists, left, j - 1);
      } else {
        quicksort(ids, dists, left, j - 1);
        quicksort(ids, dists, i, right);
      }
    }
  }
  function swap(arr, i, j) {
    const tmp = arr[i];
    arr[i] = arr[j];
    arr[j] = tmp;
  }
  function defaultGetX(p) {
    return p[0];
  }
  function defaultGetY(p) {
    return p[1];
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/tin.js
  var SNAP = 1e-4;
  var next = (e) => e % 3 === 2 ? e - 2 : e + 1;
  var prev = (e) => e % 3 === 0 ? e + 2 : e - 1;
  function buildSurface({ points = [], breaklines = [], boundary = null, maxEdge = 0 } = {}) {
    const report = { notes: [], errors: [], skippedNoZ: 0, merged: 0, crossings: 0, zConflicts: 0, constraintFailures: 0 };
    let clipped = null;
    if (boundary && boundary.length >= 3) {
      const first = triangulate(points, breaklines, null, 0, { notes: [], errors: [], skippedNoZ: 0, merged: 0, crossings: 0, zConflicts: 0, constraintFailures: 0 });
      if (!first.surface) {
        report.errors.push(...first.report.errors);
        return { surface: null, report };
      }
      const hull = first.surface.hull();
      clipped = clipConvex(ccw(boundary), hull);
      if (clipped.length < 3) {
        report.errors.push(t("tin.err.bndy"));
        return { surface: null, report };
      }
      if (clipped.length !== boundary.length || clipped.some((p, i) => {
        var _a, _b;
        return Math.hypot(p.x - ((_a = boundary[i]) == null ? void 0 : _a.x), p.y - ((_b = boundary[i]) == null ? void 0 : _b.y)) > 1e-9;
      })) {
        if (boundary.some((p) => !pointInPoly(p.x, p.y, hull))) report.notes.push(t("tin.bndy.cut"));
      }
      clipped = clipped.map((p) => ({ x: p.x, y: p.y, z: first.surface.elevationAt(p.x, p.y, 1e-6) }));
      if (clipped.some((p) => p.z === null)) {
        report.errors.push(t("tin.err.bndyz"));
        return { surface: null, report };
      }
    }
    const r = triangulate(points, breaklines, clipped, maxEdge, report);
    return r;
  }
  function triangulate(points, breaklines, boundary, maxEdge, report) {
    let ox = Infinity, oy = Infinity;
    for (const p of points) if (p.z !== null && p.z !== void 0 && Number.isFinite(p.z)) {
      if (p.x < ox) ox = p.x;
      if (p.y < oy) oy = p.y;
    }
    for (const b of breaklines) for (const p of b.pts) {
      if (p.x < ox) ox = p.x;
      if (p.y < oy) oy = p.y;
    }
    if (!Number.isFinite(ox)) {
      report.errors.push(t("tin.err.noz"));
      return { surface: null, report };
    }
    ox = Math.floor(ox);
    oy = Math.floor(oy);
    let mx = 0, my = 0;
    for (const p of points) if (p.z !== null && p.z !== void 0 && Number.isFinite(p.z)) {
      if (p.x - ox > mx) mx = p.x - ox;
      if (p.y - oy > my) my = p.y - oy;
    }
    for (const b of breaklines) for (const p of b.pts) {
      if (p.x - ox > mx) mx = p.x - ox;
      if (p.y - oy > my) my = p.y - oy;
    }
    const KO = 4, KM = Math.round(my / SNAP) + 2 * KO + 2, KX = Math.round(mx / SNAP) + 2 * KO + 2, INT = Number.isFinite(KM * KX) && KM * KX < __pow(2, 52);
    const X = [], Y = [], Z2 = [], key = /* @__PURE__ */ new Map();
    const kOf = (x, y) => {
      const kx = Math.round(x / SNAP), ky = Math.round(y / SNAP);
      if (INT && kx >= -KO && ky >= -KO && kx < KX - KO && ky < KM - KO) return (kx + KO) * KM + (ky + KO);
      return kx + "," + ky;
    };
    const addV = (x, y, z, hard) => {
      const lx = x - ox, ly = y - oy, k = kOf(lx, ly);
      const at = key.get(k);
      if (at !== void 0) {
        if (Math.abs(Z2[at] - z) > 1e-3) {
          report.zConflicts++;
          if (hard) Z2[at] = z;
        } else if (!hard) report.merged++;
        return at;
      }
      key.set(k, X.length);
      X.push(lx);
      Y.push(ly);
      Z2.push(z);
      return X.length - 1;
    };
    for (const p of points) {
      if (p.z === null || p.z === void 0 || !Number.isFinite(p.z)) {
        report.skippedNoZ++;
        continue;
      }
      addV(p.x, p.y, p.z, false);
    }
    const segs = [];
    for (const b of breaklines) {
      for (let i = 0; i + 1 < b.pts.length; i++) {
        const a = addV(b.pts[i].x, b.pts[i].y, b.pts[i].z, true), c = addV(b.pts[i + 1].x, b.pts[i + 1].y, b.pts[i + 1].z, true);
        if (a !== c) segs.push([a, c, true]);
      }
    }
    const nBreak = segs.length;
    if (boundary) {
      const before = report.merged;
      const ids = boundary.map((p) => addV(p.x, p.y, p.z, false));
      report.merged = before;
      for (let i = 0; i < ids.length; i++) {
        const a = ids[i], c = ids[(i + 1) % ids.length];
        if (a !== c) segs.push([a, c]);
      }
    }
    const pieces = splitCrossings(X, Y, Z2, segs, key, kOf, report);
    if (X.length < 3) {
      report.errors.push(t("tin.err.three"));
      return { surface: null, report };
    }
    const coords = new Float64Array(X.length * 2);
    for (let i = 0; i < X.length; i++) {
      coords[2 * i] = X[i];
      coords[2 * i + 1] = -Y[i];
    }
    const del = new Delaunator(coords);
    if (!del.triangles.length) {
      report.errors.push(t("tin.err.line"));
      return { surface: null, report };
    }
    const mesh = new Mesh(X, Y, Z2, Int32Array.from(del.triangles), Int32Array.from(del.halfedges));
    for (const [a, b] of pieces) if (!mesh.constrain(a, b)) report.constraintFailures++;
    if (pieces.length) mesh.legalizeAll();
    if (report.constraintFailures) report.notes.push(t("tin.constraint", { n: report.constraintFailures }));
    const keep = new Uint8Array(mesh.tri.length / 3).fill(1);
    if (boundary) {
      const poly = boundary.map((p) => ({ x: p.x - ox, y: p.y - oy }));
      for (let t2 = 0; t2 < keep.length; t2++) {
        const a = mesh.tri[3 * t2], b = mesh.tri[3 * t2 + 1], c = mesh.tri[3 * t2 + 2];
        if (!pointInPoly((X[a] + X[b] + X[c]) / 3, (Y[a] + Y[b] + Y[c]) / 3, poly)) keep[t2] = 0;
      }
    }
    if (maxEdge > 0) mesh.peel(keep, maxEdge);
    const tris = [];
    for (let t2 = 0; t2 < keep.length; t2++) if (keep[t2]) tris.push(mesh.tri[3 * t2], mesh.tri[3 * t2 + 1], mesh.tri[3 * t2 + 2]);
    if (!tris.length) {
      report.errors.push(t("tin.err.inside"));
      return { surface: null, report };
    }
    if (report.merged) report.notes.push(t("tin.merged", { n: report.merged }));
    if (report.zConflicts) report.notes.push(t("tin.zconflict", { n: report.zConflicts }));
    if (report.skippedNoZ) report.notes.push(t("tin.noz", { n: report.skippedNoZ }));
    report.breaklineSegments = nBreak;
    const surface = new Surface(Float64Array.from(X), Float64Array.from(Y), Float64Array.from(Z2), Int32Array.from(tris), ox, oy);
    surface.constrainedEdges = mesh.constrainedPairs();
    return { surface, report };
  }
  function surfaceFromFaces({ pts, faces: faces2 }) {
    const report = { notes: [], errors: [] };
    let ox = Infinity, oy = Infinity;
    for (const p of pts) if (p) {
      ox = Math.min(ox, p.x);
      oy = Math.min(oy, p.y);
    }
    if (!Number.isFinite(ox)) {
      report.errors.push(t("tin.err.nopts"));
      return { surface: null, report };
    }
    ox = Math.floor(ox);
    oy = Math.floor(oy);
    const X = new Float64Array(pts.length), Y = new Float64Array(pts.length), Z2 = new Float64Array(pts.length);
    pts.forEach((p, i) => {
      if (p) {
        X[i] = p.x - ox;
        Y[i] = p.y - oy;
        Z2[i] = p.z;
      }
    });
    const tris = [];
    let bad = 0;
    for (const f of faces2) {
      if (f.some((i) => !Number.isInteger(i) || i < 0 || i >= pts.length || !pts[i]) || f[0] === f[1] || f[1] === f[2] || f[0] === f[2]) {
        bad++;
        continue;
      }
      let [a, b, c] = f;
      const o = (X[b] - X[a]) * (Y[c] - Y[a]) - (Y[b] - Y[a]) * (X[c] - X[a]);
      if (o === 0) {
        bad++;
        continue;
      }
      if (o < 0) [b, c] = [c, b];
      tris.push(a, b, c);
    }
    if (bad) report.notes.push(t("tin.badfaces", { n: bad }));
    if (!tris.length) {
      report.errors.push(t("tin.err.nofaces"));
      return { surface: null, report };
    }
    return { surface: new Surface(X, Y, Z2, Int32Array.from(tris), ox, oy), report };
  }
  function splitCrossings(X, Y, Z2, segs, key, kOf, report) {
    const n = segs.length;
    const cuts = segs.map(() => []);
    const minX = new Float64Array(n), maxX = new Float64Array(n);
    const minY = new Float64Array(n), maxY = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      const [a, b] = segs[i];
      minX[i] = Math.min(X[a], X[b]);
      maxX[i] = Math.max(X[a], X[b]);
      minY[i] = Math.min(Y[a], Y[b]);
      maxY[i] = Math.max(Y[a], Y[b]);
    }
    const order2 = segs.map((_, i) => i).sort((i, j) => minX[i] - minX[j]);
    const active = [];
    for (const i of order2) {
      const [a, b] = segs[i], left = minX[i] - SNAP;
      for (let k = active.length - 1; k >= 0; k--) if (maxX[active[k]] < left) active.splice(k, 1);
      for (const j of active) {
        if (maxY[j] < minY[i] || maxY[i] < minY[j]) continue;
        const [c, d] = segs[j];
        if (a === c || a === d || b === c || b === d) continue;
        const hit = segHit(X[a], Y[a], X[b], Y[b], X[c], Y[c], X[d], Y[d]);
        if (!hit) continue;
        const x = X[a] + (X[b] - X[a]) * hit.t, y = Y[a] + (Y[b] - Y[a]) * hit.t;
        const zi = Z2[a] + (Z2[b] - Z2[a]) * hit.t, zj = Z2[c] + (Z2[d] - Z2[c]) * hit.u;
        const k = kOf(x, y);
        let v2 = key.get(k);
        const z = segs[i][2] && segs[j][2] ? i < j ? zi : zj : segs[i][2] ? zi : segs[j][2] ? zj : zi;
        if (v2 === void 0) {
          v2 = X.length;
          key.set(k, v2);
          X.push(x);
          Y.push(y);
          Z2.push(z);
        }
        if (segs[i][2] && segs[j][2] && Math.abs(zi - zj) > 0.01) report.zConflicts++;
        report.crossings++;
        cuts[i].push({ t: hit.t, v: v2 });
        cuts[j].push({ t: hit.u, v: v2 });
      }
      active.push(i);
    }
    const out = [];
    segs.forEach(([a, b], i) => {
      const c = cuts[i].sort((p, q) => p.t - q.t);
      let from = a;
      for (const { v: v2 } of c) {
        if (v2 !== from) out.push([from, v2]);
        from = v2;
      }
      if (from !== b) out.push([from, b]);
    });
    return out;
  }
  function segHit(ax, ay, bx, by, cx, cy, dx, dy) {
    const rx = bx - ax, ry = by - ay, sx = dx - cx, sy = dy - cy;
    const den = rx * sy - ry * sx;
    if (Math.abs(den) < 1e-12) return null;
    const t2 = ((cx - ax) * sy - (cy - ay) * sx) / den, u4 = ((cx - ax) * ry - (cy - ay) * rx) / den;
    const eps = 1e-9;
    if (t2 <= eps || t2 >= 1 - eps || u4 <= eps || u4 >= 1 - eps) return null;
    return { t: t2, u: u4 };
  }
  var Mesh = class {
    constructor(X, Y, Z2, tri, he) {
      this.X = X;
      this.Y = Y;
      this.Z = Z2;
      this.tri = tri;
      this.he = he;
      this.con = new Uint8Array(he.length);
      this.vmap = new Int32Array(X.length).fill(-1);
      for (let e = 0; e < tri.length; e++) this.vmap[tri[e]] = e;
    }
    orient(a, b, c) {
      const { X, Y } = this;
      return -orient2d(X[a], Y[a], X[b], Y[b], X[c], Y[c]);
    }
    // > 0: counter-clockwise (y up)
    mark(e) {
      this.con[e] = 1;
      const o = this.he[e];
      if (o >= 0) this.con[o] = 1;
    }
    /** Every half-edge leaving vertex v. */
    around(v2) {
      const out = [], start = this.vmap[v2];
      if (start < 0) return out;
      let e = start, open = false;
      do {
        out.push(e);
        const o = this.he[prev(e)];
        if (o < 0) {
          open = true;
          break;
        }
        e = o;
      } while (e !== start);
      if (open) {
        e = start;
        for (; ; ) {
          const o = this.he[e];
          if (o < 0) break;
          e = next(o);
          if (e === start) break;
          out.push(e);
        }
      }
      return out;
    }
    /** Forces the edge a–b in. Returns false when it cannot (it would cross another breakline). */
    constrain(a0, b0) {
      const todo = [[a0, b0]];
      let guard = 0;
      while (todo.length) {
        if (++guard > 1e5) return false;
        const [p, q] = todo.pop();
        if (p === q) continue;
        if (this.vmap[p] < 0 || this.vmap[q] < 0) return false;
        const r = this.walk(p, q);
        if (r === null) return false;
        if (r.edge !== void 0) {
          this.mark(r.edge);
          if (r.rest) todo.push(r.rest);
          continue;
        }
        if (!this.flipOut(p, q, r.crossed)) return false;
        if (r.rest) todo.push(r.rest);
      }
      return true;
    }
    /**
     * From p toward q: the existing edge p–q ({edge}), or p–v along an edge with v on the line
     * ({edge, rest:[v,q]}), or the edges the segment crosses up to q or to a vertex on the line
     * ({crossed, rest}). null when a crossed edge is already a constraint.
     */
    walk(p, q) {
      const { tri, he } = this;
      let first = -1;
      for (const e2 of this.around(p)) {
        const b = tri[next(e2)], c = tri[prev(e2)];
        if (b === q) return { edge: e2 };
        if (c === q) return { edge: prev(e2) };
        const ob = this.side(p, q, b), oc = this.side(p, q, c);
        if (ob === 0 && this.ahead(p, q, b)) return { edge: e2, rest: [b, q] };
        if (oc === 0 && this.ahead(p, q, c)) return { edge: prev(e2), rest: [c, q] };
        if (ob < 0 && oc > 0) {
          first = next(e2);
          break;
        }
      }
      if (first < 0) return null;
      const crossed = [];
      let e = first;
      for (let guard = 0; guard < 1e6; guard++) {
        if (this.con[e]) return null;
        crossed.push(e);
        const o = he[e];
        if (o < 0) return null;
        const v2 = tri[prev(o)];
        if (v2 === q) return { crossed, rest: null };
        const ov = this.side(p, q, v2);
        if (ov === 0) return { crossed, rest: [v2, q], to: v2 };
        e = ov > 0 ? next(o) : prev(o);
      }
      return null;
    }
    /** Which side of p→q v is on (1 left, -1 right), 0 when it is within a hair of the line. */
    side(p, q, v2) {
      const { X, Y } = this;
      const o = this.orient(p, q, v2);
      if (o === 0) return 0;
      const L = Math.hypot(X[q] - X[p], Y[q] - Y[p]);
      if (Math.abs(o) / L < 1e-7 * (1 + L)) return 0;
      return o > 0 ? 1 : -1;
    }
    ahead(p, q, v2) {
      const { X, Y } = this;
      const dx = X[q] - X[p], dy = Y[q] - Y[p];
      const t2 = ((X[v2] - X[p]) * dx + (Y[v2] - Y[p]) * dy) / (dx * dx + dy * dy);
      return t2 > 0 && t2 < 1;
    }
    /** Sloan's flips: swap crossed diagonals until none crosses p–end, then restore Delaunay. */
    flipOut(p, q0, crossed) {
      const { tri } = this;
      let q = q0;
      {
        const last = crossed[crossed.length - 1], o = this.he[last];
        q = tri[prev(o)];
      }
      const queue = crossed.slice(), made = [];
      let guard = 0;
      while (queue.length) {
        if (++guard > 50 * (crossed.length + 10) * (crossed.length + 10)) return false;
        const e = queue.shift();
        if (!this.convex(e)) {
          queue.push(e);
          continue;
        }
        const o = this.he[e], bot = prev(e), top = prev(o);
        for (let i = 0; i < queue.length; i++) {
          if (queue[i] === bot) queue[i] = o;
          else if (queue[i] === top) queue[i] = e;
        }
        const ne2 = this.flip(e);
        const u4 = tri[ne2], v2 = tri[next(ne2)];
        if (u4 !== p && u4 !== q && v2 !== p && v2 !== q && this.crosses(p, q, u4, v2)) queue.push(ne2);
        else made.push(ne2);
      }
      let found = false;
      for (const e of this.around(p)) {
        if (tri[next(e)] === q) {
          this.mark(e);
          found = true;
          break;
        }
        if (tri[prev(e)] === q) {
          this.mark(prev(e));
          found = true;
          break;
        }
      }
      if (!found) return false;
      const stack = [];
      for (const e of made) {
        const o = this.he[e];
        for (const f of [e, next(e), prev(e)]) stack.push([tri[f], tri[next(f)]]);
        if (o >= 0) for (const f of [next(o), prev(o)]) stack.push([tri[f], tri[next(f)]]);
      }
      let n = 0;
      while (stack.length && n++ < 2e5) {
        const [u4, v2] = stack.pop();
        const e = this.findEdge(u4, v2);
        if (e < 0 || this.con[e] || this.he[e] < 0 || !this.illegal(e)) continue;
        const ne2 = this.flip(e), o = this.he[ne2];
        for (const f of [next(ne2), prev(ne2), next(o), prev(o)]) stack.push([tri[f], tri[next(f)]]);
      }
      return true;
    }
    /** Lawson flips over the whole mesh until every edge that is not a constraint is locally Delaunay. */
    legalizeAll() {
      const { tri } = this;
      const stack = [];
      for (let e = 0; e < tri.length; e++) if (this.he[e] > e) stack.push([tri[e], tri[next(e)]]);
      let n = 0;
      while (stack.length && n++ < 50 * tri.length) {
        const [u4, v2] = stack.pop();
        const e = this.findEdge(u4, v2);
        if (e < 0 || this.con[e] || this.he[e] < 0 || !this.illegal(e)) continue;
        const ne2 = this.flip(e), o = this.he[ne2];
        for (const f of [next(ne2), prev(ne2), next(o), prev(o)]) stack.push([tri[f], tri[next(f)]]);
      }
    }
    findEdge(u4, v2) {
      for (const e of this.around(u4)) {
        if (this.tri[next(e)] === v2) return e;
        if (this.tri[prev(e)] === v2) return prev(e);
      }
      return -1;
    }
    crosses(p, q, u4, v2) {
      const a = this.orient(p, q, u4), b = this.orient(p, q, v2), c = this.orient(u4, v2, p), d = this.orient(u4, v2, q);
      return (a > 0 && b < 0 || a < 0 && b > 0) && (c > 0 && d < 0 || c < 0 && d > 0);
    }
    /** The two triangles on e make a strictly convex quadrilateral (so e can be flipped). */
    convex(e) {
      const o = this.he[e];
      if (o < 0) return false;
      const { tri } = this;
      const a = tri[e], b = tri[next(e)], c = tri[prev(e)], d = tri[prev(o)];
      const s1 = this.orient(c, d, a), s2 = this.orient(c, d, b);
      return s1 > 0 && s2 < 0 || s1 < 0 && s2 > 0;
    }
    illegal(e) {
      const o = this.he[e];
      if (o < 0) return false;
      const { tri, X, Y } = this;
      const a = tri[e], b = tri[next(e)], c = tri[prev(e)], d = tri[prev(o)];
      return incircle(X[a], Y[a], X[b], Y[b], X[c], Y[c], X[d], Y[d]) > 0 && this.convex(e);
    }
    /** Flips the diagonal e; returns the new diagonal's half-edge in e's old triangle. */
    flip(e) {
      const { tri, he, con } = this;
      const o = he[e];
      const bot = prev(e), lft = next(e), top = prev(o), rgt = next(o);
      const adjBot = he[bot], adjTop = he[top];
      const cBot = con[bot], cTop = con[top];
      tri[e] = tri[top];
      he[e] = adjTop;
      if (adjTop >= 0) he[adjTop] = e;
      con[e] = cTop;
      tri[o] = tri[bot];
      he[o] = adjBot;
      if (adjBot >= 0) he[adjBot] = o;
      con[o] = cBot;
      he[bot] = top;
      he[top] = bot;
      con[bot] = 0;
      con[top] = 0;
      this.vmap[tri[e]] = e;
      this.vmap[tri[lft]] = lft;
      this.vmap[tri[o]] = o;
      this.vmap[tri[rgt]] = rgt;
      return bot;
    }
    /** Removes outside triangles whose outer edge is longer than maxEdge, working inward. */
    peel(keep, maxEdge) {
      const { tri, he, X, Y, con } = this;
      const len2 = (e) => Math.hypot(X[tri[next(e)]] - X[tri[e]], Y[tri[next(e)]] - Y[tri[e]]);
      const outer = (e) => {
        const o = he[e];
        return o < 0 || !keep[o / 3 | 0];
      };
      const stack = [];
      for (let e = 0; e < tri.length; e++) if (keep[e / 3 | 0] && outer(e)) stack.push(e);
      while (stack.length) {
        const e = stack.pop(), t2 = e / 3 | 0;
        if (!keep[t2] || con[e] || !outer(e) || len2(e) <= maxEdge) continue;
        keep[t2] = 0;
        for (const f of [3 * t2, 3 * t2 + 1, 3 * t2 + 2]) {
          const o = he[f];
          if (o >= 0 && keep[o / 3 | 0]) stack.push(o);
        }
      }
    }
    constrainedPairs() {
      const out = [];
      for (let e = 0; e < this.tri.length; e++) if (this.con[e] && (this.he[e] < 0 || e < this.he[e])) out.push([this.tri[e], this.tri[next(e)]]);
      return out;
    }
  };
  var Surface = class {
    constructor(X, Y, Z2, tris, ox, oy) {
      this.X = X;
      this.Y = Y;
      this.Z = Z2;
      this.tris = tris;
      this.ox = ox;
      this.oy = oy;
      this.nT = tris.length / 3;
      this.constrainedEdges = [];
      this._grid = null;
      this._stats = null;
      this._outline = null;
    }
    /** Vertices used by triangles. */
    usedVertices() {
      const used = new Uint8Array(this.X.length);
      for (const i of this.tris) used[i] = 1;
      return used;
    }
    stats() {
      if (this._stats) return this._stats;
      const { X, Y, Z: Z2, tris, ox, oy } = this;
      const used = this.usedVertices();
      let n = 0, minZ = Infinity, maxZ = -Infinity, sum2 = 0, minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
      for (let i = 0; i < X.length; i++) {
        if (!used[i]) continue;
        n++;
        sum2 += Z2[i];
        if (Z2[i] < minZ) minZ = Z2[i];
        if (Z2[i] > maxZ) maxZ = Z2[i];
        if (X[i] < minX) minX = X[i];
        if (X[i] > maxX) maxX = X[i];
        if (Y[i] < minY) minY = Y[i];
        if (Y[i] > maxY) maxY = Y[i];
      }
      let a2 = 0, a3 = 0;
      for (let t2 = 0; t2 < tris.length; t2 += 3) {
        const a = tris[t2], b = tris[t2 + 1], c = tris[t2 + 2];
        const ux = X[b] - X[a], uy = Y[b] - Y[a], uz = Z2[b] - Z2[a], vx = X[c] - X[a], vy = Y[c] - Y[a], vz = Z2[c] - Z2[a];
        const cx = uy * vz - uz * vy, cy = uz * vx - ux * vz, cz = ux * vy - uy * vx;
        a2 += Math.abs(cz) / 2;
        a3 += Math.hypot(cx, cy, cz) / 2;
      }
      this._stats = { points: n, triangles: this.nT, minZ, maxZ, meanZ: sum2 / n, area2d: a2, area3d: a3, bounds: { minX: minX + ox, minY: minY + oy, maxX: maxX + ox, maxY: maxY + oy } };
      return this._stats;
    }
    get bounds() {
      return this.stats().bounds;
    }
    /** The convex hull of the used vertices, counter-clockwise, in project coordinates. */
    hull() {
      const used = this.usedVertices(), pts = [];
      for (let i = 0; i < this.X.length; i++) if (used[i]) pts.push({ x: this.X[i] + this.ox, y: this.Y[i] + this.oy });
      return convexHull(pts);
    }
    grid() {
      if (this._grid) return this._grid;
      const { X, Y, tris, nT } = this;
      const s = this.stats(), b = { minX: s.bounds.minX - this.ox, minY: s.bounds.minY - this.oy, maxX: s.bounds.maxX - this.ox, maxY: s.bounds.maxY - this.oy };
      const n = Math.max(1, Math.round(Math.sqrt(nT / 2)));
      const w = Math.max(b.maxX - b.minX, 1e-9), h = Math.max(b.maxY - b.minY, 1e-9);
      const nx = Math.max(1, Math.round(n * Math.sqrt(w / h))), ny = Math.max(1, Math.round(n * Math.sqrt(h / w)));
      const cw = w / nx, ch = h / ny;
      const counts = new Int32Array(nx * ny + 1);
      const cells = (t2, f) => {
        const a = tris[3 * t2], c = tris[3 * t2 + 1], d = tris[3 * t2 + 2];
        const x0 = Math.min(X[a], X[c], X[d]), x1 = Math.max(X[a], X[c], X[d]), y0 = Math.min(Y[a], Y[c], Y[d]), y1 = Math.max(Y[a], Y[c], Y[d]);
        const i0 = clampI((x0 - b.minX) / cw, nx), i1 = clampI((x1 - b.minX) / cw, nx), j0 = clampI((y0 - b.minY) / ch, ny), j1 = clampI((y1 - b.minY) / ch, ny);
        for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) f(j * nx + i);
      };
      for (let t2 = 0; t2 < nT; t2++) cells(t2, (k) => counts[k + 1]++);
      for (let k = 1; k < counts.length; k++) counts[k] += counts[k - 1];
      const items = new Int32Array(counts[counts.length - 1]), fill2 = counts.slice(0, -1);
      for (let t2 = 0; t2 < nT; t2++) cells(t2, (k) => {
        items[fill2[k]++] = t2;
      });
      this._grid = { b, nx, ny, cw, ch, start: counts, items };
      return this._grid;
    }
    /** The triangle under (local) x, y and its barycentric weights, or null. */
    locate(lx, ly, tol = 1e-9) {
      const g = this.grid(), { X, Y, tris } = this;
      if (lx < g.b.minX - tol || lx > g.b.maxX + tol || ly < g.b.minY - tol || ly > g.b.maxY + tol) return null;
      const i = clampI((lx - g.b.minX) / g.cw, g.nx), j = clampI((ly - g.b.minY) / g.ch, g.ny), k = j * g.nx + i;
      let best = null, bestMin = -Infinity;
      for (let s = g.start[k]; s < g.start[k + 1]; s++) {
        const t2 = g.items[s], a = tris[3 * t2], b = tris[3 * t2 + 1], c = tris[3 * t2 + 2];
        const d = (Y[b] - Y[c]) * (X[a] - X[c]) + (X[c] - X[b]) * (Y[a] - Y[c]);
        if (d === 0) continue;
        const w1 = ((Y[b] - Y[c]) * (lx - X[c]) + (X[c] - X[b]) * (ly - Y[c])) / d;
        const w2 = ((Y[c] - Y[a]) * (lx - X[c]) + (X[a] - X[c]) * (ly - Y[c])) / d;
        const w3 = 1 - w1 - w2, m = Math.min(w1, w2, w3);
        if (m >= 0) return { t: t2, w: [w1, w2, w3] };
        if (m > bestMin) {
          bestMin = m;
          best = { t: t2, w: [w1, w2, w3] };
        }
      }
      if (best && tol > 0) {
        const t2 = best.t, a = tris[3 * t2], b = tris[3 * t2 + 1], c = tris[3 * t2 + 2];
        const scale2 = Math.max(Math.hypot(X[b] - X[a], Y[b] - Y[a]), Math.hypot(X[c] - X[b], Y[c] - Y[b]), Math.hypot(X[a] - X[c], Y[a] - Y[c]));
        if (-bestMin * scale2 <= tol) {
          const w = best.w.map((v2) => Math.max(0, v2));
          const s = w[0] + w[1] + w[2];
          return { t: t2, w: w.map((v2) => v2 / s) };
        }
      }
      return null;
    }
    elevationAt(x, y, tol = 1e-9) {
      const r = this.locate(x - this.ox, y - this.oy, tol);
      if (!r) return null;
      const { tris, Z: Z2 } = this, t2 = r.t;
      return r.w[0] * Z2[tris[3 * t2]] + r.w[1] * Z2[tris[3 * t2 + 1]] + r.w[2] * Z2[tris[3 * t2 + 2]];
    }
    /** Triangle t's plane: slope (rise/run), downhill direction (radians), gradient. */
    slopeOf(t2) {
      const { X, Y, Z: Z2, tris } = this;
      const a = tris[3 * t2], b = tris[3 * t2 + 1], c = tris[3 * t2 + 2];
      const ux = X[b] - X[a], uy = Y[b] - Y[a], uz = Z2[b] - Z2[a], vx = X[c] - X[a], vy = Y[c] - Y[a], vz = Z2[c] - Z2[a];
      const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz3 = ux * vy - uy * vx;
      const gx = -nx / nz3, gy = -ny / nz3;
      return { slope: Math.hypot(gx, gy), dir: Math.atan2(-gy, -gx), gx, gy };
    }
    slopes() {
      const { X, Y, tris, nT, ox, oy } = this, out = [];
      for (let t2 = 0; t2 < nT; t2++) {
        const a = tris[3 * t2], b = tris[3 * t2 + 1], c = tris[3 * t2 + 2];
        const s = this.slopeOf(t2);
        out.push({ x: (X[a] + X[b] + X[c]) / 3 + ox, y: (Y[a] + Y[b] + Y[c]) / 3 + oy, slope: s.slope, dir: s.dir, size: Math.sqrt(Math.abs((X[b] - X[a]) * (Y[c] - Y[a]) - (Y[b] - Y[a]) * (X[c] - X[a])) / 2) });
      }
      return out;
    }
    /** Contour polylines every `interval` (levels at base + k·interval), joined across triangles. */
    contours(interval, { base = 0, maxLevels = 2e3, keys = false } = {}) {
      if (!(interval > 0)) return [];
      const { X, Y, Z: Z2, tris, ox, oy } = this, s = this.stats();
      const k0 = Math.ceil((s.minZ - base) / interval - 1e-9), k1 = Math.floor((s.maxZ - base) / interval + 1e-9);
      if (k1 - k0 > maxLevels) return null;
      const out = [];
      const eps = interval * 1e-7;
      const tiny = 1e-6 * Math.hypot(s.bounds.maxX - s.bounds.minX, s.bounds.maxY - s.bounds.minY);
      for (let k = k0; k <= k1; k++) {
        const L = base + k * interval;
        const zv = (i) => Math.abs(Z2[i] - L) < eps ? L + eps : Z2[i];
        const segs = [];
        const cross3 = (i, j) => {
          const zi = zv(i), zj = zv(j);
          if (zi > L === zj > L) return null;
          const t2 = (L - zi) / (zj - zi);
          return { k: i < j ? i + "_" + j : j + "_" + i, x: X[i] + (X[j] - X[i]) * t2, y: Y[i] + (Y[j] - Y[i]) * t2, i, j };
        };
        for (let t2 = 0; t2 < tris.length; t2 += 3) {
          const a = tris[t2], b = tris[t2 + 1], c = tris[t2 + 2];
          const za = zv(a), zb = zv(b), zc = zv(c);
          if (za > L && zb > L && zc > L || za < L && zb < L && zc < L) continue;
          const hits = [cross3(a, b), cross3(b, c), cross3(c, a)].filter(Boolean);
          if (hits.length === 2) segs.push(hits);
        }
        for (const line3 of chain(segs)) if (extent(line3.pts) > tiny) out.push({ z: L, pts: line3.pts.map((p) => keys ? { x: p.x + ox, y: p.y + oy, e: [p.i, p.j] } : { x: p.x + ox, y: p.y + oy }), closed: line3.closed });
      }
      return out;
    }
    /** Elevation band pieces: levels ascending [l0, l1, …]; band i is l(i) ≤ z < l(i+1) (below l0 = -1). */
    bands(levels2) {
      const { X, Y, Z: Z2, tris, ox, oy } = this, out = [];
      for (let t2 = 0; t2 < tris.length; t2 += 3) {
        const v2 = [tris[t2], tris[t2 + 1], tris[t2 + 2]].map((i) => [X[i] + ox, Y[i] + oy, Z2[i]]);
        const zmin = Math.min(v2[0][2], v2[1][2], v2[2][2]), zmax = Math.max(v2[0][2], v2[1][2], v2[2][2]);
        let bi = bandIndex(levels2, zmin);
        const bj = bandIndex(levels2, zmax);
        if (bi === bj) {
          out.push({ band: bi, loop: v2.flatMap((p) => [p[0], p[1]]) });
          continue;
        }
        for (; bi <= bj; bi++) {
          let poly = v2;
          if (bi >= 0) poly = clipZ(poly, levels2[bi], 1);
          if (bi + 1 < levels2.length) poly = clipZ(poly, levels2[bi + 1], -1);
          if (poly.length >= 3) out.push({ band: bi, loop: poly.flatMap((p) => [p[0], p[1]]) });
        }
      }
      return out;
    }
    *triangles() {
      const { X, Y, Z: Z2, tris, ox, oy } = this;
      for (let t2 = 0; t2 < tris.length; t2 += 3) {
        const a = tris[t2], b = tris[t2 + 1], c = tris[t2 + 2];
        yield [X[a] + ox, Y[a] + oy, Z2[a], X[b] + ox, Y[b] + oy, Z2[b], X[c] + ox, Y[c] + oy, Z2[c]];
      }
    }
    /** Unique edges as vertex pairs (for drawing the triangles once). */
    edges() {
      const { tris } = this, seen = /* @__PURE__ */ new Set(), out = [];
      for (let t2 = 0; t2 < tris.length; t2 += 3) for (let k = 0; k < 3; k++) {
        const a = tris[t2 + k], b = tris[t2 + (k + 1) % 3], key = a < b ? a * 4294967296 + b : b * 4294967296 + a;
        if (seen.has(key)) continue;
        seen.add(key);
        out.push(a, b);
      }
      return out;
    }
    /**
     * The outer edge(s) of the surface as closed loops (project coordinates). 0.10 PERF.31: integer edge lists instead of 3M string keys
     * (20 to 30 s at 1 M triangles, 7 s in Node), and the answer is kept on the surface (like stats() and the grid) because the plan scene asks
     * for it at every zoom step. The loops are the same, in the same order, as the string-keyed version gave. Do not change the returned arrays.
     */
    outline() {
      if (this._outline) return this._outline;
      const { tris, X, Y, ox, oy } = this, nV = X.length;
      const start = new Int32Array(nV + 1);
      for (let i = 0; i < tris.length; i++) start[tris[i] + 1]++;
      for (let v2 = 0; v2 < nV; v2++) start[v2 + 1] += start[v2];
      const fill2 = start.slice(0, nV), ends = new Int32Array(tris.length), slot = new Int32Array(tris.length);
      for (let t2 = 0; t2 < tris.length; t2 += 3) for (let k = 0; k < 3; k++) {
        const a = tris[t2 + k], b = tris[t2 + (k + 1) % 3], s = fill2[a]++;
        ends[s] = b;
        slot[t2 + k] = s;
      }
      const has2 = (a, b, upTo) => {
        for (let s = start[a]; s < upTo; s++) if (ends[s] === b) return true;
        return false;
      };
      const nextOf = /* @__PURE__ */ new Map();
      for (let t2 = 0; t2 < tris.length; t2 += 3) for (let k = 0; k < 3; k++) {
        const a = tris[t2 + k], b = tris[t2 + (k + 1) % 3], s = slot[t2 + k];
        if (has2(a, b, s)) continue;
        if (has2(b, a, start[b + 1])) continue;
        nextOf.set(a, b);
      }
      const loops = [];
      while (nextOf.size) {
        const [s] = nextOf.keys();
        const loop = [];
        let v2 = s;
        for (let g = 0; g < 1e7 && nextOf.has(v2); g++) {
          loop.push({ x: X[v2] + ox, y: Y[v2] + oy });
          const n = nextOf.get(v2);
          nextOf.delete(v2);
          v2 = n;
        }
        if (loop.length >= 3) loops.push(loop);
      }
      return this._outline = loops;
    }
    /**
     * 0.13 PERF.79: the same vertices and faces as toFaces(), as two typed arrays (no object per point, no array per triangle: at 5,000,000 points those are
     * 5 million objects and 10 million small arrays). pos = x, y, z of each used vertex (project coordinates, Float64), idx = three vertex numbers per triangle (Uint32),
     * in the order toFaces() lists them.
     */
    toMesh() {
      const used = this.usedVertices(), map = new Int32Array(this.X.length).fill(-1);
      let n = 0;
      for (let i = 0; i < this.X.length; i++) if (used[i]) map[i] = n++;
      const pos3 = new Float64Array(n * 3), idx = new Uint32Array(this.tris.length);
      for (let i = 0; i < this.X.length; i++) if (map[i] >= 0) {
        const k = map[i] * 3;
        pos3[k] = this.X[i] + this.ox;
        pos3[k + 1] = this.Y[i] + this.oy;
        pos3[k + 2] = this.Z[i];
      }
      for (let t2 = 0; t2 < this.tris.length; t2++) idx[t2] = map[this.tris[t2]];
      return { pos: pos3, idx };
    }
    /** Vertices in project coordinates [{x,y,z}] and faces [[i,j,k]] (for LandXML). */
    toFaces() {
      const used = this.usedVertices(), map = new Int32Array(this.X.length).fill(-1), pts = [];
      for (let i = 0; i < this.X.length; i++) if (used[i]) {
        map[i] = pts.length;
        pts.push({ x: this.X[i] + this.ox, y: this.Y[i] + this.oy, z: this.Z[i] });
      }
      const faces2 = [];
      for (let t2 = 0; t2 < this.tris.length; t2 += 3) faces2.push([map[this.tris[t2]], map[this.tris[t2 + 1]], map[this.tris[t2 + 2]]]);
      return { pts, faces: faces2 };
    }
  };
  function extent(pts) {
    let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
    for (const p of pts) {
      a = Math.min(a, p.x);
      b = Math.min(b, p.y);
      c = Math.max(c, p.x);
      d = Math.max(d, p.y);
    }
    return Math.max(c - a, d - b);
  }
  function clampI(v2, n) {
    const i = Math.floor(v2);
    return i < 0 ? 0 : i >= n ? n - 1 : i;
  }
  function bandIndex(levels2, z) {
    let i = -1;
    while (i + 1 < levels2.length && z >= levels2[i + 1]) i++;
    return i;
  }
  function clipZ(poly, L, sign) {
    const out = [];
    for (let i = 0; i < poly.length; i++) {
      const p = poly[i], q = poly[(i + 1) % poly.length];
      const fp = sign * (p[2] - L), fq = sign * (q[2] - L);
      if (fp >= 0) out.push(p);
      if (fp >= 0 !== fq >= 0) {
        const t2 = fp / (fp - fq);
        out.push([p[0] + (q[0] - p[0]) * t2, p[1] + (q[1] - p[1]) * t2, L]);
      }
    }
    return out;
  }
  function chain(segs) {
    const at = /* @__PURE__ */ new Map();
    segs.forEach((s, i) => {
      for (const h of s) {
        const a = at.get(h.k);
        if (a) a.push(i);
        else at.set(h.k, [i]);
      }
    });
    const used = new Uint8Array(segs.length), out = [];
    const follow = (i, fromKey) => {
      const pts = [];
      let cur = i, k = fromKey;
      for (; ; ) {
        used[cur] = 1;
        const s = segs[cur];
        const nextH = s[0].k === k ? s[1] : s[0];
        pts.push(nextH);
        const list2 = at.get(nextH.k) || [];
        const n = list2.find((j) => !used[j]);
        if (n === void 0) return { pts, end: nextH.k };
        cur = n;
        k = nextH.k;
      }
    };
    for (const [k, list2] of at) {
      if (list2.length !== 1 || used[list2[0]]) continue;
      const s = segs[list2[0]], startH = s[0].k === k ? s[0] : s[1];
      const r = follow(list2[0], k);
      out.push({ pts: [startH, ...r.pts], closed: false });
    }
    for (let i = 0; i < segs.length; i++) {
      if (used[i]) continue;
      const s = segs[i];
      const r = follow(i, s[0].k);
      out.push({ pts: [s[0], ...r.pts], closed: true });
    }
    return out;
  }
  function convexHull(pts) {
    const p = pts.slice().sort((a, b) => a.x - b.x || a.y - b.y);
    if (p.length < 3) return p;
    const cr = (o, a, b) => (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
    const lo = [], hi = [];
    for (const q of p) {
      while (lo.length >= 2 && cr(lo[lo.length - 2], lo[lo.length - 1], q) <= 0) lo.pop();
      lo.push(q);
    }
    for (let i = p.length - 1; i >= 0; i--) {
      const q = p[i];
      while (hi.length >= 2 && cr(hi[hi.length - 2], hi[hi.length - 1], q) <= 0) hi.pop();
      hi.push(q);
    }
    lo.pop();
    hi.pop();
    return lo.concat(hi);
  }
  function polyArea(pts) {
    let a = 0;
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i], q = pts[(i + 1) % pts.length];
      a += p.x * q.y - q.x * p.y;
    }
    return a / 2;
  }
  function ccw(pts) {
    return polyArea(pts) < 0 ? pts.slice().reverse() : pts.slice();
  }
  function pointInPoly(x, y, pts) {
    let inside4 = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const a = pts[i], b = pts[j];
      if (a.y > y !== b.y > y && x < (b.x - a.x) * (y - a.y) / (b.y - a.y) + a.x) inside4 = !inside4;
    }
    return inside4;
  }
  function clipConvex(subject, clip) {
    let out = subject;
    for (let i = 0; i < clip.length && out.length; i++) {
      const a = clip[i], b = clip[(i + 1) % clip.length];
      const inside4 = (p) => (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x) >= -1e-9;
      const inp = out;
      out = [];
      for (let k = 0; k < inp.length; k++) {
        const p = inp[k], q = inp[(k + 1) % inp.length];
        const ip = inside4(p), iq = inside4(q);
        if (ip) out.push(p);
        if (ip !== iq) {
          const dx = q.x - p.x, dy = q.y - p.y, ex = b.x - a.x, ey = b.y - a.y;
          const t2 = ((a.x - p.x) * ey - (a.y - p.y) * ex) / (dx * ey - dy * ex);
          out.push({ x: p.x + dx * t2, y: p.y + dy * t2 });
        }
      }
    }
    return out.filter((p, i) => {
      const q = out[(i + 1) % out.length];
      return Math.hypot(p.x - q.x, p.y - q.y) > 1e-9;
    });
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/profile.js
  function sampleSurface(surface, alignment, { step } = {}) {
    if (!surface || !(alignment == null ? void 0 : alignment.ok)) return [];
    const st = step > 0 ? step : Math.max(0.5, alignment.length / 1e3);
    const stas = /* @__PURE__ */ new Set();
    for (let s = alignment.start; s < alignment.end; s += st) stas.add(Number(s.toFixed(6)));
    stas.add(alignment.end);
    for (const k of alignment.keyStations()) stas.add(k.sta);
    return [...stas].sort((a, b) => a - b).map((sta) => {
      const p = alignment.pointAt(sta);
      return { sta, z: surface.elevationAt(p.x, p.y, 1e-6) };
    });
  }
  function buildProfile(pvisIn) {
    const errors = [];
    const pvis = (pvisIn || []).filter((p) => Number.isFinite(p.sta) && Number.isFinite(p.z)).map((p) => __spreadValues({}, p)).sort((a, b) => a.sta - b.sta);
    for (let i = 1; i < pvis.length; i++) if (pvis[i].sta - pvis[i - 1].sta < 1e-6) errors.push(t("prof.err.two", { sta: pvis[i].sta }));
    const grades = [];
    for (let i = 0; i + 1 < pvis.length; i++) grades.push({ from: pvis[i].sta, to: pvis[i + 1].sta, g: (pvis[i + 1].z - pvis[i].z) / (pvis[i + 1].sta - pvis[i].sta) });
    const curves = [];
    for (let i = 1; i + 1 < pvis.length; i++) {
      const v2 = pvis[i], g1 = grades[i - 1].g, g2 = grades[i].g, A = (g2 - g1) * 100;
      let L = Number(v2.L) || 0;
      if (!L && Number(v2.K) > 0) L = Number(v2.K) * Math.abs(A);
      const R2 = Number(v2.R) > 0 ? Number(v2.R) : 0;
      if (R2 > 0 && Math.abs(A) >= 1e-9) {
        const th1 = Math.atan(g1), th2 = Math.atan(g2), T = R2 * Math.tan(Math.abs(th2 - th1) / 2);
        const bvc2 = v2.sta - T * Math.cos(th1), evc2 = v2.sta + T * Math.cos(th2);
        L = evc2 - bvc2;
        v2.L = L;
        const sag = g2 > g1, zBvc = v2.z - g1 * (v2.sta - bvc2), zEvc = v2.z + g2 * (evc2 - v2.sta);
        const cx = bvc2 + (sag ? -1 : 1) * R2 * Math.sin(th1), cz = zBvc + (sag ? 1 : -1) * R2 * Math.cos(th1);
        const c2 = { i, pvi: v2.sta, zPvi: v2.z, bvc: bvc2, evc: evc2, L, R: R2, T, circ: true, cx, cz, sg: sag ? -1 : 1, g1, g2, A, K: L / Math.abs(A), zBvc, zEvc, kind: sag ? "sag" : "crest" };
        if (g1 * g2 < 0 && cx > bvc2 && cx < evc2) {
          const pt = { sta: cx, z: sag ? cz - R2 : cz + R2 };
          if (sag) c2.low = pt;
          else c2.high = pt;
        }
        curves.push(c2);
        continue;
      }
      v2.L = L;
      if (L <= 0 || Math.abs(A) < 1e-9) continue;
      const bvc = v2.sta - L / 2, evc = v2.sta + L / 2;
      const c = { i, pvi: v2.sta, zPvi: v2.z, bvc, evc, L, g1, g2, A, K: L / Math.abs(A), zBvc: v2.z - g1 * L / 2, zEvc: v2.z + g2 * L / 2, kind: g2 < g1 ? "crest" : "sag" };
      if (g1 * g2 < 0) {
        const x = -g1 * L / (g2 - g1);
        const pt = { sta: bvc + x, z: c.zBvc + g1 * x + (g2 - g1) * x * x / (2 * L) };
        if (c.kind === "crest") c.high = pt;
        else c.low = pt;
      }
      curves.push(c);
    }
    for (let k = 0; k < curves.length; k++) {
      const c = curves[k], prevEnd = k ? curves[k - 1].evc : pvis[0].sta;
      const left = pvis[c.i - 1].sta, right = pvis[c.i + 1].sta;
      if (c.bvc < left - 1e-9 || c.bvc < prevEnd - 1e-9) errors.push(t("prof.err.before", { pvi: c.i + 1, len: c.L.toFixed(2) }));
      if (c.evc > right + 1e-9) errors.push(t("prof.err.past", { pvi: c.i + 1, len: c.L.toFixed(2) }));
    }
    return new Profile(pvis, grades, curves, errors);
  }
  var circleZ = (c, sta) => c.cz + c.sg * Math.sqrt(Math.max(0, c.R * c.R - __pow(sta - c.cx, 2)));
  var Profile = class {
    constructor(pvis, grades, curves, errors) {
      this.pvis = pvis;
      this.grades = grades;
      this.curves = curves;
      this.errors = errors;
      this.start = pvis.length ? pvis[0].sta : 0;
      this.end = pvis.length ? pvis[pvis.length - 1].sta : 0;
    }
    get ok() {
      return this.pvis.length >= 2 && !this.errors.length;
    }
    elevationAt(sta) {
      const P4 = this.pvis;
      if (P4.length < 2 || sta < this.start - 1e-9 || sta > this.end + 1e-9) return null;
      for (const c of this.curves) if (sta >= c.bvc && sta <= c.evc) {
        if (c.circ) return circleZ(c, sta);
        const x = sta - c.bvc;
        return c.zBvc + c.g1 * x + (c.g2 - c.g1) * x * x / (2 * c.L);
      }
      for (let i = 0; i + 1 < P4.length; i++) if (sta <= P4[i + 1].sta + 1e-9) return P4[i].z + this.grades[i].g * (sta - P4[i].sta);
      return null;
    }
    gradeAt(sta) {
      for (const c of this.curves) if (sta >= c.bvc && sta <= c.evc) return c.circ ? -(sta - c.cx) / (circleZ(c, sta) - c.cz) : c.g1 + (c.g2 - c.g1) * (sta - c.bvc) / c.L;
      for (const g of this.grades) if (sta <= g.to + 1e-9) return g.g;
      return null;
    }
    /** Stations to draw at: every step plus curve ends and PVIs. */
    sample(step) {
      const s = new Set(this.pvis.map((p) => p.sta));
      for (const c of this.curves) {
        const n = Math.max(8, Math.ceil(c.L / (step || c.L / 32)));
        for (let k = 0; k <= n; k++) s.add(c.bvc + c.L * k / n);
      }
      return [...s].sort((a, b) => a - b).map((sta) => ({ sta, z: this.elevationAt(sta) }));
    }
  };

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/lencalc.js
  var MINUS = /* @__PURE__ */ new Set(["-", "\u2212", "\u2013"]);
  var OPS = /* @__PURE__ */ new Set(["+", "*", "/", "(", ")", "\xD7", "\xF7", ...MINUS]);
  var FUNCS = Object.assign(/* @__PURE__ */ Object.create(null), {
    abs: Math.abs,
    round: (x) => x < 0 ? -Math.floor(-x + 0.5) : Math.floor(x + 0.5),
    ceil: (x) => Math.ceil(x - 1e-9 * Math.max(1, Math.abs(x))),
    floor: (x) => Math.floor(x + 1e-9 * Math.max(1, Math.abs(x)))
  });
  var CALC_ERRORS = Object.freeze(["char", "end", "paren", "extra", "length", "divide", "deep", "long", "area", "ratio", "function", "number"]);

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/unit-table.js
  var KINDS = Object.freeze(["length", "area", "volume", "mass", "temperature", "angle", "slope"]);
  var BASE = Object.freeze({ length: "m", area: "m2", volume: "m3", mass: "kg", temperature: "kelvin", angle: "rad", slope: "riserun" });
  var ROWS = [
    // ---- length (metre) ----
    ["nm", "length", "nm", 1, 1e9, { dec: 0, ins: 12, sys: "metric", marks: ["nanometre", "nanometres", "nanometer", "nanometers"], src: "SI prefix nano 10^-9 (SI Brochure, 9th ed.)" }],
    ["um", "length", "\xB5m", 1, 1e6, { on: true, dec: 1, ins: 13, sys: "metric", marks: ["\u03BCm", "um", "micron", "microns", "micrometre", "micrometres", "micrometer", "micrometers"], src: "SI prefix micro 10^-6" }],
    ["mm", "length", "mm", 1, 1e3, { on: true, dec: 1, ins: 4, sys: "metric", marks: ["millimetre", "millimetres", "millimeter", "millimeters"], src: "SI prefix milli 10^-3" }],
    ["cm", "length", "cm", 1, 100, { on: true, dec: 2, ins: 5, sys: "metric", marks: ["centimetre", "centimetres", "centimeter", "centimeters"], src: "SI prefix centi 10^-2" }],
    ["dm", "length", "dm", 1, 10, { dec: 2, ins: 14, sys: "metric", marks: ["decimetre", "decimetres", "decimeter", "decimeters"], src: "SI prefix deci 10^-1" }],
    ["m", "length", "m", 1, 1, { on: true, dec: 3, ins: 6, sys: "metric", marks: ["metre", "metres", "meter", "meters"], src: "SI base unit" }],
    ["dam", "length", "dam", 10, 1, { dec: 3, ins: 15, sys: "metric", marks: ["decametre", "decametres", "decameter", "decameters"], src: "SI prefix deca 10^1" }],
    ["hm", "length", "hm", 100, 1, { dec: 3, ins: 16, sys: "metric", marks: ["hectometre", "hectometres", "hectometer", "hectometers"], src: "SI prefix hecto 10^2" }],
    ["km", "length", "km", 1e3, 1, { on: true, dec: 3, ins: 7, sys: "metric", marks: ["kilometre", "kilometres", "kilometer", "kilometers"], src: "SI prefix kilo 10^3" }],
    ["mil", "length", "mil", 254, 1e7, { on: true, dec: 1, ins: 9, sys: "imperial", marks: ["mils", "thou"], src: "1/1000 in" }],
    ["in", "length", "in", 254, 1e4, { on: true, dec: 3, ins: 1, sys: "imperial", marks: ['"', "inch", "inches"], src: "25.4 mm exactly (International Yard and Pound Agreement, 1959)" }],
    ["ft", "length", "ft", 3048, 1e4, { on: true, dec: 2, ins: 2, sys: "imperial", marks: ["'", "foot", "feet"], src: "12 in = 0.3048 m (1959)" }],
    ["ft-in", "length", "ft-in", 3048, 1e4, { on: true, dec: 0, sys: "imperial", bare: "in", src: `feet and inches (the international foot): 12'-6 1/2"` }],
    ["usft", "length", "US ft", 1200, 3937, { on: true, dec: 2, ins: 21, sys: "us", marks: ["usft", "ftUS", "ft US", "sft", "US survey ft", "US survey foot", "US survey feet", "survey ft", "survey foot", "survey feet"], src: "1200/3937 m (Mendenhall Order, 1893; kept for surveys, Federal Register 85 FR 62698)" }],
    ["yd", "length", "yd", 9144, 1e4, { on: true, dec: 2, ins: 10, sys: "imperial", marks: ["yard", "yards"], src: "0.9144 m exactly (1959) = 3 ft" }],
    ["rod", "length", "rd", 50292, 1e4, { dec: 2, sys: "imperial", marks: ["rod", "rods", "pole", "perch"], src: "16.5 ft (NIST Handbook 44, 2023, App. C)" }],
    ["link", "length", "li", 201168, 1e6, { dec: 2, sys: "imperial", marks: ["lk", "link", "links"], src: "0.66 ft = 1/100 chain (NIST HB 44 App. C)" }],
    ["chain", "length", "ch", 201168, 1e4, { dec: 2, sys: "imperial", marks: ["chain", "chains"], src: "66 ft = 4 rods (NIST HB 44 App. C)" }],
    ["fur", "length", "fur", 201168, 1e3, { dec: 3, sys: "imperial", marks: ["furlong", "furlongs"], src: "660 ft = 10 chains (NIST HB 44 App. C)" }],
    ["mi", "length", "mi", 1609344, 1e3, { on: true, dec: 3, ins: 3, sys: "imperial", marks: ["mile", "miles"], src: "5280 ft = 1609.344 m" }],
    ["usmi", "length", "US mi", 6336e3, 3937, { dec: 3, ins: 24, sys: "us", marks: ["usmi", "mi US", "US survey mi", "US survey mile", "US survey miles", "survey mi", "survey mile", "survey miles"], src: "5280 US survey ft" }],
    ["nmi", "length", "nmi", 1852, 1, { dec: 3, sys: "nautical", marks: ["NM", "n mile", "nautical mile", "nautical miles"], cs: true, src: "1852 m exactly (International Hydrographic Conference, 1929; NIST SP 811)" }],
    ["fathom", "length", "ftm", 18288, 1e4, { dec: 2, sys: "imperial", marks: ["fathom", "fathoms"], src: "6 ft = 2 yd (NIST HB 44 App. C)" }],
    ["pt", "length", "pt", 254, 72e4, { dec: 1, sys: "any", marks: ["point", "points"], src: "1/72 in (the desktop / PDF point)" }],
    ["pc", "length", "pc", 254, 6e4, { dec: 2, sys: "any", marks: ["pica", "picas"], src: "12 points = 1/6 in" }],
    // ---- area (square metre) ----
    ["mm2", "area", "mm\xB2", 1, 1e6, { dec: 0, sys: "metric", sq: "mm", src: "(10^-3 m)^2" }],
    ["cm2", "area", "cm\xB2", 1, 1e4, { dec: 1, sys: "metric", sq: "cm", src: "(10^-2 m)^2" }],
    ["m2", "area", "m\xB2", 1, 1, { on: true, dec: 2, sys: "metric", sq: "m", marks: ["sqm"], src: "SI derived unit" }],
    ["are", "area", "a", 100, 1, { dec: 2, sys: "metric", marks: ["are", "ares"], src: "100 m\xB2 (SI Brochure, Table 8)" }],
    ["ha", "area", "ha", 1e4, 1, { on: true, dec: 3, sys: "metric", marks: ["hectare", "hectares"], src: "100 a = 10^4 m\xB2 (SI Brochure, Table 8)" }],
    ["km2", "area", "km\xB2", 1e6, 1, { dec: 4, sys: "metric", sq: "km", src: "(10^3 m)^2" }],
    ["in2", "area", "in\xB2", 16129, 25e6, { dec: 1, sys: "imperial", sq: "in", marks: ["sqin"], src: "(0.0254 m)^2 = 0.00064516 m\xB2" }],
    ["ft2", "area", "ft\xB2", 9290304, 1e8, { on: true, dec: 1, sys: "imperial", sq: "ft", marks: ["sqft", "SF", "sf"], src: "(0.3048 m)^2 = 0.09290304 m\xB2" }],
    ["yd2", "area", "yd\xB2", 52257960, 625e5, { on: true, dec: 2, sys: "imperial", sq: "yd", marks: ["sqyd", "SY", "sy"], src: "9 ft\xB2 = 0.83612736 m\xB2" }],
    ["square", "area", "sq", 9290304, 1e6, { on: true, dec: 2, sys: "imperial", marks: ["SQ", "square", "squares"], src: "100 ft\xB2 (roofing)" }],
    ["rood", "area", "ro", 10117141056, 1e7, { dec: 3, sys: "imperial", marks: ["rood", "roods"], src: "1/4 acre = 1210 yd\xB2" }],
    ["acre", "area", "ac", 40468564224, 1e7, { on: true, dec: 3, sys: "imperial", marks: ["acre", "acres"], src: "43 560 ft\xB2 = 10 square chains (international foot)" }],
    ["mi2", "area", "mi\xB2", 2589988110336, 1e6, { dec: 4, sys: "imperial", sq: "mi", marks: ["sqmi"], src: "640 acres = (1609.344 m)^2" }],
    // ---- volume (cubic metre) ----
    ["mm3", "volume", "mm\xB3", 1, 1e9, { dec: 0, sys: "metric", cu: "mm", src: "(10^-3 m)^3" }],
    ["cm3", "volume", "cm\xB3", 1, 1e6, { dec: 1, sys: "metric", cu: "cm", marks: ["cc", "ccm"], src: "(10^-2 m)^3" }],
    ["ml", "volume", "mL", 1, 1e6, { dec: 0, sys: "metric", marks: ["ml", "millilitre", "millilitres", "milliliter", "milliliters"], src: "1 cm\xB3 (CGPM 1964)" }],
    ["l", "volume", "L", 1, 1e3, { on: true, dec: 2, sys: "metric", marks: ["l", "litre", "litres", "liter", "liters"], src: "1 dm\xB3 (CGPM 1964)" }],
    ["m3", "volume", "m\xB3", 1, 1, { on: true, dec: 3, sys: "metric", cu: "m", src: "SI derived unit" }],
    ["in3", "volume", "in\xB3", 2048383, 125e9, { dec: 1, sys: "imperial", cu: "in", src: "(0.0254 m)^3 = 16.387064 cm\xB3" }],
    ["ft3", "volume", "ft\xB3", 3539605824, 125e9, { on: true, dec: 2, sys: "imperial", cu: "ft", marks: ["CF", "cf"], src: "(0.3048 m)^3 = 0.028316846592 m\xB3" }],
    ["yd3", "volume", "yd\xB3", 95569357248, 125e9, { on: true, dec: 2, sys: "imperial", cu: "yd", marks: ["CY", "cy", "cubic yards"], src: "27 ft\xB3 = 0.764554857984 m\xB3" }],
    ["gal", "volume", "US gal", 473176473, 125e9, { on: true, dec: 2, sys: "us", marks: ["gal", "USgal", "gallon", "gallons", "US gallon", "US gallons"], src: "231 in\xB3 (US liquid gallon) = 3.785411784 L" }],
    ["impgal", "volume", "imp gal", 454609, 1e8, { dec: 2, sys: "imperial", marks: ["impgal", "UK gal", "imperial gallon", "imperial gallons"], src: "4.54609 L exactly (UK Weights and Measures Act 1985)" }],
    ["bf", "volume", "FBM", 294967152, 125e9, { dec: 1, sys: "us", marks: ["fbm", "BF", "bf", "bd ft", "bdft", "board foot", "board feet"], src: "144 in\xB3 (1 ft \xD7 1 ft \xD7 1 in)" }],
    ["acft", "volume", "ac-ft", 15418522969344, 125e8, { dec: 3, sys: "us", marks: ["ac ft", "acre-ft", "acre-foot", "acre-feet", "AF", "af"], src: "43 560 ft\xB3 (an acre one foot deep)" }],
    // ---- mass (kilogram) ----
    ["mg", "mass", "mg", 1, 1e6, { dec: 1, sys: "metric", marks: ["milligram", "milligrams"], src: "SI prefix milli of the gram, 10^-6 kg" }],
    ["g", "mass", "g", 1, 1e3, { on: true, dec: 1, sys: "metric", marks: ["gram", "grams", "gm"], src: "1/1000 kg (SI)" }],
    ["kg", "mass", "kg", 1, 1, { on: true, dec: 2, sys: "metric", marks: ["kilogram", "kilograms", "kilo", "kilos", "kgs"], src: "SI base unit" }],
    ["tonne", "mass", "t", 1e3, 1, { on: true, dec: 3, sys: "metric", marks: ["tonne", "tonnes", "metric ton", "metric tons", "mt"], src: "1000 kg (SI Brochure, Table 8)" }],
    ["oz", "mass", "oz", 28349523125, 1e12, { on: true, dec: 2, sys: "imperial", marks: ["ounce", "ounces"], src: "1/16 lb (avoirdupois)" }],
    ["lb", "mass", "lb", 45359237, 1e8, { on: true, dec: 2, sys: "imperial", marks: ["lbs", "pound", "pounds", "#"], src: "0.45359237 kg exactly (International Yard and Pound Agreement, 1959)" }],
    ["ton", "mass", "ton", 90718474, 1e5, { on: true, dec: 3, sys: "us", marks: ["tons", "short ton", "short tons", "US ton", "US tons", "tn"], src: "2000 lb (US short ton, NIST Handbook 44 App. C)" }],
    ["lton", "mass", "long ton", 10160469088, 1e7, { dec: 3, sys: "imperial", marks: ["long ton", "long tons", "UK ton", "UK tons", "imperial ton", "imperial tons"], src: "2240 lb (UK long ton, NIST Handbook 44 App. C)" }],
    // ---- temperature (kelvin; pre = what is added to the value before the scale factor) ----
    ["kelvin", "temperature", "K", 1, 1, { dec: 2, sys: "metric", cs: true, marks: ["kelvin", "kelvins"], src: "SI base unit" }],
    ["degc", "temperature", "\xB0C", 1, 1, { on: true, dec: 1, sys: "metric", pre: 27315 / 100, marks: ["C", "degC", "deg C", "\u2103", "celsius", "centigrade", "degrees C", "degrees celsius"], src: "K \u2212 273.15 (SI Brochure, 9th ed.)" }],
    ["degf", "temperature", "\xB0F", 5, 9, { on: true, dec: 1, sys: "us", pre: 45967 / 100, marks: ["F", "degF", "deg F", "\u2109", "fahrenheit", "degrees F", "degrees fahrenheit"], src: "(\xB0F + 459.67) \xD7 5/9 K" }],
    ["degr", "temperature", "\xB0R", 5, 9, { dec: 1, sys: "us", marks: ["R", "degR", "deg R", "rankine"], src: "5/9 K, zero at absolute zero" }],
    // ---- angle (radian) ----
    ["deg", "angle", "\xB0", 1, 180, { on: true, pi: true, dec: 2, sys: "any", marks: ["deg", "degree", "degrees"], src: "\u03C0/180 rad" }],
    ["dms", "angle", `\xB0'"`, 1, 180, { on: true, pi: true, dec: 0, sys: "any", bare: "deg", src: "degrees, minutes (1/60\xB0) and seconds (1/3600\xB0)" }],
    ["gon", "angle", "gon", 1, 200, { pi: true, dec: 3, sys: "any", marks: ["gons", "grad", "grads", "g", "\u1D4D"], src: "\u03C0/200 rad (ISO 80000-3)" }],
    ["rad", "angle", "rad", 1, 1, { on: true, dec: 4, sys: "any", marks: ["radian", "radians"], src: "SI derived unit" }],
    // ---- slope (rise / run; H:V and rise:run read and write a ratio) ----
    ["pct", "slope", "%", 1, 100, { on: true, dec: 2, sys: "any", src: "rise / run \xD7 100" }],
    ["hv", "slope", "H:V", 1, 1, { on: true, dec: 2, sys: "any", src: "run : rise (3:1 = 3 across for 1 up)" }],
    ["riserun", "slope", "rise:run", 1, 1, { dec: 2, sys: "any", src: "rise : run (1:3, 2:1, a roof pitch 6:12)" }]
  ];
  var UNITS = Object.freeze(ROWS.map(([id, kind, mark, n, d, x]) => {
    var _a, _b;
    return Object.freeze({
      id,
      kind,
      mark,
      n,
      d,
      pi: !!x.pi,
      factor: (x.pi ? Math.PI : 1) * n / d,
      on: !!x.on,
      dec: (_a = x.dec) != null ? _a : 2,
      ins: (_b = x.ins) != null ? _b : null,
      sys: x.sys || "any",
      pre: x.pre || 0,
      bare: x.bare || null,
      src: x.src || "",
      cs: !!x.cs,
      marks: Object.freeze([
        mark,
        ...x.marks || [],
        ...x.sq ? [x.sq + "2", x.sq + "^2", "sq " + x.sq, "sq. " + x.sq, "square " + x.sq] : [],
        ...x.cu ? [x.cu + "3", x.cu + "^3", "cu " + x.cu, "cu. " + x.cu, "cubic " + x.cu] : []
      ])
    });
  }));
  var BY_ID = new Map(UNITS.map((u4) => [u4.id, u4]));
  var EXACT = /* @__PURE__ */ new Map();
  var LOWER = /* @__PURE__ */ new Map();
  for (const u4 of UNITS) {
    for (const m of u4.marks) {
      const k = u4.kind + "|" + norm(m);
      if (!EXACT.has(k)) EXACT.set(k, u4.id);
      const lk = k.toLowerCase();
      if (!LOWER.has(lk)) LOWER.set(lk, /* @__PURE__ */ new Set());
      LOWER.get(lk).add(u4.id);
    }
  }
  function norm(m) {
    return String(m).replace(/\s+/g, " ").replace(/\s*\.$/, "").trim();
  }
  var NUM = "(?:\\d+(?:\\.\\d*)?|\\.\\d+)(?:[eE][-+]?\\d+)?";
  var MIXED = new RegExp("^(" + NUM + ")(?:(?:\\s+|\\s*-\\s*)(\\d+)\\s*/\\s*(\\d+))?$|^(\\d+)\\s*/\\s*(\\d+)$");

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/units.js
  var UNITS2 = {
    ft: { key: "ft", get name() {
      return t("units.ft");
    }, short: "ft", area: "sq ft", vol: "cu yd", volPer: 27, staLen: 100, staDec: 2, dec: 2, landxml: "USSurveyFoot" },
    // i18n-ignore: unit symbols and the LandXML unit name
    m: { key: "m", get name() {
      return t("units.m");
    }, short: "m", area: "sq m", vol: "cu m", volPer: 1, staLen: 1e3, staDec: 3, dec: 3, landxml: "meter" }
    // i18n-ignore: unit symbols and the LandXML unit name
  };
  var unitOf = (u4) => UNITS2[u4] || UNITS2.ft;
  var TABLE_ID = Object.freeze({ ft: "usft", m: "m" });
  var M_PER_UNIT = { ft: 1200 / 3937, m: 1 };
  var METRES_PER = { USSurveyFoot: 1200 / 3937, foot: 0.3048, ft: 0.3048, meter: 1, m: 1, metre: 1, millimeter: 1e-3, centimeter: 0.01, kilometer: 1e3 };
  function formatStation(sta, unit3 = "ft", dec) {
    if (!Number.isFinite(sta)) return "";
    const u4 = unitOf(unit3), d = dec != null ? dec : u4.staDec;
    const neg = sta < 0;
    const r = Number(Math.abs(sta).toFixed(d));
    const big2 = Math.floor(r / u4.staLen + 1e-9);
    let rest = r - big2 * u4.staLen;
    if (rest < 0) rest = 0;
    const w = String(u4.staLen).length - 1;
    const restStr = rest.toFixed(d).padStart(w + (d ? d + 1 : 0), "0");
    return (neg ? "-" : "") + big2 + "+" + restStr;
  }
  function fixed(n, d = 2) {
    if (!Number.isFinite(n)) return "";
    const v2 = Math.abs(n) < 0.5 * Math.pow(10, -d) ? 0 : n;
    return v2.toFixed(d);
  }
  function grouped(n, d = 0) {
    if (!Number.isFinite(n)) return "";
    return n.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  var pct = (g, d = 2) => Number.isFinite(g) ? (g * 100 >= 0 ? "+" : "") + fixed(g * 100, d) + "%" : "";
  function bearing(a) {
    let az = (90 - a * 180 / Math.PI) % 360;
    if (az < 0) az += 360;
    let q, ang;
    if (az <= 90) {
      q = ["N", "E"];
      ang = az;
    } else if (az <= 180) {
      q = ["S", "E"];
      ang = 180 - az;
    } else if (az <= 270) {
      q = ["S", "W"];
      ang = az - 180;
    } else {
      q = ["N", "W"];
      ang = 360 - az;
    }
    return q[0] + " " + dms(ang) + " " + q[1];
  }
  function dms(deg) {
    let s = Math.round(Math.abs(deg) * 3600);
    const d = Math.floor(s / 3600);
    s -= d * 3600;
    const m = Math.floor(s / 60);
    s -= m * 60;
    return d + "\xB0" + String(m).padStart(2, "0") + "'" + String(s).padStart(2, "0") + '"';
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/point-table.js
  var BLOCK = 4096;
  var MAX_BLOCK = 2 * BLOCK;

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/points.js
  function groupKey(desc) {
    const w = String(desc || "").trim().split(/\s+/)[0];
    return w ? w.toUpperCase() : "(no description)";
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/point-markers.js
  function markerShape(kind, size) {
    const r = size / 2, segs = [], circles = [];
    let disc = 0;
    const ring = (pts) => pts.forEach((p, i) => {
      const q = pts[(i + 1) % pts.length];
      segs.push([p[0], p[1], q[0], q[1]]);
    });
    const plus = (a) => {
      segs.push([-a, 0, a, 0], [0, -a, 0, a]);
    };
    if (kind === "cross") plus(r);
    else if (kind === "x") segs.push([-r, -r, r, r], [-r, r, r, -r]);
    else if (kind === "circle") circles.push(r);
    else if (kind === "circle-cross") {
      circles.push(r);
      plus(r);
    } else if (kind === "dot") disc = r;
    else if (kind === "square") ring([[-r, -r], [r, -r], [r, r], [-r, r]]);
    else if (kind === "diamond") ring([[0, -r], [r, 0], [0, r], [-r, 0]]);
    else if (kind === "triangle") {
      const h = size * Math.sqrt(3) / 2;
      ring([[-r, -h / 3], [r, -h / 3], [0, 2 * h / 3]]);
    }
    return { segs, circles, disc };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/dwg/model.js
  var ACI = (() => {
    const t2 = new Uint32Array(256);
    const fixed2 = [0, 16711680, 16776960, 65280, 65535, 255, 16711935, 16777215, 8421504, 12632256];
    for (let i = 0; i < 10; i++) t2[i] = fixed2[i];
    const bright = [1, 0.65, 0.5, 0.3, 0.15];
    for (let i = 10; i < 250; i++) {
      const hue = Math.floor(i / 10) - 1, k = i % 10;
      const v2 = bright[k >> 1], s = k & 1 ? 0.5 : 1;
      const h = hue * 15 / 60, f = h - Math.floor(h), sector = Math.floor(h) % 6;
      const p = v2 * (1 - s), q = v2 * (1 - s * f), u4 = v2 * (1 - s * (1 - f));
      const [r, g, b] = [[v2, u4, p], [q, v2, p], [p, v2, u4], [p, q, v2], [u4, p, v2], [v2, p, q]][sector];
      t2[i] = Math.floor(r * 255) << 16 | Math.floor(g * 255) << 8 | Math.floor(b * 255);
    }
    const greys = [51, 80, 105, 130, 190, 255];
    for (let i = 0; i < 6; i++) t2[250 + i] = greys[i] * 65793;
    return t2;
  })();

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/element-styles.js
  var VIEWS = ["plan", "profile", "section", "view3d"];
  var VIEW_HEAD = { plan: "Plan", profile: "Profile", section: "Cross section", view3d: "3d" };
  var COLUMNS = [
    "layer",
    "color",
    "line type",
    "line weight",
    "point layer",
    "point node symbol",
    "point block symbol",
    "point scale",
    "point rotation",
    "point rotation relative to element",
    "fill on",
    "fill color",
    "fill transparency",
    "shape pattern",
    "text layer",
    "text font",
    "text font height",
    "text font width",
    "text line spacing",
    "text justification",
    "text style",
    "leader layer",
    "leader arrowhead height",
    "leader arrowhead width",
    "leader arrowhead type (closed,open,hollow,dot,none)",
    "leader arrowhead block symbol",
    "leader arrowhead block scale",
    "leader arrowhead block rotation relative to leader",
    "leader margin",
    "leader tail length",
    "leader under first line (on,off)"
  ];
  var D2 = "Default";
  var list = (s) => s.split(";");
  var ABC = (w) => [D2, ..."ABCDE".split("").map((c) => w + " " + c)];
  var only = (...types) => types.map((t2) => [t2, [D2]]);
  var SURF = [D2, "Surface A", "Surface B", "Surface C"];
  var surfaceTypes = (p) => [
    [p + " boundary"],
    [p + " breaklines"],
    [p + " contour depression"],
    [p + " contour major"],
    [p + " contour minor"],
    [p + " contour supplementary"],
    [p + " cross section display", SURF],
    [p + " points"],
    [p + " profile display", SURF],
    [p + " slope arrows"],
    [p + " triangles", SURF]
  ].map(([t2, n]) => [t2, n || [D2]]);
  var CATALOG = [
    ["alignment", [...only("Alignment curve data"), ["Alignment line", ABC("Alignment")], ...only(
      "Alignment PC data",
      "Alignment PC point",
      "Alignment PI data",
      "Alignment PI point",
      "Alignment PI tangent line",
      "Alignment POB data",
      "Alignment POB point",
      "Alignment POE data",
      "Alignment POE point",
      "Alignment PT data",
      "Alignment PT point",
      "Alignment station major tick",
      "Alignment station minor tick",
      "Alignment tangent data"
    ), ["Offset alignment", ABC("Offset Alignment")]]],
    ["section", only(
      "Cross section",
      "Cross section grid elevation",
      "Cross section grid extra data",
      "Cross section grid major",
      "Cross section grid minor",
      "Cross section grid offset",
      "Cross section grid tick",
      "Cross section grid title",
      "Cross section label cross slope",
      "Cross section label point"
    )],
    ["erosion", [
      ["Erosion Line", list("Silt fence;Fiber roll;Diversion berm;Limit of disturbance")],
      ["Erosion Point", list("Inlet protection;Stabilized entrance;Check dam;Sediment trap;Concrete washout")],
      ["Erosion Area", list("Erosion matting;Seeding;Mulch;Stockpile")]
    ]],
    ["linear", [["Linear feature", list("Approach edge;Approach field;Approach rural;Approach urban;Barrier;Barrier bottom face;Barrier mid face;Barrier top face;Base top;Berm toe;Berm top;Binder top;Boundary exterior;Boundary interior;Breakline;Breakline hidden;Concrete crown;Concrete edge;Concrete top;Curb bottom back;Curb bottom face;Curb flowline;Curb lip of gutter;Curb top back;Curb top face;Default;Ditch bottom;Ditch top;DNC;Driveway edge;Gravel crown;Gravel edge;Gravel top;Guardrail;Guardrail post face;Guardrail rail face;Guardrail terminal face;Gutter flowline;Gutter lip;Null;Pad breakline;Pad daylight;Pad edge;Parcel line;Path edge;Pavement breakline;Pavement crown;Pavement edge;Pavement lane;Property line;Ramp edge;Right-of-way line;Right-of-way line type A;Right-of-way line type B;Right-of-way line type C;Road edge;Section line;Section quarter line;Section sixteenth line;Sidewalk back;Sidewalk face;Sidewalk ramp;Sidewalk stairs;Slope cut;Slope fill;Slope hinge;Slope toe;Slope top;Subbase top;Subgrade;Trail edge;Transverse line;Wall;Wall back bottom;Wall back top;Wall coping bottom;Wall coping top;Wall face bottom;Wall face grade line;Wall face top;Wall footing bottom;Wall footing top")]]],
    ["ownership", [
      ["Ownership parcel", ["Parcel line"]],
      ["Ownership property", ["Property line"]],
      ["Ownership right-of-way", list("Right-of-way line;Right-of-way line type A;Right-of-way line type B;Right-of-way line type C")],
      ["Ownership sections", list("Section line;Section quarter line;Section sixteenth line")],
      ["Ownership easement", list("Easement permanent line;Easement temporary line;Easement construction line;Easement utility line")]
    ]],
    ["component", [["Template Component", list("Barrier block;Barrier concrete;Barrier noisewall;Base;Base type A;Base type B;Base type C;Binder course;Cement stabilized soil;Concrete;Curb;Curb asphalt;Curb concrete;Cut;Default;DNC component;Embankment borrow;Embankment fill;Excavation;Fill;Gutter concrete;Null component;Pavement filling;Pavement milling;Piles sheet;Removal base;Removal pavement;Removal structure;Removal subbase;Removal topsoil;RipRap;Rock cut;Sidewalk concrete;Sidewalk hma;Slope armor;Slope paving;Structural backfill;Structural base;Structural concrete;Structural excavation;Structural steel;Subbase;Subbase type A;Subbase type B;Subbase type C;Surface course;Surface course concrete;Surface course hma;Unsuitable;Wall;Wall base;Wall block;Wall concrete;Wall coping;Wall footing")]]],
    ["pad", [["Pad top", list("Default;Pad;Pad top;Pad top gravel;Pad top pavement;Pad top concrete")], ["Pad daylight", list("Default;Pad;Pad daylight;Pad daylight dashed")]]],
    ["points", [
      ...only("Point description", "Point elevation", "Point leader", "Point name"),
      ["Point node", list("As-built point;Boundary point;Control point;Default;DNC point;Survey point")]
    ]],
    ["profile", [
      ...only("Profile curve data", "Profile grid elevation", "Profile grid extra data", "Profile grid major", "Profile grid minor", "Profile grid station", "Profile grid tick"),
      ["Profile line", [...ABC("Alignment"), ...list("Wall top;Wall bottom;Wall grade;Ditch right;Ditch left")]],
      ...only(
        "Profile tangent data",
        "Profile VPC data",
        "Profile VPC point",
        "Profile VPI data",
        "Profile VPI point",
        "Profile VPI tangent line",
        "Profile VPOB data",
        "Profile VPOB point",
        "Profile VPOE data",
        "Profile VPOE point",
        "Profile VPT data",
        "Profile VPT point"
      )
    ]],
    ["surface", surfaceTypes("Surface")],
    ["terrain", surfaceTypes("Terrain")],
    ["labels", only("Label point", "Label slope", "Label station offset", "Label element")]
  ];
  var CATEGORIES = CATALOG.map((c) => c[0]);
  var TYPES = CATALOG.flatMap((c) => c[1].map((t2) => t2[0]));
  var headOf = (side, view, col) => (side === "existing" ? "Existing " : "") + VIEW_HEAD[view] + " " + col;
  var COLS = ["design", "existing"].flatMap((side) => VIEWS.flatMap((view) => COLUMNS.map((col) => ({ side, view, col, head: headOf(side, view, col) }))));
  var CSV_HEAD = ["Element type", "Name", ...COLS.map((c) => c.head)];

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/element-scene.js
  var PX_MM = 96 / 25.4;

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/scene.js
  var LAYERS = [
    { name: "C-TOPO-MINR", token: "minor", aci: 8, get label() {
      return t("scene.layer.minr");
    } },
    { name: "C-TOPO-MAJR", token: "major", aci: 7, get label() {
      return t("scene.layer.majr");
    } },
    { name: "C-TOPO-TEXT", token: "major", aci: 7, get label() {
      return t("scene.layer.topotext");
    } },
    { name: "C-TOPO-TINN", token: "tin", aci: 8, get label() {
      return t("scene.layer.tin");
    } },
    { name: "C-TOPO-BRKL", token: "orange", aci: 30, get label() {
      return t("scene.layer.brkl");
    } },
    { name: "C-TOPO-BNDY", token: "ink2", aci: 7, get label() {
      return t("scene.layer.bndy");
    } },
    { name: "C-TOPO-SLOP", token: "cyan", aci: 4, get label() {
      return t("scene.layer.slop");
    } },
    { name: "V-NODE", token: "green", aci: 3, get label() {
      return t("scene.layer.node");
    } },
    { name: "V-NODE-TEXT", token: "green", aci: 3, get label() {
      return t("scene.layer.nodetext");
    } },
    { name: "V-NODE-LINE", token: "green", aci: 3, get label() {
      return t("scene.layer.figure");
    } },
    // 0.4 V16 lines from line codes (codes-ui.js)
    { name: "C-ROAD-CNTR", token: "red", aci: 1, get label() {
      return t("scene.layer.cntr");
    } },
    { name: "C-ROAD-STAN", token: "red", aci: 1, get label() {
      return t("scene.layer.stan");
    } },
    { name: "C-ROAD-CORR", token: "ochre", aci: 2, get label() {
      return t("scene.layer.corr");
    } },
    { name: "C-ROAD-SCTN", token: "ink2", aci: 8, get label() {
      return t("scene.layer.sctn");
    } },
    // 0.4 V13 sample lines (sections-ui.js adds them)
    { name: "C-GRAD-PADS", token: "blue", aci: 5, get label() {
      return t("scene.layer.pads");
    } },
    { name: "C-GRAD-DAYL", token: "magenta", aci: 6, get label() {
      return t("scene.layer.dayl");
    } },
    { name: "C-GRAD-SLOP", token: "magenta", aci: 6, get label() {
      return t("scene.layer.gradslop");
    } },
    { name: "C-GRAD-FEAT", token: "green", aci: 3, get label() {
      return t("scene.layer.feat");
    } },
    { name: "C-GRAD-CONS", token: "#7b3fb8", aci: 200, get label() {
      return t("scene.layer.cons");
    } },
    // 0.13 FX.800 construction elements (features-ui.js adds them, dashed; left out of sheets and exports unless asked)
    { name: "C-ROAD-SWPT", token: "orange", aci: 30, get label() {
      return t("scene.layer.swpt");
    } },
    // 0.6 WL.28 swept paths (swept-ui.js adds them)   // 0.4 V14 feature lines (features-ui.js adds them)
    { name: "V-PROP", token: "ink2", aci: 7, get label() {
      return t("scene.layer.prop");
    } },
    // 0.4 V21 parcels (parcels-ui.js adds them)
    { name: "V-PROP-TEXT", token: "ink2", aci: 7, get label() {
      return t("scene.layer.proptext");
    } },
    { name: "V-PROP-TABL", token: "ink2", aci: 7, get label() {
      return t("scene.layer.proptable");
    } },
    // 0.15 MW.835: parcel and course tables (plan-tables-ui.js)
    { name: "V-NODE-TABL", token: "green", aci: 3, get label() {
      return t("scene.layer.nodetable");
    } },
    // 0.15 MW.835: point tables
    { name: "A-MASS", token: "ink2", aci: 7, get label() {
      return t("scene.layer.mass");
    } },
    // 0.7 LC.1 building masses (massing-ui.js adds them)
    { name: "A-MASS-ENVL", token: "orange", aci: 30, get label() {
      return t("scene.layer.massenvl");
    } },
    // 0.7 LC.1 M3 the setback envelope
    { name: "A-MASS-TEXT", token: "ink2", aci: 7, get label() {
      return t("scene.layer.masstext");
    } },
    { name: "C-STRM-PIPE", token: "blue", aci: 5, get label() {
      return t("scene.layer.pipe");
    } },
    { name: "C-STRM-STRC", token: "blue", aci: 5, get label() {
      return t("scene.layer.strc");
    } },
    { name: "C-STRM-TEXT", token: "blue", aci: 5, get label() {
      return t("scene.layer.strmtext");
    } },
    { name: "C-STRM-PROB", token: "red", aci: 1, get label() {
      return t("scene.layer.prob");
    } }
  ];
  function eachPoint(it, fn) {
    var _a;
    const t2 = it.table, skip = it.skip;
    let i = 0;
    for (const b of t2.blocks) for (let k = 0; k < b.n; k++, i++) {
      if (skip && skip[i]) continue;
      const o = b.irr && b.irr.get(k);
      if (o) {
        fn(o.x, o.y, (_a = o.z) != null ? _a : 0);
        continue;
      }
      const z = b.z[k];
      fn(b.x[k], b.y[k], z !== z ? 0 : z);
    }
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/sides.js
  if (!LAYERS.some((l) => l.name === "C-GRAD-WALL")) LAYERS.push({ name: "C-GRAD-WALL", token: "major", aci: 7, get label() {
    return t("scene.layer.gradwall");
  } });
  function wallRuns(rays) {
    const runs = [];
    let cur = null;
    for (const r of rays) {
      if (r.kind !== "wall") {
        cur = null;
        continue;
      }
      if (!cur) runs.push(cur = { k: [], pts: [] });
      if (!cur.k.includes(r.k)) cur.k.push(r.k);
      const zPad = r.z0, zGround = r.z;
      cur.pts.push({ x: r.x0, y: r.y0, ox: r.x, oy: r.y, zPad, zGround, top: Math.max(zPad, zGround), bottom: Math.min(zPad, zGround), h: Math.abs(zPad - zGround) });
    }
    if (runs.length > 1 && rays.length && rays[0].kind === "wall" && rays[rays.length - 1].kind === "wall") {
      const first = runs.shift(), last = runs[runs.length - 1];
      last.pts.push(...first.pts);
      for (const k of first.k) if (!last.k.includes(k)) last.k.push(k);
    } else if (runs.length === 1 && rays.every((r) => r.kind === "wall")) runs[0].closed = true;
    return runs;
  }
  function wallQuantities(walls) {
    let length = 0, faceArea = 0, maxH = 0;
    for (const w of walls || []) {
      const P4 = w.pts, n = P4.length, m = w.closed ? n : n - 1;
      for (let i = 0; i < m; i++) {
        const a = P4[i], b = P4[(i + 1) % n], l = Math.hypot(b.x - a.x, b.y - a.y);
        length += l;
        faceArea += l * (a.h + b.h) / 2;
      }
      for (const p of P4) maxH = Math.max(maxH, p.h);
    }
    return { n: (walls || []).length, length, faceArea, maxH, avgH: length > 0 ? faceArea / length : 0 };
  }
  function sideWarnings(dl, pad) {
    var _a, _b;
    const S = pad.sides, out = [], u4 = (S == null ? void 0 : S.u) || "ft", name = pad.name || t("scene.pad.default"), ref = (_a = pad.id) != null ? _a : null;
    if (!S) return out;
    for (const w of dl.walls || []) {
      const h = Math.max(0, ...w.pts.map((p) => p.h));
      const vars = { name, h: h.toFixed(2), limit: S.wallLimit.toFixed(2), u: u4 };
      if (h > S.wallLimit + 1e-9) out.push({ code: "grade.wall.tall", text: t("sides.w.tall", vars), hard: false, severity: "warning", msg: { key: "sides.w.tall", vars }, ref, about: pad.about || null, k: w.k, h, limit: S.wallLimit });
    }
    if (S.maxSlope > 0) {
      const steep = /* @__PURE__ */ new Map();
      for (const r of dl.rays) {
        if (r.kind !== "cut" && r.kind !== "fill" || !(r.k >= 0) || !(r.d > 1e-6)) continue;
        const e = (_b = S.edges) == null ? void 0 : _b[r.k], H = r.kind === "cut" ? (e == null ? void 0 : e.cut) || Number(pad.cut) : (e == null ? void 0 : e.fill) || Number(pad.fill);
        if (H < S.maxSlope - 1e-9 && !steep.has(r.k + r.kind)) steep.set(r.k + r.kind, { k: r.k, kind: r.kind, H });
      }
      for (const s of steep.values()) {
        const vars = { name, side: s.k + 1, h: s.H.toFixed(2), max: S.maxSlope.toFixed(2) };
        out.push({ code: "grade.slope.steep", text: t("sides.w.steep." + s.kind, vars), hard: false, severity: "warning", msg: { key: "sides.w.steep." + s.kind, vars }, ref, about: pad.about || null, k: [s.k], kind: s.kind, H: s.H, limit: S.maxSlope });
      }
    }
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/grading.js
  function daylightPad(surface, pad, { spacing, fanStep = Math.PI / 18, maxDist } = {}) {
    const problems = [];
    const kept = pad.pts.map((p, k) => __spreadProps(__spreadValues({}, p), { _k: k })).filter((p, i, a) => i === 0 || Math.hypot(p.x - a[i - 1].x, p.y - a[i - 1].y) > 1e-9);
    const rev = polyArea(kept) < 0;
    const poly = ccw(kept);
    if (poly.length > 2 && Math.hypot(poly[0].x - poly[poly.length - 1].x, poly[0].y - poly[poly.length - 1].y) < 1e-9) poly.pop();
    if (poly.length >= 4 && selfCrosses(poly)) return { rays: [], daylight: [], problems: [t("grade.err.cross")], poly };
    if (poly.length < 3 || Math.abs(polyArea(poly)) < 1e-9) return { rays: [], daylight: [], problems: [t("grade.err.three")], poly };
    const cut = Number(pad.cut), fill2 = Number(pad.fill), z = Number(pad.z);
    const zv = (p) => Number.isFinite(p.z) ? p.z : z;
    if (!(cut > 0) || !(fill2 > 0)) return { rays: [], daylight: [], problems: [t("grade.err.slopes")], poly };
    const S = pad.sides || null, wallT = Number(S == null ? void 0 : S.wallT) > 0 ? Number(S.wallT) : 0;
    const sideOf = (i) => {
      var _a;
      const a = poly[i], b = poly[(i + 1) % poly.length], k = rev ? b._k : a._k, e = ((_a = S == null ? void 0 : S.edges) == null ? void 0 : _a[k]) || null;
      return { k, wall: !!(e == null ? void 0 : e.wall) && wallT > 0, cut: Number(e == null ? void 0 : e.cut) > 0 ? Number(e.cut) : cut, fill: Number(e == null ? void 0 : e.fill) > 0 ? Number(e.fill) : fill2 };
    };
    let size = 0;
    for (const p of poly) for (const q of poly) size = Math.max(size, Math.hypot(p.x - q.x, p.y - q.y));
    const sp = spacing > 0 ? spacing : Math.max(size / 20, 0.5);
    const sb = surface.bounds, far = maxDist || 2 * Math.hypot(sb.maxX - sb.minX, sb.maxY - sb.minY);
    const n = poly.length, rays = [], concave = [];
    const edgeN = (i) => {
      const a = poly[i], b = poly[(i + 1) % n], L = Math.hypot(b.x - a.x, b.y - a.y);
      return { x: (b.y - a.y) / L, y: -(b.x - a.x) / L, L };
    };
    for (let i = 0; i < n; i++) {
      const v2 = poly[i], nIn = edgeN((i - 1 + n) % n), nOut = edgeN(i);
      const sIn = sideOf((i - 1 + n) % n), sOut = sideOf(i);
      const turn = Math.atan2(nIn.x * nOut.y - nIn.y * nOut.x, nIn.x * nOut.x + nIn.y * nOut.y);
      if (sIn.wall && sOut.wall && Math.abs(turn) > 1e-9) {
        const bx = nIn.x + nOut.x, by = nIn.y + nOut.y, L = Math.hypot(bx, by);
        rays.push(wall(v2, bx / L, by / L, wallT / Math.max(0.25, Math.cos(Math.abs(turn) / 2)), zv(v2), sOut.k));
      } else if (turn > 1e-9) {
        const a0 = Math.atan2(nIn.y, nIn.x), k = Math.max(1, Math.ceil(turn / fanStep));
        if (sIn.wall) rays.push(wall(v2, nIn.x, nIn.y, wallT, zv(v2), sIn.k));
        for (let j = sIn.wall ? 1 : 0; j <= (sOut.wall ? k - 1 : k); j++) {
          const a = a0 + turn * j / k;
          rays.push(cast(v2, Math.cos(a), Math.sin(a), 1, zv(v2), j * 2 <= k ? sIn.wall ? sOut : sIn : sOut.wall ? sIn : sOut));
        }
        if (sOut.wall) rays.push(wall(v2, nOut.x, nOut.y, wallT, zv(v2), sOut.k));
      } else if (turn < -1e-9) {
        const bx = nIn.x + nOut.x, by = nIn.y + nOut.y, L = Math.hypot(bx, by);
        rays.push(cast(v2, bx / L, by / L, Math.cos(Math.abs(turn) / 2), zv(v2), sIn.wall ? sOut : sIn));
        concave.push({ i, v: v2, bx: bx / L, by: by / L });
      } else rays.push(sOut.wall || sIn.wall ? wall(v2, nOut.x, nOut.y, wallT, zv(v2), sOut.wall ? sOut.k : sIn.k) : cast(v2, nOut.x, nOut.y, 1, zv(v2), sOut));
      const b = poly[(i + 1) % n], m = Math.max(1, Math.ceil(nOut.L / sp));
      for (let j = 1; j < m; j++) {
        const t2 = j / m, p = { x: v2.x + (b.x - v2.x) * t2, y: v2.y + (b.y - v2.y) * t2 }, ze = zv(v2) + (zv(b) - zv(v2)) * t2;
        const r = sOut.wall ? wall(p, nOut.x, nOut.y, wallT, ze, sOut.k) : cast(p, nOut.x, nOut.y, 1, ze, sOut);
        r.edge = i;
        rays.push(r);
      }
    }
    for (const c of concave) {
      const side = (x, y) => c.bx * (y - c.v.y) - c.by * (x - c.v.x);
      for (let k = rays.length - 1; k >= 0; k--) {
        const r = rays[k];
        if (r.edge !== c.i && r.edge !== (c.i - 1 + n) % n) continue;
        const s0 = side(r.x0, r.y0), s1 = side(r.x, r.y);
        if (s0 > 1e-9 && s1 < -1e-9 || s0 < -1e-9 && s1 > 1e-9) rays.splice(k, 1);
      }
    }
    const bad = rays.filter((r) => r.kind === "off");
    if (bad.length) problems.push(t("grade.off", { n: bad.length }));
    const daylight = rays.map((r) => ({ x: r.x, y: r.y, z: r.z }));
    if (!bad.length && selfCrosses(daylight)) problems.push(t("grade.daycross"));
    const out = { rays, daylight, problems, poly };
    if (S) {
      out.walls = wallRuns(rays);
      out.warnings = sideWarnings(out, pad);
    }
    return out;
    function cast(p0, ux, uy, rate, z0 = z, sd = null) {
      const r = castSlope(surface, p0, ux, uy, z0, sd ? sd.cut : cut, sd ? sd.fill : fill2, { rate, step: Math.max(sp / 4, 0.05), far });
      r.z0 = z0;
      if (sd) r.k = sd.k;
      return r;
    }
    function wall(p0, ux, uy, d, z0, k) {
      const x = p0.x + ux * d, y = p0.y + uy * d, g = surface.elevationAt(x, y, 1e-6);
      return { x0: p0.x, y0: p0.y, x, y, z: g != null ? g : z0, d, kind: g === null ? "off" : "wall", z0, k };
    }
  }
  function castSlope(surface, p0, ux, uy, z, cut, fill2, { rate = 1, step = 0.25, far = 1e4 } = {}) {
    const z0 = surface.elevationAt(p0.x, p0.y, 1e-6);
    if (z0 === null) return { x0: p0.x, y0: p0.y, x: p0.x, y: p0.y, z, d: 0, kind: "off" };
    if (Math.abs(z0 - z) < 1e-9) return { x0: p0.x, y0: p0.y, x: p0.x, y: p0.y, z, d: 0, kind: "flat" };
    const kind = z0 > z ? "cut" : "fill";
    const g = kind === "cut" ? rate / cut : -rate / fill2;
    const f = (d2) => {
      const e = surface.elevationAt(p0.x + ux * d2, p0.y + uy * d2, 1e-6);
      return e === null ? null : z + g * d2 - e;
    };
    const s0 = Math.sign(f(0));
    let a = 0, b = step, fb = f(b);
    while (fb !== null && Math.sign(fb) === s0 && b < far) {
      a = b;
      b += step;
      fb = f(b);
    }
    if (fb === null || b >= far) return { x0: p0.x, y0: p0.y, x: p0.x + ux * a, y: p0.y + uy * a, z: z + g * a, d: a, kind: "off" };
    for (let it = 0; it < 60 && b - a > 1e-7; it++) {
      const m = (a + b) / 2, fm = f(m);
      if (fm !== null && Math.sign(fm) === s0) a = m;
      else b = m;
    }
    const d = (a + b) / 2;
    return { x0: p0.x, y0: p0.y, x: p0.x + ux * d, y: p0.y + uy * d, z: z + g * d, d, kind };
  }
  function padPatch(surf, pad) {
    var _a;
    const dl = daylightPad(surf, pad, pad.options || {});
    if (dl.problems.length || !dl.rays.length) return { problems: dl.problems.length ? dl.problems : [t("grade.none")], region: null, points: [], breaklines: [], info: dl };
    const region = dl.daylight, padZ = Number(pad.z), bl = [], zv = (p) => Number.isFinite(p.z) ? p.z : padZ;
    bl.push({ name: t("grade.bl.edge", { name: pad.name || t("scene.pad.default") }), pts: [...dl.poly, dl.poly[0]].map((p) => ({ x: p.x, y: p.y, z: zv(p) })) });
    bl.push({ name: t("grade.bl.daylight", { name: pad.name || t("scene.pad.default") }), pts: [...region, region[0]].map((p) => ({ x: p.x, y: p.y, z: p.z })) });
    for (const r of dl.rays) if (r.d > 1e-6) bl.push({ name: "slope", pts: [{ x: r.x0, y: r.y0, z: (_a = r.z0) != null ? _a : padZ }, { x: r.x, y: r.y, z: r.z }] });
    return { problems: [], region, points: [], breaklines: bl, info: dl };
  }
  function selfCrosses(pts) {
    const n = pts.length;
    for (let i = 0; i < n; i++) {
      const a = pts[i], b = pts[(i + 1) % n];
      for (let j = i + 2; j < n; j++) {
        if (i === 0 && j === n - 1) continue;
        const c = pts[j], d = pts[(j + 1) % n];
        if (properCross(a, b, c, d)) return true;
      }
    }
    return false;
  }
  function properCross(a, b, c, d) {
    const o = (p, q, r) => (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
    const d1 = o(a, b, c), d2 = o(a, b, d), d3 = o(c, d, a), d4 = o(c, d, b);
    return (d1 > 1e-12 && d2 < -1e-12 || d1 < -1e-12 && d2 > 1e-12) && (d3 > 1e-12 && d4 < -1e-12 || d3 < -1e-12 && d4 > 1e-12);
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/superelev.js
  function rateFor(R2, rate) {
    for (const [r, e] of rate) if (R2 >= r) return e;
    return rate.length ? rate[rate.length - 1][1] : null;
  }
  function superPlan(al, { super: sp, nc = 0.02, lane = 12 } = {}) {
    var _a;
    const curves = [], problems = [];
    if (!(al == null ? void 0 : al.ok) || !(sp == null ? void 0 : sp.on)) return { curves, problems };
    const cvs = ((_a = al.curves) == null ? void 0 : _a.length) ? al.curves : al.elements.filter((e) => e.type === "arc").map((e) => ({ r: e.r, ccw: e.ccw, ls1: 0, ls2: 0, ts: e.sta, sc: e.sta, cs: e.sta + e.len, st: e.sta + e.len }));
    cvs.forEach((c, i) => {
      const e = rateFor(c.r, sp.rate);
      if (e === null || !(e > 0)) return;
      const dir = c.ccw ? "left" : "right";
      const full = lane * e / sp.delta;
      const Lr1 = c.ls1 > 0 ? c.ls1 : full, Lr2 = c.ls2 > 0 ? c.ls2 : full;
      const Lt1 = nc / Math.max(e, 1e-9) * Lr1, Lt2 = nc / Math.max(e, 1e-9) * Lr2;
      const st = {};
      if (c.ls1 > 0) {
        st.lc0 = c.ts;
        st.fs0 = c.sc;
      } else {
        st.lc0 = c.ts - 2 * Lr1 / 3;
        st.fs0 = c.ts + Lr1 / 3;
      }
      if (c.ls2 > 0) {
        st.lc1 = c.st;
        st.fs1 = c.cs;
      } else {
        st.lc1 = c.st + 2 * Lr2 / 3;
        st.fs1 = c.st - Lr2 / 3;
      }
      st.nc0 = st.lc0 - Lt1;
      st.nc1 = st.lc1 + Lt2;
      st.rc0 = st.lc0 + Lr1 * Math.min(1, nc / e);
      st.rc1 = st.lc1 - Lr2 * Math.min(1, nc / e);
      if (st.fs1 < st.fs0) problems.push(t("se.short", { n: i + 1, r: +c.r.toFixed(2) }));
      for (const [k, ls] of [[1, c.ls1], [2, c.ls2]]) if (ls > 0 && ls < full - 1e-9) problems.push(t("se.spiral.steep", { n: i + 1, end: k === 1 ? "TS" : "ST", ls: +ls.toFixed(2), need: +full.toFixed(2) }));
      curves.push({ i: i + 1, R: c.r, dir, outside: dir === "right" ? "L" : "R", e, Lr: Lr1, Lt: Lt1, Lr1, Lr2, Lt1, Lt2, pc: c.ts, pt: c.st, spirals: c.ls1 > 0 || c.ls2 > 0, stations: st });
    });
    for (let k = 1; k < curves.length; k++) if (curves[k].stations.nc0 < curves[k - 1].stations.nc1) problems.push(t("se.overlap", { a: curves[k - 1].i, b: curves[k].i }));
    return { curves, problems };
  }
  function outsideAt(c, sta, nc) {
    const s = c.stations, e = c.e;
    const up = (x) => {
      if (x <= s.nc0) return nc;
      if (x <= s.lc0) return nc - nc * (x - s.nc0) / Math.max(c.Lt1, 1e-9);
      return -(e * (x - s.lc0)) / Math.max(c.Lr1, 1e-9);
    };
    const down = (x) => {
      if (x >= s.nc1) return nc;
      if (x >= s.lc1) return nc - nc * (s.nc1 - x) / Math.max(c.Lt2, 1e-9);
      return -(e * (s.lc1 - x)) / Math.max(c.Lr2, 1e-9);
    };
    return Math.max(up(sta), down(sta), -e);
  }
  function slopesAt(plan, sta, nc = 0.02) {
    let L = nc, R2 = nc;
    for (const c of (plan == null ? void 0 : plan.curves) || []) {
      if (sta <= c.stations.nc0 || sta >= c.stations.nc1) continue;
      const o = outsideAt(c, sta, nc);
      const inside4 = Math.max(nc, -o);
      if (c.outside === "L") {
        L = o;
        R2 = inside4;
      } else {
        R2 = o;
        L = inside4;
      }
    }
    return { L, R: R2 };
  }
  function keyStations(plan) {
    const out = [];
    for (const c of (plan == null ? void 0 : plan.curves) || []) for (const v2 of Object.values(c.stations)) out.push(v2);
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/rail-clearance.js
  if (!LAYERS.some((l) => l.name === "C-RAIL-CLRN")) LAYERS.push({ name: "C-RAIL-CLRN", token: "cyan", aci: 4, get label() {
    return t("scene.layer.railclrn");
  } });
  var M_PER_FT = 1200 / 3937;

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/rail.js
  if (!LAYERS.some((l) => l.name === "C-RAIL-TRAK")) LAYERS.push({ name: "C-RAIL-TRAK", token: "major", aci: 7, get label() {
    return t("scene.layer.railtrak");
  } }, { name: "C-RAIL-CNTR", token: "red", aci: 1, get label() {
    return t("scene.layer.railcntr");
  } });
  var RAIL_PROFILES = {
    "60E1": { h: 172, head: 72, foot: 150, web: 16.5, kg: 60.21 },
    "54E1": { h: 159, head: 70, foot: 140, web: 16, kg: 54.77 },
    "49E1": { h: 149, head: 67, foot: 125, web: 14, kg: 49.39 },
    "115RE": { h: 168.3, head: 69.1, foot: 139.7, web: 15.9, kg: 56.9 },
    "136RE": { h: 185.7, head: 74.6, foot: 152.4, web: 17.5, kg: 67.6 }
  };
  var G = 9.81;
  var M_PER_FT2 = 1200 / 3937;
  var MORE_LIMITS = { m: { grade: 12.5, vRadius: 0.35, vLength: 20, radius: 0, elementTime: 1.8, defRate: 55 }, ft: { grade: 10, vRadius: 0.35, vLength: 100, radius: 0, elementTime: 1.8, defRate: 55 } };
  function railDefaults(units = "ft") {
    const m = units === "m";
    return {
      on: true,
      gauge: 1435,
      base: null,
      tracks: 1,
      centres: m ? 4 : 14,
      pivot: "low",
      rail: m ? "60E1" : "115RE",
      pad: 10,
      sleeper: m ? { material: "concrete", length: 2.6, width: 0.28, depth: 0.22, spacing: 0.6 } : { material: "timber", length: 8.5, width: 0.75, depth: 0.583, spacing: 1.625 },
      ballast: m ? { depth: 0.3, shoulder: 0.4, slope: 1.5, crib: 0.03 } : { depth: 1, shoulder: 1, slope: 1.5, crib: 0.1 },
      sub: m ? { depth: 0.2, cess: 0.6, fall: 0.03 } : { depth: 0.5, cess: 2, fall: 0.03 },
      limits: m ? __spreadValues({ cant: 160, deficiency: 130, excess: 110, gradient: 2.25, rate: 55 }, MORE_LIMITS.m) : __spreadValues({ cant: 152, deficiency: 76, excess: 76, gradient: 2.1, rate: 50 }, MORE_LIMITS.ft),
      minSpeed: null,
      std: "none",
      cites: {}
    };
  }
  var fin5 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var baseOf = (rail) => {
    var _a;
    return fin5(rail == null ? void 0 : rail.base) ? rail.base : ((rail == null ? void 0 : rail.gauge) || 1435) + (((_a = RAIL_PROFILES[rail == null ? void 0 : rail.rail]) == null ? void 0 : _a.head) || 72);
  };
  var toM = (v2, units) => units === "m" ? v2 : v2 * M_PER_FT2;
  var toProj = (m, units) => units === "m" ? m : m / M_PER_FT2;
  var mmTo = (v2, units) => units === "m" ? v2 / 1e3 : v2 / 1e3 / M_PER_FT2;
  function equilibriumCant(vKmh, Rm, base = 1500) {
    if (!(vKmh > 0) || !(Rm > 0)) return 0;
    const v2 = vKmh / 3.6;
    return base * v2 * v2 / (G * Rm);
  }
  function rampShape(kind) {
    switch (kind) {
      case "bloss":
        return (u4) => u4 * u4 * (3 - 2 * u4);
      case "helmert":
        return (u4) => u4 <= 0.5 ? 2 * u4 * u4 : 1 - 2 * __pow(1 - u4, 2);
      case "sinehalf":
        return (u4) => (1 - Math.cos(Math.PI * u4)) / 2;
      case "sine":
        return (u4) => u4 - Math.sin(2 * Math.PI * u4) / (2 * Math.PI);
      default:
        return (u4) => u4;
    }
  }
  var RAMP_PEAK = { linear: 1, bloss: 1.5, helmert: 2, sinehalf: Math.PI / 2, sine: 2 };
  var SHAPE_OF = { clothoid: "linear", cubic: "linear", bloss: "bloss", helmert: "helmert", sinehalf: "sinehalf", sine: "sine" };
  var CANT_TYPES = { linear: "LINEARTRANSITION", bloss: "BLOSSCURVE", helmert: "HELMERTCURVE", sinehalf: "COSINECURVE", sine: "SINECURVE" };
  function heights(E, high, pivot) {
    const c = high === "R" ? E : -E;
    if (pivot === "centre") return { L: -c / 2, R: c / 2 };
    if (pivot === "inner") return high === "R" ? { L: 0, R: E } : { L: E, R: 0 };
    return { L: Math.max(0, -c), R: Math.max(0, c) };
  }
  function cantPlan(al, rail, { speed = null, minSpeed = null, units = "m", id = "", name = "", t: t2 = t } = {}) {
    var _a;
    const curves = [], warnings = [], segments2 = [], stations2 = [];
    if (!(al == null ? void 0 : al.ok) || !(rail == null ? void 0 : rail.on)) return { curves, segments: segments2, warnings, stations: stations2 };
    const L = rail.limits || railDefaults(units).limits, base = baseOf(rail), U3 = units === "m" ? "m" : "ft";
    const v2 = speed > 0 ? speed / 3.6 : null;
    const n1 = (x) => String(Math.round(x * 10) / 10), n2 = (x) => String(Math.round(x * 100) / 100);
    const warn = (code, severity, part, vars, extra = {}) => {
      const msg = { key: code, vars: __spreadValues({ name }, vars) };
      warnings.push(__spreadValues({ code, severity, text: t2(code, msg.vars), hard: false, msg, ref: id, about: { kind: "alignment", id }, part }, extra));
    };
    const recs = al.curves || [];
    recs.forEach((c, k) => {
      var _a2;
      const pi = ((_a2 = al.pis) == null ? void 0 : _a2[c.piIndex]) || {}, E = fin5(pi.cant) ? pi.cant : 0, kind = c.tr || "clothoid";
      const dir = c.ccw ? "left" : "right", high = c.ccw ? "R" : "L";
      const Rm = toM(c.r, units), eq = v2 ? equilibriumCant(speed, Rm, base) : null, eqMin = minSpeed > 0 ? equilibriumCant(minSpeed, Rm, base) : null;
      const rec = { i: k + 1, piIndex: c.piIndex, R: c.r, dir, high, cant: E, eq, deficiency: eq === null ? null : eq - E, excess: eqMin === null ? null : E - eqMin, tr: kind, ts: c.ts, sc: c.sc, cs: c.cs, st: c.st, rampIn: null, rampOut: null };
      const part = "pi" + (c.piIndex + 1);
      if (E !== 0) {
        const ramp = (end, on, from, to) => {
          const len2 = to - from, shape = on ? SHAPE_OF[kind] || "linear" : "linear";
          const gradient = len2 > 1e-9 ? Math.abs(E) / toM(len2, units) * RAMP_PEAK[shape] : Infinity;
          return { end, from, to, len: len2, shape, onTransition: on, gradient, rate: v2 ? gradient * v2 : null };
        };
        rec.rampIn = c.ls1 > 0 ? ramp("in", true, c.ts, c.sc) : ramp("in", false, c.ts - toProj(Math.abs(E) / L.gradient, units), c.ts);
        rec.rampOut = c.ls2 > 0 ? ramp("out", true, c.cs, c.st) : ramp("out", false, c.st, c.st + toProj(Math.abs(E) / L.gradient, units));
        for (const r of [rec.rampIn, rec.rampOut]) {
          stations2.push(r.from, r.to);
          if (!r.onTransition) warn("rail.cant.notransition", "warning", part + "-" + r.end, { pi: c.piIndex + 1, cant: n1(E), len: n2(r.len), u: U3, end: r.end === "in" ? "TS" : "ST" });
          if (r.gradient > L.gradient + 1e-9) warn("rail.cant.gradient", "warning", part + "-" + r.end, { pi: c.piIndex + 1, end: r.end === "in" ? "TS" : "ST", g: n2(r.gradient), max: n2(L.gradient) }, { limit: L.gradient, value: r.gradient, unit: "mm/m" });
          if (r.rate !== null && r.rate > L.rate + 1e-9) warn("rail.cant.rate", "warning", part + "-" + r.end, { pi: c.piIndex + 1, end: r.end === "in" ? "TS" : "ST", r: n1(r.rate), max: n1(L.rate) }, { limit: L.rate, value: r.rate, unit: "mm/s" });
        }
      }
      if (Math.abs(E) > L.cant + 1e-9) warn("rail.cant.max", "warning", part, { pi: c.piIndex + 1, cant: n1(E), max: n1(L.cant) }, { limit: L.cant, value: Math.abs(E), unit: "mm" });
      if (rec.deficiency !== null && rec.deficiency > L.deficiency + 1e-9) warn("rail.cant.deficiency", "warning", part, { pi: c.piIndex + 1, d: n1(rec.deficiency), max: n1(L.deficiency), eq: n1(eq), cant: n1(E) }, { limit: L.deficiency, value: rec.deficiency, unit: "mm" });
      if (rec.excess !== null && rec.excess > L.excess + 1e-9) warn("rail.cant.excess", "warning", part, { pi: c.piIndex + 1, x: n1(rec.excess), max: n1(L.excess), eq: n1(eqMin), cant: n1(E) }, { limit: L.excess, value: rec.excess, unit: "mm" });
      curves.push(rec);
    });
    if (!v2 && curves.length) warn("rail.speed.none", "note", "", {});
    for (let k = 1; k < curves.length; k++) {
      const a = curves[k - 1], b = curves[k], aEnd = a.rampOut ? a.rampOut.to : a.st, bStart = b.rampIn ? b.rampIn.from : b.ts;
      if ((a.cant || b.cant) && bStart < aEnd - 1e-9) warn("rail.cant.overlap", "warning", "pi" + (a.piIndex + 1) + "-" + (b.piIndex + 1), { a: a.piIndex + 1, b: b.piIndex + 1 });
    }
    const plan = { curves, segments: segments2, warnings, stations: stations2, pivot: rail.pivot || "low", start: al.start, end: al.end };
    const pieces = [];
    for (const c of curves) {
      if (!c.cant) continue;
      const ri = c.rampIn, ro = c.rampOut;
      pieces.push({ from: ri.from, to: ri.to, shape: ri.shape, e0: 0, e1: c.cant, c }, { from: ri.to, to: ro.from, shape: null, e0: c.cant, e1: c.cant, c }, { from: ro.from, to: ro.to, shape: ro.shape, e0: c.cant, e1: 0, c });
    }
    let at = al.start;
    const seg = (from, to, type, e0, e1, high) => {
      const a = Math.max(from, al.start), b = Math.min(to, al.end);
      if (!(b - a > 1e-9)) return;
      const h0 = heights(e0, high, plan.pivot), h1 = heights(e1, high, plan.pivot);
      segments2.push({ start: a, length: b - a, type, startCant: e0, endCant: e1, startLeft: h0.L, startRight: h0.R, endLeft: h1.L, endRight: h1.R, high });
    };
    for (const p of pieces) {
      const from = Math.max(p.from, at);
      if (from > at + 1e-9) seg(at, from, "CONSTANTCANT", 0, 0, p.c.high);
      if (p.to - from > 1e-9) {
        const g = p.shape ? rampShape(p.shape) : null, val = (s) => g ? p.e0 + (p.e1 - p.e0) * g(Math.min(1, Math.max(0, (s - p.from) / (p.to - p.from)))) : p.e0;
        seg(from, p.to, p.shape ? CANT_TYPES[p.shape] : "CONSTANTCANT", val(from), val(p.to), p.c.high);
      }
      at = Math.max(at, p.to);
    }
    if (al.end > at + 1e-9) seg(at, al.end, "CONSTANTCANT", 0, 0, ((_a = curves[curves.length - 1]) == null ? void 0 : _a.high) || "L");
    return plan;
  }
  function cantAt(plan, sta) {
    for (const s of (plan == null ? void 0 : plan.segments) || []) {
      if (sta < s.start - 1e-9 || sta > s.start + s.length + 1e-9) continue;
      if (s.type === "CONSTANTCANT") return { E: s.startCant, L: s.startLeft, R: s.startRight };
      const shape = Object.keys(CANT_TYPES).find((k) => CANT_TYPES[k] === s.type), g = rampShape(shape);
      const c = plan.curves.find((x) => x.rampIn && sta >= x.rampIn.from - 1e-9 && sta <= x.rampIn.to + 1e-9 && CANT_TYPES[x.rampIn.shape] === s.type) || plan.curves.find((x) => x.rampOut && sta >= x.rampOut.from - 1e-9 && sta <= x.rampOut.to + 1e-9 && CANT_TYPES[x.rampOut.shape] === s.type);
      let E;
      if (c) {
        const inn = c.rampIn && sta >= c.rampIn.from - 1e-9 && sta <= c.rampIn.to + 1e-9, r = inn ? c.rampIn : c.rampOut, u4 = (sta - r.from) / Math.max(r.len, 1e-12);
        E = c.cant * (inn ? g(u4) : 1 - g(u4));
      } else E = s.startCant + (s.endCant - s.startCant) * (sta - s.start) / Math.max(s.length, 1e-12);
      const h = heights(E, s.high, plan.pivot);
      return { E, L: h.L, R: h.R };
    }
    return { E: 0, L: 0, R: 0 };
  }
  function trackShape(rail, { hL = 0, hR = 0 } = {}, units = "m") {
    const mm = (v2) => mmTo(v2, units), P4 = RAIL_PROFILES[rail.rail] || RAIL_PROFILES["60E1"];
    const base = mm(baseOf(rail)), n = rail.tracks || 1, S = rail.sleeper, B2 = rail.ballast, SB = rail.sub;
    const below = mm(P4.h + (rail.pad || 0));
    const slope = (mm(hR) - mm(hL)) / base;
    const tracks = [];
    for (let k = 0; k < n; k++) {
      const c = (k - (n - 1) / 2) * rail.centres;
      const zl = mm(hL), plane = (o) => zl + (o - (c - base / 2)) * slope - below;
      const a = c - S.length / 2, b = c + S.length / 2;
      const lowO = hL <= hR ? c - base / 2 : c + base / 2;
      tracks.push({ c, slope, below, rails: [{ o: c - base / 2, z: mm(hL) }, { o: c + base / 2, z: mm(hR) }], sleeper: [{ o: a, z: plane(a) }, { o: b, z: plane(b) }, { o: b, z: plane(b) - S.depth }, { o: a, z: plane(a) - S.depth }], plane, lowO, under: plane(lowO) - S.depth });
    }
    const z0 = Math.min(...tracks.map((k) => k.under - B2.depth + Math.abs(k.lowO) * SB.fall));
    const sbTop = (o) => z0 - Math.abs(o) * SB.fall;
    const crib = B2.crib || 0;
    const ends = tracks.flatMap((k) => [{ o: k.sleeper[0].o, z: k.sleeper[0].z - crib }, { o: k.sleeper[1].o, z: k.sleeper[1].z - crib }]);
    const topAt0 = () => {
      const on = tracks.find((k) => k.sleeper[0].o <= 1e-9 && k.sleeper[1].o >= -1e-9);
      if (on) return on.plane(0) - crib;
      const l = ends.filter((e) => e.o < 0).sort((p, q) => q.o - p.o)[0], r = ends.filter((e) => e.o > 0).sort((p, q) => p.o - q.o)[0];
      return l && r ? l.z + (r.z - l.z) * (0 - l.o) / (r.o - l.o) : (l || r).z;
    };
    const top = {}, tz = topAt0();
    for (const [side, sx] of [["L", -1], ["R", 1]]) {
      const out = [{ o: 0, z: tz, code: "CL" }];
      const mine = ends.filter((e) => e.o * sx > 1e-9).sort((p, q) => Math.abs(p.o) - Math.abs(q.o));
      mine.forEach((e, i) => out.push({ o: e.o, z: e.z, code: i ? "SLP" + (i + 1) : "SLP" }));
      const last = mine.length ? mine[mine.length - 1] : { o: 0, z: tz };
      const bsh = { o: last.o + sx * B2.shoulder, z: last.z, code: "BSH" };
      const d = Math.max(0, (bsh.z - z0 + Math.abs(bsh.o) * SB.fall) / Math.max(1 / B2.slope - SB.fall, 1e-6));
      const toe = { o: bsh.o + sx * d, z: sbTop(bsh.o + sx * d), code: "BTOE" };
      const cess = { o: toe.o + sx * SB.cess, z: sbTop(toe.o + sx * SB.cess), code: "CESS" };
      out.push(bsh, toe, cess);
      top[side] = out;
    }
    const Lr = top.L.slice().reverse(), Rr = top.R;
    const tL = Lr.filter((q) => q.code !== "CESS"), tR = Rr.filter((q) => q.code !== "CESS" && q.code !== "CL");
    const ballast = [...tL.map(({ o, z }) => ({ o, z })), ...tR.map(({ o, z }) => ({ o, z }))];
    const toeL = top.L.find((q) => q.code === "BTOE"), toeR = top.R.find((q) => q.code === "BTOE");
    ballast.push({ o: 0, z: z0 });
    const cL = top.L.find((q) => q.code === "CESS"), cR = top.R.find((q) => q.code === "CESS");
    const sub = [{ o: cL.o, z: cL.z }, { o: 0, z: z0 }, { o: cR.o, z: cR.z }, { o: cR.o, z: cR.z - SB.depth }, { o: 0, z: z0 - SB.depth }, { o: cL.o, z: cL.z - SB.depth }];
    void toeL;
    void toeR;
    return { tracks: tracks.map((_a) => {
      var _b = _a, { plane, lowO, under } = _b, k = __objRest(_b, ["plane", "lowO", "under"]);
      return k;
    }), top, ballast, sub, areas: { ballast: Math.abs(area(ballast)), sub: Math.abs(area(sub)) }, z0 };
  }
  function area(P4) {
    let s = 0;
    for (let i = 0; i < P4.length; i++) {
      const a = P4[i], b = P4[(i + 1) % P4.length];
      s += a.o * b.z - b.o * a.z;
    }
    return s / 2;
  }
  function trackQuantities(sections, rail, units = "m") {
    var _a;
    const secs = (sections || []).filter((s) => s.track);
    const n = (rail == null ? void 0 : rail.tracks) || 1, out = { length: 0, tracks: [], sleepers: 0, railLength: 0, sleeperVolume: 0, ballastGross: 0, ballast: 0, sub: 0 };
    if (secs.length < 2) return out;
    out.length = secs[secs.length - 1].sta - secs[0].sta;
    for (let i = 1; i < secs.length; i++) {
      const a = secs[i - 1].track, b = secs[i].track, ds = secs[i].sta - secs[i - 1].sta;
      out.ballastGross += (a.shape.areas.ballast + b.shape.areas.ballast) / 2 * ds;
      out.sub += (a.shape.areas.sub + b.shape.areas.sub) / 2 * ds;
    }
    const S = rail.sleeper, world = (sec, o) => ({ x: sec.track.p.x + sec.track.r.x * o, y: sec.track.p.y + sec.track.r.y * o });
    for (let k = 0; k < n; k++) {
      let len2 = 0, rl = 0;
      for (let i = 1; i < secs.length; i++) {
        const A = secs[i - 1].track.shape.tracks[k], B2 = secs[i].track.shape.tracks[k];
        const p = world(secs[i - 1], A.c), q = world(secs[i], B2.c);
        len2 += Math.hypot(q.x - p.x, q.y - p.y);
        for (let j = 0; j < 2; j++) {
          const u4 = world(secs[i - 1], A.rails[j].o), w = world(secs[i], B2.rails[j].o);
          rl += Math.hypot(w.x - u4.x, w.y - u4.y);
        }
      }
      const sleepers = Math.floor(len2 / S.spacing + 1e-9) + 1;
      out.tracks.push({ c: secs[0].track.shape.tracks[k].c, length: len2, sleepers, rail: rl });
      out.sleepers += sleepers;
      out.railLength += rl;
    }
    out.sleeperVolume = out.sleepers * S.length * S.width * S.depth;
    out.ballast = Math.max(0, out.ballastGross - out.sleepers * S.length * S.width * Math.max(0, S.depth - (((_a = rail.ballast) == null ? void 0 : _a.crib) || 0)));
    void units;
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/geom2d.js
  function pointInPolygon(x, y, pts) {
    let inside4 = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const p = pts[i], q = pts[j];
      if (p.y > y !== q.y > y && x < (q.x - p.x) * (y - p.y) / (q.y - p.y) + p.x) inside4 = !inside4;
    }
    return inside4;
  }
  function signedArea(pts) {
    let s = 0;
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i], q = pts[(i + 1) % pts.length];
      s += p.x * q.y - p.y * q.x;
    }
    return s / 2;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/point-controls.js
  var fin6 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var CONTROL_KINDS = /* @__PURE__ */ new Set(["slope", "delta", "vertical"]);
  function rateValueAt(rate, sta) {
    const R2 = (rate == null ? void 0 : rate.rows) || [];
    if (!R2.length) return null;
    if (sta <= R2[0].sta) return R2[0].v;
    if (sta >= R2[R2.length - 1].sta) return R2[R2.length - 1].v;
    let i = 0;
    while (R2[i + 1].sta < sta) i++;
    const a = R2[i], b = R2[i + 1], u4 = (sta - a.sta) / (b.sta - a.sta);
    if (b.tr === "hold") return sta < b.sta ? a.v : b.v;
    const w = b.tr === "curve" ? u4 * u4 * (3 - 2 * u4) : u4;
    return a.v + (b.v - a.v) * w;
  }
  function rateStations(pc) {
    const out = [];
    for (const r of (pc == null ? void 0 : pc.rates) || []) for (const q of r.rows) out.push(q.sta);
    return out;
  }
  var newLog = () => /* @__PURE__ */ new Map();
  var entry = (log, key, init2) => {
    let e = log.get(key);
    if (!e) {
      e = __spreadProps(__spreadValues({}, init2), { n: 0, used: 0, fb: [], nfb: 0, why: {}, minRate: Infinity, maxRate: -Infinity });
      log.set(key, e);
    }
    return e;
  };
  var fallback = (e, sta, why) => {
    e.nfb++;
    e.why[why] = (e.why[why] || 0) + 1;
    if (e.fb.length < 6) e.fb.push(sta);
  };
  function makeControl({ resolved, rates, sec, log, tplId = "" }) {
    if (!resolved || !Object.keys(resolved).length) return null;
    return (q, nat, base, pts) => {
      const r = resolved[q.code];
      if (!r || !CONTROL_KINDS.has(q.kind)) return null;
      const out = {}, sx = sec.sx;
      const key = sec.side + "|" + sec.region + "|" + sec.use + "|" + q.code;
      const init2 = { side: sec.side, region: sec.region, use: sec.use, code: q.code, tpl: tplId };
      let mark = "";
      const a = r.spec.a;
      if (a) {
        const e = entry(log, key + "|a", __spreadProps(__spreadValues({}, init2), { type: "a", hz: !!a.hz, vt: !!a.vt, src: r.srcId, srcName: r.srcName, ho: a.ho || 0, vo: a.vo || 0 }));
        e.n++;
        const c = r.src ? r.src.at(sec, sx * nat.o) : { why: "gone" };
        if (c.why) {
          if (a.hz) fallback(e, sec.sta, c.why);
          else if (a.vt) fallback(e, sec.sta, c.why);
        } else {
          let ok = true;
          if (a.hz) {
            const o = sx * (c.t + (a.ho || 0));
            if (o < -1e-9) {
              fallback(e, sec.sta, "side");
              ok = false;
            } else {
              out.o = o;
              mark = "a";
            }
          }
          if (a.vt) {
            if (c.z === null || c.z === void 0) {
              fallback(e, sec.sta, "noz");
              ok = false;
            } else {
              out.z = c.z + (a.vo || 0);
              mark = "a";
            }
          }
          if (ok) e.used++;
        }
      }
      const s = r.spec.s;
      if (s) {
        const e = entry(log, key + "|s", __spreadProps(__spreadValues({}, init2), { type: "s", rate: s.rate, ref: s.ref || "CL" }));
        e.n++;
        const rate = (rates || []).find((x) => x.key === s.rate), slope = rate ? rateValueAt(rate, sec.sta) : null;
        const ref = (s.ref || "CL") === "CL" ? { o: 0, z: sec.z0 } : pts.get(s.ref);
        if (slope === null) fallback(e, sec.sta, "norate");
        else if (!ref || !fin6(ref.z)) fallback(e, sec.sta, "noref");
        else {
          const o = out.o !== void 0 ? out.o : nat.o;
          out.z = ref.z + slope * sx * (o - ref.o);
          mark = mark ? "as" : "s";
          e.used++;
          e.minRate = Math.min(e.minRate, slope);
          e.maxRate = Math.max(e.maxRate, slope);
        }
      }
      if (out.o === void 0 && out.z === void 0) return null;
      out.mark = mark;
      return out;
    };
  }
  function logRows(log) {
    const rows = [...log.values()].map((e) => __spreadProps(__spreadValues({}, e), { minRate: e.minRate === Infinity ? null : e.minRate, maxRate: e.maxRate === -Infinity ? null : e.maxRate }));
    rows.sort((p, q) => p.side < q.side ? -1 : p.side > q.side ? 1 : p.region - q.region || String(p.use).localeCompare(String(q.use)) || p.code.localeCompare(q.code) || p.type.localeCompare(q.type));
    return rows;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/templates.js
  var ORIGIN = "0";
  var END_KINDS = /* @__PURE__ */ new Set(["daylight", "ground", "wall"]);
  var fin7 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  function paramValue(tpl, v2, overrides = {}) {
    var _a;
    if (fin7(v2)) return v2;
    if (typeof v2 !== "string") return NaN;
    const neg = v2.startsWith("-"), k = neg ? v2.slice(1) : v2, sg = neg ? -1 : 1;
    if (overrides && fin7(overrides[k])) return sg * overrides[k];
    const p = (_a = tpl.params) == null ? void 0 : _a.find((x) => x.key === k);
    return p ? sg * p.value : NaN;
  }
  function namedValueAt(n, sta) {
    const rows = (n == null ? void 0 : n.rows) || [];
    if (!rows.length) return null;
    if (sta <= rows[0].sta0) return rows[0].v0;
    let held = rows[0].v0;
    for (const r of rows) {
      if (sta < r.sta0) return held;
      if (sta <= r.sta1) return r.sta1 > r.sta0 ? r.v0 + (r.v1 - r.v0) * (sta - r.sta0) / (r.sta1 - r.sta0) : r.v1;
      held = r.v1;
    }
    return held;
  }
  function namedAt(named, sta) {
    const out = {};
    for (const n of named || []) {
      const v2 = namedValueAt(n, sta);
      if (v2 !== null) out[n.key] = v2;
    }
    return out;
  }
  function endKind(tpl) {
    const tops = ((tpl == null ? void 0 : tpl.points) || []).filter((p) => p.top);
    const last = tops[tops.length - 1];
    return last && END_KINDS.has(last.kind) ? last.kind : null;
  }
  function evalTemplate(tpl, { params = {}, origin = { o: 0, z: 0 }, ground: ground2 = null, cast = null, hit = null, control = null } = {}) {
    const pts = /* @__PURE__ */ new Map([[ORIGIN, { o: origin.o, z: origin.z, code: ORIGIN, kind: "origin" }]]);
    const top = [], problems = [], comps = [];
    let hits = 0;
    const V = (v2) => paramValue(tpl, v2, params);
    const wallComps = [];
    for (const q of tpl.points || []) {
      const b = pts.get(q.from);
      if (!b || !Number.isFinite(b.z)) {
        problems.push("from");
        continue;
      }
      let o = b.o, z = b.z, kind = q.kind;
      const h = q.target && hit ? hit(q.code, q.target) : null;
      if (h) hits++;
      if (q.kind === "slope" || q.kind === "delta") {
        const dx = V(q.dx);
        o = h && q.target === "width" && Number.isFinite(h.o) ? h.o : b.o + dx;
        z = q.kind === "slope" ? b.z + (o - b.o) * V(q.slope) : b.z + V(q.dz);
        if (h && q.target === "elev" && Number.isFinite(h.z)) z = h.z;
      } else if (q.kind === "vertical") {
        z = h && q.target === "elev" && Number.isFinite(h.z) ? h.z : b.z + V(q.dz);
      } else if (q.kind === "daylight") {
        const cut = V(q.cut), fill2 = V(q.fill);
        if (cast) {
          const r = cast(b, cut, fill2);
          o = r.o;
          z = r.z;
          kind = r.kind === "off" ? "off" : "daylight";
        } else {
          o = b.o + fill2;
          z = b.z - 1;
          kind = "preview";
        }
      } else if (q.kind === "ground") {
        o = b.o + V(q.dx);
        const g = ground2 ? ground2(o) : null;
        if (g === null || g === void 0) {
          z = ground2 ? b.z : b.z - 1;
          kind = ground2 ? "off" : "preview";
        } else z = g;
      } else if (q.kind === "wall") {
        const T = Math.max(0, V(q.dx));
        const gi = ground2 ? ground2(b.o) : b.z - 3, go = ground2 ? ground2(b.o + T) : b.z - 3;
        if (gi === null || go === null || gi === void 0 || go === void 0) {
          const off = { o: b.o + T, z: b.z, code: q.code, kind: "off" };
          pts.set(q.code + "_I", { o: b.o + T, z: b.z, code: q.code + "_I", kind: "wall" });
          pts.set(q.code, off);
          if (q.top) top.push(pts.get(q.code + "_I"), off);
          continue;
        }
        const cut = go > b.z;
        const inner = cut ? { o: b.o, z: gi } : { o: b.o + T, z: b.z };
        const outer = { o: b.o + T, z: go };
        pts.set(q.code + "_I", __spreadProps(__spreadValues({}, inner), { code: q.code + "_I", kind: "wall" }));
        pts.set(q.code, __spreadProps(__spreadValues({}, outer), { code: q.code, kind: ground2 ? "wall" : "preview" }));
        top.push(pts.get(q.code + "_I"), pts.get(q.code));
        const poly = cut ? [{ o: b.o, z: b.z }, { o: b.o, z: gi }, { o: b.o + T, z: go }, { o: b.o + T, z: b.z }] : [{ o: b.o, z: b.z }, { o: b.o + T, z: b.z }, { o: b.o + T, z: go }, { o: b.o, z: gi }];
        wallComps.push({ name: q.name || "", material: q.material || "", kind: "wall", poly, wall: q.code, h: Math.abs(go - b.z) });
        continue;
      }
      let mark = "";
      if (control && (q.kind === "slope" || q.kind === "delta" || q.kind === "vertical")) {
        const c = control(q, { o, z }, b, pts);
        if (c) {
          if (c.o !== void 0 && Number.isFinite(c.o)) {
            o = c.o;
            if (q.kind === "slope") z = b.z + (o - b.o) * V(q.slope);
          }
          if (c.z !== void 0 && Number.isFinite(c.z)) z = c.z;
          mark = c.mark || "";
        }
      }
      if (!Number.isFinite(o) || !Number.isFinite(z)) {
        problems.push("number");
        continue;
      }
      const p = __spreadValues({ o, z, code: q.code, kind }, mark ? { ctl: mark } : {});
      pts.set(q.code, p);
      if (q.top) top.push(p);
    }
    (tpl.components || []).forEach((c, k) => {
      const poly = c.pts.map((code) => pts.get(code)).filter(Boolean);
      if (poly.length !== c.pts.length || poly.length < 3) return;
      comps.push({ k, name: c.name, material: c.material, kind: c.kind, poly: poly.map((p) => ({ o: p.o, z: p.z })), area: Math.abs(polyArea2(poly)) });
    });
    wallComps.forEach((w, i) => comps.push(__spreadProps(__spreadValues({ k: (tpl.components || []).length + i }, w), { area: Math.abs(polyArea2(w.poly)) })));
    const last = top[top.length - 1];
    const end = endKind(tpl) !== null;
    return { pts, top, attach: last || pts.get(ORIGIN), end, comps, problems, hits };
  }
  function polyArea2(poly) {
    var _a, _b, _c, _d;
    let a = 0;
    for (let i = 0; i < poly.length; i++) {
      const p = poly[i], q = poly[(i + 1) % poly.length];
      const px = (_a = p.o) != null ? _a : p.x, pz = (_b = p.z) != null ? _b : p.y, qx = (_c = q.o) != null ? _c : q.x, qz = (_d = q.z) != null ? _d : q.y;
      a += px * qz - qx * pz;
    }
    return a / 2;
  }
  function regionAt(regions, sta) {
    let k = -1;
    for (let i = 0; i < (regions || []).length; i++) if (regions[i].from <= sta + 1e-9) k = i;
    return k;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/junction.js
  var hyp = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  var MIN_SIN = 0.34;
  function nominalWidths(asm, units = "ft") {
    var _a, _b;
    const simple2 = () => {
      const lane = (asm == null ? void 0 : asm.lane) > 0 ? asm.lane : units === "m" ? 3.6 : 12, sh = (asm == null ? void 0 : asm.shoulder) >= 0 ? asm.shoulder : 0;
      return { pave: lane, body: lane + sh };
    };
    const tplOn = Array.isArray(asm == null ? void 0 : asm.regions) && asm.regions.length > 0;
    const side = (parts2) => {
      if (tplOn || !Array.isArray(parts2) || !parts2.length) return simple2();
      let pave = 0, body = 0, inPave = true, lanes = 0;
      for (const q of parts2) {
        if (q.type === "daylight") break;
        const w = Number(q.w) > 0 ? Number(q.w) : 0;
        body += w;
        if (inPave && (q.type === "lane" || (q.type === "gutter" || q.type === "curb") && lanes > 0)) {
          pave += w;
          if (q.type === "lane") lanes++;
        } else inPave = false;
      }
      return pave > 0 ? { pave, body } : simple2();
    };
    return { L: side((_a = asm == null ? void 0 : asm.parts) == null ? void 0 : _a.L), R: side((_b = asm == null ? void 0 : asm.parts) == null ? void 0 : _b.R) };
  }
  var maxPave = (r) => Math.max(r.w.L.pave, r.w.R.pave);
  var maxBody = (r) => Math.max(r.w.L.body, r.w.R.body);
  var sinBetween = (d1, d2) => Math.abs(Math.sin(d1 - d2));
  function tangentCross(A, staA, B2, staB) {
    const pa = A.al.pointAt(staA), pb = B2.al.pointAt(staB);
    if (!pa || !pb) return null;
    const ax = Math.cos(pa.dir), ay = Math.sin(pa.dir), bx = Math.cos(pb.dir), by = Math.sin(pb.dir), den = ax * by - ay * bx;
    if (Math.abs(den) < 1e-9) return null;
    const dx = pb.x - pa.x, dy = pb.y - pa.y, t2 = (dx * by - dy * bx) / den, s = (dx * ay - dy * ax) / den;
    return { staA: staA + t2, staB: staB + s, x: pa.x + ax * t2, y: pa.y + ay * t2 };
  }
  var MIN_ANGLE = Math.PI / 4;
  function endsOn(minor, major, minTol) {
    const out = [], tol = Math.max(maxPave(minor), minTol), len2 = minor.to - minor.from;
    if (!(len2 > 1e-6)) return out;
    for (const end of ["start", "end"]) {
      const sta = end === "start" ? minor.from : minor.to, p = minor.al.pointAt(sta);
      if (!p) continue;
      const q = major.al.stationOffset(p.x, p.y);
      if (!q || q.outside || q.sta < major.from - tol || q.sta > major.to + tol) continue;
      const pm = major.al.pointAt(q.sta), sn = sinBetween(p.dir, pm.dir);
      if (sn < MIN_SIN) continue;
      const inward = end === "start" ? p.dir : p.dir + Math.PI;
      const side = Math.cos(inward) * Math.sin(pm.dir) - Math.sin(inward) * Math.cos(pm.dir) > 0 ? "R" : "L";
      const body = major.w[side].body;
      if (Math.abs(q.off) > Math.max(major.w.L.body, major.w.R.body) + tol) continue;
      const sgn = end === "start" ? 1 : -1, offAt = (s) => {
        const pt = minor.al.pointAt(s), o = major.al.stationOffset(pt.x, pt.y);
        return o ? side === "R" ? o.off : -o.off : null;
      };
      let sEdge = sta;
      const o0 = offAt(sta);
      if (o0 !== null && o0 < body) {
        let a = sta, b = sta;
        const reach = Math.min(len2, (body + tol) / sn + tol);
        for (let k = 1; k <= 16; k++) {
          b = sta + sgn * (reach * k) / 16;
          const o = offAt(b);
          if (o === null || o >= body) break;
          a = b;
        }
        const ob = offAt(b);
        if (ob !== null && ob >= body) {
          for (let it = 0; it < 40 && Math.abs(b - a) > 1e-5; it++) {
            const m = (a + b) / 2, o = offAt(m);
            if (o !== null && o < body) a = m;
            else b = m;
          }
          sEdge = b;
        }
      }
      const pe = minor.al.pointAt(sEdge), qe = major.al.stationOffset(pe.x, pe.y), h = maxPave(minor) / Math.max(sn, MIN_SIN);
      const X = tangentCross(major, qe ? qe.sta : q.sta, minor, sEdge), hp = major.w[side].pave / Math.max(sn, MIN_SIN);
      const cl = X ? { staMajor: X.staA, staMinor: X.staB } : { staMajor: qe ? qe.sta : q.sta, staMinor: sEdge };
      const mouth = { major: { before: cl.staMajor - h, after: cl.staMajor + h }, minor: end === "end" ? { before: cl.staMinor - hp, after: null } : { before: null, after: cl.staMinor + hp } };
      out.push({ major: major.key, minor: minor.key, end, at: { x: pe.x, y: pe.y }, staMajor: qe ? qe.sta : q.sta, staMinor: sEdge, angle: Math.asin(Math.min(1, sn)), openings: [{ side, from: (qe ? qe.sta : q.sta) - h, to: (qe ? qe.sta : q.sta) + h }], cl, mouth });
    }
    return out;
  }
  function crossings(A, B2, minTol) {
    const out = [], seg = Math.max(0.5, Math.min(maxBody(A), maxBody(B2)) / 2);
    const pa = A.al.polyline(seg).filter((p) => p.sta >= A.from - 1e-9 && p.sta <= A.to + 1e-9), pb = B2.al.polyline(seg).filter((p) => p.sta >= B2.from - 1e-9 && p.sta <= B2.to + 1e-9);
    for (let i = 0; i + 1 < pa.length; i++) for (let j = 0; j + 1 < pb.length; j++) {
      const a = pa[i], b = pa[i + 1], c = pb[j], d = pb[j + 1];
      const dx = b.x - a.x, dy = b.y - a.y, ex = d.x - c.x, ey = d.y - c.y, den = dx * ey - dy * ex;
      if (Math.abs(den) < 1e-15) continue;
      const u4 = ((c.x - a.x) * ey - (c.y - a.y) * ex) / den, v2 = ((c.x - a.x) * dy - (c.y - a.y) * dx) / den;
      if (u4 < 0 || u4 >= 1 || v2 < 0 || v2 >= 1) continue;
      const sA = a.sta + u4 * (b.sta - a.sta), sB = c.sta + v2 * (d.sta - c.sta), sn = sinBetween(Math.atan2(dy, dx), Math.atan2(ey, ex));
      if (sn < MIN_SIN) continue;
      const h = maxPave(B2) / Math.max(sn, MIN_SIN);
      const dirA = Math.atan2(dy, dx), dirB = Math.atan2(ey, ex);
      const cr = Math.cos(dirB) * Math.sin(dirA) - Math.sin(dirB) * Math.cos(dirA) > 0 ? "L" : "R", cf = cr === "R" ? "L" : "R";
      const mouth = { major: { before: sA - h, after: sA + h }, minor: { before: sB - A.w[cr].pave / Math.max(sn, MIN_SIN), after: sB + A.w[cf].pave / Math.max(sn, MIN_SIN) } };
      out.push({ major: A.key, minor: B2.key, end: null, at: { x: a.x + u4 * dx, y: a.y + u4 * dy }, staMajor: sA, staMinor: sB, angle: Math.asin(Math.min(1, sn)), openings: [{ side: "L", from: sA - h, to: sA + h }, { side: "R", from: sA - h, to: sA + h }], cl: { staMajor: sA, staMinor: sB }, mouth });
    }
    return out;
  }
  function findJunctions(roads, { units = "ft" } = {}) {
    const out = [], minTol = units === "m" ? 2 : 6;
    const list2 = (roads || []).filter((r) => {
      var _a;
      return ((_a = r == null ? void 0 : r.al) == null ? void 0 : _a.ok) && r.to - r.from > 1e-6;
    });
    for (let i = 0; i < list2.length; i++) for (let j = i + 1; j < list2.length; j++) {
      const A = list2[i], B2 = list2[j];
      if (A.alId === B2.alId) continue;
      const near = (p, q) => hyp(p, q) < maxBody(A) + maxBody(B2) + minTol;
      const found = endsOn(B2, A, minTol);
      for (const k of endsOn(A, B2, minTol)) if (!found.some((f) => near(f.at, k.at))) found.push(k);
      for (const k of crossings(A, B2, minTol)) if (!found.some((f) => near(f.at, k.at))) found.push(k);
      out.push(...found);
    }
    const seen = /* @__PURE__ */ new Map();
    for (const j of out) {
      const base = j.major + "|" + j.minor + "|" + (j.end || "x"), n = (seen.get(base) || 0) + 1;
      seen.set(base, n);
      j.id = n > 1 ? base + "#" + n : base;
    }
    return out;
  }
  function padEnds(road, pads, { units = "ft" } = {}) {
    const out = [], tol = Math.max(maxPave(road), units === "m" ? 2 : 6);
    for (const end of ["start", "end"]) {
      const p = road.al.pointAt(end === "start" ? road.from : road.to);
      if (!p) continue;
      for (const pad of pads || []) {
        const P4 = pad.pts || [];
        if (P4.length < 3) continue;
        let hit = pointInPoly(p.x, p.y, P4);
        for (let i = 0; i < P4.length && !hit; i++) {
          const a = P4[i], b = P4[(i + 1) % P4.length], dx = b.x - a.x, dy = b.y - a.y, L = dx * dx + dy * dy;
          const u4 = L ? Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / L)) : 0;
          if (Math.hypot(p.x - a.x - dx * u4, p.y - a.y - dy * u4) <= tol) hit = true;
        }
        if (hit) {
          out.push({ pad: pad.id, end });
          break;
        }
      }
    }
    return out;
  }
  var bodySide = (s, side) => {
    const a = s.det ? s.det[side] : s[side];
    return a.slice(0, a.length - 1);
  };
  function bodyOf(info) {
    const secs = (info == null ? void 0 : info.sections) || [];
    if (secs.length < 2) return null;
    const edge = (side) => secs.map((s) => {
      const a = bodySide(s, side), q = a[a.length - 1];
      return { x: q.x, y: q.y, z: q.z };
    });
    const eop = (side) => secs.map((s) => {
      const q = s[side][1];
      return { x: q.x, y: q.y, z: q.z };
    });
    const L = edge("L"), R2 = edge("R"), cl = secs.map((s) => {
      const q = s.L[0];
      return { x: q.x, y: q.y, z: q.z };
    });
    return { poly: [...L, ...R2.slice().reverse()].map((q) => ({ x: q.x, y: q.y })), lines: [cl, eop("L"), eop("R"), L, R2] };
  }
  function roadZAt(info, al) {
    const secs = (info == null ? void 0 : info.sections) || [], n = secs.length;
    if (n < 2 || !(al == null ? void 0 : al.ok)) return () => null;
    const across = (s, off) => {
      const a = bodySide(s, off >= 0 ? "R" : "L"), o = Math.abs(off), c = a[0];
      let d0 = 0;
      for (let k = 1; k < a.length; k++) {
        const d1 = hyp(a[k], c);
        if (o <= d1 + 1e-9) return d1 - d0 > 1e-9 ? a[k - 1].z + (Math.max(o, d0) - d0) / (d1 - d0) * (a[k].z - a[k - 1].z) : a[k].z;
        d0 = d1;
      }
      return a.length === 1 && o < 1e-9 ? c.z : null;
    };
    return (x, y) => {
      const q = al.stationOffset(x, y);
      if (!q || q.outside || q.sta < secs[0].sta - 1e-6 || q.sta > secs[n - 1].sta + 1e-6) return null;
      let lo = 0, hi = n - 1;
      while (hi - lo > 1) {
        const m = lo + hi >> 1;
        if (secs[m].sta <= q.sta) lo = m;
        else hi = m;
      }
      const za = across(secs[lo], q.off), zb = across(secs[hi], q.off);
      if (za === null || zb === null) return null;
      const L = secs[hi].sta - secs[lo].sta, f = L > 1e-9 ? Math.min(1, Math.max(0, (q.sta - secs[lo].sta) / L)) : 0;
      return za + f * (zb - za);
    };
  }
  function padZAt(pad) {
    const P4 = (pad == null ? void 0 : pad.pts) || [], z0 = Number(pad == null ? void 0 : pad.z);
    if (P4.length < 3) return () => null;
    const zs = P4.map((p) => Number.isFinite(p.z) ? p.z : z0), flat = P4.every((p) => !Number.isFinite(p.z));
    return (x, y) => {
      if (!pointInPoly(x, y, P4)) {
        for (let i = 0; i < P4.length; i++) {
          const a = P4[i], b = P4[(i + 1) % P4.length], dx = b.x - a.x, dy = b.y - a.y, L = dx * dx + dy * dy;
          const u4 = L ? Math.max(0, Math.min(1, ((x - a.x) * dx + (y - a.y) * dy) / L)) : 0;
          if (Math.hypot(x - a.x - dx * u4, y - a.y - dy * u4) <= 1e-6) return zs[i] + u4 * (zs[(i + 1) % P4.length] - zs[i]);
        }
        return null;
      }
      if (flat) return Number.isFinite(z0) ? z0 : null;
      const n = P4.length, r = P4.map((p) => Math.hypot(p.x - x, p.y - y));
      for (let i = 0; i < n; i++) if (r[i] < 1e-9) return zs[i];
      const tanHalf = [];
      for (let i = 0; i < n; i++) {
        const j = (i + 1) % n, ax = P4[i].x - x, ay = P4[i].y - y, bx = P4[j].x - x, by = P4[j].y - y, cr = ax * by - ay * bx, dt = ax * bx + ay * by;
        if (Math.abs(cr) < 1e-12 && dt < 0) {
          const u4 = r[i] / (r[i] + r[j]);
          return zs[i] + u4 * (zs[j] - zs[i]);
        }
        tanHalf.push(Math.abs(cr) < 1e-12 ? 0 : (r[i] * r[j] - dt) / cr);
      }
      let W = 0, Z2 = 0;
      for (let i = 0; i < n; i++) {
        const w = (tanHalf[(i - 1 + n) % n] + tanHalf[i]) / r[i];
        W += w;
        Z2 += w * zs[i];
      }
      return Math.abs(W) > 1e-12 ? Z2 / W : z0;
    };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/corridor.js
  function defaultAssembly(units = "ft") {
    return units === "m" ? { lane: 3.6, laneSlope: 0.02, shoulder: 1.2, shoulderSlope: 0.04, cut: 2, fill: 3, step: 5 } : { lane: 12, laneSlope: 0.02, shoulder: 4, shoulderSlope: 0.04, cut: 2, fill: 3, step: 10 };
  }
  var PART_CODES = { lane: "LANE", shoulder: "SH", gutter: "FL", strip: "STRIP", walk: "WALK" };
  function defaultPart(type, units = "ft") {
    const m = units === "m";
    switch (type) {
      case "lane":
        return { type, w: m ? 3.6 : 12, slope: 0.02 };
      case "shoulder":
        return { type, w: m ? 1.2 : 4, slope: 0.04 };
      case "gutter":
        return { type, w: m ? 0.6 : 2, slope: 0.08 };
      case "curb":
        return { type, h: m ? 0.15 : 0.5, w: m ? 0.15 : 0.5, drop: 0 };
      case "strip":
        return { type, w: m ? 1.5 : 5, slope: -0.02 };
      case "walk":
        return { type, w: m ? 1.8 : 5, slope: -0.02 };
      case "daylight":
        return { type, cut: 2, fill: 3 };
      default:
        return null;
    }
  }
  function presetParts(name, units = "ft") {
    const P4 = (type, o = {}) => __spreadValues(__spreadValues({}, defaultPart(type, units)), o);
    if (name === "urban") return [P4("lane"), P4("lane"), P4("gutter"), P4("curb"), P4("strip"), P4("walk"), P4("daylight")];
    return [P4("lane"), P4("shoulder"), P4("daylight")];
  }
  function ncOf(asm) {
    var _a;
    const q = (asm == null ? void 0 : asm.parts) && ["L", "R"].map((k) => {
      var _a2;
      return (_a2 = asm.parts[k]) == null ? void 0 : _a2.find((x) => x.type === "lane");
    }).find(Boolean);
    return q ? q.slope : (_a = asm == null ? void 0 : asm.laneSlope) != null ? _a : defaultAssembly().laneSlope;
  }
  function laneRunWidth(asm) {
    var _a, _b;
    if (!(asm == null ? void 0 : asm.parts)) return (_a = asm == null ? void 0 : asm.lane) != null ? _a : defaultAssembly().lane;
    const run = (L) => {
      let w = 0;
      for (const q of L || []) {
        if (q.type !== "lane") break;
        w += q.w;
      }
      return w;
    };
    return Math.max(run(asm.parts.L), run(asm.parts.R)) || ((_b = asm.lane) != null ? _b : defaultAssembly().lane);
  }
  var TARGET_SIDES = ["L", "R"];
  var TARGET_WHAT = ["width", "elev"];
  var TARGET_PARTS = ["eop", "sh"];
  function sectionHit(p, ux, uy, line3) {
    let best = null;
    for (let i = 1; i < ((line3 == null ? void 0 : line3.length) || 0); i++) {
      const a = line3[i - 1], b = line3[i], dx = b.x - a.x, dy = b.y - a.y, den = ux * dy - uy * dx;
      if (Math.abs(den) < 1e-15) continue;
      const wx = a.x - p.x, wy = a.y - p.y;
      const t2 = (wx * dy - wy * dx) / den, u4 = (wx * uy - wy * ux) / den;
      if (t2 <= 1e-9 || u4 < -1e-12 || u4 > 1 + 1e-12) continue;
      if (!best || t2 < best.t) best = { t: t2, z: a.z + Math.min(1, Math.max(0, u4)) * (b.z - a.z) };
    }
    return best;
  }
  function edgeEnd(last, ux, uy, eps) {
    return { x: last.x + ux * eps, y: last.y + uy * eps, z: last.z, kind: "flat", code: "DL" };
  }
  function walkSide(parts2, c) {
    var _a;
    const { p, ux, uy, z0, cl, dsl, A, surface, step, far, eps, tg } = c;
    const day = parts2.find((q) => q.type === "daylight");
    const body = parts2.filter((q) => q.type !== "daylight");
    let run = 0;
    while (run < body.length && body[run].type === "lane") run++;
    const hW = tg("width", "eop"), hE = tg("elev", "eop"), hSW = tg("width", "sh"), hSE = tg("elev", "sh");
    let lw = -1;
    body.forEach((q, i) => {
      if (q.type !== "curb" && q.w > 1e-9) lw = i;
    });
    const det = [cl], seen = {};
    const code = (base) => {
      seen[base] = (seen[base] || 0) + 1;
      return seen[base] > 1 ? base + seen[base] : base;
    };
    let t2 = 0, z = z0, eop = cl, prev2 = null;
    const push = (cd2) => {
      const q = { x: p.x + ux * t2, y: p.y + uy * t2, z, code: cd2 };
      det.push(q);
      return q;
    };
    body.forEach((q, i) => {
      var _a2;
      if (q.type === "curb") {
        t2 += eps;
        z += q.h;
        push(code("TOC"));
        t2 += q.w;
        push(code("BOC"));
        if (q.drop > 0) {
          t2 += eps;
          z -= q.drop;
          push(code("BC"));
        }
        return;
      }
      let w = q.w;
      if (hW && i === run - 1) w = Math.max(0, hW.t - t2);
      if (hSW && i === lw) w = Math.max(0, hSW.t - t2);
      if (!(w > 1e-9)) return;
      let slope = q.slope;
      if (q.type === "lane") slope = q.slope + dsl;
      else if (q.type === "shoulder" && i === run && prev2 !== null) slope = prev2 > q.slope ? prev2 : q.slope;
      if (q.type === "lane" && hE && i === run - 1) {
        const total = t2 + w;
        slope = total > 1e-9 ? (z0 - hE.z) / total : slope;
        z = z0 - t2 * slope;
        for (const d of det) if (d.code && /^LANE/.test(d.code)) d.z = z0 - Math.hypot(d.x - p.x, d.y - p.y) * slope;
      }
      t2 += w;
      z -= w * slope;
      const pt = push(q.type === "lane" ? i === run - 1 ? "EOP" : code("LANE") : code(PART_CODES[q.type]));
      if ((_a2 = q.layers) == null ? void 0 : _a2.length) {
        pt.part = q.type;
        pt.layers = q.layers;
      }
      if (q.type === "lane") {
        prev2 = slope;
        if (i === run - 1) eop = pt;
      }
      if (hSE && i === lw) {
        z = hSE.z;
        pt.z = z;
      }
    });
    const sh = det[det.length - 1];
    let dl;
    if ((_a = A.noEnd) == null ? void 0 : _a[c.side]) dl = edgeEnd(sh, ux, uy, eps);
    else {
      const r = castSlope(surface, sh, ux, uy, sh.z, (day == null ? void 0 : day.cut) || A.cut, (day == null ? void 0 : day.fill) || A.fill, { step: Math.max(0.1, step / 20), far });
      dl = { x: r.x, y: r.y, z: r.z, kind: r.kind, code: "DL" };
    }
    det.push(dl);
    return { det, eop, sh, dl };
  }
  function walkTemplates(sideDef, c) {
    var _a;
    const { p, ux, uy, z0, cl, A, surface, step, far, tplMiss, eps, sta } = c;
    const rx0 = Math.sin(p.dir), ry0 = -Math.cos(p.dir);
    const named = ((_a = A.named) == null ? void 0 : _a.length) ? namedAt(A.named, sta) : null;
    const W = (o) => ({ x: p.x + ux * o, y: p.y + uy * o });
    const ground2 = (o) => {
      const q = W(o), z = surface.elevationAt(q.x, q.y, 1e-6);
      return z === null || !Number.isFinite(z) ? null : z;
    };
    const cast = (b, cut, fill2) => {
      const q = W(b.o), r = castSlope(surface, q, ux, uy, b.z, cut, fill2, { step: Math.max(0.1, step / 20), far });
      return { o: b.o + r.d, z: r.z, kind: r.kind };
    };
    const det = [cl], comps = [], seen = {};
    const code = (base2) => {
      seen[base2] = (seen[base2] || 0) + 1;
      return seen[base2] > 1 ? base2 + seen[base2] : base2;
    };
    let base = { o: 0, z: z0 }, eop = cl, dl = null, lastO = 0;
    const uses = [...((sideDef == null ? void 0 : sideDef.uses) || []).map((u4) => ({ u: u4, end: false })), ...(sideDef == null ? void 0 : sideDef.end) ? [{ u: sideDef.end, end: true }] : []];
    uses.forEach(({ u: u4, end }, k) => {
      var _a2, _b;
      if (dl) return;
      const tpl = A.templates.get(u4.tpl);
      if (!tpl) {
        tplMiss.add(u4.tpl);
        return;
      }
      const hit = (cd2, what) => {
        var _a3;
        const line3 = (_a3 = u4.lines) == null ? void 0 : _a3[cd2];
        if (!line3 || line3.length < 2) return null;
        const h = sectionHit(p, ux, uy, line3);
        return h ? what === "width" ? { o: h.t } : Number.isFinite(h.z) ? { z: h.z } : null : null;
      };
      const control = u4.ctlRes && c.ctlLog ? makeControl({ resolved: u4.ctlRes, rates: (_a2 = A.pc) == null ? void 0 : _a2.rates, log: c.ctlLog, tplId: u4.tpl, sec: { sta, px: p.x, py: p.y, dir: p.dir, rx: rx0, ry: ry0, sx: c.sx, z0, side: c.side, region: c.ri, use: end ? "E" : k } }) : null;
      const r = evalTemplate(tpl, __spreadValues({ params: named ? __spreadValues(__spreadValues({}, u4.params || {}), named) : u4.params || {}, origin: base, ground: ground2, cast, hit }, control ? { control } : {}));
      for (const q of r.top) {
        const o = Math.max(q.o, lastO + eps);
        lastO = o;
        const w = W(o);
        det.push(__spreadValues(__spreadValues({ x: w.x, y: w.y, z: q.z, code: code(q.code) }, q.kind === "off" ? { kind: "off" } : {}), q.ctl ? { ctl: q.ctl } : {}));
      }
      for (const cp of r.comps) comps.push(__spreadValues({ key: (end ? "E" : "P" + k) + ":" + u4.tpl + ":" + cp.k, use: k, end, tpl: u4.tpl, name: cp.name, material: cp.material, kind: cp.kind, poly: cp.poly, area: cp.area }, cp.wall ? { wall: true, h: cp.h } : {}));
      if (r.end) {
        dl = det[det.length - 1];
        const lk = (_b = r.top[r.top.length - 1]) == null ? void 0 : _b.kind;
        dl.code = "DL";
        dl.kind = lk === "off" ? "off" : dl.z > base.z + 1e-9 ? "cut" : dl.z < base.z - 1e-9 ? "fill" : "flat";
        return;
      }
      base = { o: r.attach.o, z: r.attach.z };
      if (!end) eop = det[det.length - 1];
    });
    if (!dl) {
      const sh0 = det[det.length - 1];
      if (sideDef == null ? void 0 : sideDef.noEnd) dl = edgeEnd(sh0, ux, uy, eps);
      else {
        const r = castSlope(surface, sh0, ux, uy, sh0.z, A.cut, A.fill, { step: Math.max(0.1, step / 20), far });
        dl = { x: r.x, y: r.y, z: r.z, kind: r.kind, code: "DL" };
      }
      det.push(dl);
    }
    const sh = det.length >= 2 ? det[det.length - 2] : cl;
    return { det, eop, sh, dl, comps };
  }
  function componentQuantities(sections) {
    var _a, _b, _c;
    const out = /* @__PURE__ */ new Map();
    for (let i = 1; i < sections.length; i++) {
      const a = sections[i - 1], b = sections[i], L = b.sta - a.sta;
      if (!(L > 0)) continue;
      for (const side of ["L", "R"]) {
        const A = ((_a = a.comps) == null ? void 0 : _a[side]) || [], B2 = ((_b = b.compsBefore) == null ? void 0 : _b[side]) || ((_c = b.comps) == null ? void 0 : _c[side]) || [];
        const keys = /* @__PURE__ */ new Set([...A.map((c) => c.key), ...B2.map((c) => c.key)]);
        for (const key of keys) {
          const ca3 = A.find((c) => c.key === key), cb = B2.find((c) => c.key === key), cc2 = ca3 || cb;
          const id = side + "|" + a.region + "|" + key;
          let r = out.get(id);
          if (!r) {
            r = __spreadValues({ side, region: a.region, key, tpl: cc2.tpl, name: cc2.name, material: cc2.material, kind: cc2.kind, from: a.sta, to: b.sta, length: 0, volume: 0 }, cc2.wall ? { wall: true, maxH: 0 } : {});
            out.set(id, r);
          }
          r.volume += (((ca3 == null ? void 0 : ca3.area) || 0) + ((cb == null ? void 0 : cb.area) || 0)) / 2 * L;
          r.to = b.sta;
          r.length = r.to - r.from;
          if (r.wall) r.maxH = Math.max(r.maxH, (ca3 == null ? void 0 : ca3.h) || 0, (cb == null ? void 0 : cb.h) || 0);
        }
      }
    }
    return [...out.values()];
  }
  function corridorPatch(surface, alignment, profile2, asm, { targets = [], units = "ft", ties = [], openings = [], widen = [] } = {}) {
    var _a, _b, _c, _d, _e, _f, _g, _h, _i, _j, _k, _l, _m, _n, _q, _r;
    const problems = [];
    const empty = (msg) => ({ problems: [msg], region: null, points: [], breaklines: [], info: { sections: [], lines: {} } });
    if (!(alignment == null ? void 0 : alignment.ok)) return empty(t("corr.err.al"));
    if (!(profile2 == null ? void 0 : profile2.ok)) return empty(t("corr.err.prof"));
    const A = __spreadValues(__spreadValues({}, defaultAssembly()), asm);
    if (!(A.cut > 0 && A.fill > 0)) return empty(t("corr.err.slopes"));
    const tplOn = !((_a = A.rail) == null ? void 0 : _a.on) && Array.isArray(A.regions) && A.regions.length > 0 && A.templates instanceof Map;
    let from = Math.max(alignment.start, profile2.start), to = Math.min(alignment.end, profile2.end);
    if (Number.isFinite(A.from)) from = Math.max(from, A.from);
    if (Number.isFinite(A.to)) to = Math.min(to, A.to);
    if (tplOn) from = Math.max(from, A.regions[0].from);
    if (!(to - from > 1e-6)) return empty(t("corr.err.overlap"));
    const st = /* @__PURE__ */ new Set([from, to]);
    const step = A.step > 0 ? A.step : 10;
    const gridStep = A.stationStep > 0 ? A.stationStep : step;
    for (let s = Math.ceil(from / gridStep) * gridStep; s < to; s += gridStep) st.add(Number(s.toFixed(6)));
    for (const k of alignment.keyStations()) if (k.sta > from && k.sta < to) st.add(k.sta);
    for (const c of profile2.curves) for (const s of [c.bvc, c.evc]) if (s > from && s < to) st.add(s);
    if (Array.isArray(A.extraStations)) {
      const tol = units === "m" ? 3e-3 : 0.01;
      for (const s of A.extraStations) {
        if (!Number.isFinite(s) || !(s > from + tol) || !(s < to - tol)) continue;
        for (const x of [...st]) if (x !== from && x !== to && Math.abs(x - s) < tol) st.delete(x);
        st.add(Number(s.toFixed(6)));
      }
    }
    if (tplOn) {
      for (const n of A.named || []) for (const r of n.rows) for (const q of [r.sta0, r.sta1]) if (q > from && q < to) st.add(q);
    }
    if (tplOn && A.pc) {
      for (const s of rateStations(A.pc)) if (s > from && s < to) st.add(Number(s.toFixed(6)));
    }
    if (tplOn) {
      for (const r of A.regions) for (const sd of [r.L, r.R]) for (const u4 of [...sd.uses || [], sd.end]) for (const cs of Object.values((u4 == null ? void 0 : u4.ctlRes) || {})) for (const s of ((_c = (_b = cs.src) == null ? void 0 : _b.stations) == null ? void 0 : _c.call(_b)) || []) if (s > from && s < to) st.add(Number(s.toFixed(6)));
    }
    if (tplOn) {
      for (const r of A.regions) if (r.from > from && r.from < to) {
        st.add(r.from);
        const e = Math.min((A.step > 0 ? A.step : 10) * 0.01, units === "m" ? 0.1 : 0.3);
        if (r.from - e > from) st.add(Number((r.from - e).toFixed(6)));
      }
    }
    const railOn = !!((_d = A.rail) == null ? void 0 : _d.on);
    const rp = railOn ? cantPlan(alignment, A.rail, { speed: A.rail.speed, minSpeed: A.rail.minSpeed, units, id: A.rail.id, name: A.rail.name }) : null;
    if (rp) {
      for (const s of rp.stations) if (s > from && s < to) st.add(Number(s.toFixed(6)));
    }
    const custom = !railOn && !tplOn && !!(A.parts && (((_e = A.parts.L) == null ? void 0 : _e.length) || ((_f = A.parts.R) == null ? void 0 : _f.length)));
    const nc = custom ? ncOf(A) : A.laneSlope;
    const sp = !railOn && !tplOn && ((_g = A.super) == null ? void 0 : _g.on) ? superPlan(alignment, { super: A.super, nc, lane: custom ? laneRunWidth(A) : A.lane }) : null;
    if (sp) {
      for (const s of keyStations(sp)) if (s > from && s < to) st.add(Number(s.toFixed(6)));
      problems.push(...sp.problems);
    }
    const opens = railOn ? [] : (openings || []).filter((o) => ((o == null ? void 0 : o.side) === "L" || (o == null ? void 0 : o.side) === "R") && o.to > o.from && o.to > from && o.from < to);
    const addSta = (s) => {
      for (const x of st) if (Math.abs(x - s) < 1e-3) return x;
      const v2 = Number(s.toFixed(6));
      if (v2 > from && v2 < to) st.add(v2);
      return v2;
    };
    for (const o of opens) {
      const e = Math.min(step * 0.01, units === "m" ? 0.1 : 0.3);
      for (const [s, d] of [[o.from, -e], [o.to, e]]) if (s > from && s < to) {
        addSta(s);
        if (s + d > from && s + d < to) addSta(s + d);
      }
    }
    const wid = railOn ? [] : (widen || []).filter((w) => ((w == null ? void 0 : w.side) === "L" || (w == null ? void 0 : w.side) === "R") && Array.isArray(w.knots) && w.knots.length >= 2);
    for (const w of wid) for (const [s] of w.knots) if (s > from && s < to) addSta(s);
    const tieList = railOn ? [] : (ties || []).filter((g) => g && typeof g.inside === "function" && typeof g.zAt === "function").map((g) => __spreadProps(__spreadValues({}, g), { edges: [] }));
    if (tieList.length) {
      const fine = Math.max(step / 8, (to - from) / 4e3), n = Math.max(2, Math.ceil((to - from) / fine));
      const cl = [];
      for (let k = 0; k <= n; k++) {
        const s = from + (to - from) * k / n, p = alignment.pointAt(s);
        cl.push({ s, x: p.x, y: p.y });
      }
      for (const g of tieList) {
        let was = g.inside(cl[0].x, cl[0].y);
        for (let k = 1; k <= n; k++) {
          const now = g.inside(cl[k].x, cl[k].y);
          if (now !== was) {
            let a = cl[k - 1].s, b = cl[k].s;
            for (let it = 0; it < 40 && b - a > 1e-5; it++) {
              const m = (a + b) / 2, p = alignment.pointAt(m);
              if (g.inside(p.x, p.y) === was) a = m;
              else b = m;
            }
            g.edges.push(addSta(was ? a : b));
          }
          was = now;
        }
        let extra = 0;
        for (const line4 of g.lines || []) for (let i = 0; i + 1 < line4.length && extra < 64; i++) for (let k = 1; k <= n; k++) {
          const a = cl[k - 1], b = cl[k], c = line4[i], d = line4[i + 1], dx = b.x - a.x, dy = b.y - a.y, ex = d.x - c.x, ey = d.y - c.y, den = dx * ey - dy * ex;
          if (Math.abs(den) < 1e-15) continue;
          const u4 = ((c.x - a.x) * ey - (c.y - a.y) * ex) / den, v2 = ((c.x - a.x) * dy - (c.y - a.y) * dx) / den;
          if (u4 < 0 || u4 >= 1 || v2 < 0 || v2 > 1) continue;
          addSta(a.s + u4 * (b.s - a.s));
          extra++;
        }
        if (((_h = g.lines) == null ? void 0 : _h.length) && !tplOn) {
          const nw = nominalWidths(A, units);
          let more = 0;
          for (const side of ["L", "R"]) for (const off2 of [nw[side].pave, nw[side].body]) {
            const sg = side === "L" ? -1 : 1, os = cl.map((q) => {
              const p = alignment.pointAt(q.s);
              return { s: q.s, x: p.x + Math.sin(p.dir) * sg * off2, y: p.y - Math.cos(p.dir) * sg * off2 };
            });
            for (const line4 of g.lines) for (let i = 0; i + 1 < line4.length && more < 256; i++) for (let k = 1; k <= n; k++) {
              const a = os[k - 1], b = os[k], c = line4[i], d = line4[i + 1], dx = b.x - a.x, dy = b.y - a.y, ex = d.x - c.x, ey = d.y - c.y, den = dx * ey - dy * ex;
              if (Math.abs(den) < 1e-15) continue;
              const u4 = ((c.x - a.x) * ey - (c.y - a.y) * ex) / den, v2 = ((c.x - a.x) * dy - (c.y - a.y) * dx) / den;
              if (u4 < 0 || u4 >= 1 || v2 < 0 || v2 > 1) continue;
              addSta(a.s + u4 * (b.s - a.s));
              more++;
            }
          }
        }
      }
    }
    const stations2 = [...st].sort((a, b) => a - b).filter((s, i, a) => !i || s - a[i - 1] > 1e-6);
    const sb = surface.bounds, far = 2 * Math.hypot(sb.maxX - sb.minX, sb.maxY - sb.minY);
    const sections = [];
    const tgs = (targets || []).filter((g) => TARGET_SIDES.includes(g.side) && TARGET_WHAT.includes(g.what) && TARGET_PARTS.includes(g.part)).map((g) => __spreadProps(__spreadValues({}, g), { found: 0, of: 0 }));
    for (const g of tgs) g.missing = !g.line || g.line.length < 2;
    const tgOf = (side, what, part) => tgs.find((g) => {
      var _a2;
      return g.side === side && g.what === what && g.part === part && ((_a2 = g.line) == null ? void 0 : _a2.length) >= 2;
    }) || null;
    const hitOf = (g, p, ux, uy) => {
      if (!g) return null;
      g.of++;
      let h = sectionHit(p, ux, uy, g.line);
      if (h && g.what === "elev" && !Number.isFinite(h.z)) {
        h = null;
        g.noz = (g.noz || 0) + 1;
      }
      if (h) g.found++;
      return h;
    };
    let off = 0;
    const tplMiss = /* @__PURE__ */ new Set();
    const ctlLog = tplOn ? newLog() : null;
    for (const sta of stations2) {
      const p = alignment.pointAt(sta), z0 = profile2.elevationAt(sta);
      if (z0 === null) continue;
      const rx = Math.sin(p.dir), ry = -Math.cos(p.dir);
      const sec = { sta };
      const sl = sp ? slopesAt(sp, sta, nc) : { L: nc, R: nc };
      if (sp) sec.slopes = sl;
      const tk = rp ? (() => {
        const h = cantAt(rp, sta);
        return { E: h.E, hL: h.L, hR: h.R, shape: trackShape(A.rail, { hL: h.L, hR: h.R }, units), p: { x: p.x, y: p.y }, r: { x: rx, y: ry }, z0 };
      })() : null;
      if (tk) sec.track = tk;
      for (const [side, sx] of [["L", -1], ["R", 1]]) {
        const ux = rx * sx, uy = ry * sx;
        const cl = { x: p.x, y: p.y, z: z0 };
        if (tk) {
          const det = tk.shape.top[side].map((q) => ({ x: p.x + rx * q.o, y: p.y + ry * q.o, z: z0 + q.z, code: q.code }));
          const sh2 = det[det.length - 1];
          const r2 = castSlope(surface, sh2, ux, uy, sh2.z, A.cut, A.fill, { step: Math.max(0.1, step / 20), far });
          if (r2.kind === "off") off++;
          const dl = { x: r2.x, y: r2.y, z: r2.z, kind: r2.kind, code: "DL" };
          det.push(dl);
          sec[side] = [det[0], det.find((q) => q.code === "BSH"), sh2, dl];
          (sec.det || (sec.det = {}))[side] = det;
          continue;
        }
        if (tplOn) {
          cl.code = "CL";
          const ri = Math.max(0, regionAt(A.regions, sta));
          const side0 = { side, p, ux, uy, z0, cl, A, surface, step, far, tplMiss, sta, eps: units === "m" ? 3e-3 : 0.01, sx, ri, ctlLog };
          const r2 = walkTemplates(A.regions[ri][side], side0);
          if (r2.dl.kind === "off") off++;
          sec[side] = [cl, r2.eop, r2.sh, r2.dl];
          (sec.det || (sec.det = {}))[side] = r2.det;
          (sec.comps || (sec.comps = {}))[side] = r2.comps;
          sec.region = ri;
          if (ri > 0 && Math.abs(A.regions[ri].from - sta) < 1e-6) (sec.compsBefore || (sec.compsBefore = {}))[side] = walkTemplates(A.regions[ri - 1][side], __spreadProps(__spreadValues({}, side0), { ctlLog: null })).comps;
          continue;
        }
        if (custom) {
          cl.code = "CL";
          const r2 = walkSide(((_i = A.parts[side]) == null ? void 0 : _i.length) ? A.parts[side] : presetParts("rural", units), { side, p, ux, uy, z0, cl, dsl: sl[side] - nc, A, surface, step, far, eps: units === "m" ? 3e-3 : 0.01, tg: (what, part) => hitOf(tgOf(side, what, part), p, ux, uy) });
          if (r2.dl.kind === "off") off++;
          sec[side] = [cl, r2.eop, r2.sh, r2.dl];
          (sec.det || (sec.det = {}))[side] = r2.det;
          continue;
        }
        const hW = hitOf(tgOf(side, "width", "eop"), p, ux, uy), hE = hitOf(tgOf(side, "elev", "eop"), p, ux, uy);
        const laneW = hW ? hW.t : A.lane;
        const eopZ = hE ? hE.z : z0 - laneW * sl[side];
        const ls = laneW > 1e-9 ? (z0 - eopZ) / laneW : sl[side];
        const ss = ls > A.shoulderSlope ? ls : A.shoulderSlope;
        const eop = { x: p.x + ux * laneW, y: p.y + uy * laneW, z: eopZ };
        const hSW = hitOf(tgOf(side, "width", "sh"), p, ux, uy), hSE = hitOf(tgOf(side, "elev", "sh"), p, ux, uy);
        const shW = hSW ? Math.max(0, hSW.t - laneW) : A.shoulder;
        const sh = { x: eop.x + ux * shW, y: eop.y + uy * shW, z: hSE ? hSE.z : eop.z - shW * ss };
        const r = ((_j = A.noEnd) == null ? void 0 : _j[side]) ? edgeEnd(sh, ux, uy, units === "m" ? 3e-3 : 0.01) : castSlope(surface, sh, ux, uy, sh.z, A.cut, A.fill, { step: Math.max(0.1, step / 20), far });
        if (r.kind === "off") off++;
        sec[side] = [cl, eop, sh, { x: r.x, y: r.y, z: r.z, kind: r.kind }];
      }
      sections.push(sec);
    }
    const sidePts = (s, side) => s.det ? s.det[side] : s[side];
    const recast = (s, side) => {
      var _a2, _b2, _c2, _d2;
      const pts = sidePts(s, side), sh = pts[pts.length - 2], dl = pts[pts.length - 1], p = alignment.pointAt(s.sta), sx = side === "L" ? -1 : 1;
      const day = custom ? (A.parts[side] || []).find((q) => q.type === "daylight") : null;
      const noEnd = !!(((_a2 = A.noEnd) == null ? void 0 : _a2[side]) || tplOn && ((_d2 = (_c2 = A.regions[(_b2 = s.region) != null ? _b2 : 0]) == null ? void 0 : _c2[side]) == null ? void 0 : _d2.noEnd));
      if (noEnd) {
        const e = units === "m" ? 3e-3 : 0.01;
        dl.x = sh.x + Math.sin(p.dir) * sx * e;
        dl.y = sh.y - Math.cos(p.dir) * sx * e;
        dl.z = sh.z;
        dl.kind = "flat";
        return;
      }
      const r = castSlope(surface, sh, Math.sin(p.dir) * sx, -Math.cos(p.dir) * sx, sh.z, (day == null ? void 0 : day.cut) || A.cut, (day == null ? void 0 : day.fill) || A.fill, { step: Math.max(0.1, step / 20), far });
      dl.x = r.x;
      dl.y = r.y;
      dl.z = r.z;
      dl.kind = r.kind;
    };
    for (const s of sections) for (const w of wid) {
      let e = 0;
      {
        const K3 = w.knots;
        if (s.sta >= K3[0][0] && s.sta <= K3[K3.length - 1][0]) for (let i = 1; i < K3.length; i++) {
          const [s0, w0] = K3[i - 1], [s1, w1] = K3[i];
          if (s.sta <= s1) {
            e = s1 - s0 < 1e-9 ? Math.max(w0, w1) : w0 + (s.sta - s0) / (s1 - s0) * (w1 - w0);
            break;
          }
        }
      }
      if (!(e > 1e-9)) continue;
      const pts = sidePts(s, w.side), eop = s[w.side][1], ie = pts.indexOf(eop), cl0 = pts[0];
      if (ie < 1 || ie >= pts.length - 1) continue;
      const d0 = Math.hypot(eop.x - cl0.x, eop.y - cl0.y), sl = d0 > 1e-9 ? (cl0.z - eop.z) / d0 : 0, p = alignment.pointAt(s.sta), sx = w.side === "L" ? -1 : 1;
      const ux = Math.sin(p.dir) * sx, uy = -Math.cos(p.dir) * sx;
      for (let k = ie; k < pts.length - 1; k++) {
        pts[k].x += ux * e;
        pts[k].y += uy * e;
        pts[k].z -= e * sl;
      }
      (s.widen || (s.widen = {}))[w.side] = (s.widen[w.side] || 0) + e;
      recast(s, w.side);
    }
    for (const s of sections) for (const o of opens) {
      if (s.sta < o.from - 1e-6 || s.sta > o.to + 1e-6) continue;
      const pts = sidePts(s, o.side), cl = pts[0], eop = s[o.side][1], ie = pts.indexOf(eop);
      if (ie < 0 || ie >= pts.length - 2) continue;
      const d0 = Math.hypot(eop.x - cl.x, eop.y - cl.y), sl = d0 > 1e-9 ? (cl.z - eop.z) / d0 : 0;
      for (let k = ie + 1; k < pts.length - 1; k++) {
        pts[k].z = eop.z - Math.hypot(pts[k].x - eop.x, pts[k].y - eop.y) * sl;
        pts[k].open = true;
      }
      (s.open || (s.open = {}))[o.side] = true;
      recast(s, o.side);
    }
    const tieInfo = [];
    if (tieList.length && sections.length >= 2) {
      const N = sections.length, ease2 = (u4) => u4 <= 0 ? 0 : u4 >= 1 ? 1 : u4 * u4 * (3 - 2 * u4);
      const zOf = (g, q) => {
        const z = g.zAt(q.x, q.y);
        return z === null || z === void 0 || !Number.isFinite(z) ? null : z;
      };
      const taken = new Uint8Array(N);
      for (const g of tieList) {
        const inZone = sections.map((s) => {
          const c = sidePts(s, "L")[0];
          return g.inside(c.x, c.y) || g.edges.some((e) => Math.abs(e - s.sta) < 1e-5);
        });
        if (!inZone.some(Boolean)) {
          if (g.end === "start") inZone[0] = true;
          else if (g.end === "end") inZone[N - 1] = true;
          else continue;
        }
        for (let i0 = 0; i0 < N; i0++) {
          if (!inZone[i0]) continue;
          let i1 = i0;
          while (i1 + 1 < N && inZone[i1 + 1]) i1++;
          const snap = (i) => {
            const m = {};
            for (const side of ["L", "R"]) sidePts(sections[i], side).slice(0, -1).forEach((q, k) => {
              const z = zOf(g, q);
              if (z !== null) m[side + (k ? q.code || k : "CL")] = z - q.z;
            });
            return m;
          };
          const dA = snap(i0), dB = snap(i1), clA = (_l = (_k = dA.LCL) != null ? _k : dA.RCL) != null ? _l : 0, clB = (_n = (_m = dB.LCL) != null ? _m : dB.RCL) != null ? _n : 0;
          const cap2 = 0.45 * (to - from), base = units === "m" ? 10 : 30;
          const lenOf = (d) => Math.min(cap2, A.tieLen > 0 ? A.tieLen : Math.max(base, 20 * Math.abs(d)));
          const LA = lenOf(clA), LB = lenOf(clB), sA = sections[i0].sta, sB = sections[i1].sta;
          for (let i = i0; i <= i1; i++) {
            const s = sections[i];
            for (const side of ["L", "R"]) {
              const pts = sidePts(s, side), c = zOf(g, pts[0]), dc = c !== null ? c - pts[0].z : i - i0 <= i1 - i ? clA : clB;
              for (let k = 0; k < pts.length - 1; k++) {
                const z = zOf(g, pts[k]);
                pts[k].z = z !== null ? z : pts[k].z + dc;
              }
              recast(s, side);
            }
            s.tie = { kind: g.kind, id: g.id };
            taken[i] = 1;
          }
          const blend = (i, w, d, dcl) => {
            var _a2;
            const s = sections[i];
            if (taken[i] || !(w > 0)) return;
            for (const side of ["L", "R"]) {
              const pts = sidePts(s, side);
              for (let k = 0; k < pts.length - 1; k++) pts[k].z += w * ((_a2 = d[side + (k ? pts[k].code || k : "CL")]) != null ? _a2 : dcl);
              for (let k = 0; k < pts.length - 1; k++) if (g.inside(pts[k].x, pts[k].y)) {
                const z = zOf(g, pts[k]);
                if (z !== null) pts[k].z = z;
              }
              recast(s, side);
            }
            s.blend = Math.max(s.blend || 0, w);
          };
          for (let i = i0 - 1; i >= 0 && sA - sections[i].sta < LA; i--) blend(i, ease2(1 - (sA - sections[i].sta) / LA), dA, clA);
          for (let i = i1 + 1; i < N && sections[i].sta - sB < LB; i++) blend(i, ease2(1 - (sections[i].sta - sB) / LB), dB, clB);
          tieInfo.push(__spreadProps(__spreadValues({ kind: g.kind, id: g.id, name: g.name || "" }, g.end ? { end: g.end } : {}), { from: sA, to: sB, dz: i0 > 0 ? clA : clB, len: i0 > 0 ? LA : LB }));
          i0 = i1;
        }
      }
    }
    if (sections.length < 2) return empty(t("corr.err.two"));
    if (off) problems.push(t("corr.off", { n: off }));
    if (tplMiss.size) problems.push(t("tpl.err.missing", { n: tplMiss.size }));
    const tgInfo = tgs.map((_o) => {
      var _p = _o, { line: line4 } = _p, g = __objRest(_p, ["line"]);
      return g;
    });
    const line3 = (side, k) => sections.map((s) => s[side][k]);
    const lines = { CL: line3("L", 0), EOP_L: line3("L", 1), SH_L: line3("L", 2), DL_L: line3("L", 3), EOP_R: line3("R", 1), SH_R: line3("R", 2), DL_R: line3("R", 3) };
    if (tplOn) {
      for (const side of ["L", "R"]) {
        const codes = new Set(sections.flatMap((s) => {
          var _a2;
          return (((_a2 = s.det) == null ? void 0 : _a2[side]) || []).map((q) => q.code);
        }).filter((cd2) => cd2 && cd2 !== "DL" && cd2 !== "CL"));
        for (const cd2 of codes) {
          let run = [], n = 0;
          const flush = () => {
            if (run.length >= 2) {
              n++;
              const key = cd2 + "_" + side + (n > 1 ? "." + n : "");
              if (!lines[key]) lines[key] = run;
            }
            run = [];
          };
          for (const s of sections) {
            const q = s.det[side].find((x) => x.code === cd2);
            if (q) run.push(q);
            else flush();
          }
          flush();
        }
      }
    }
    if (custom || railOn) {
      for (const side of ["L", "R"]) {
        const codes = (((_q = sections[0].det) == null ? void 0 : _q[side]) || []).map((q) => q.code).filter((cd2) => cd2 && cd2 !== "DL" && cd2 !== "EOP");
        for (const cd2 of new Set(codes)) {
          const key = cd2 + "_" + side;
          if (!lines[key]) lines[key] = sections.map((s) => s.det[side].find((q) => q.code === cd2)).filter(Boolean);
        }
      }
    }
    const detOf = (s, side) => s.det ? s.det[side] : s[side];
    const region = [...lines.DL_L, ...lines.DL_R.slice().reverse()].map((q) => ({ x: q.x, y: q.y, z: q.z }));
    let crossing2 = false;
    for (let i = 0; i + 1 < sections.length && !crossing2; i++) for (const side of ["L", "R"]) {
      const a = sections[i][side], b = sections[i + 1][side];
      if (cross(a[0], a[3], b[0], b[3])) {
        crossing2 = true;
        break;
      }
    }
    if (crossing2 || !problems.length && selfCrosses(region)) problems.push(t("corr.cross"));
    const points = [];
    for (const s of sections) for (const side of ["L", "R"]) for (const q of detOf(s, side).slice(side === "L" ? 0 : 1)) points.push({ x: q.x, y: q.y, z: q.z });
    const breaklines = Object.entries(lines).map(([name, pts]) => ({ name, pts: pts.map((q) => ({ x: q.x, y: q.y, z: q.z })) }));
    for (const s of sections) breaklines.push({ name: "section", pts: [...detOf(s, "L").slice().reverse(), ...detOf(s, "R").slice(1)].map((q) => ({ x: q.x, y: q.y, z: q.z })) });
    const courses2 = [];
    if (custom) for (const side of ["L", "R"]) {
      const det0 = ((_r = sections[0].det) == null ? void 0 : _r[side]) || [];
      det0.forEach((q, k) => {
        var _a2;
        if (!q.layers || k === 0) return;
        const inner = det0[k - 1].code, edges = [];
        for (const sc of sections) {
          const D3 = ((_a2 = sc.det) == null ? void 0 : _a2[side]) || [], o = D3.find((x) => x.code === q.code), i = D3.find((x) => x.code === inner);
          if (o && i) edges.push({ sta: sc.sta, i: { x: i.x, y: i.y, z: i.z }, o: { x: o.x, y: o.y, z: o.z } });
        }
        if (edges.length >= 2) courses2.push({ side, code: q.code, part: q.part, layers: q.layers, edges });
      });
    }
    const rail = rp ? { plan: rp, rail: A.rail, units, quantities: trackQuantities(sections, A.rail, units), at: (sta) => {
      const z0 = profile2.elevationAt(sta);
      if (z0 === null) return null;
      const h = cantAt(rp, sta);
      return { z0, E: h.E, shape: trackShape(A.rail, { hL: h.L, hR: h.R }, units) };
    } } : null;
    const components = tplOn ? componentQuantities(sections) : null;
    const controls = ctlLog && ctlLog.size ? logRows(ctlLog) : null;
    return { problems, region, points, breaklines, info: __spreadValues(__spreadValues(__spreadValues(__spreadValues(__spreadValues({ sections, lines, from, to, assembly: A, super: sp, targets: tgInfo, courses: courses2 }, tieInfo.length ? { ties: tieInfo } : {}), wid.length ? { widen: wid.map((w) => ({ side: w.side, jid: w.jid, approach: w.approach, turn: w.turn, w: Math.max(...w.knots.map((k) => k[1])), from: w.knots[0][0], to: w.knots[w.knots.length - 1][0] })) } : {}), rail ? { rail } : {}), components ? { components } : {}), controls ? { controls } : {}) };
  }
  function cross(a, b, c, d) {
    const o = (p, q, r) => (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
    const d1 = o(a, b, c), d2 = o(a, b, d), d3 = o(c, d, a), d4 = o(c, d, b);
    return (d1 > 1e-12 && d2 < -1e-12 || d1 < -1e-12 && d2 > 1e-12) && (d3 > 1e-12 && d4 < -1e-12 || d3 < -1e-12 && d4 > 1e-12);
  }
  function courseQuantities(info) {
    const out = [];
    for (const c of (info == null ? void 0 : info.courses) || []) {
      let area5 = 0;
      for (let k = 1; k < c.edges.length; k++) {
        const a = c.edges[k - 1], b = c.edges[k], w = (e) => Math.hypot(e.o.x - e.i.x, e.o.y - e.i.y);
        area5 += (w(a) + w(b)) / 2 * (b.sta - a.sta);
      }
      c.layers.forEach((L, k) => out.push({ side: c.side, code: c.code, part: c.part, k, name: L.name, material: L.material, course: L.course, t: L.t, area: area5, volume: area5 * L.t, length: c.edges[c.edges.length - 1].sta - c.edges[0].sta }));
    }
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/intersection.js
  var TAU = Math.PI * 2;
  var len = (a) => Math.hypot(a.x, a.y);
  var unit2 = (a) => {
    const l = len(a) || 1;
    return { x: a.x / l, y: a.y / l };
  };
  var dot = (a, b) => a.x * b.x + a.y * b.y;
  function cornerFillet({ corner, dirA, dirB, radius, step = 0.05 }) {
    const a = unit2(dirA), b = unit2(dirB), cosPsi = dot(a, b), psi = Math.acos(Math.max(-1, Math.min(1, cosPsi)));
    if (!(radius > 0) || psi < 1e-3 || psi > Math.PI - 1e-3) return null;
    const T = radius / Math.tan(psi / 2), bis = unit2({ x: a.x + b.x, y: a.y + b.y }), cd2 = radius / Math.sin(psi / 2);
    const T1 = { x: corner.x + a.x * T, y: corner.y + a.y * T }, T2 = { x: corner.x + b.x * T, y: corner.y + b.y * T }, centre = { x: corner.x + bis.x * cd2, y: corner.y + bis.y * cd2 };
    const a1 = Math.atan2(T1.y - centre.y, T1.x - centre.x), a2 = Math.atan2(T2.y - centre.y, T2.x - centre.x);
    let d = a2 - a1;
    while (d > Math.PI) d -= TAU;
    while (d < -Math.PI) d += TAU;
    const n = Math.max(2, Math.ceil(Math.abs(d) / step)), arc = [];
    for (let i = 0; i <= n; i++) {
      const t2 = a1 + d * i / n;
      arc.push({ x: centre.x + radius * Math.cos(t2), y: centre.y + radius * Math.sin(t2) });
    }
    return { T1, T2, centre, arc, tangent: T, angle: Math.abs(d), length: radius * Math.abs(d), radius };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/junction-corner.js
  var TAU2 = Math.PI * 2;
  var ease = (u4) => u4 <= 0 ? 0 : u4 >= 1 ? 1 : u4 * u4 * (3 - 2 * u4);
  var hyp2 = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  var dot2 = (a, b) => a.x * b.x + a.y * b.y;
  var crs = (a, b) => a.x * b.y - a.y * b.x;
  var fin8 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var cornerArea = (interior, r) => r * r * (1 / Math.tan(interior / 2) - (Math.PI - interior) / 2);
  var bearingOf = (from, to) => {
    let a = Math.atan2(to.y - from.y, to.x - from.x) * 180 / Math.PI;
    if (a < 0) a += 360;
    return a;
  };
  function junctionCorners(j, major, minor, { radius = 9, radii = null, extra = null } = {}) {
    var _a, _b;
    const problems = [];
    if (!j || !((_a = major == null ? void 0 : major.al) == null ? void 0 : _a.ok) || !((_b = minor == null ? void 0 : minor.al) == null ? void 0 : _b.ok)) return { corners: [], problems };
    if (j.angle < MIN_ANGLE - 1e-9) {
      problems.push({ code: "angle", angle: j.angle });
      return { corners: [], problems };
    }
    const X = tangentCross(major, j.staMajor, minor, j.staMinor);
    if (!X) return { corners: [], problems };
    const pM = major.al.pointAt(X.staA), pN = minor.al.pointAt(X.staB);
    if (!pM || !pN) return { corners: [], problems };
    const dM = { x: Math.cos(pM.dir), y: Math.sin(pM.dir) }, dN = { x: Math.cos(pN.dir), y: Math.sin(pN.dir) };
    const legs = [];
    if (j.end !== "start") legs.push({ k: "b", m: { x: -dN.x, y: -dN.y }, avail: X.staB - minor.from });
    if (j.end !== "end") legs.push({ k: "f", m: { x: dN.x, y: dN.y }, avail: minor.to - X.staB });
    const majors = [{ k: "f", M: dM, avail: major.to - X.staA }, { k: "b", M: { x: -dM.x, y: -dM.y }, avail: X.staA - major.from }];
    const nM = { x: -dM.y, y: dM.x }, corners = [];
    for (const lg of legs) for (const mj of majors) {
      const m = lg.m, M = mj.M, nm = { x: -m.y, y: m.x }, sn = crs(m, M);
      if (Math.abs(sn) < 1e-6 || !(lg.avail > 1e-6) || !(mj.avail > 1e-6)) continue;
      const sgnN = dot2(nm, M) >= 0 ? 1 : -1, alongFwd = dot2(m, dN) > 0;
      const sideMinor = sgnN > 0 === alongFwd ? "L" : "R";
      const sgnM = dot2(nM, m) >= 0 ? 1 : -1, sideMajor = sgnM > 0 ? "L" : "R";
      const offN = minor.w[sideMinor].pave + (extra ? extra(minor.key, sideMinor, lg.k) || 0 : 0), offM = major.w[sideMajor].pave + (extra ? extra(major.key, sideMajor, mj.k) || 0 : 0);
      const a = { x: nm.x * sgnN * offN, y: nm.y * sgnN * offN }, b = { x: nM.x * sgnM * offM, y: nM.y * sgnM * offM }, dx = b.x - a.x, dy = b.y - a.y, den = -crs(m, M);
      const tau = (dx * -M.y - dy * -M.x) / den, sigma = (m.x * dy - m.y * dx) / den;
      const C = { x: X.x + a.x + m.x * tau, y: X.y + a.y + m.y * tau };
      const psi = Math.acos(Math.max(-1, Math.min(1, dot2(m, M))));
      const key = lg.k + mj.k, requested = radii && fin8(radii[key]) ? radii[key] : radius;
      const kind = psi < Math.PI / 2 - 1e-6 ? "acute" : psi > Math.PI / 2 + 1e-6 ? "obtuse" : "right";
      const base = { key, minorLeg: lg.k, majorLeg: mj.k, sideMinor, sideMajor, C, interior: psi, turn: Math.PI - psi, kind, requested };
      if (!(requested > 0)) {
        corners.push(__spreadProps(__spreadValues({}, base), { radius: 0, clamped: false, T1: C, T2: C, centre: C, arc: [], tangent: 0, area: 0, length: 0, bearing: bearingOf(X, C) }));
        continue;
      }
      let r = requested, clamped = false;
      const T0 = r / Math.tan(psi / 2), Tmax = Math.min(0.95 * lg.avail - tau, 0.95 * mj.avail - sigma);
      if (T0 > Tmax) {
        if (!(Tmax > 1e-3)) {
          problems.push({ code: "radius.none", corner: key });
          corners.push(__spreadProps(__spreadValues({}, base), { radius: 0, clamped: true, T1: C, T2: C, centre: C, arc: [], tangent: 0, area: 0, length: 0, bearing: bearingOf(X, C) }));
          continue;
        }
        r = Tmax * Math.tan(psi / 2);
        clamped = true;
        problems.push({ code: "radius.long", corner: key, requested, radius: r });
      }
      const f = cornerFillet({ corner: C, dirA: m, dirB: M, radius: r, step: 0.06 });
      if (!f) {
        corners.push(__spreadProps(__spreadValues({}, base), { radius: 0, clamped, T1: C, T2: C, centre: C, arc: [], tangent: 0, area: 0, length: 0, bearing: bearingOf(X, C) }));
        continue;
      }
      corners.push(__spreadProps(__spreadValues({}, base), { radius: r, clamped, T1: f.T1, T2: f.T2, centre: f.centre, arc: f.arc, tangent: f.tangent, area: cornerArea(psi, r), length: f.length, bearing: bearingOf(C, f.centre) }));
    }
    return { corners, problems };
  }
  function laneZ(info, al) {
    const secs = (info == null ? void 0 : info.sections) || [], n = secs.length;
    if (n < 2 || !(al == null ? void 0 : al.ok)) return () => null;
    const plane = (s, side) => {
      const a = s.det ? s.det[side] : s[side], cl = a[0], eop = s[side][1], d = hyp2(cl, eop);
      return { z: cl.z, k: d > 1e-9 ? (cl.z - eop.z) / d : 0 };
    };
    return (x, y) => {
      const q = al.stationOffset(x, y);
      if (!q || q.outside || q.sta < secs[0].sta - 1e-6 || q.sta > secs[n - 1].sta + 1e-6) return null;
      const side = q.off >= 0 ? "R" : "L", o = Math.abs(q.off);
      let lo = 0, hi = n - 1;
      while (hi - lo > 1) {
        const m = lo + hi >> 1;
        if (secs[m].sta <= q.sta) lo = m;
        else hi = m;
      }
      const a = plane(secs[lo], side), b = plane(secs[hi], side), L = secs[hi].sta - secs[lo].sta, f = L > 1e-9 ? Math.min(1, Math.max(0, (q.sta - secs[lo].sta) / L)) : 0;
      const za = a.z - o * a.k, zb = b.z - o * b.k;
      return za + f * (zb - za);
    };
  }
  function cornerPiece(corner, zMinor, zMajor, { spacing, inset = 0.03 } = {}) {
    var _a, _b, _c, _d, _e, _f;
    const { C, T1, T2, arc } = corner;
    if (!(corner.radius > 0) || arc.length < 3) return null;
    const sp = spacing > 0 ? spacing : Math.max(corner.radius / 6, 0.25);
    const zn = (p) => {
      const z = zMinor(p.x, p.y);
      return z === null || z === void 0 || !Number.isFinite(z) ? null : z;
    };
    const zm = (p) => {
      const z = zMajor(p.x, p.y);
      return z === null || z === void 0 || !Number.isFinite(z) ? null : z;
    };
    const zC = (_a = zm(C)) != null ? _a : zn(C), z1 = (_b = zn(T1)) != null ? _b : zC, z2 = (_c = zm(T2)) != null ? _c : zC;
    if (zC === null || z1 === null || z2 === null) return null;
    const zCn = (_d = zn(C)) != null ? _d : zC, dz = zC - zCn;
    const lerp2 = (p, q, u4) => ({ x: p.x + (q.x - p.x) * u4, y: p.y + (q.y - p.y) * u4 });
    const n1 = Math.max(2, Math.ceil(hyp2(C, T1) / sp)), e1 = [];
    for (let i = 0; i <= n1; i++) {
      const u4 = i / n1, p = lerp2(C, T1, u4);
      e1.push(__spreadProps(__spreadValues({}, p), { z: i === 0 ? zC : i === n1 ? z1 : ((_e = zn(p)) != null ? _e : z1) + (1 - u4) * dz }));
    }
    const n2 = Math.max(2, Math.ceil(hyp2(T2, C) / sp)), e2 = [];
    for (let i = 0; i <= n2; i++) {
      const u4 = i / n2, p = lerp2(T2, C, u4);
      e2.push(__spreadProps(__spreadValues({}, p), { z: i === 0 ? z2 : i === n2 ? zC : (_f = zm(p)) != null ? _f : zC }));
    }
    let len2 = 0;
    const cum = [0];
    for (let i = 1; i < arc.length; i++) {
      len2 += hyp2(arc[i], arc[i - 1]);
      cum.push(len2);
    }
    const arcZ = arc.map((p, i) => ({ x: p.x, y: p.y, z: z1 + (z2 - z1) * ease(len2 > 0 ? cum[i] / len2 : 0) }));
    arcZ[0] = __spreadProps(__spreadValues({}, arcZ[0]), { x: T1.x, y: T1.y, z: z1 });
    arcZ[arcZ.length - 1] = __spreadProps(__spreadValues({}, arcZ[arcZ.length - 1]), { x: T2.x, y: T2.y, z: z2 });
    const unit3 = (a, b) => {
      const l = hyp2(a, b) || 1;
      return { x: (b.x - a.x) / l, y: (b.y - a.y) / l };
    };
    const nu1 = unit3(T1, corner.centre), nu2 = unit3(T2, corner.centre), kC = inset / (1 + dot2(nu1, nu2));
    const mv1 = (p, i, n) => i === 0 ? __spreadProps(__spreadValues({}, p), { x: p.x + (nu1.x + nu2.x) * kC, y: p.y + (nu1.y + nu2.y) * kC }) : __spreadProps(__spreadValues({}, p), { x: p.x + n.x * inset, y: p.y + n.y * inset });
    const E1 = e1.map((p, i) => mv1(p, i, nu1)), E2 = e2.map((p, i) => i === e2.length - 1 ? mv1(p, 0, nu2) : __spreadProps(__spreadValues({}, p), { x: p.x + nu2.x * inset, y: p.y + nu2.y * inset }));
    arcZ[0] = __spreadProps(__spreadValues({}, arcZ[0]), { x: E1[E1.length - 1].x, y: E1[E1.length - 1].y });
    arcZ[arcZ.length - 1] = __spreadProps(__spreadValues({}, arcZ[arcZ.length - 1]), { x: E2[0].x, y: E2[0].y });
    const poly = [...E1, ...arcZ.slice(1, -1), ...E2.slice(0, -1)].map((p) => ({ x: p.x, y: p.y, z: p.z }));
    const region = poly.map((p) => ({ x: p.x, y: p.y }));
    const mv = padZAt({ pts: poly });
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, zlo = Infinity, zhi = -Infinity;
    for (const p of poly) {
      x0 = Math.min(x0, p.x);
      y0 = Math.min(y0, p.y);
      x1 = Math.max(x1, p.x);
      y1 = Math.max(y1, p.y);
      zlo = Math.min(zlo, p.z);
      zhi = Math.max(zhi, p.z);
    }
    const points = [], clear = sp * 0.35, nearEdge = (p) => {
      for (let i = 0; i < poly.length; i++) {
        const a = poly[i], b = poly[(i + 1) % poly.length], ex = b.x - a.x, ey = b.y - a.y, L = ex * ex + ey * ey, u4 = L ? Math.max(0, Math.min(1, ((p.x - a.x) * ex + (p.y - a.y) * ey) / L)) : 0;
        if (Math.hypot(p.x - a.x - ex * u4, p.y - a.y - ey * u4) < clear) return true;
      }
      return false;
    };
    for (let x = Math.ceil(x0 / sp) * sp; x <= x1; x += sp) for (let y = Math.ceil(y0 / sp) * sp; y <= y1; y += sp) {
      const p = { x, y };
      if (!pointInPoly(x, y, region) || nearEdge(p)) continue;
      const z = mv(x, y);
      if (z === null || !Number.isFinite(z)) continue;
      points.push({ x, y, z: Math.min(zhi, Math.max(zlo, z)) });
    }
    const breaklines = [
      { name: "return", pts: arcZ },
      { name: "return-edge", pts: E1.slice().reverse() },
      // T1 → C
      { name: "return-edge", pts: E2.slice().reverse() }
      // C → T2
    ];
    const fan = [];
    for (let i = 0; i + 1 < arcZ.length; i++) fan.push([{ x: E1[0].x, y: E1[0].y, z: zC }, arcZ[i], arcZ[i + 1]]);
    return { region, points, breaklines, poly, fan };
  }
  function turnWidenings(corridor2, junctions, key, { units = "ft", from = -Infinity, to = Infinity } = {}) {
    const out = [];
    for (const q of (corridor2 == null ? void 0 : corridor2.turns) || []) {
      const jn = (junctions || []).find((x) => x.id === q.j && (x.major === key || x.minor === key));
      if (!(jn == null ? void 0 : jn.mouth)) continue;
      const role = jn.major === key ? "major" : "minor", mouth = jn.mouth[role], problems = [];
      const sE = mouth == null ? void 0 : mouth[q.approach];
      if (sE === null || sE === void 0 || !Number.isFinite(sE)) continue;
      const other = q.approach === "before" ? mouth.after : mouth.before;
      const dirn = q.approach === "before" ? -1 : 1, w = q.w, taper = q.taper, storage = q.storage;
      const side = q.approach === "before" === (q.turn === "left") ? "L" : "R";
      const sFull = sE + dirn * storage, sS = sFull + dirn * taper, far = other !== null && other !== void 0 && Number.isFinite(other) ? other : sE - dirn * 3 * w;
      const knots = q.approach === "before" ? [...taper > 0 ? [[sS, 0]] : [[sS - 1e-4, 0]], [sFull, w], [sE, w], [far, 0]] : [[far, 0], [sE, w], [sFull, w], ...taper > 0 ? [[sS, 0]] : [[sS + 1e-4, 0]]];
      const ks = knots.slice().sort((a, b) => a[0] - b[0]);
      if (Math.min(sS, sE) < from - 1e-6 || Math.max(sS, sE) > to + 1e-6) problems.push({ code: "turn.short", need: Math.abs(sS - sE) });
      out.push({ jid: q.j, side, approach: q.approach, turn: q.turn, w, taper, storage, knots: ks, from: Math.min(sS, far), to: Math.max(sS, far), mouth: sE, problems });
    }
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/surface-volume.js
  var fin9 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var MAX_PIECES = 4e5;
  var Sum = class {
    constructor() {
      this.s = 0;
      this.c = 0;
    }
    add(x) {
      const t2 = this.s + x;
      this.c += Math.abs(this.s) >= Math.abs(x) ? this.s - t2 + x : x - t2 + this.s;
      this.s = t2;
    }
    get v() {
      return this.s + this.c;
    }
  };
  function meshOf(s) {
    const { X, Y, Z: Z2, tris, ox, oy } = s;
    const n = X.length, x = new Float64Array(n), y = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      x[i] = X[i] + ox;
      y[i] = Y[i] + oy;
    }
    return { n, X: x, Y: y, Z: Z2, tris, nT: tris.length / 3, bounds: s.bounds || boundsOf(x, y, tris) };
  }
  function boundsOf(x, y, tris) {
    let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
    for (let i = 0; i < tris.length; i++) {
      const k = tris[i];
      if (x[k] < a) a = x[k];
      if (x[k] > c) c = x[k];
      if (y[k] < b) b = y[k];
      if (y[k] > d) d = y[k];
    }
    return { minX: a, minY: b, maxX: c, maxY: d };
  }
  function planeOf(m, t2, cx, cy) {
    const a = m.tris[3 * t2], b = m.tris[3 * t2 + 1], c = m.tris[3 * t2 + 2];
    const x0 = m.X[a] - cx, y0 = m.Y[a] - cy, x1 = m.X[b] - cx, y1 = m.Y[b] - cy, x2 = m.X[c] - cx, y2 = m.Y[c] - cy;
    const det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
    if (!(Math.abs(det) > 1e-12)) return null;
    const dz1 = m.Z[b] - m.Z[a], dz2 = m.Z[c] - m.Z[a];
    const gx = (dz1 * (y2 - y0) - dz2 * (y1 - y0)) / det, gy = (dz2 * (x1 - x0) - dz1 * (x2 - x0)) / det;
    const ccw2 = det > 0;
    return { z0: m.Z[a] - gx * x0 - gy * y0, gx, gy, tri: ccw2 ? [x0, y0, x1, y1, x2, y2] : [x0, y0, x2, y2, x1, y1], det };
  }
  function clipTri(poly, tri) {
    let cur = poly;
    for (let e = 0; e < 3 && cur.length >= 6; e++) {
      const ax = tri[2 * e], ay = tri[2 * e + 1], bx = tri[2 * ((e + 1) % 3)], by = tri[2 * ((e + 1) % 3) + 1];
      const ex = bx - ax, ey = by - ay, out = [], n = cur.length / 2;
      for (let i = 0; i < n; i++) {
        const j = (i + 1) % n, px = cur[2 * i], py = cur[2 * i + 1], qx = cur[2 * j], qy = cur[2 * j + 1];
        const fp = ex * (py - ay) - ey * (px - ax), fq = ex * (qy - ay) - ey * (qx - ax);
        if (fp >= 0) out.push(px, py);
        if (fp > 0 && fq < 0 || fp < 0 && fq > 0) {
          const u4 = fp / (fp - fq);
          out.push(px + (qx - px) * u4, py + (qy - py) * u4);
        }
      }
      cur = out;
    }
    return cur.length >= 6 ? cur : null;
  }
  var polyArea4 = (p) => {
    let s = 0;
    const n = p.length / 2;
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n;
      s += p[2 * i] * p[2 * j + 1] - p[2 * j] * p[2 * i + 1];
    }
    return s / 2;
  };
  function splitZero(xy4, d) {
    const n = d.length, res = {};
    for (const sign of [1, -1]) {
      const px = [], pd = [], cross3 = [];
      for (let i = 0; i < n; i++) {
        const j = (i + 1) % n, fp = sign * d[i], fq = sign * d[j];
        if (fp >= 0) {
          px.push(xy4[2 * i], xy4[2 * i + 1]);
          pd.push(d[i]);
        }
        if (fp > 0 && fq < 0 || fp < 0 && fq > 0) {
          const u4 = fp / (fp - fq), x = xy4[2 * i] + (xy4[2 * j] - xy4[2 * i]) * u4, y = xy4[2 * i + 1] + (xy4[2 * j + 1] - xy4[2 * i + 1]) * u4;
          px.push(x, y);
          pd.push(0);
          cross3.push(x, y);
        }
      }
      res[sign > 0 ? "pos" : "neg"] = pd.length >= 3 ? { xy: px, d: pd } : null;
      if (sign > 0 && cross3.length === 4) res.seg = cross3;
    }
    return res;
  }
  function prismOf(poly) {
    const n = poly.d.length;
    let v2 = 0, a = 0;
    for (let k = 1; k < n - 1; k++) {
      const ax = poly.xy[2 * k] - poly.xy[0], ay = poly.xy[2 * k + 1] - poly.xy[1], bx = poly.xy[2 * k + 2] - poly.xy[0], by = poly.xy[2 * k + 3] - poly.xy[1];
      const ar = Math.abs(ax * by - ay * bx) / 2;
      a += ar;
      v2 += ar * (poly.d[0] + poly.d[k] + poly.d[k + 1]) / 3;
    }
    return { v: v2, a };
  }
  function triangulateOutline(pts, scale2 = 1) {
    const n = pts.length;
    if (n < 3) return null;
    let idx = pts.map((_, i) => i);
    const area5 = (() => {
      let s = 0;
      for (let i = 0; i < n; i++) {
        const p = pts[i], q = pts[(i + 1) % n];
        s += p.x * q.y - q.x * p.y;
      }
      return s / 2;
    })();
    if (!(Math.abs(area5) > 1e-12 * scale2 * scale2)) return null;
    if (area5 < 0) idx.reverse();
    const P4 = (i) => pts[i];
    const cross3 = (a, b, c) => (P4(b).x - P4(a).x) * (P4(c).y - P4(a).y) - (P4(b).y - P4(a).y) * (P4(c).x - P4(a).x);
    const inside4 = (a, b, c, p) => cross3(a, b, p) >= 0 && cross3(b, c, p) >= 0 && cross3(c, a, p) >= 0;
    const out = [];
    let guard = 0;
    while (idx.length > 3 && guard++ < n * n + 10) {
      let cut = false;
      for (let k = 0; k < idx.length; k++) {
        const a = idx[(k + idx.length - 1) % idx.length], b = idx[k], c = idx[(k + 1) % idx.length];
        if (!(cross3(a, b, c) > 1e-14 * scale2 * scale2)) continue;
        let ear = true;
        for (const q of idx) {
          if (q === a || q === b || q === c) continue;
          const pq = P4(q);
          if (pq.x === P4(a).x && pq.y === P4(a).y || pq.x === P4(b).x && pq.y === P4(b).y || pq.x === P4(c).x && pq.y === P4(c).y) continue;
          if (inside4(a, b, c, q)) {
            ear = false;
            break;
          }
        }
        if (!ear) continue;
        out.push([P4(a).x, P4(a).y, P4(b).x, P4(b).y, P4(c).x, P4(c).y]);
        idx.splice(k, 1);
        cut = true;
        break;
      }
      if (!cut) {
        const z = idx.findIndex((b, k) => Math.abs(cross3(idx[(k + idx.length - 1) % idx.length], b, idx[(k + 1) % idx.length])) <= 1e-14 * scale2 * scale2);
        if (z < 0) return null;
        idx.splice(z, 1);
      }
    }
    if (idx.length === 3 && cross3(idx[0], idx[1], idx[2]) > 0) out.push([P4(idx[0]).x, P4(idx[0]).y, P4(idx[1]).x, P4(idx[1]).y, P4(idx[2]).x, P4(idx[2]).y]);
    return out.length ? out : null;
  }
  var insidePoly = (x, y, poly) => {
    let o = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const p = poly[i], q = poly[j];
      if (p.y > y !== q.y > y && x < (q.x - p.x) * (y - p.y) / (q.y - p.y) + p.x) o = !o;
    }
    return o;
  };
  var insideAny = (x, y, polys) => {
    for (let k = 0; k < polys.length; k++) if (insidePoly(x, y, polys[k])) return true;
    return false;
  };
  function prismMethod(A, B2, region, keep, visit = null) {
    const ba = A.bounds, bb2 = B2.bounds;
    let b = { minX: Math.max(ba.minX, bb2.minX), minY: Math.max(ba.minY, bb2.minY), maxX: Math.min(ba.maxX, bb2.maxX), maxY: Math.min(ba.maxY, bb2.maxY) };
    if (region == null ? void 0 : region.length) {
      const r = { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity };
      for (const poly of region) for (const p of poly) {
        r.minX = Math.min(r.minX, p.x);
        r.minY = Math.min(r.minY, p.y);
        r.maxX = Math.max(r.maxX, p.x);
        r.maxY = Math.max(r.maxY, p.y);
      }
      b = { minX: Math.max(b.minX, r.minX), minY: Math.max(b.minY, r.minY), maxX: Math.min(b.maxX, r.maxX), maxY: Math.min(b.maxY, r.maxY) };
    }
    const W = b.maxX - b.minX, H = b.maxY - b.minY;
    if (!(W > 0 && H > 0)) return { ok: false, why: "empty" };
    const cx = (b.minX + b.maxX) / 2, cy = (b.minY + b.maxY) / 2, scale2 = Math.max(W, H);
    let rtris = null;
    if (region == null ? void 0 : region.length) {
      rtris = [];
      for (const poly of region) {
        const tr = triangulateOutline(poly.map((p) => ({ x: p.x - cx, y: p.y - cy })), scale2);
        if (!tr) return { ok: false, why: "outline" };
        rtris.push(...tr);
      }
      for (const t2 of rtris) {
        t2.bx0 = Math.min(t2[0], t2[2], t2[4]);
        t2.bx1 = Math.max(t2[0], t2[2], t2[4]);
        t2.by0 = Math.min(t2[1], t2[3], t2[5]);
        t2.by1 = Math.max(t2[1], t2[3], t2[5]);
      }
    }
    const cell = Math.max(scale2 / 2e3, Math.sqrt(W * H / Math.max(1, B2.nT)) * 1.5);
    const gx = Math.max(1, Math.min(2e3, Math.ceil(W / cell))), gy = Math.max(1, Math.min(2e3, Math.ceil(H / cell)));
    const gcw = W / gx, gch = H / gy;
    const grid = new Array(gx * gy);
    const planesB = new Array(B2.nT), boxB = new Float64Array(B2.nT * 4);
    const cellRange = (x0, x1, y0, y1) => [Math.max(0, Math.floor((x0 - b.minX) / gcw)), Math.min(gx - 1, Math.floor((x1 - b.minX) / gcw)), Math.max(0, Math.floor((y0 - b.minY) / gch)), Math.min(gy - 1, Math.floor((y1 - b.minY) / gch))];
    for (let t2 = 0; t2 < B2.nT; t2++) {
      const i = B2.tris[3 * t2], j = B2.tris[3 * t2 + 1], k = B2.tris[3 * t2 + 2];
      const x0 = Math.min(B2.X[i], B2.X[j], B2.X[k]), x1 = Math.max(B2.X[i], B2.X[j], B2.X[k]), y0 = Math.min(B2.Y[i], B2.Y[j], B2.Y[k]), y1 = Math.max(B2.Y[i], B2.Y[j], B2.Y[k]);
      boxB[4 * t2] = x0;
      boxB[4 * t2 + 1] = x1;
      boxB[4 * t2 + 2] = y0;
      boxB[4 * t2 + 3] = y1;
      if (x1 < b.minX || x0 > b.maxX || y1 < b.minY || y0 > b.maxY) continue;
      const [c0, c1, r0, r1] = cellRange(x0, x1, y0, y1);
      for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) (grid[r * gx + c] || (grid[r * gx + c] = [])).push(t2);
    }
    const stamp = new Int32Array(B2.nT).fill(-1);
    const cut = new Sum(), fill2 = new Sum(), cutA = new Sum(), fillA = new Sum();
    let maxCut = 0, maxFill = 0, count2 = 0, truncated = false;
    const pieces = [], zero = [];
    const tiny = 1e-12 * scale2 * scale2;
    const take = (poly, planeA, planeB, ta, tb) => {
      const m = poly.length / 2, d = new Array(m);
      for (let i = 0; i < m; i++) {
        const x = poly[2 * i], y = poly[2 * i + 1];
        d[i] = planeB.z0 + planeB.gx * x + planeB.gy * y - (planeA.z0 + planeA.gx * x + planeA.gy * y);
      }
      const sp = splitZero(poly, d);
      if (sp.seg) zero.push([sp.seg[0] + cx, sp.seg[1] + cy, sp.seg[2] + cx, sp.seg[3] + cy]);
      for (const [part, sign] of [[sp.pos, 1], [sp.neg, -1]]) {
        if (!part) continue;
        const pr = prismOf(part);
        if (!(pr.a > tiny)) continue;
        count2++;
        if (visit) visit(part.xy, part.d, planeA, planeB, cx, cy, ta, tb, pr.a);
        let top = 0;
        for (const v2 of part.d) top = Math.max(top, Math.abs(v2));
        if (sign > 0) {
          fill2.add(pr.v);
          fillA.add(pr.a);
          if (top > maxFill) maxFill = top;
        } else {
          cut.add(-pr.v);
          cutA.add(pr.a);
          if (top > maxCut) maxCut = top;
        }
        if (keep) {
          if (pieces.length < MAX_PIECES) {
            const xy4 = new Array(part.xy.length);
            for (let i = 0; i < xy4.length; i += 2) {
              xy4[i] = part.xy[i] + cx;
              xy4[i + 1] = part.xy[i + 1] + cy;
            }
            pieces.push({ xy: xy4, d: part.d });
          } else truncated = true;
        }
      }
    };
    for (let ta = 0; ta < A.nT; ta++) {
      const i = A.tris[3 * ta], j = A.tris[3 * ta + 1], k = A.tris[3 * ta + 2];
      const x0 = Math.min(A.X[i], A.X[j], A.X[k]), x1 = Math.max(A.X[i], A.X[j], A.X[k]), y0 = Math.min(A.Y[i], A.Y[j], A.Y[k]), y1 = Math.max(A.Y[i], A.Y[j], A.Y[k]);
      if (x1 < b.minX || x0 > b.maxX || y1 < b.minY || y0 > b.maxY) continue;
      const pa = planeOf(A, ta, cx, cy);
      if (!pa) continue;
      const [c0, c1, r0, r1] = cellRange(x0, x1, y0, y1);
      for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) {
        const list2 = grid[r * gx + c];
        if (!list2) continue;
        for (const tb of list2) {
          if (stamp[tb] === ta) continue;
          stamp[tb] = ta;
          if (boxB[4 * tb + 1] < x0 || boxB[4 * tb] > x1 || boxB[4 * tb + 3] < y0 || boxB[4 * tb + 2] > y1) continue;
          let pb = planesB[tb];
          if (pb === void 0) pb = planesB[tb] = planeOf(B2, tb, cx, cy);
          if (!pb) continue;
          let poly = clipTri(pa.tri, pb.tri);
          if (!poly || !(Math.abs(polyArea4(poly)) > tiny)) continue;
          if (rtris) {
            let px0 = Infinity, px1 = -Infinity, py0 = Infinity, py1 = -Infinity;
            for (let q = 0; q < poly.length; q += 2) {
              px0 = Math.min(px0, poly[q]);
              px1 = Math.max(px1, poly[q]);
              py0 = Math.min(py0, poly[q + 1]);
              py1 = Math.max(py1, poly[q + 1]);
            }
            for (const rt of rtris) {
              if (rt.bx1 < px0 || rt.bx0 > px1 || rt.by1 < py0 || rt.by0 > py1) continue;
              const sub = clipTri(poly, rt);
              if (sub && Math.abs(polyArea4(sub)) > tiny) take(sub, pa, pb, ta, tb);
            }
          } else take(poly, pa, pb, ta, tb);
        }
      }
    }
    return { ok: true, method: "prism", cut: cut.v, fill: fill2.v, cutArea: cutA.v, fillArea: fillA.v, maxCut, maxFill, count: count2, pieces, zero, truncated };
  }
  function niceCell(v2) {
    if (!(v2 > 0)) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v2))), m = v2 / p;
    return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p;
  }
  function gridMethod(base, comp, region, cellIn, keep) {
    const ba = base.bounds, bb2 = comp.bounds;
    let b = { minX: Math.max(ba.minX, bb2.minX), minY: Math.max(ba.minY, bb2.minY), maxX: Math.min(ba.maxX, bb2.maxX), maxY: Math.min(ba.maxY, bb2.maxY) };
    if (region == null ? void 0 : region.length) {
      const r = { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity };
      for (const poly of region) for (const p of poly) {
        r.minX = Math.min(r.minX, p.x);
        r.minY = Math.min(r.minY, p.y);
        r.maxX = Math.max(r.maxX, p.x);
        r.maxY = Math.max(r.maxY, p.y);
      }
      b = { minX: Math.max(b.minX, r.minX), minY: Math.max(b.minY, r.minY), maxX: Math.min(b.maxX, r.maxX), maxY: Math.min(b.maxY, r.maxY) };
    }
    const W = b.maxX - b.minX, H = b.maxY - b.minY;
    if (!(W > 0 && H > 0)) return { ok: false, why: "empty" };
    let c = cellIn > 0 ? cellIn : niceCell(Math.sqrt(W * H / 25e4)), raised = false;
    while (W / c * (H / c) > 4e6) {
      c *= 2;
      raised = true;
    }
    const i0 = Math.floor(b.minX / c), i1 = Math.ceil(b.maxX / c), j0 = Math.floor(b.minY / c), j1 = Math.ceil(b.maxY / c);
    const cut = new Sum(), fill2 = new Sum();
    let cells = 0, nc = 0, nf = 0, maxCut = 0, maxFill = 0, truncated = false;
    const pieces = [], A = c * c;
    for (let j = j0; j < j1; j++) {
      const y = (j + 0.5) * c;
      for (let i = i0; i < i1; i++) {
        const x = (i + 0.5) * c;
        if ((region == null ? void 0 : region.length) && !insideAny(x, y, region)) continue;
        const z0 = base.elevationAt(x, y), z1 = comp.elevationAt(x, y);
        if (z0 === null || z1 === null) continue;
        cells++;
        const dz = z1 - z0;
        if (dz > 0) {
          fill2.add(dz * A);
          nf++;
          if (dz > maxFill) maxFill = dz;
        } else if (dz < 0) {
          cut.add(-dz * A);
          nc++;
          if (-dz > maxCut) maxCut = -dz;
        }
        if (keep) {
          if (pieces.length < MAX_PIECES) pieces.push({ xy: [x - c / 2, y - c / 2, x + c / 2, y - c / 2, x + c / 2, y + c / 2, x - c / 2, y + c / 2], d: [dz, dz, dz, dz] });
          else truncated = true;
        }
      }
    }
    return { ok: true, method: "grid", cut: cut.v, fill: fill2.v, cutArea: nc * A, fillArea: nf * A, maxCut, maxFill, cell: c, cells, raised, pieces, zero: [], truncated };
  }
  function compareSurfaces(base, comp, { method = "prism", cell = 0, region = null, shrink: shrink2 = 0, swell = 0, keep = true } = {}) {
    if (!base || !comp) return { ok: false, why: "nosurface" };
    const rg = region && region.length ? region.filter((p) => p && p.length >= 3) : null;
    const t0 = Date.now();
    const r = method === "grid" ? gridMethod(base, comp, rg, fin9(cell) ? cell : 0, keep) : prismMethod(meshOf(base), meshOf(comp), rg, keep);
    if (!r.ok) return r;
    const s = Math.min(99, Math.max(0, fin9(shrink2) ? shrink2 : 0)), w = Math.min(500, Math.max(0, fin9(swell) ? swell : 0));
    r.net = r.fill - r.cut;
    r.area = r.cutArea + r.fillArea;
    r.shrink = s;
    r.swell = w;
    r.usable = r.cut * (1 - s / 100);
    r.netAfterShrink = r.usable - r.fill;
    r.loose = r.cut * (1 + w / 100);
    r.ms = Date.now() - t0;
    return r;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/earthwork.js
  function cellsInside(ground2, polygon, { cell } = {}) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const p of polygon) {
      x0 = Math.min(x0, p.x);
      y0 = Math.min(y0, p.y);
      x1 = Math.max(x1, p.x);
      y1 = Math.max(y1, p.y);
    }
    if (!(x1 > x0 && y1 > y0)) return [];
    const c = cell > 0 ? cell : Math.sqrt((x1 - x0) * (y1 - y0) / 2e4);
    const inside4 = (x, y) => pointInPolygon(x, y, polygon);
    const out = [];
    for (let y = y0 + c / 2; y < y1; y += c) for (let x = x0 + c / 2; x < x1; x += c) {
      if (!inside4(x, y)) continue;
      const z = ground2.elevationAt(x, y);
      if (z !== null && z !== void 0 && Number.isFinite(z)) out.push({ x, y, zg: z });
    }
    out.cell = c;
    return out;
  }
  function volumes(cells, designOf, z0, { area: area5 = 1, factor = 1 } = {}) {
    let cut = 0, fill2 = 0;
    for (const p of cells) {
      const dz = designOf(p.x, p.y, z0) - p.zg;
      if (dz > 0) fill2 += dz;
      else cut -= dz;
    }
    cut *= area5;
    fill2 *= area5;
    return { cut, fill: fill2, usable: cut * factor, net: cut * factor - fill2 };
  }
  function balanceLevel(cells, designOf, { area: area5 = 1, factor = 1, lo = null, hi = null } = {}) {
    if (!cells.length) return { z0: 0, cut: 0, fill: 0, net: 0, ok: false };
    let a = lo, b = hi;
    if (a === null || b === null) {
      let mn = Infinity, mx = -Infinity;
      for (const p of cells) {
        const d = designOf(p.x, p.y, 0);
        mn = Math.min(mn, p.zg - d);
        mx = Math.max(mx, p.zg - d);
      }
      a = mn - 1;
      b = mx + 1;
    }
    for (let k = 0; k < 80; k++) {
      const m = (a + b) / 2;
      if (volumes(cells, designOf, m, { area: area5, factor }).net > 0) a = m;
      else b = m;
    }
    const z0 = (a + b) / 2, v2 = volumes(cells, designOf, z0, { area: area5, factor });
    return { z0, cut: v2.cut, fill: v2.fill, net: v2.net, ok: true };
  }
  var planeOf2 = ({ cx = 0, cy = 0, gx = 0, gy = 0 } = {}) => (x, y, z0) => z0 + gx * (x - cx) + gy * (y - cy);

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/sections.js
  var MAX_SECTIONS = 2e3;
  function SAMPLE_DEFAULTS(units = "ft") {
    return units === "m" ? { step: 20, left: 30, right: 30 } : { step: 50, left: 100, right: 100 };
  }
  function sampleStations(al, { step, extra = [], from, to } = {}) {
    var _a;
    if (!(al == null ? void 0 : al.ok)) return [];
    const lo = Math.max(al.start, Number.isFinite(from) ? from : al.start), hi = Math.min(al.end, Number.isFinite(to) ? to : al.end);
    if (!(hi >= lo)) return [];
    const st = /* @__PURE__ */ new Set([lo, hi]);
    if (step > 0) for (let k = Math.ceil(lo / step - 1e-9); k * step < hi - 1e-9 && st.size < MAX_SECTIONS; k++) st.add(Number((k * step).toFixed(6)));
    for (const k of ((_a = al.keyStations) == null ? void 0 : _a.call(al)) || []) if (k.sta > lo && k.sta < hi) st.add(k.sta);
    for (const s of extra) if (s >= lo && s <= hi) st.add(s);
    const out = [...st].sort((a, b) => a - b).filter((s, i, a) => !i || s - a[i - 1] > 1e-6);
    return out.slice(0, MAX_SECTIONS);
  }
  function sampleLine(al, sta, left, right) {
    const p = al.pointAt(sta);
    const rx = Math.sin(p.dir), ry = -Math.cos(p.dir);
    return { sta, c: { x: p.x, y: p.y }, a: { x: p.x - rx * left, y: p.y - ry * left }, b: { x: p.x + rx * right, y: p.y + ry * right }, dir: p.dir, left, right };
  }
  function surfaceSection(surface, a, b, offA, offB) {
    if (!surface) return [];
    const { X, Y, tris, ox, oy } = surface;
    const ax = a.x - ox, ay = a.y - oy, bx = b.x - ox, by = b.y - oy, dx = bx - ax, dy = by - ay;
    const L = Math.hypot(dx, dy);
    if (!(L > 0)) return [];
    const ts = [0, 1];
    const g = surface.grid();
    const clampI2 = (v2, n) => Math.max(0, Math.min(n - 1, Math.floor(v2)));
    const x0 = Math.min(ax, bx), x1 = Math.max(ax, bx), y0 = Math.min(ay, by), y1 = Math.max(ay, by);
    if (!(x1 < g.b.minX || x0 > g.b.maxX || y1 < g.b.minY || y0 > g.b.maxY)) {
      const i0 = clampI2((x0 - g.b.minX) / g.cw, g.nx), i1 = clampI2((x1 - g.b.minX) / g.cw, g.nx), j0 = clampI2((y0 - g.b.minY) / g.ch, g.ny), j1 = clampI2((y1 - g.b.minY) / g.ch, g.ny);
      const seen = /* @__PURE__ */ new Set();
      for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
        const cx0 = g.b.minX + i * g.cw, cy0 = g.b.minY + j * g.ch;
        if (!segHitsBox(ax, ay, bx, by, cx0, cy0, cx0 + g.cw, cy0 + g.ch)) continue;
        const k = j * g.nx + i;
        for (let s = g.start[k]; s < g.start[k + 1]; s++) {
          const tri = g.items[s];
          if (seen.has(tri)) continue;
          seen.add(tri);
          for (let e = 0; e < 3; e++) {
            const p = tris[3 * tri + e], q = tris[3 * tri + (e + 1) % 3];
            const tt = segCross(ax, ay, dx, dy, X[p], Y[p], X[q] - X[p], Y[q] - Y[p]);
            if (tt !== null) ts.push(tt);
          }
        }
      }
    }
    ts.sort((u4, v2) => u4 - v2);
    const runs = [];
    let run = null, last = -1;
    for (const tt of ts) {
      if (tt - last < 1e-12) continue;
      last = tt;
      const z = surface.elevationAt(a.x + (b.x - a.x) * tt, a.y + (b.y - a.y) * tt, 1e-7);
      const o = offA + (offB - offA) * tt;
      if (z === null) {
        run = null;
        continue;
      }
      if (!run) runs.push(run = []);
      run.push({ o, z });
    }
    return runs.filter((r) => r.length >= 2);
  }
  function segCross(px, py, rx, ry, qx, qy, sx, sy) {
    const den = rx * sy - ry * sx;
    if (Math.abs(den) < 1e-15) return null;
    const t0 = ((qx - px) * sy - (qy - py) * sx) / den, u4 = ((qx - px) * ry - (qy - py) * rx) / den;
    return t0 >= -1e-12 && t0 <= 1 + 1e-12 && u4 >= -1e-12 && u4 <= 1 + 1e-12 ? Math.max(0, Math.min(1, t0)) : null;
  }
  function segHitsBox(ax, ay, bx, by, x0, y0, x1, y1) {
    let t0 = 0, t1 = 1;
    const dx = bx - ax, dy = by - ay;
    for (const [p, q] of [[-dx, ax - x0], [dx, x1 - ax], [-dy, ay - y0], [dy, y1 - ay]]) {
      if (p === 0) {
        if (q < 0) return false;
        continue;
      }
      const r = q / p;
      if (p < 0) {
        if (r > t1) return false;
        if (r > t0) t0 = r;
      } else {
        if (r < t0) return false;
        if (r < t1) t1 = r;
      }
    }
    return true;
  }
  function zAt(runs, o) {
    for (const r of runs) {
      if (o < r[0].o - 1e-9 || o > r[r.length - 1].o + 1e-9) continue;
      for (let i = 1; i < r.length; i++) {
        if (o <= r[i].o + 1e-9) {
          const p = r[i - 1], q = r[i], d = q.o - p.o;
          return d > 0 ? p.z + (q.z - p.z) * (o - p.o) / d : q.z;
        }
      }
    }
    return null;
  }
  function segValues(runs, o0, o1) {
    const om = (o0 + o1) / 2;
    for (const r of runs) {
      if (om < r[0].o - 1e-12 || om > r[r.length - 1].o + 1e-12) continue;
      for (let i = 1; i < r.length; i++) {
        const p = r[i - 1], q = r[i], w = q.o - p.o;
        if (!(w > 0) || om > q.o + 1e-12 || om < p.o - 1e-12) continue;
        const k = (q.z - p.z) / w;
        return [p.z + k * (o0 - p.o), p.z + k * (o1 - p.o)];
      }
    }
    return null;
  }
  function bottomSurface(design, layers) {
    const segs = [];
    for (const r of design) for (let i = 1; i < r.length; i++) if (r[i].o - r[i - 1].o > 1e-9) segs.push([r[i - 1].o, r[i - 1].z, r[i].o, r[i].z]);
    const nd = segs.length;
    for (const L of layers || []) {
      const a = L.a.o <= L.b.o ? L.a : L.b, b = L.a.o <= L.b.o ? L.b : L.a;
      if (b.o - a.o > 1e-9 && Number.isFinite(a.z) && Number.isFinite(b.z)) segs.push([a.o, a.z, b.o, b.z]);
    }
    if (segs.length === nd) return design;
    const xs = /* @__PURE__ */ new Set();
    for (const g of segs) {
      xs.add(g[0]);
      xs.add(g[2]);
    }
    for (let i = 0; i < segs.length; i++) for (let j = i + 1; j < segs.length; j++) {
      const A = segs[i], B2 = segs[j], ka = (A[3] - A[1]) / (A[2] - A[0]), kb = (B2[3] - B2[1]) / (B2[2] - B2[0]);
      if (Math.abs(ka - kb) < 1e-12) continue;
      const o = (B2[1] - kb * B2[0] - (A[1] - ka * A[0])) / (ka - kb);
      if (o > Math.max(A[0], B2[0]) + 1e-9 && o < Math.min(A[2], B2[2]) - 1e-9) xs.add(o);
    }
    const bp = [...xs].sort((m, n) => m - n), covered = (o) => design.some((r) => o >= r[0].o - 1e-12 && o <= r[r.length - 1].o + 1e-12);
    const out = [];
    let cur = null;
    for (let i = 1; i < bp.length; i++) {
      const o0 = bp[i - 1], o1 = bp[i], om = (o0 + o1) / 2;
      if (o1 - o0 < 1e-9 || !covered(om)) {
        cur = null;
        continue;
      }
      let best = null, bz = Infinity;
      for (const g of segs) if (om >= g[0] && om <= g[2]) {
        const z = g[1] + (g[3] - g[1]) * (om - g[0]) / (g[2] - g[0]);
        if (z < bz) {
          bz = z;
          best = g;
        }
      }
      if (!best) {
        cur = null;
        continue;
      }
      const k = (best[3] - best[1]) / (best[2] - best[0]), z0 = best[1] + k * (o0 - best[0]), z1 = best[1] + k * (o1 - best[0]);
      if (cur && Math.abs(cur[cur.length - 1].o - o0) < 1e-9 && Math.abs(cur[cur.length - 1].z - z0) < 1e-9) cur.push({ o: o1, z: z1 });
      else {
        cur = [{ o: o0, z: z0 }, { o: o1, z: z1 }];
        out.push(cur);
      }
    }
    return out.length ? out : design;
  }
  function cutFill(ground2, design) {
    const os = /* @__PURE__ */ new Set();
    for (const r of [...ground2, ...design]) for (const p of r) os.add(p.o);
    const xs = [...os].sort((a, b) => a - b);
    let cut = 0, fill2 = 0;
    const parts2 = [];
    const push = (o0, o1, kind, area5) => {
      if (!(area5 > 0) || o1 - o0 <= 0) return;
      const l = parts2[parts2.length - 1];
      if (l && l.kind === kind && Math.abs(l.o1 - o0) < 1e-9) l.o1 = o1;
      else parts2.push({ o0, o1, kind });
      if (kind === "cut") cut += area5;
      else fill2 += area5;
    };
    for (let i = 1; i < xs.length; i++) {
      const o0 = xs[i - 1], o1 = xs[i], om = (o0 + o1) / 2;
      const gv = segValues(ground2, o0, o1), dv = segValues(design, o0, o1);
      if (!gv || !dv) continue;
      const [g0, g1] = gv, [d0, d1] = dv;
      const e0 = d0 - g0, e1 = d1 - g1, w = o1 - o0;
      if (e0 >= 0 && e1 >= 0) push(o0, o1, "fill", (e0 + e1) / 2 * w);
      else if (e0 <= 0 && e1 <= 0) push(o0, o1, "cut", (-e0 - e1) / 2 * w);
      else {
        const om2 = o0 + w * e0 / (e0 - e1);
        const a0 = Math.abs(e0) / 2 * (om2 - o0), a1 = Math.abs(e1) / 2 * (o1 - om2);
        push(o0, om2, e0 > 0 ? "fill" : "cut", a0);
        push(om2, o1, e1 > 0 ? "fill" : "cut", a1);
      }
    }
    return { cut, fill: fill2, parts: parts2 };
  }
  function featureMarks(lines, line3) {
    const out = [];
    const { a, b, left, right } = line3;
    const dx = b.x - a.x, dy = b.y - a.y;
    for (const [code, pts] of Object.entries(lines || {})) {
      if (!Array.isArray(pts)) continue;
      for (let i = 1; i < pts.length; i++) {
        const p = pts[i - 1], q = pts[i];
        const tt = segCross(a.x, a.y, dx, dy, p.x, p.y, q.x - p.x, q.y - p.y);
        if (tt === null) continue;
        const u4 = segCross(p.x, p.y, q.x - p.x, q.y - p.y, a.x, a.y, dx, dy);
        const z = Number.isFinite(p.z) && Number.isFinite(q.z) && u4 !== null ? p.z + (q.z - p.z) * u4 : null;
        out.push(__spreadValues({ code, o: -left + (left + right) * tt, z }, p.ctl || q.ctl ? { ctl: p.ctl || q.ctl } : {}));
        break;
      }
    }
    return out.sort((m, n) => m.o - n.o);
  }
  function regionSpans(line3, regions) {
    const { a, b, left, right } = line3, dx = b.x - a.x, dy = b.y - a.y;
    const ts = /* @__PURE__ */ new Set([0, 1]);
    for (const r of regions || []) for (let i = 0; i < r.length; i++) {
      const p = r[i], q = r[(i + 1) % r.length];
      const tt = segCross(a.x, a.y, dx, dy, p.x, p.y, q.x - p.x, q.y - p.y);
      if (tt !== null) ts.add(tt);
    }
    const xs = [...ts].sort((m, n) => m - n), out = [];
    const onEdge2 = (x, y, r) => r.some((p, i) => {
      const q = r[(i + 1) % r.length], ex = q.x - p.x, ey = q.y - p.y, L = ex * ex + ey * ey, u4 = L ? Math.max(0, Math.min(1, ((x - p.x) * ex + (y - p.y) * ey) / L)) : 0;
      return Math.hypot(x - p.x - u4 * ex, y - p.y - u4 * ey) <= 1e-6 * Math.max(1, Math.sqrt(L));
    });
    const inside4 = (x, y) => (regions || []).some((r) => pointInPolygon(x, y, r) || onEdge2(x, y, r));
    for (let i = 1; i < xs.length; i++) {
      const tm = (xs[i - 1] + xs[i]) / 2;
      if (xs[i] - xs[i - 1] < 1e-12 || !inside4(a.x + dx * tm, a.y + dy * tm)) continue;
      const o0 = -left + (left + right) * xs[i - 1], o1 = -left + (left + right) * xs[i];
      const l = out[out.length - 1];
      if (l && Math.abs(l[1] - o0) < 1e-9) l[1] = o1;
      else out.push([o0, o1]);
    }
    return out;
  }
  function clipRuns(runs, spans) {
    const out = [];
    for (const [o0, o1] of spans) for (const r of runs) {
      if (r[r.length - 1].o <= o0 || r[0].o >= o1) continue;
      const pts = [];
      const z0 = zAt([r], Math.max(o0, r[0].o)), z1 = zAt([r], Math.min(o1, r[r.length - 1].o));
      pts.push({ o: Math.max(o0, r[0].o), z: z0 });
      for (const q of r) if (q.o > o0 + 1e-12 && q.o < o1 - 1e-12) pts.push(q);
      pts.push({ o: Math.min(o1, r[r.length - 1].o), z: z1 });
      if (pts.length >= 2 && pts[pts.length - 1].o - pts[0].o > 1e-12) out.push(pts);
    }
    return out;
  }
  function layerMarks(courses2, line3) {
    const out = [];
    for (const c of courses2 || []) {
      let D3 = 0;
      c.layers.forEach((L, k) => {
        D3 += L.t;
        const low = (key) => c.edges.map((e) => ({ x: e[key].x, y: e[key].y, z: e[key].z - D3 }));
        const m = featureMarks({ i: low("i"), o: low("o") }, line3);
        const a = m.find((x) => x.code === "i"), b = m.find((x) => x.code === "o");
        if (a && b && Number.isFinite(a.z) && Number.isFinite(b.z)) out.push({ side: c.side, code: c.code, k, name: L.name, a: { o: a.o, z: a.z }, b: { o: b.o, z: b.z } });
      });
    }
    return out;
  }
  function trackMarks(track, sta) {
    var _a;
    const s = (_a = track == null ? void 0 : track.at) == null ? void 0 : _a.call(track, sta);
    if (!s) return [];
    const out = [], z = (q) => ({ o: q.o, z: s.z0 + q.z }), seg = (code, k, a, b) => out.push({ side: a.o + b.o < 0 ? "L" : "R", code, k, name: "", a: z(a), b: z(b) });
    s.shape.tracks.forEach((tk, k) => {
      const S = tk.sleeper;
      for (let i = 0; i < 4; i++) seg("SLEEPER", k, S[i], S[(i + 1) % 4]);
      for (const r of tk.rails) seg("RAIL", k, { o: r.o, z: r.z - tk.below }, r);
    });
    const B2 = s.shape.ballast, iT = B2.length - 1;
    seg("BALLAST", 0, B2[iT - 1], B2[iT]);
    seg("BALLAST", 0, B2[iT], B2[0]);
    const U3 = s.shape.sub;
    seg("SUBBALLAST", 0, U3[5], U3[4]);
    seg("SUBBALLAST", 0, U3[4], U3[3]);
    return out;
  }
  function buildSections({ alignment, ground: ground2, design, regions = null, corridor: corridor2 = null, courses: courses2 = null, track = null, sampling, from, to, volumeBasis = "bottom", extraLayers = null, stripLayers = null }) {
    const smp = sampling || SAMPLE_DEFAULTS();
    const stations2 = sampleStations(alignment, { step: smp.step, extra: smp.extra, from, to });
    const sections = stations2.map((sta) => {
      const line3 = sampleLine(alignment, sta, smp.left, smp.right);
      const g = surfaceSection(ground2, line3.a, line3.b, -smp.left, smp.right);
      let d = design && design !== ground2 ? surfaceSection(design, line3.a, line3.b, -smp.left, smp.right) : g;
      if (d !== g && regions) d = clipRuns(d, regionSpans(line3, regions));
      const layers = [...(courses2 == null ? void 0 : courses2.length) ? layerMarks(courses2, line3) : [], ...track ? trackMarks(track, sta) : [], ...extraLayers ? extraLayers(sta, { a: line3.a, b: line3.b, left: smp.left, right: smp.right }) : []];
      const top = cutFill(g, d);
      const basis = d !== g && volumeBasis !== "top" ? bottomSurface(d, layers) : d;
      const slAll = stripLayers ? stripLayers(sta, { a: line3.a, b: line3.b, left: smp.left, right: smp.right }) : [], sl = d !== g && volumeBasis !== "top" ? slAll : [];
      const low = sl.length ? bottomSurface(g, sl) : g, stripped = low !== g;
      let cf = basis === d && !stripped ? top : cutFill(g, basis);
      if (stripped) {
        const bs = cutFill(g, low), over2 = cutFill(low, basis);
        cf = __spreadProps(__spreadValues({}, cf), { cut: bs.cut + over2.cut, fill: over2.fill });
      }
      return { sta, a: line3.a, b: line3.b, c: line3.c, left: smp.left, right: smp.right, ground: g, design: d, basis, cut: cf.cut, fill: cf.fill, cutTop: top.cut, fillTop: top.fill, parts: cf.parts, marks: corridor2 ? featureMarks(corridor2, line3) : [], layers: slAll.length ? [...layers, ...slAll] : layers };
    });
    const rows = [];
    let cumCut = 0, cumFill = 0;
    sections.forEach((s, i) => {
      let cutVol = 0, fillVol = 0;
      if (i) {
        const p = sections[i - 1], L = s.sta - p.sta;
        cutVol = (p.cut + s.cut) / 2 * L;
        fillVol = (p.fill + s.fill) / 2 * L;
      }
      cumCut += cutVol;
      cumFill += fillVol;
      rows.push({ sta: s.sta, cut: s.cut, fill: s.fill, cutVol, fillVol, cumCut, cumFill });
    });
    return { sections, rows, totals: { cut: cumCut, fill: cumFill }, volumeBasis: volumeBasis === "top" ? "top" : "bottom" };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/masshaul.js
  function massHaul(rows, { factor = 1 } = {}) {
    var _a, _b;
    const k = Number.isFinite(factor) && factor > 0 && factor < 5 ? factor : 1;
    const points = [];
    let m = 0, cut = 0, fill2 = 0;
    rows.forEach((r, i) => {
      if (i > 0) {
        m += (r.cutVol || 0) * k - (r.fillVol || 0);
        cut += r.cutVol || 0;
        fill2 += r.fillVol || 0;
      }
      points.push({ sta: r.sta, m });
    });
    const balance = [];
    for (let i = 1; i < points.length; i++) {
      const a = points[i - 1], b = points[i];
      if (a.m > 0 && b.m < 0 || a.m < 0 && b.m > 0) balance.push(a.sta + (b.sta - a.sta) * a.m / (a.m - b.m));
      else if (b.m === 0 && a.m !== 0 && i < points.length - 1) balance.push(b.sta);
    }
    const cuts = [(_a = points[0]) == null ? void 0 : _a.sta, ...balance, (_b = points.at(-1)) == null ? void 0 : _b.sta].filter((v2) => v2 !== void 0);
    const at = (s) => {
      var _a2, _b2;
      for (let i = 1; i < points.length; i++) if (s <= points[i].sta + 1e-9) {
        const a = points[i - 1], b = points[i], f = b.sta > a.sta ? (s - a.sta) / (b.sta - a.sta) : 0;
        return a.m + (b.m - a.m) * f;
      }
      return (_b2 = (_a2 = points.at(-1)) == null ? void 0 : _a2.m) != null ? _b2 : 0;
    };
    const spans = [];
    for (let j = 1; j < cuts.length; j++) {
      const s0 = cuts[j - 1], s1 = cuts[j];
      if (!(s1 > s0)) continue;
      const pts = [{ sta: s0, m: at(s0) }, ...points.filter((p) => p.sta > s0 + 1e-9 && p.sta < s1 - 1e-9), { sta: s1, m: at(s1) }];
      const e = pts.at(-1).m;
      let peak = 0;
      for (const q of pts) if (Math.abs(q.m) > Math.abs(peak)) peak = q.m;
      const volume = Math.abs(peak) - Math.abs(e);
      if (!(volume > 1e-9)) continue;
      const sg = Math.sign(peak), ex = (v2) => Math.max(0, sg * v2 - Math.abs(e));
      let area5 = 0;
      for (let i = 1; i < pts.length; i++) {
        const a = pts[i - 1], b = pts[i], fa = ex(a.m), fb = ex(b.m), L = b.sta - a.sta;
        if (fa > 0 && fb > 0) area5 += (fa + fb) / 2 * L;
        else if (fa > 0 || fb > 0) {
          const ga = sg * a.m - Math.abs(e), gb = sg * b.m - Math.abs(e), x = ga / (ga - gb) * L;
          area5 += fa > 0 ? fa * x / 2 : fb * (L - x) / 2;
        }
      }
      spans.push({ from: s0, to: s1, volume, dir: peak > 0 ? "ahead" : "back", haul: area5 / volume });
    }
    const end = m;
    return { points, balance, spans, totals: { cut, cutAdj: cut * k, fill: fill2, end, kind: Math.abs(end) < 1e-6 * Math.max(1, cut + fill2) ? "balanced" : end > 0 ? "waste" : "borrow" }, factor: k };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/plot.js
  function markerStroke(it, tx, keep = null) {
    const shape = markerShape(it.marker.kind, it.marker.size), segs = [], circles = [], discs = [];
    for (let i = 0; i < it.x.length; i++) {
      if (keep && !keep(it.x[i], it.y[i])) continue;
      const p = tx({ x: it.x[i], y: it.y[i] });
      for (const g of shape.segs) segs.push([{ x: p.x + g[0], y: p.y + g[1] }, { x: p.x + g[2], y: p.y + g[3] }]);
      for (const r of shape.circles) circles.push({ x: p.x, y: p.y, r });
      if (shape.disc) discs.push({ x: p.x, y: p.y, r: shape.disc });
    }
    return { color: it.color, width: 0.18, segs, circles, discs };
  }
  var PAPERS = [
    { key: "letter", get name() {
      return t("plot.paper.letter");
    }, w: 279.4, h: 215.9 },
    { key: "tabloid", get name() {
      return t("plot.paper.tabloid");
    }, w: 431.8, h: 279.4 },
    { key: "ansi-d", get name() {
      return t("plot.paper.ansi-d");
    }, w: 863.6, h: 558.8 },
    { key: "arch-d", get name() {
      return t("plot.paper.arch-d");
    }, w: 914.4, h: 609.6 },
    { key: "a4", get name() {
      return t("plot.paper.a4");
    }, w: 297, h: 210 },
    { key: "a3", get name() {
      return t("plot.paper.a3");
    }, w: 420, h: 297 },
    { key: "a1", get name() {
      return t("plot.paper.a1");
    }, w: 841, h: 594 }
  ];
  var paperBy = (k) => PAPERS.find((p) => p.key === k) || PAPERS[1];
  var MARGIN = 12;
  var TITLE_H = 16;
  function orient(paper, landscape) {
    return landscape ? { w: Math.max(paper.w, paper.h), h: Math.min(paper.w, paper.h) } : { w: Math.min(paper.w, paper.h), h: Math.max(paper.w, paper.h) };
  }
  var WIDTH = { "C-TOPO-MAJR": 0.35, "C-TOPO-MINR": 0.13, "C-TOPO-TINN": 0.09, "C-ROAD-CNTR": 0.5, "C-GRAD-PADS": 0.5, "C-GRAD-DAYL": 0.35, "C-GRAD-SLOP": 0.09, "C-TOPO-BRKL": 0.25, "C-STRM-PIPE": 0.5, "C-STRM-STRC": 0.35, "C-STRM-PROB": 0.5 };
  var RGB = { 1: "#c00000", 2: "#b09000", 3: "#008000", 4: "#007a8a", 5: "#1e48c8", 6: "#9a1f86", 7: "#000000", 8: "#808080", 30: "#c05000" };
  function tint(color, strength) {
    const k = Math.min(100, Math.max(0, strength)) / 100;
    return "#" + [1, 3, 5].map((i) => Math.round(255 - (255 - parseInt(color.slice(i, i + 2), 16)) * k).toString(16).padStart(2, "0")).join("");
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/pp-sheets.js
  function designIn(profile2, a, b) {
    if (!(profile2 == null ? void 0 : profile2.ok)) return [];
    const st = /* @__PURE__ */ new Set([a, b]);
    for (const q of profile2.sample(Math.max((b - a) / 300, 0.05))) if (q.sta > a && q.sta < b) st.add(q.sta);
    return [...st].sort((m, n) => m - n).map((sta) => ({ sta, z: profile2.elevationAt(sta) })).filter((q) => q.z !== null);
  }
  var INK = "#000000";
  var EG = "#606060";
  var FG = "#c00000";
  var GRID = "#b8b8b8";
  var VEXES = [10, 5, 4, 2, 1];
  function layout(paper, landscape) {
    const P4 = orient(paperBy(paper), landscape);
    const ix0 = MARGIN + 16, ix1 = P4.w - MARGIN - 16;
    const top = P4.h - MARGIN - 3, bottom = MARGIN + TITLE_H + 9;
    const span = top - bottom;
    const profile2 = { x0: ix0, x1: ix1, y0: bottom, y1: bottom + span * 0.4 };
    const plan = { x0: ix0, x1: ix1, y0: profile2.y1 + 10, y1: top };
    return { P: P4, plan, profile: profile2 };
  }
  function sheetPlan(al, { paper = "tabloid", landscape = true, scale: scale2, from, to, units = "ft" } = {}) {
    const L = layout(paper, landscape);
    const a0 = Math.max(al.start, Number.isFinite(from) ? from : al.start), a1 = Math.min(al.end, Number.isFinite(to) ? to : al.end);
    const fits2 = (L.plan.x1 - L.plan.x0) / scale2.mmPerUnit;
    const round3 = units === "m" ? fits2 > 200 ? 20 : fits2 > 25 ? 5 : 0 : fits2 > 500 ? 50 : fits2 > 50 ? 10 : 0;
    const length = round3 ? Math.floor(fits2 / round3) * round3 : fits2;
    const stations2 = [];
    for (let a = a0; a < a1 - 1e-6 && stations2.length < 500; a += length) stations2.push([a, Math.min(a1, a + length)]);
    return { length, stations: stations2, window: L };
  }
  function rotation(al, a, b) {
    const p = al.pointAt(a), q = al.pointAt(b);
    return Math.atan2(q.y - p.y, q.x - p.x);
  }
  function planProfileSheets(scene, { alignment: al, eg = [], profile: profile2 = null, paper = "tabloid", landscape = true, scale: scale2, vex = 10, units = "ft", title = "", name = "", from, to, cant = null }) {
    var _a, _b;
    const plan = sheetPlan(al, { paper, landscape, scale: scale2, from, to, units });
    const { P: P4, plan: PW, profile: VW0 } = plan.window;
    const band = ((_a = cant == null ? void 0 : cant.curves) == null ? void 0 : _a.some((c) => c.cant)) ? { y0: VW0.y0, y1: VW0.y0 + 10 } : null;
    const VW = band ? __spreadProps(__spreadValues({}, VW0), { y0: VW0.y0 + 16 }) : VW0;
    const s = scale2.mmPerUnit, notes = [];
    const N = plan.stations.length;
    const hAvail = VW.y1 - VW.y0 - 8;
    const zRange = ([a, b]) => {
      let lo = Infinity, hi = -Infinity;
      for (const p of eg) if (p.z !== null && p.sta >= a - 1e-9 && p.sta <= b + 1e-9) {
        lo = Math.min(lo, p.z);
        hi = Math.max(hi, p.z);
      }
      for (const q of designIn(profile2, a, b)) {
        lo = Math.min(lo, q.z);
        hi = Math.max(hi, q.z);
      }
      return Number.isFinite(lo) ? [lo, hi] : null;
    };
    const ranges = plan.stations.map(zRange);
    const need2 = Math.max(1e-9, ...ranges.filter(Boolean).map(([lo, hi]) => hi - lo));
    const want = VEXES.includes(vex) ? vex : 10;
    const used = (_b = VEXES.filter((v2) => v2 <= want).find((v2) => need2 * s * v2 <= hAvail)) != null ? _b : 1;
    if (used !== want) notes.push(t("pp.vex.lowered", { want, used }));
    if (need2 * s * used > hAvail) notes.push(t("pp.vex.clipped"));
    const sv = s * used;
    const layerAci = new Map(scene.layers.map((l) => [l.name, l.aci]));
    const sheets = plan.stations.map(([a, b], k) => {
      const th = rotation(al, a, b), c = Math.cos(-th), sn = Math.sin(-th), pa = al.pointAt(a);
      const rot = (p) => ({ x: (p.x - pa.x) * c - (p.y - pa.y) * sn, y: (p.x - pa.x) * sn + (p.y - pa.y) * c });
      let ylo = Infinity, yhi = -Infinity;
      for (let i = 0; i <= 40; i++) {
        const q = rot(al.pointAt(a + (b - a) * i / 40));
        ylo = Math.min(ylo, q.y);
        yhi = Math.max(yhi, q.y);
      }
      const ymid = (ylo + yhi) / 2, cy = (PW.y0 + PW.y1) / 2;
      const tx = (p) => {
        const q = rot(p);
        return { x: PW.x0 + q.x * s, y: cy + (q.y - ymid) * s };
      };
      const inv = (X2, Y2) => {
        const qx = (X2 - PW.x0) / s, qy = (Y2 - cy) / s + ymid;
        return { x: pa.x + qx * Math.cos(th) - qy * Math.sin(th), y: pa.y + qx * Math.sin(th) + qy * Math.cos(th) };
      };
      const corners = [inv(PW.x0, PW.y0), inv(PW.x1, PW.y0), inv(PW.x1, PW.y1), inv(PW.x0, PW.y1)];
      const wb = { minX: Math.min(...corners.map((q) => q.x)), maxX: Math.max(...corners.map((q) => q.x)), minY: Math.min(...corners.map((q) => q.y)), maxY: Math.max(...corners.map((q) => q.y)) };
      const hit = (pts) => {
        let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
        for (const p of pts) {
          x0 = Math.min(x0, p.x);
          x1 = Math.max(x1, p.x);
          y0 = Math.min(y0, p.y);
          y1 = Math.max(y1, p.y);
        }
        return !(x1 < wb.minX || x0 > wb.maxX || y1 < wb.minY || y0 > wb.maxY);
      };
      const strokes = [], texts = [], points = [], fills = [];
      for (const it of scene.items) {
        const color = it.color || RGB[layerAci.get(it.layer)] || INK, width2 = it.width || WIDTH[it.layer] || 0.18;
        if (it.kind === "fill") {
          if (hit(it.pts)) fills.push({ color: tint(it.color, it.strength), pts: it.pts.map(tx) });
        } else if (it.kind === "segs") strokes.unshift({ color, width: width2, segs: it.segs.filter((g) => hit([{ x: g[0], y: g[1] }, { x: g[2], y: g[3] }])).map((g) => [tx({ x: g[0], y: g[1] }), tx({ x: g[2], y: g[3] })]) });
        else if (it.kind === "poly") {
          if (it.pts.length && hit(it.pts)) strokes.push({ color, width: width2, pts: it.pts.map(tx), closed: !!it.closed });
        } else if (it.kind === "arc") {
          if (hit([{ x: it.c.x - it.r, y: it.c.y - it.r }, { x: it.c.x + it.r, y: it.c.y + it.r }])) strokes.push({ color, width: width2, arc: __spreadProps(__spreadValues({}, tx(it.c)), { r: it.r * s, a0: it.a0 - th, a1: it.a1 - th }) });
        } else if (it.kind === "point") {
          if (hit([it])) points.push(__spreadValues({ color }, tx(it)));
        } else if (it.kind === "points") eachPoint(it, (x, y) => {
          if (hit([{ x, y }])) points.push(__spreadValues({ color }, tx({ x, y })));
        });
        else if (it.kind === "markers") strokes.push(markerStroke(it, tx, (x, y) => hit([{ x, y }])));
        else if (it.kind === "text") {
          if (hit([it])) texts.push(__spreadProps(__spreadValues({ color }, tx(it)), { h: it.mm, rot: (it.rot || 0) - th, text: it.text, align: it.align, middle: it.middle }));
        }
      }
      const half = (PW.y1 - PW.y0) / 2 / s;
      for (const [sta, other] of [[a, k], [b, k + 2]]) {
        if (other < 1 || other > N || sta === a && k === 0 || sta === b && k === N - 1) continue;
        const p = al.pointAt(sta), nx2 = Math.sin(p.dir), ny2 = -Math.cos(p.dir);
        const e1 = tx({ x: p.x - nx2 * half, y: p.y - ny2 * half }), e2 = tx({ x: p.x + nx2 * half, y: p.y + ny2 * half });
        strokes.push({ color: INK, width: 0.7, dash: [6, 1.5, 1, 1.5], pts: [e1, e2] });
        const up = e1.y > e2.y ? e1 : e2, dn = up === e1 ? e2 : e1, ang = Math.atan2(up.y - dn.y, up.x - dn.x);
        const at = { x: dn.x + (up.x - dn.x) * 0.95, y: dn.y + (up.y - dn.y) * 0.95 };
        texts.push({ color: INK, x: at.x + (sta === a ? 2.2 : -2.2), y: at.y, h: 2.2, rot: ang, align: "right", middle: true, text: t("pp.match", { sta: formatStation(sta, units), sheet: other }) });
      }
      const pv = { strokes: [], texts: [], clip: { x0: VW.x0 - 15, y0: VW.y0 - 8, x1: VW.x1 + 15, y1: VW.y1 + 2 } };
      const r = ranges[k] || [0, 1];
      const zmid = (r[0] + r[1]) / 2, zSpan = (VW.y1 - VW.y0) / sv;
      const zStepRaw = 6 / sv, zStep = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100].find((v2) => v2 >= zStepRaw) || 100;
      const z0 = Math.floor((zmid - zSpan / 2) / zStep) * zStep;
      const X = (sta) => VW.x0 + (sta - a) * s, Y = (z) => VW.y0 + (z - z0) * sv;
      const xEnd = X(b);
      const sStepRaw = 12 / s, sStep = [5, 10, 20, 25, 50, 100, 200, 500, 1e3].find((v2) => v2 >= sStepRaw) || 1e3;
      for (let st = Math.ceil(a / sStep - 1e-9) * sStep; st <= b + 1e-9; st += sStep) {
        pv.strokes.push({ color: GRID, width: 0.1, pts: [{ x: X(st), y: VW.y0 }, { x: X(st), y: VW.y1 }] });
        pv.texts.push({ color: INK, x: X(st), y: VW.y0 - 4, h: 1.8, rot: 0, align: "center", text: formatStation(st, units, 0) });
      }
      for (let z = z0; z <= z0 + zSpan + 1e-9; z += zStep) {
        const y = Y(z);
        if (y > VW.y1 + 1e-6) break;
        pv.strokes.push({ color: GRID, width: 0.1, pts: [{ x: VW.x0, y }, { x: xEnd, y }] });
        const lbl = fixed(z, zStep < 1 ? 1 : 0).replace(/,/g, "");
        pv.texts.push({ color: INK, x: VW.x0 - 1.5, y, h: 1.8, rot: 0, align: "right", middle: true, text: lbl }, { color: INK, x: xEnd + 1.5, y, h: 1.8, rot: 0, align: "left", middle: true, text: lbl });
      }
      pv.strokes.push({ color: INK, width: 0.35, pts: [{ x: VW.x0, y: VW.y0 }, { x: xEnd, y: VW.y0 }, { x: xEnd, y: VW.y1 }, { x: VW.x0, y: VW.y1 }], closed: true });
      let run = [];
      const flush = () => {
        if (run.length >= 2) pv.strokes.push({ color: EG, width: 0.3, dash: [2, 1], pts: run });
        run = [];
      };
      for (const p of eg) {
        if (p.sta < a - 1e-9 || p.sta > b + 1e-9) continue;
        if (p.z === null) {
          flush();
          continue;
        }
        run.push({ x: X(p.sta), y: Y(p.z) });
      }
      flush();
      if (profile2 == null ? void 0 : profile2.ok) {
        const q = designIn(profile2, a, b);
        if (q.length >= 2) pv.strokes.push({ color: FG, width: 0.6, pts: q.map((v2) => ({ x: X(v2.sta), y: Y(v2.z) })) });
        for (const g of profile2.grades) {
          const m = (Math.max(g.from, a) + Math.min(g.to, b)) / 2;
          if (Math.min(g.to, b) - Math.max(g.from, a) < 30 / s) continue;
          const zm = profile2.elevationAt(m);
          if (zm === null) continue;
          pv.texts.push({ color: FG, x: X(m), y: Y(zm) + 2.5, h: 1.8, rot: Math.atan(g.g * used), align: "center", text: pct(g.g) });
        }
        for (const cv of profile2.curves) {
          if (cv.pvi < a || cv.pvi > b) continue;
          pv.texts.push({ color: INK, x: X(cv.pvi), y: Y(cv.zPvi) + (cv.kind === "crest" ? 5 : -6), h: 1.8, rot: 0, align: "center", text: t("pp.vc", { sta: formatStation(cv.pvi, units), z: fixed(cv.zPvi, 2), L: fixed(cv.L, 2), K: fixed(cv.K, 1) }) });
        }
      }
      if (band) {
        const top = Math.max(10, ...cant.curves.map((c2) => Math.abs(c2.cant))), BY = (v2) => band.y0 + 1 + Math.max(0, v2) / top * (band.y1 - band.y0 - 4.5);
        pv.strokes.push({ color: INK, width: 0.25, pts: [{ x: VW.x0, y: band.y0 }, { x: xEnd, y: band.y0 }, { x: xEnd, y: band.y1 }, { x: VW.x0, y: band.y1 }], closed: true });
        pv.texts.push({ color: INK, x: VW.x0 - 1.5, y: (band.y0 + band.y1) / 2, h: 1.8, rot: 0, align: "right", middle: true, text: t("pp.cant") });
        for (const [k2, dash, color] of [["L", null, FG], ["R", [1.5, 1], INK]]) {
          const pts = [];
          for (let i = 0; i <= 200; i++) {
            const st = a + (b - a) * i / 200;
            pts.push({ x: X(st), y: BY(cantAt(cant, st)[k2]) });
          }
          pv.strokes.push(__spreadProps(__spreadValues({ color, width: 0.35 }, dash ? { dash } : {}), { pts }));
        }
        for (const c2 of cant.curves) {
          const m = (c2.sc + c2.cs) / 2;
          if (c2.cant && m >= a && m <= b) pv.texts.push({ color: INK, x: X(m), y: band.y1 - 3, h: 1.6, rot: 0, align: "center", text: t("pv.cant.curve", { cant: fixed(c2.cant, 0) }) });
        }
      }
      const chrome = [], tt = [];
      chrome.push({ color: INK, width: 0.5, pts: [{ x: MARGIN, y: MARGIN }, { x: P4.w - MARGIN, y: MARGIN }, { x: P4.w - MARGIN, y: P4.h - MARGIN }, { x: MARGIN, y: P4.h - MARGIN }], closed: true });
      chrome.push({ color: INK, width: 0.35, pts: [{ x: MARGIN, y: MARGIN + TITLE_H }, { x: P4.w - MARGIN, y: MARGIN + TITLE_H }] });
      chrome.push({ color: INK, width: 0.25, pts: [{ x: PW.x0, y: PW.y0 }, { x: PW.x1, y: PW.y0 }, { x: PW.x1, y: PW.y1 }, { x: PW.x0, y: PW.y1 }], closed: true });
      const hLabel = scale2.label, vLabel = units === "m" ? "1:" + Math.round(1e3 / sv) : '1" = ' + String(+(25.4 / sv).toFixed(1)) + "'";
      tt.push({ color: INK, x: MARGIN + 4, y: MARGIN + TITLE_H - 6, h: 4, rot: 0, align: "left", text: title || name });
      tt.push({ color: INK, x: MARGIN + 4, y: MARGIN + 3.5, h: 2.2, rot: 0, align: "left", text: t("pp.strip", { name, a: formatStation(a, units), b: formatStation(b, units), h: hLabel, v: vLabel, vex: used }) });
      tt.push({ color: INK, x: P4.w - MARGIN - 4, y: MARGIN + TITLE_H - 6, h: 4, rot: 0, align: "right", text: t("pp.sheet", { n: k + 1, N }) });
      tt.push({ color: INK, x: P4.w - MARGIN - 4, y: MARGIN + 3.5, h: 2.2, rot: 0, align: "right", text: t("pp.made", { date: (/* @__PURE__ */ new Date()).toISOString().slice(0, 10) }) });
      const na = { x: PW.x1 - 10, y: PW.y1 - 14 }, nd = { x: Math.sin(th), y: Math.cos(th) };
      const nx = -nd.y, ny = nd.x;
      chrome.push({ color: INK, width: 0.35, pts: [{ x: na.x - nd.x * 6, y: na.y - nd.y * 6 }, { x: na.x + nd.x * 8, y: na.y + nd.y * 8 }] });
      chrome.push({ color: INK, width: 0.35, pts: [{ x: na.x + nd.x * 3 + nx * 3, y: na.y + nd.y * 3 + ny * 3 }, { x: na.x + nd.x * 8, y: na.y + nd.y * 8 }, { x: na.x + nd.x * 3 - nx * 3, y: na.y + nd.y * 3 - ny * 3 }] });
      tt.push({ color: INK, x: na.x + nd.x * 11, y: na.y + nd.y * 11, h: 3, rot: 0, align: "center", middle: true, text: t("pp.north") });
      return {
        w: P4.w,
        h: P4.h,
        name: (title || name) + " " + (k + 1),
        views: [{ clip: PW, fills, strokes, texts, points }, pv],
        chrome,
        chromeTexts: tt,
        stations: [a, b],
        theta: th
      };
    });
    return { sheets, vex: used, notes, plan };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/section-sheets.js
  var INK2 = "#000000";
  var EG2 = "#606060";
  var FG2 = "#c00000";
  var GRID2 = "#c4c4c4";
  var CUT = "#f3c9a6";
  var FILL = "#bfe3c4";
  var MARK = "#8a6200";
  var SHEET_VEXES = [10, 5, 2, 1];
  function sectionSheets(set, { paper = "tabloid", landscape = true, scale: scale2, vex = 5, units = "ft", title = "", name = "", from = -Infinity, to = Infinity } = {}) {
    var _a;
    const secs = ((set == null ? void 0 : set.sections) || []).filter((x) => x.sta >= from - 1e-9 && x.sta <= to + 1e-9);
    const notes = [];
    if (!secs.length) return { sheets: [], cell: null, perPage: 0, vex, notes: [t("xs.none")] };
    const P4 = orient(paperBy(paper), landscape);
    const area5 = { x0: MARGIN + 4, x1: P4.w - MARGIN - 4, y0: MARGIN + TITLE_H + 4, y1: P4.h - MARGIN - 4 };
    const s = scale2.mmPerUnit;
    const left = secs[0].left, right = secs[0].right;
    const relief = (x) => {
      let lo = Infinity, hi = -Infinity;
      for (const r of [...x.ground, ...x.design]) for (const q of r) {
        lo = Math.min(lo, q.z);
        hi = Math.max(hi, q.z);
      }
      return Number.isFinite(lo) ? [lo, hi] : null;
    };
    const rel = secs.map(relief);
    const maxRel = Math.max(1, ...rel.filter(Boolean).map(([lo, hi]) => hi - lo));
    const padX = 14, padTop = 6, padBot = 13;
    const cw = (left + right) * s + padX + 4;
    if (cw > area5.x1 - area5.x0) notes.push(t("xs.wide"));
    const fitV = (v2) => maxRel * 1.2 * s * v2 + padTop + padBot <= area5.y1 - area5.y0;
    const want = SHEET_VEXES.includes(vex) ? vex : 5;
    const used = (_a = SHEET_VEXES.filter((v2) => v2 <= want).find(fitV)) != null ? _a : 1;
    if (used !== want) notes.push(t("xs.vex", { want, used }));
    const sv = s * used;
    const ch = maxRel * 1.2 * sv + padTop + padBot;
    const cols = Math.max(1, Math.floor((area5.x1 - area5.x0) / cw)), rows = Math.max(1, Math.floor((area5.y1 - area5.y0) / ch));
    const perPage = cols * rows;
    const pages = Math.ceil(secs.length / perPage);
    const oStepRaw = 10 / s, oStep = [1, 2, 5, 10, 20, 25, 50, 100, 200].find((v2) => v2 >= oStepRaw) || 200;
    const zStepRaw = 5 / sv, zStep = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50].find((v2) => v2 >= zStepRaw) || 50;
    const hLabel = scale2.label, vLabel = units === "m" ? "1:" + Math.round(1e3 / sv) : '1" = ' + String(+(25.4 / sv).toFixed(1)) + "'";
    const areaU = unitOf(units).area;
    const sheets = [];
    for (let pg = 0; pg < pages; pg++) {
      const strokes = [], texts = [], fills = [];
      const here = secs.slice(pg * perPage, (pg + 1) * perPage);
      here.forEach((x, k) => {
        const col = k % cols, row = Math.floor(k / cols);
        const cx0 = area5.x0 + col * cw + padX, cy1 = area5.y1 - row * ch - padTop, cy0 = cy1 - (ch - padTop - padBot);
        const r = rel[pg * perPage + k] || [0, 1], zmid = (r[0] + r[1]) / 2, zSpan = (cy1 - cy0) / sv;
        const z0 = Math.floor((zmid - zSpan / 2) / zStep) * zStep;
        const X = (o) => cx0 + (o + left) * s, Y = (z) => cy0 + (z - z0) * sv;
        const xr = X(right);
        for (let o = Math.ceil(-left / oStep) * oStep; o <= right + 1e-9; o += oStep) {
          strokes.push({ color: GRID2, width: 0.08, pts: [{ x: X(o), y: cy0 }, { x: X(o), y: cy1 }] });
          texts.push({ color: INK2, x: X(o), y: cy0 - 2.6, h: 1.3, rot: 0, align: "center", text: (o > 0 ? "+" : "") + fixed(o, 0) });
        }
        for (let z = z0; z <= z0 + zSpan + 1e-9; z += zStep) {
          const y = Y(z);
          if (y > cy1 + 1e-6) break;
          strokes.push({ color: GRID2, width: 0.08, pts: [{ x: cx0, y }, { x: xr, y }] });
          texts.push({ color: INK2, x: cx0 - 1, y, h: 1.3, rot: 0, align: "right", middle: true, text: fixed(z, zStep < 1 ? 1 : 0).replace(/,/g, "") });
        }
        strokes.push({ color: INK2, width: 0.25, pts: [{ x: cx0, y: cy0 }, { x: xr, y: cy0 }, { x: xr, y: cy1 }, { x: cx0, y: cy1 }], closed: true });
        strokes.push({ color: FG2, width: 0.15, dash: [3, 1, 0.5, 1], pts: [{ x: X(0), y: cy0 }, { x: X(0), y: cy1 }] });
        const os = [...new Set([...x.ground, ...x.design].flat().map((q) => q.o))].sort((a, b) => a - b);
        for (const part of x.parts) {
          const xs = [part.o0, ...os.filter((o) => o > part.o0 && o < part.o1), part.o1];
          const top = xs.map((o) => ({ x: X(o), y: Y(zAt(x.design, o)) })), bot = xs.slice().reverse().map((o) => ({ x: X(o), y: Y(zAt(x.ground, o)) }));
          if (top.concat(bot).every((q) => Number.isFinite(q.y))) fills.push({ color: part.kind === "cut" ? CUT : FILL, pts: [...top, ...bot] });
        }
        for (const run of x.ground) strokes.push({ color: EG2, width: 0.25, dash: [1.5, 0.8], pts: run.map((q) => ({ x: X(q.o), y: Y(q.z) })) });
        if (x.design !== x.ground) for (const run of x.design) strokes.push({ color: FG2, width: 0.4, pts: run.map((q) => ({ x: X(q.o), y: Y(q.z) })) });
        for (const L of x.layers || []) strokes.push({ color: INK2, width: 0.13, dash: [1, 0.5], pts: [{ x: X(L.a.o), y: Y(L.a.z) }, { x: X(L.b.o), y: Y(L.b.z) }] });
        for (const m of x.marks || []) if (Number.isFinite(m.z)) {
          const q = { x: X(m.o), y: Y(m.z) };
          strokes.push({ color: MARK, width: 0.25, pts: [{ x: q.x - 0.6, y: q.y - 0.6 }, { x: q.x + 0.6, y: q.y + 0.6 }, { x: q.x - 0.6, y: q.y + 0.6 }, { x: q.x + 0.6, y: q.y - 0.6 }] });
        }
        texts.push({ color: INK2, x: (cx0 + xr) / 2, y: cy0 - 7.5, h: 1.8, rot: 0, align: "center", text: t("xs.cell", { sta: formatStation(x.sta, units), cut: fixed(x.cut, 2), fill: fixed(x.fill, 2), u: areaU }) });
      });
      const chrome = [], tt = [];
      chrome.push({ color: INK2, width: 0.5, pts: [{ x: MARGIN, y: MARGIN }, { x: P4.w - MARGIN, y: MARGIN }, { x: P4.w - MARGIN, y: P4.h - MARGIN }, { x: MARGIN, y: P4.h - MARGIN }], closed: true });
      chrome.push({ color: INK2, width: 0.35, pts: [{ x: MARGIN, y: MARGIN + TITLE_H }, { x: P4.w - MARGIN, y: MARGIN + TITLE_H }] });
      tt.push({ color: INK2, x: MARGIN + 4, y: MARGIN + TITLE_H - 6, h: 4, rot: 0, align: "left", text: title || name });
      tt.push({ color: INK2, x: MARGIN + 4, y: MARGIN + 3.5, h: 2.2, rot: 0, align: "left", text: t("xs.strip", { name, a: formatStation(here[0].sta, units), b: formatStation(here[here.length - 1].sta, units), h: hLabel, v: vLabel, vex: used }) });
      tt.push({ color: INK2, x: P4.w - MARGIN - 4, y: MARGIN + TITLE_H - 6, h: 4, rot: 0, align: "right", text: t("pp.sheet", { n: pg + 1, N: pages }) });
      tt.push({ color: INK2, x: P4.w - MARGIN - 4, y: MARGIN + 3.5, h: 2.2, rot: 0, align: "right", text: t("pp.made", { date: (/* @__PURE__ */ new Date()).toISOString().slice(0, 10) }) });
      sheets.push({ w: P4.w, h: P4.h, name: (title || name) + " " + (pg + 1), views: [{ clip: { x0: MARGIN, y0: MARGIN + TITLE_H, x1: P4.w - MARGIN, y1: P4.h - MARGIN }, strokes, texts, fills }], chrome, chromeTexts: tt, stations: here.map((x) => x.sta) });
    }
    return { sheets, cell: { w: cw, h: ch, cols, rows }, perPage, vex: used, notes };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/alignment.js
  var TAU3 = Math.PI * 2;
  var normAng = (a) => {
    a %= TAU3;
    if (a <= -Math.PI) a += TAU3;
    if (a > Math.PI) a -= TAU3;
    return a;
  };
  function clothoid(l, R2, Ls) {
    const th = l * l / (2 * R2 * Ls), t2 = th * th;
    let x = 0, y = 0, fx = 1, fy = th;
    for (let n = 0; n < 24; n++) {
      x += fx / (4 * n + 1);
      y += fy / (4 * n + 3);
      fx *= -t2 / ((2 * n + 1) * (2 * n + 2));
      fy *= -t2 / ((2 * n + 2) * (2 * n + 3));
    }
    return { x: l * x, y: l * y, th };
  }
  function spiralConstants(R2, Ls, kind = "clothoid") {
    if (!(Ls > 0) || !(R2 > 0)) return { th: 0, Xc: 0, Yc: 0, p: 0, k: 0, len: 0 };
    const len2 = transitionLength(kind, R2, Ls), c = transitionAt(kind, len2, R2, Ls);
    return { th: c.th, Xc: c.x, Yc: c.y, p: c.y - R2 * (1 - Math.cos(c.th)), k: c.x - R2 * Math.sin(c.th), len: len2 };
  }
  var TRANSITIONS = ["clothoid", "cubic", "bloss", "helmert", "sinehalf", "sine"];
  var trOf = (v2) => TRANSITIONS.includes(v2) ? v2 : "clothoid";
  var SHAPES = {
    bloss: { f: (u4) => u4 * u4 * (3 - 2 * u4), F: (u4) => __pow(u4, 3) - __pow(u4, 4) / 2 },
    helmert: { f: (u4) => u4 <= 0.5 ? 2 * u4 * u4 : 1 - 2 * __pow(1 - u4, 2), F: (u4) => u4 <= 0.5 ? 2 * __pow(u4, 3) / 3 : u4 - 0.5 + 2 / 3 * __pow(1 - u4, 3) },
    sinehalf: { f: (u4) => (1 - Math.cos(Math.PI * u4)) / 2, F: (u4) => u4 / 2 - Math.sin(Math.PI * u4) / (2 * Math.PI) },
    sine: { f: (u4) => u4 - Math.sin(2 * Math.PI * u4) / (2 * Math.PI), F: (u4) => u4 * u4 / 2 + (Math.cos(2 * Math.PI * u4) - 1) / (4 * Math.PI * Math.PI) }
  };
  var transitionShape = (kind) => SHAPES[kind] || { f: (u4) => u4, F: (u4) => u4 * u4 / 2 };
  var GX = [-0.9602898564975363, -0.7966664774136267, -0.525532409916329, -0.1834346424956498, 0.1834346424956498, 0.525532409916329, 0.7966664774136267, 0.9602898564975363];
  var GW = [0.1012285362903763, 0.2223810344533745, 0.3137066458778873, 0.362683783378362, 0.362683783378362, 0.3137066458778873, 0.2223810344533745, 0.1012285362903763];
  function gauss(f, a, b, panels = 8) {
    let s = 0;
    const h = (b - a) / panels;
    for (let p = 0; p < panels; p++) {
      const m = a + h * (p + 0.5);
      for (let k = 0; k < 8; k++) s += GW[k] * f(m + h / 2 * GX[k]);
    }
    return s * h / 2;
  }
  var cubicArc = (x, R2, Ls) => gauss((v2) => Math.hypot(1, v2 * v2 / (2 * R2 * Ls)), 0, x, 4);
  function transitionLength(kind, R2, Ls) {
    return kind === "cubic" && R2 > 0 && Ls > 0 ? cubicArc(Ls, R2, Ls) : Ls;
  }
  function cubicParamFor(R2, len2) {
    let L = len2;
    for (let i = 0; i < 30; i++) {
      const d = cubicArc(L, R2, L) - len2;
      if (Math.abs(d) < 1e-12 * Math.max(1, len2)) break;
      L -= d / Math.hypot(1, L / (2 * R2));
    }
    return L;
  }
  function transitionAt(kind, l, R2, Ls) {
    if (kind === "cubic") {
      let x = l;
      for (let i = 0; i < 30; i++) {
        const d = cubicArc(x, R2, Ls) - l;
        if (Math.abs(d) < 1e-13 * Math.max(1, l)) break;
        x -= d / Math.hypot(1, x * x / (2 * R2 * Ls));
      }
      return { x, y: __pow(x, 3) / (6 * R2 * Ls), th: Math.atan(x * x / (2 * R2 * Ls)) };
    }
    if (!SHAPES[kind]) return clothoid(l, R2, Ls);
    const F = SHAPES[kind].F, th = (s) => Ls * F(Math.min(1, Math.max(0, s / Ls))) / R2;
    if (!(l > 0)) return { x: 0, y: 0, th: 0 };
    const n = Math.max(4, Math.ceil(16 * (l / Ls)));
    return { x: gauss((s) => Math.cos(th(s)), 0, l, n), y: gauss((s) => Math.sin(th(s)), 0, l, n), th: th(l) };
  }
  var finPos = (v2) => typeof v2 === "number" && Number.isFinite(v2) && v2 > 0 ? v2 : 0;
  function buildAlignment({ pis, start = 0 }) {
    var _a, _b, _c, _d;
    const errors = [], elements = [];
    const P4 = (pis || []).filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y));
    const Q = P4.filter((p, i) => i === 0 || Math.hypot(p.x - P4[i - 1].x, p.y - P4[i - 1].y) > 1e-9);
    if (Q.length < 2) return new Alignment([], start, [t("al.err.two")]);
    const n = Q.length;
    const curves = new Array(n).fill(null);
    const compNext = new Array(n).fill(false);
    for (let i = 1; i < n - 2; i++) compNext[i] = finPos(Q[i].lsc) > 0 && Number(Q[i].r) > 0 && Number(Q[i + 1].r) > 0;
    for (let i = 1; i < n - 1; i++) {
      const r = Number(Q[i].r) || 0;
      const a1 = Math.atan2(Q[i].y - Q[i - 1].y, Q[i].x - Q[i - 1].x), a2 = Math.atan2(Q[i + 1].y - Q[i].y, Q[i + 1].x - Q[i].x);
      const d = normAng(a2 - a1);
      if (r <= 0 || Math.abs(d) < 1e-9) {
        curves[i] = { r: 0, d, T: 0, T1: 0, T2: 0, a1, a2 };
        continue;
      }
      if (Math.abs(Math.abs(d) - Math.PI) < 1e-6) {
        errors.push(t("al.err.back", { pi: i + 1 }));
        curves[i] = { r: 0, d, T: 0, T1: 0, T2: 0, a1, a2 };
        continue;
      }
      const ls1 = compNext[i - 1] ? 0 : finPos(Q[i].ls1) || finPos(Q[i].ls), ls2 = compNext[i] ? 0 : finPos(Q[i].ls2) || finPos(Q[i].ls);
      if (!ls1 && !ls2) {
        const T = r * Math.tan(Math.abs(d) / 2);
        curves[i] = { r, d, T, T1: T, T2: T, a1, a2, ls1: 0, ls2: 0 };
        continue;
      }
      const tr = trOf(Q[i].tr), S1 = spiralConstants(r, ls1, tr), S2 = spiralConstants(r, ls2, tr);
      if (S1.th + S2.th > Math.abs(d) + 1e-12) {
        errors.push(t("al.err.spiral", { pi: i + 1, ls: +(ls1 + ls2).toFixed(2) }));
        curves[i] = { r: 0, d, T: 0, T1: 0, T2: 0, a1, a2 };
        continue;
      }
      const sg = d > 0 ? 1 : -1, u1 = { x: Math.cos(a1), y: Math.sin(a1) }, u22 = { x: Math.cos(a2), y: Math.sin(a2) };
      const n1 = { x: -sg * u1.y, y: sg * u1.x }, n2 = { x: -sg * u22.y, y: sg * u22.x };
      const det = n1.x * n2.y - n1.y * n2.x, b1 = r + S1.p, b2 = r + S2.p;
      const cx = (b1 * n2.y - n1.y * b2) / det, cy = (n1.x * b2 - b1 * n2.x) / det;
      const T1 = S1.k - (u1.x * cx + u1.y * cy), T2 = u22.x * cx + u22.y * cy + S2.k;
      curves[i] = { r, d, T: Math.max(T1, T2), T1, T2, a1, a2, ls1, ls2, S1, S2, cx, cy, tr };
    }
    for (let i = 0; i < n - 1; i++) {
      const L = Math.hypot(Q[i + 1].x - Q[i].x, Q[i + 1].y - Q[i].y);
      const need2 = (((_a = curves[i]) == null ? void 0 : _a.T2) || 0) + (((_b = curves[i + 1]) == null ? void 0 : _b.T1) || 0);
      if (compNext[i]) {
        if (!(((_c = curves[i]) == null ? void 0 : _c.r) > 0 && ((_d = curves[i + 1]) == null ? void 0 : _d.r) > 0)) errors.push(t("al.err.comp.pair", { a: i + 1, b: i + 2 }));
        continue;
      }
      if (need2 > L + 1e-9) errors.push(t("al.err.overlap", { a: i + 1, b: i + 2, need: need2.toFixed(2), dist: L.toFixed(2) }));
    }
    if (errors.length) return new Alignment([], start, errors, Q);
    let sta = start, cur = { x: Q[0].x, y: Q[0].y };
    const records = [];
    let afterComp = false;
    for (let i = 1; i < n; i++) {
      const c = i < n - 1 ? curves[i] : null;
      const dir = Math.atan2(Q[i].y - Q[i - 1].y, Q[i].x - Q[i - 1].x);
      const ux = Math.cos(dir), uy = Math.sin(dir);
      const T = (c == null ? void 0 : c.T1) || 0;
      const end = { x: Q[i].x - ux * T, y: Q[i].y - uy * T };
      if (afterComp && (end.x - cur.x) * ux + (end.y - cur.y) * uy < -1e-6) {
        errors.push(t("al.err.comp.fit", { a: i, b: i + 1 }));
        break;
      }
      afterComp = false;
      const len2 = Math.hypot(end.x - cur.x, end.y - cur.y);
      if (len2 > 1e-9) {
        elements.push({ type: "line", p0: cur, p1: end, dir, sta, len: len2 });
        sta += len2;
      }
      if (compNext[i]) {
        const k = compoundBlock({ start: end, a1: dir, c1: c, c2: curves[i + 1], Q1: Q[i], Q2: Q[i + 1], Q3: Q[i + 2], lsc: finPos(Q[i].lsc), tr: trOf(Q[i].tr), tr2: trOf(Q[i + 1].tr), sta, i });
        if (k.error) {
          errors.push(k.error);
          break;
        }
        elements.push(...k.elements);
        records.push(...k.records);
        sta = k.sta;
        cur = k.end;
        i++;
        afterComp = true;
        continue;
      }
      if (c && c.r > 0 && !(c.ls1 || c.ls2)) {
        const ccw2 = c.d > 0, r = c.r, delta = Math.abs(c.d);
        const nx = ccw2 ? -uy : uy, ny = ccw2 ? ux : -ux;
        const ctr = { x: end.x + nx * r, y: end.y + ny * r };
        const dir2 = c.a2, pt = { x: Q[i].x + Math.cos(dir2) * T, y: Q[i].y + Math.sin(dir2) * T };
        const a0 = Math.atan2(end.y - ctr.y, end.x - ctr.x);
        const L = r * delta;
        elements.push({
          type: "arc",
          p0: end,
          p1: pt,
          c: ctr,
          r,
          ccw: ccw2,
          delta,
          a0,
          sta,
          len: L,
          pi: { x: Q[i].x, y: Q[i].y },
          piIndex: i,
          T,
          E: r * (1 / Math.cos(delta / 2) - 1),
          M: r * (1 - Math.cos(delta / 2)),
          chord: 2 * r * Math.sin(delta / 2),
          dirIn: dir,
          dirOut: dir2
        });
        records.push({ piIndex: i, r, ccw: ccw2, d: c.d, ls1: 0, ls2: 0, theta1: 0, theta2: 0, Lc: L, T1: T, T2: T, Es: r * (1 / Math.cos(delta / 2) - 1), ts: sta, sc: sta, cs: sta + L, st: sta + L });
        sta += L;
        cur = pt;
      } else if (c && c.r > 0) {
        const ccw2 = c.d > 0, sg = ccw2 ? 1 : -1, r = c.r, ts = sta;
        const st = { x: Q[i].x + Math.cos(c.a2) * c.T2, y: Q[i].y + Math.sin(c.a2) * c.T2 };
        const rec = { piIndex: i, r, ccw: ccw2, d: c.d, ls1: c.S1.len, ls2: c.S2.len, lp1: c.ls1, lp2: c.ls2, tr: c.tr, theta1: c.S1.th, theta2: c.S2.th, T1: c.T1, T2: c.T2, Es: Math.hypot(c.cx, c.cy) - r, ts };
        let p = end, dirNow = dir;
        if (c.ls1 > 0) {
          const sp = spiralElement("in", { p0: end, dir0: dir, r, Ls: c.ls1, ccw: ccw2, sta, piIndex: i, tr: c.tr });
          elements.push(sp);
          sta += sp.len;
          p = sp.p1;
          dirNow = sp.dir1;
        }
        const delta = Math.abs(c.d) - c.S1.th - c.S2.th, sc = { sta, x: p.x, y: p.y };
        rec.sc = sta;
        let outStart = p;
        if (delta > 1e-12) {
          const nx = ccw2 ? -Math.sin(dirNow) : Math.sin(dirNow), ny = ccw2 ? Math.cos(dirNow) : -Math.cos(dirNow);
          const ctr = { x: p.x + nx * r, y: p.y + ny * r }, a0 = Math.atan2(p.y - ctr.y, p.x - ctr.x), L = r * delta;
          const a1 = a0 + sg * delta, pe = { x: ctr.x + Math.cos(a1) * r, y: ctr.y + Math.sin(a1) * r };
          const dirOut2 = dirNow + sg * delta, Tc = r * Math.tan(delta / 2);
          elements.push({
            type: "arc",
            p0: p,
            p1: pe,
            c: ctr,
            r,
            ccw: ccw2,
            delta,
            a0,
            sta,
            len: L,
            pi: { x: p.x + Math.cos(dirNow) * Tc, y: p.y + Math.sin(dirNow) * Tc },
            piIndex: i,
            T: Tc,
            E: r * (1 / Math.cos(delta / 2) - 1),
            M: r * (1 - Math.cos(delta / 2)),
            chord: 2 * r * Math.sin(delta / 2),
            dirIn: dirNow,
            dirOut: dirOut2,
            spIn: c.ls1,
            spOut: c.ls2
          });
          sta += L;
          outStart = pe;
        }
        rec.Lc = Math.max(0, delta) * r;
        rec.cs = sta;
        if (c.ls2 > 0) {
          const so = spiralElement("out", { p1: st, dir1: c.a2, r, Ls: c.ls2, ccw: ccw2, sta, piIndex: i, tr: c.tr });
          elements.push(so);
          sta += so.len;
        }
        rec.st = sta;
        records.push(rec);
        cur = st;
        void outStart;
        void sc;
      } else cur = { x: Q[i].x, y: Q[i].y };
    }
    if (errors.length) return new Alignment([], start, errors, Q);
    const al = new Alignment(elements, start, [], Q);
    al.curves = records;
    return al;
  }
  var GP = (n) => Math.max(8, Math.ceil(n));
  function linearCurvatureAt(p, h, k1, k2, L, s) {
    const th = (u4) => h + k1 * u4 + (k2 - k1) * u4 * u4 / (2 * L);
    const panels = GP(Math.abs(th(s) - h) * 8 + 1);
    return { x: p.x + gauss((u4) => Math.cos(th(u4)), 0, s, panels), y: p.y + gauss((u4) => Math.sin(th(u4)), 0, s, panels), dir: th(s) };
  }
  function outEnd(p, h, r, Ls, sg, tr) {
    const K3 = spiralConstants(r, Ls, tr), th = (s) => h + sg * (K3.th - transitionAt(tr, Math.max(0, K3.len - s), r, Ls).th);
    const panels = GP(K3.th * 8 + 1);
    return { x: p.x + gauss((u4) => Math.cos(th(u4)), 0, K3.len, panels), y: p.y + gauss((u4) => Math.sin(th(u4)), 0, K3.len, panels), dir: h + sg * K3.th, len: K3.len, th: K3.th };
  }
  function arcEl(p, h, r, sg, m, sta, piIndex) {
    const ccw2 = sg > 0, nx = ccw2 ? -Math.sin(h) : Math.sin(h), ny = ccw2 ? Math.cos(h) : -Math.cos(h);
    const ctr = { x: p.x + nx * r, y: p.y + ny * r }, a0 = Math.atan2(p.y - ctr.y, p.x - ctr.x), a1 = a0 + sg * m;
    const p1 = { x: ctr.x + Math.cos(a1) * r, y: ctr.y + Math.sin(a1) * r }, dirOut2 = h + sg * m, Tc = r * Math.tan(m / 2);
    return { type: "arc", p0: p, p1, c: ctr, r, ccw: ccw2, delta: m, a0, sta, len: r * m, pi: { x: p.x + Math.cos(h) * Tc, y: p.y + Math.sin(h) * Tc }, piIndex, T: Tc, E: r * (1 / Math.cos(m / 2) - 1), M: r * (1 - Math.cos(m / 2)), chord: 2 * r * Math.sin(m / 2), dirIn: h, dirOut: dirOut2 };
  }
  function compoundBlock({ start, a1, c1, c2, Q1, Q2, Q3, lsc, tr, tr2, sta, i }) {
    var _a, _b;
    const sg1 = c1.d > 0 ? 1 : -1, sg2 = c2.d > 0 ? 1 : -1, r1 = c1.r, r2 = c2.r, k1 = sg1 / r1, k2 = sg2 / r2;
    const D3 = c1.d + c2.d, a3 = a1 + D3, thC = (k1 + k2) / 2 * lsc;
    const S1 = c1.ls1 > 0 ? spiralConstants(r1, c1.ls1, tr) : { th: 0 }, S2 = c2.ls2 > 0 ? spiralConstants(r2, c2.ls2, tr2) : { th: 0 };
    const u32 = { x: Math.cos(a3), y: Math.sin(a3) };
    const run = (m1, build2) => {
      const els2 = [];
      let p = start, h = a1, s = sta;
      const push = (e, len2, p1, h1) => {
        if (build2) els2.push(e);
        p = p1;
        h = h1;
        s += len2;
      };
      if (c1.ls1 > 0) {
        const sp = spiralElement("in", { p0: p, dir0: h, r: r1, Ls: c1.ls1, ccw: sg1 > 0, sta: s, piIndex: i, tr });
        push(sp, sp.len, sp.p1, sp.dir1);
      }
      const m2 = sg2 * (D3 - sg1 * (S1.th + m1) - thC - sg2 * S2.th);
      if (!(m1 >= -1e-12) || !(m2 >= -1e-12)) return null;
      const A = arcEl(p, h, r1, sg1, Math.max(0, m1), s, i);
      push(A, A.len, A.p1, A.dirOut);
      const arc1 = A;
      const cs = { type: "spiral", io: "cs", ccw: sg1 > 0, r: r1, r1, r2, k1, k2, Ls: lsc, Lp: lsc, tr: "clothoid", len: lsc, sta: s, piIndex: i, p0: p, dir0: h, dirIn: h, delta: Math.abs(thC), theta: Math.abs(thC) };
      const e1 = linearCurvatureAt(p, h, k1, k2, lsc, lsc);
      cs.p1 = { x: e1.x, y: e1.y };
      cs.dir1 = e1.dir;
      push(cs, lsc, cs.p1, cs.dir1);
      const B2 = arcEl(p, h, r2, sg2, Math.max(0, m2), s, i + 1);
      push(B2, B2.len, B2.p1, B2.dirOut);
      let out = null;
      if (c2.ls2 > 0) {
        const q2 = outEnd(p, h, r2, c2.ls2, sg2, tr2);
        out = { start: p, h, len: q2.len };
        p = { x: q2.x, y: q2.y };
        h = q2.dir;
        s += q2.len;
      }
      return { els: els2, end: p, h, s, arc1, cs, arc2: B2, out, m1, m2 };
    };
    const f = (m1) => {
      const q2 = run(m1, false);
      return q2 ? (q2.end.x - Q2.x) * u32.y - (q2.end.y - Q2.y) * u32.x : NaN;
    };
    const same = sg1 === sg2, lo = same ? 0 : Math.max(0, S2.th - S1.th - sg2 * (D3 - thC)), hi = same ? sg1 * (D3 - thC) - S1.th - S2.th : lo + Math.PI;
    const guess = Math.max(0, Math.abs(c1.d) - S1.th);
    const N = 2e3;
    let best = null, prev2 = null;
    for (let k = 0; k <= N; k++) {
      const m = lo + (hi - lo) * k / N, v2 = f(m);
      if (Number.isFinite(v2)) {
        if (prev2 && Math.sign(prev2.v) !== Math.sign(v2)) {
          const root = { a: prev2.m, b: m, va: prev2.v };
          if (!best || Math.abs((root.a + root.b) / 2 - guess) < Math.abs((best.a + best.b) / 2 - guess)) best = root;
        }
        prev2 = { m, v: v2 };
      } else prev2 = null;
    }
    if (!best) return { error: t("al.err.comp.none", { a: i + 1, b: i + 2 }) };
    let { a, b, va } = best;
    for (let k = 0; k < 80; k++) {
      const m = (a + b) / 2, v2 = f(m);
      if (Math.sign(v2) === Math.sign(va)) {
        a = m;
        va = v2;
      } else b = m;
    }
    const q = run((a + b) / 2, true);
    const els = q.els, recs = [];
    const th1 = c1.ls1 > 0 ? S1.th : 0;
    recs.push({ piIndex: i, r: r1, ccw: sg1 > 0, d: c1.d, ls1: c1.ls1 || 0, ls2: 0, lp1: c1.ls1 || 0, lp2: 0, theta1: th1, theta2: 0, tr, T1: c1.T1, T2: c1.T2, Es: (_a = c1.Es) != null ? _a : 0, Lc: q.arc1.len, ts: sta, sc: q.arc1.sta, cs: q.arc1.sta + q.arc1.len, st: q.arc1.sta + q.arc1.len, lsc });
    recs.push({ piIndex: i + 1, r: r2, ccw: sg2 > 0, d: c2.d, ls1: 0, ls2: c2.ls2 || 0, lp1: 0, lp2: c2.ls2 || 0, theta1: 0, theta2: c2.ls2 > 0 ? S2.th : 0, tr: tr2, T1: c2.T1, T2: c2.T2, Es: (_b = c2.Es) != null ? _b : 0, Lc: q.arc2.len, ts: q.arc2.sta, sc: q.arc2.sta, cs: q.arc2.sta + q.arc2.len, st: q.s, lsc, compoundWith: i });
    if (q.out) {
      const so = spiralElement("out", { p1: q.end, dir1: a3, r: r2, Ls: c2.ls2, ccw: sg2 > 0, sta: q.arc2.sta + q.arc2.len, piIndex: i + 1, tr: tr2 });
      els.push(so);
    }
    return { elements: els, records: recs, end: q.end, sta: q.s, error: null };
  }
  function spiralElement(io, { p0, dir0, p1, dir1, r, Ls, ccw: ccw2, sta, piIndex, tr = "clothoid" }) {
    const sg = ccw2 ? 1 : -1, K3 = spiralConstants(r, Ls, tr), e = { type: "spiral", io, ccw: ccw2, r, Ls, Lp: Ls, tr, len: K3.len, sta, piIndex, theta: K3.th, delta: K3.th, Xc: K3.Xc, Yc: K3.Yc, p: K3.p, k: K3.k };
    if (io === "in") {
      e.p0 = p0;
      e.dir0 = dir0;
      e.dirIn = dir0;
      e.dir1 = dir0 + sg * K3.th;
    } else {
      e.p1 = p1;
      e.dir1 = dir1;
      e.dir0 = dir1 - sg * K3.th;
      e.dirIn = e.dir0;
    }
    const at = (s) => spiralAt(e, s);
    if (io === "in") e.p1 = at(e.len);
    else e.p0 = at(0);
    const tl = K3.Xc - K3.Yc / Math.tan(K3.th), ts = K3.Yc / Math.sin(K3.th);
    e.tanLong = tl;
    e.tanShort = ts;
    e.pi = io === "in" ? { x: e.p0.x + Math.cos(e.dir0) * tl, y: e.p0.y + Math.sin(e.dir0) * tl } : { x: e.p1.x - Math.cos(e.dir1) * tl, y: e.p1.y - Math.sin(e.dir1) * tl };
    return e;
  }
  function spiralAt(e, s) {
    var _a, _b;
    const sg = e.ccw ? 1 : -1;
    if (e.io === "cs") return linearCurvatureAt(e.p0, e.dir0, e.k1, e.k2, e.len, s);
    if (e.io === "in") {
      const c2 = transitionAt(e.tr, s, e.r, (_a = e.Lp) != null ? _a : e.Ls), co2 = Math.cos(e.dir0), si3 = Math.sin(e.dir0);
      return { x: e.p0.x + c2.x * co2 - sg * c2.y * si3, y: e.p0.y + c2.x * si3 + sg * c2.y * co2, dir: e.dir0 + sg * c2.th };
    }
    const l = Math.max(0, e.len - s), c = transitionAt(e.tr, l, e.r, (_b = e.Lp) != null ? _b : e.Ls), db = e.dir1 + Math.PI, co = Math.cos(db), si2 = Math.sin(db);
    return { x: e.p1.x + c.x * co + sg * c.y * si2, y: e.p1.y + c.x * si2 - sg * c.y * co, dir: e.dir1 - sg * c.th };
  }
  function spiralNearest(e, x, y) {
    const N = 32, P4 = [];
    let k = 0, best = Infinity;
    for (let i = 0; i <= N; i++) {
      const q = spiralAt(e, e.len * i / N), d = __pow(q.x - x, 2) + __pow(q.y - y, 2);
      P4.push(q);
      if (d < best) {
        best = d;
        k = i;
      }
    }
    const g = (s2) => {
      const q = spiralAt(e, s2);
      return (q.x - x) * Math.cos(q.dir) + (q.y - y) * Math.sin(q.dir);
    };
    let lo = e.len * Math.max(0, k - 1) / N, hi = e.len * Math.min(N, k + 1) / N;
    const glo = g(lo), ghi = g(hi);
    let s;
    if (glo >= 0) s = lo;
    else if (ghi <= 0) s = hi;
    else {
      for (let i = 0; i < 70; i++) {
        const m = (lo + hi) / 2;
        if (g(m) < 0) lo = m;
        else hi = m;
      }
      s = (lo + hi) / 2;
    }
    return __spreadValues({ s }, spiralAt(e, s));
  }
  var Alignment = class {
    constructor(elements, start, errors, pis = []) {
      this.elements = elements;
      this.start = start;
      this.errors = errors;
      this.pis = pis;
      this.curves = [];
      this.length = elements.reduce((s, e) => s + e.len, 0);
      this.end = start + this.length;
    }
    get ok() {
      return this.elements.length > 0 && !this.errors.length;
    }
    elementAt(sta) {
      const els = this.elements;
      if (!els.length) return null;
      for (const e of els) if (sta <= e.sta + e.len + 1e-9) return e;
      return els[els.length - 1];
    }
    pointAt(sta) {
      const e = this.elementAt(sta);
      if (!e) return null;
      const s = sta - e.sta;
      if (e.type === "line") return { x: e.p0.x + Math.cos(e.dir) * s, y: e.p0.y + Math.sin(e.dir) * s, dir: e.dir };
      if (e.type === "spiral") return spiralAt(e, Math.min(e.len, Math.max(0, s)));
      const sw = (e.ccw ? 1 : -1) * s / e.r, a = e.a0 + sw;
      return { x: e.c.x + Math.cos(a) * e.r, y: e.c.y + Math.sin(a) * e.r, dir: a + (e.ccw ? Math.PI / 2 : -Math.PI / 2) };
    }
    /** Nearest station and offset (right = +). `outside` is true when the point is beyond either end. */
    stationOffset(x, y) {
      let best = null;
      for (const e of this.elements) {
        let s, px, py, dir;
        if (e.type === "line") {
          const ux = Math.cos(e.dir), uy = Math.sin(e.dir);
          s = Math.max(0, Math.min(e.len, (x - e.p0.x) * ux + (y - e.p0.y) * uy));
          px = e.p0.x + ux * s;
          py = e.p0.y + uy * s;
          dir = e.dir;
        } else if (e.type === "spiral") {
          const q = spiralNearest(e, x, y);
          s = q.s;
          px = q.x;
          py = q.y;
          dir = q.dir;
        } else {
          const a = Math.atan2(y - e.c.y, x - e.c.x);
          let sw = (a - e.a0) * (e.ccw ? 1 : -1) % TAU3;
          if (sw < 0) sw += TAU3;
          if (sw > e.delta) sw = sw - e.delta < TAU3 - sw ? e.delta : 0;
          s = sw * e.r;
          const aa2 = e.a0 + (e.ccw ? sw : -sw);
          px = e.c.x + Math.cos(aa2) * e.r;
          py = e.c.y + Math.sin(aa2) * e.r;
          dir = aa2 + (e.ccw ? Math.PI / 2 : -Math.PI / 2);
        }
        const d = Math.hypot(x - px, y - py);
        if (!best || d < best.d - 1e-12) {
          const off = (x - px) * Math.sin(dir) - (y - py) * Math.cos(dir);
          best = { d, sta: e.sta + s, off, x: px, y: py, dir };
        }
      }
      if (!best) return null;
      const along = (p, dir) => (x - p.x) * Math.cos(dir) + (y - p.y) * Math.sin(dir);
      const p0 = this.pointAt(this.start), p1 = this.pointAt(this.end);
      best.outside = best.sta <= this.start + 1e-9 && along(p0, p0.dir) < -1e-9 || best.sta >= this.end - 1e-9 && along(p1, p1.dir) > 1e-9;
      return { sta: best.sta, off: best.off, x: best.x, y: best.y, outside: best.outside, dist: best.d };
    }
    polyline(maxSeg = Infinity, maxTurn = Math.PI / 360) {
      const out = [];
      for (const e of this.elements) {
        if (!out.length) out.push({ x: e.p0.x, y: e.p0.y, sta: e.sta });
        if (e.type === "line") {
          out.push({ x: e.p1.x, y: e.p1.y, sta: e.sta + e.len });
          continue;
        }
        const n = Math.max(1, Math.ceil(e.delta / maxTurn), e.type === "spiral" ? 4 : 1, Number.isFinite(maxSeg) ? Math.ceil(e.len / maxSeg) : 1);
        for (let k = 1; k <= n; k++) {
          const s = e.sta + e.len * k / n;
          const p = this.pointAt(s);
          out.push({ x: p.x, y: p.y, sta: s });
        }
      }
      return out;
    }
    ticks(step) {
      if (!(step > 0) || !this.elements.length) return [];
      const out = [];
      const k0 = Math.ceil(this.start / step - 1e-9), k1 = Math.floor(this.end / step + 1e-9);
      if (k1 - k0 > 2e4) return [];
      for (let k = k0; k <= k1; k++) {
        const sta = k * step;
        const p = this.pointAt(sta);
        out.push(__spreadValues({ sta }, p));
      }
      return out;
    }
    /** Key stations: start, TS / SC / CS / ST of a curve with spirals, PC / PT of a plain one, end (for labels and tables). */
    keyStations() {
      const out = [{ sta: this.start, kind: "Start" }];
      for (const c of this.curves || []) {
        if (c.ls1 || c.ls2) out.push({ sta: c.ts, kind: c.ls1 ? "TS" : "PC" }, ...c.ls1 ? [{ sta: c.sc, kind: "SC" }] : [], ...c.ls2 ? [{ sta: c.cs, kind: "CS" }] : [], { sta: c.st, kind: c.ls2 ? "ST" : "PT" });
        else out.push({ sta: c.ts, kind: "PC" }, { sta: c.st, kind: "PT" });
      }
      out.push({ sta: this.end, kind: "End" });
      return out;
    }
    /** The elements with each spiral cut into straight pieces no more than `maxTurn` of turn apiece (lines and arcs as they are). */
    pieces(maxTurn = Math.PI / 720) {
      if (this._pieces && this._pieces.maxTurn === maxTurn) return this._pieces.list;
      const list2 = [];
      for (const e of this.elements) {
        if (e.type !== "spiral") {
          list2.push(e);
          continue;
        }
        const n = Math.max(4, Math.ceil(e.delta / maxTurn));
        let q = this.pointAt(e.sta);
        for (let k = 1; k <= n; k++) {
          const sta = e.sta + e.len * k / n, p = this.pointAt(sta), len2 = Math.hypot(p.x - q.x, p.y - q.y);
          list2.push({ type: "line", p0: { x: q.x, y: q.y }, p1: { x: p.x, y: p.y }, dir: Math.atan2(p.y - q.y, p.x - q.x), sta: sta - e.len / n, len: e.len / n, chordLen: len2 });
          q = p;
        }
      }
      this._pieces = { maxTurn, list: list2 };
      return list2;
    }
  };

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/alignment-from-line.js
  var MAX_SEGMENTS = 5e3;
  var DEG = Math.PI / 180;
  var TAN_TOL = 0.1 * DEG;
  var SPLIT_OVER = 175 * DEG;
  var MAX_CHORD_TURN = 11 * DEG;
  var dist2 = (a, b) => Math.hypot(b.x - a.x, b.y - a.y);
  var dirOf = (a, b) => Math.atan2(b.y - a.y, b.x - a.x);
  var xy = (p) => ({ x: p.x, y: p.y });
  var isArc = (s) => s.type === "arc";
  var dirIn = (s) => isArc(s) ? dirOf(s.c, s.a) + Math.sign(s.sweep) * Math.PI / 2 : dirOf(s.a, s.b);
  var dirOut = (s) => isArc(s) ? dirOf(s.c, s.b) + Math.sign(s.sweep) * Math.PI / 2 : dirOf(s.a, s.b);
  var pointOn = (s, u4) => {
    if (!isArc(s)) return { x: s.a.x + (s.b.x - s.a.x) * u4, y: s.a.y + (s.b.y - s.a.y) * u4 };
    const th = dirOf(s.c, s.a) + s.sweep * u4;
    return { x: s.c.x + s.r * Math.cos(th), y: s.c.y + s.r * Math.sin(th) };
  };
  var lengthOf = (s) => isArc(s) ? s.r * Math.abs(s.sweep) : dist2(s.a, s.b);
  function segDist(p, a, b) {
    const dx = b.x - a.x, dy = b.y - a.y, L = dx * dx + dy * dy;
    const u4 = L ? Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / L)) : 0;
    return Math.hypot(p.x - a.x - dx * u4, p.y - a.y - dy * u4);
  }
  function meet(p, u4, q, v2) {
    const ux = Math.cos(u4), uy = Math.sin(u4), vx = Math.cos(v2), vy = Math.sin(v2), det = ux * vy - uy * vx;
    if (Math.abs(det) < 1e-9) return null;
    const s = ((q.x - p.x) * vy - (q.y - p.y) * vx) / det;
    return { x: p.x + ux * s, y: p.y + uy * s };
  }
  function tidy(input, tol) {
    const list2 = [];
    for (const s of input) {
      if (!(s == null ? void 0 : s.a) || !(s == null ? void 0 : s.b) || ![s.a.x, s.a.y, s.b.x, s.b.y].every(Number.isFinite)) continue;
      const arc = isArc(s) && s.c && [s.c.x, s.c.y, s.r, s.sweep].every(Number.isFinite) && s.r > 0 && Math.abs(s.sweep) < 2 * Math.PI;
      const flat = arc && Math.abs(s.sweep) < Math.PI && s.r * (1 - Math.cos(s.sweep / 2)) <= tol / 2;
      const e = arc && !flat ? { type: "arc", a: xy(s.a), b: xy(s.b), c: xy(s.c), r: s.r, sweep: s.sweep } : { type: "line", a: xy(s.a), b: xy(s.b) };
      if (lengthOf(e) <= 1e-6) continue;
      list2.push(e);
    }
    const out = [];
    let run = [];
    for (const e of list2) {
      const p = out[out.length - 1];
      if (p && !isArc(p) && !isArc(e) && Math.abs(normAng(dirOut(e) - dirOut(p))) < Math.PI / 2 && [...run, p.b].every((q) => segDist(q, p.a, e.b) <= tol)) {
        run.push(p.b);
        p.b = e.b;
        continue;
      }
      if (p && isArc(p) && isArc(e) && Math.sign(p.sweep) === Math.sign(e.sweep) && Math.abs(p.r - e.r) <= tol && dist2(p.c, e.c) <= tol && Math.abs(p.sweep + e.sweep) < 2 * Math.PI) {
        p.sweep += e.sweep;
        p.b = e.b;
        continue;
      }
      out.push(__spreadValues({}, e));
      run = [];
    }
    return out;
  }
  var reversed = (list2) => list2.slice().reverse().map((s) => isArc(s) ? __spreadProps(__spreadValues({}, s), { a: s.b, b: s.a, sweep: -s.sweep }) : __spreadProps(__spreadValues({}, s), { a: s.b, b: s.a }));
  function splitLong(list2) {
    const out = [];
    for (const s of list2) {
      if (!isArc(s) || Math.abs(s.sweep) < SPLIT_OVER) {
        out.push(s);
        continue;
      }
      const k = Math.ceil(Math.abs(s.sweep) / (Math.PI / 2) - 1e-9);
      for (let i = 0; i < k; i++) out.push(__spreadProps(__spreadValues({}, s), { a: i ? pointOn(s, i / k) : s.a, b: i === k - 1 ? s.b : pointOn(s, (i + 1) / k), sweep: s.sweep / k, whole: s, part: i }));
    }
    return out;
  }
  var cleanRadius = (r) => {
    const q = Math.round(r * 1e6) / 1e6;
    return Math.abs(q - r) <= 1e-8 * Math.max(1, r) ? q : r;
  };
  function controlLine(E, tanTol, chorded) {
    const n = E.length;
    const joint = (i) => normAng(dirIn(E[i]) - dirOut(E[i - 1]));
    const tangent = (i) => i > 0 && i < n && Math.abs(joint(i)) <= tanTol;
    const held = (i) => i >= 0 && i < n && isArc(E[i]) && !chorded.has(i);
    const side = (i, s) => {
      const e = E[i], j = i + s, at = s < 0 ? e.a : e.b, own = s < 0 ? dirIn(e) : dirOut(e);
      if (j < 0 || j >= n || !tangent(s < 0 ? i : j)) return { p: at, u: own };
      const o = E[j];
      if (!isArc(o)) return { p: s < 0 ? o.a : o.b, u: dirOut(o) };
      if (!held(j)) return { p: at, u: own };
      const other = s < 0 ? dirOut(o) : dirIn(o);
      return { p: at, u: own + normAng(other - own) / 2 };
    };
    const pis = [__spreadProps(__spreadValues({}, E[0].a), { arc: null })];
    for (let i = 0; i < n; i++) {
      const e = E[i];
      if (i > 0) {
        const t2 = tangent(i), straightJoint = !isArc(E[i - 1]) && !isArc(e);
        if (straightJoint || !t2 && (held(i - 1) || held(i)) || isArc(e) && !held(i) || isArc(E[i - 1]) && !held(i - 1)) pis.push(__spreadProps(__spreadValues({}, e.a), { arc: null }));
      }
      if (!isArc(e)) continue;
      if (!held(i)) {
        pis.push(__spreadProps(__spreadValues({}, pointOn(e, 0.5)), { arc: null }));
        continue;
      }
      const A = side(i, -1), B2 = side(i, 1), P4 = meet(A.p, A.u, B2.p, B2.u);
      if (!P4) return { bad: [i] };
      pis.push({ x: P4.x, y: P4.y, radius: cleanRadius(e.r), arc: i });
    }
    pis.push(__spreadProps(__spreadValues({}, E[n - 1].b), { arc: null }));
    const hair = (end, next2, u4) => {
      var _a;
      if ((_a = pis[next2]) == null ? void 0 : _a.radius) {
        end.x += Math.cos(u4) * 1e-7;
        end.y += Math.sin(u4) * 1e-7;
      }
    };
    if (isArc(E[0])) hair(pis[0], 1, dirIn(E[0]) + Math.PI);
    if (isArc(E[n - 1])) hair(pis[pis.length - 1], pis.length - 2, dirOut(E[n - 1]));
    return fit(pis);
  }
  function fit(pis) {
    const T = (i) => {
      var _a;
      if (!(((_a = pis[i]) == null ? void 0 : _a.radius) > 0) || i <= 0 || i >= pis.length - 1) return 0;
      const d = normAng(dirOf(pis[i], pis[i + 1]) - dirOf(pis[i - 1], pis[i]));
      return pis[i].radius * Math.tan(Math.abs(d) / 2);
    };
    for (let pass = 0; pass < 8; pass++) {
      let again = false;
      for (let i = 0; i + 1 < pis.length; i++) {
        const L = dist2(pis[i], pis[i + 1]), a = T(i), b = T(i + 1), need2 = a + b;
        if (need2 <= L + 5e-10) continue;
        again = true;
        const f = Math.max(0, L - 2e-9) / need2;
        const arcs = [i, i + 1].filter((k) => pis[k].radius > 0).map((k) => pis[k].arc);
        if (f < 0.98) return { bad: arcs };
        for (const k of [i, i + 1]) if (pis[k].radius > 0) pis[k].radius *= f;
      }
      if (!again) return { pis };
    }
    return { bad: pis.filter((p) => p.radius > 0).map((p) => p.arc) };
  }
  function offBy(al, E, which) {
    let worst = 0;
    for (const i of which) {
      const e = E[i];
      if (!e) continue;
      const k = isArc(e) ? Math.max(8, Math.ceil(Math.abs(e.sweep) / (2 * DEG))) : 2;
      for (let j = 0; j <= k; j++) {
        const p = pointOn(e, j / k), so = al.stationOffset(p.x, p.y);
        if (so && so.dist > worst) worst = so.dist;
      }
    }
    return worst;
  }
  function alignmentFromPath(segments2, { tol = 0.01, tanTol = TAN_TOL, reverse = false, closed = false } = {}) {
    const fail = (error) => ({ pis: [], notes: [], curves: 0, error });
    if (!Array.isArray(segments2)) return fail("short");
    if (segments2.length > MAX_SEGMENTS) return fail("many");
    let L = tidy(segments2, tol);
    if (!L.length) return fail("short");
    if (closed || dist2(L[0].a, L[L.length - 1].b) <= tol) return fail("closed");
    if (reverse) L = reversed(L);
    const E = splitLong(L);
    const chorded = /* @__PURE__ */ new Set();
    let built = null, al = null;
    for (let tries = 0; tries <= E.length; tries++) {
      built = controlLine(E, tanTol, chorded);
      if (built.bad) {
        const fresh = built.bad.filter((i) => i !== null && !chorded.has(i));
        if (!fresh.length) return fail("fit");
        for (const i of fresh) chorded.add(i);
        continue;
      }
      al = buildAlignment({ pis: built.pis.map((p) => ({ x: p.x, y: p.y, r: p.radius || 0 })) });
      break;
    }
    if (!(al == null ? void 0 : al.ok)) return fail("fit");
    const notes = [], listed2 = /* @__PURE__ */ new Set();
    const add = (at, kind, which, extra = {}) => {
      notes.push(__spreadValues({ at: xy(at), kind, moved: offBy(al, E, which) }, extra));
      for (const i of which) listed2.add(i);
    };
    for (let i = 0; i < E.length; i++) {
      const e = E[i], p = E[i - 1];
      if (chorded.has(i)) {
        add(pointOn(e, 0.5), "chord", [i]);
        continue;
      }
      if (e.whole && e.part === 0) add(pointOn(e.whole, 0.5), "split", E.map((q, k) => q.whole === e.whole ? k : -1).filter((k) => k >= 0));
      if (isArc(e) && i === 0) add(e.a, "end", [i]);
      if (isArc(e) && i === E.length - 1) add(e.b, "end", [i]);
      if (!p || e.whole && e.whole === p.whole || !(isArc(p) || isArc(e))) continue;
      const turn = normAng(dirIn(e) - dirOut(p));
      if (Math.abs(turn) > tanTol) add(e.a, "kink", [i - 1, i], { angle: Math.abs(turn) / DEG });
      else if (isArc(p) && isArc(e)) add(e.a, Math.sign(p.sweep) === Math.sign(e.sweep) ? "compound" : "reverse", [i - 1, i]);
    }
    for (let i = 0; i < E.length; i++) {
      const near = notes.some((q) => q.moved > tol) && listed2.has(i);
      if (near) continue;
      const d = offBy(al, E, [i]);
      if (d > tol) notes.push({ at: pointOn(E[i], 0.5), kind: "moved", moved: d });
    }
    const pis = built.pis.map((p) => p.radius > 0 ? { x: p.x, y: p.y, radius: p.radius } : { x: p.x, y: p.y });
    return { pis, notes, curves: al.curves.length, error: null };
  }
  function circle(a, b, c) {
    const bx = b.x - a.x, by = b.y - a.y, cx = c.x - a.x, cy = c.y - a.y, d = 2 * (bx * cy - by * cx);
    if (Math.abs(d) < 1e-12 * Math.max(1, bx * bx + by * by)) return null;
    const b2 = bx * bx + by * by, c2 = cx * cx + cy * cy;
    const ux = (cy * b2 - by * c2) / d, uy = (bx * c2 - cx * b2) / d;
    return { c: { x: a.x + ux, y: a.y + uy }, r: Math.hypot(ux, uy) };
  }
  function segmentsFromPoints(pts, { tol = 0.01, tanTol = TAN_TOL } = {}) {
    const P4 = [];
    for (const p of pts || []) if (Number.isFinite(p == null ? void 0 : p.x) && Number.isFinite(p == null ? void 0 : p.y) && (!P4.length || dist2(P4[P4.length - 1], p) > 1e-6)) P4.push(xy(p));
    const m = P4.length - 1;
    if (m > MAX_SEGMENTS) return { segments: P4.slice(1).map((b, i) => ({ type: "line", a: P4[i], b })), found: 0 };
    const len2 = (i) => dist2(P4[i], P4[i + 1]);
    const turn = (i) => normAng(dirOf(P4[i], P4[i + 1]) - dirOf(P4[i - 1], P4[i]));
    const same = Math.max(2e-4, tol / 10);
    const runFrom = (i) => {
      if (i + 1 >= m) return 1;
      const L0 = len2(i), t0 = turn(i + 1);
      const ok = (j2) => Math.abs(len2(j2) - L0) <= same && Math.abs(turn(j2) - t0) * L0 <= 4 * same;
      if (!(Math.abs(t0) > 1e-5) || Math.abs(t0) > MAX_CHORD_TURN || !ok(i + 1)) return 1;
      let j = i + 2;
      while (j < m && ok(j)) j++;
      return j - i;
    };
    const arcOver = (i, k) => {
      const C = circle(P4[i], P4[i + Math.ceil(k / 2)], P4[i + k]);
      if (!C) return null;
      for (let j = i; j <= i + k; j++) if (Math.abs(dist2(C.c, P4[j]) - C.r) > same) return null;
      let sweep = 0;
      for (let j = i; j < i + k; j++) sweep += normAng(dirOf(C.c, P4[j + 1]) - dirOf(C.c, P4[j]));
      return { type: "arc", a: P4[i], b: P4[i + k], c: C.c, r: C.r, sweep };
    };
    const out = [];
    let found = 0;
    for (let i = 0; i < m; ) {
      const k = runFrom(i);
      let A = k >= 2 ? arcOver(i, k) : null;
      if (A && k === 2) {
        const fits2 = i > 0 && i + 2 < m && Math.abs(normAng(dirIn(A) - dirOf(P4[i - 1], P4[i]))) <= tanTol && Math.abs(normAng(dirOf(P4[i + 2], P4[i + 3]) - dirOut(A))) <= tanTol;
        if (!fits2) A = null;
      }
      if (A) {
        out.push(A);
        found++;
        i += k;
      } else {
        out.push({ type: "line", a: P4[i], b: P4[i + 1] });
        i++;
      }
    }
    return { segments: out, found };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/parcels.js
  var MAX_CORNERS = 5e3;
  var fin10 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var TAU4 = Math.PI * 2;
  var wrap = (a) => {
    a %= TAU4;
    return a < 0 ? a + TAU4 : a;
  };
  function parseAngle(x) {
    const n = (String(x != null ? x : "").match(/\d+(?:\.\d+)?/g) || []).map(Number);
    if (!n.length || n.length > 3) return null;
    const [d, m = 0, sec = 0] = n;
    if (m >= 60 || sec >= 60 || n.length > 1 && !Number.isInteger(d) || n.length > 2 && !Number.isInteger(m)) return null;
    return d + m / 60 + sec / 3600;
  }
  function parseBearing(s) {
    const str7 = String(s != null ? s : "").trim().toUpperCase().replace(/[’′]/g, "'").replace(/[”″]/g, '"').replace(/º/g, "\xB0");
    if (!str7 || str7.length > 60) return null;
    const az = /^AZ(?:IMUTH)?\s*(.+)$/.exec(str7);
    if (az) {
      const a2 = parseAngle(az[1]);
      return a2 === null || a2 > 360 ? null : wrap((90 - a2) * Math.PI / 180);
    }
    const m = /^([NS])\s*(.*?)\s*([EW])$/.exec(str7);
    if (!m) return null;
    const a = parseAngle(m[2]);
    if (a === null || a > 90) return null;
    const azd = m[1] === "N" ? m[3] === "E" ? a : 360 - a : m[3] === "E" ? 180 - a : 180 + a;
    return wrap((90 - azd) * Math.PI / 180);
  }
  function arcOf(a, b, bulge) {
    const chord = Math.hypot(b.x - a.x, b.y - a.y), delta = 4 * Math.atan(Math.abs(bulge)), turn = bulge > 0 ? 1 : -1;
    const R2 = chord / (2 * Math.sin(delta / 2)), chordDir = Math.atan2(b.y - a.y, b.x - a.x);
    const dirIn2 = chordDir - turn * delta / 2, dirOut2 = chordDir + turn * delta / 2;
    const toC = dirIn2 + turn * Math.PI / 2, c = { x: a.x + R2 * Math.cos(toC), y: a.y + R2 * Math.sin(toC) };
    return { R: R2, L: R2 * delta, delta, turn, chordDir, chord, dirIn: dirIn2, dirOut: dirOut2, c };
  }
  function courses(pts) {
    const out = [];
    for (let i = 0; i < pts.length; i++) {
      const a = pts[i], b = pts[(i + 1) % pts.length];
      if (a.b) out.push(__spreadValues({ kind: "curve", from: a, to: b }, arcOf(a, b, a.b)));
      else out.push({ kind: "line", from: a, to: b, dir: Math.atan2(b.y - a.y, b.x - a.x), dist: Math.hypot(b.x - a.x, b.y - a.y) });
    }
    return out;
  }
  var parcelArea = (pts) => Math.abs(signedParcelArea(pts));
  function signedParcelArea(pts) {
    let a = 0;
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i], q = pts[(i + 1) % pts.length];
      a += p.x * q.y - q.x * p.y;
      if (p.b) {
        const c = arcOf(p, q, p.b);
        a += 2 * Math.sign(p.b) * (c.R * c.R / 2) * (c.delta - Math.sin(c.delta));
      }
    }
    return a / 2;
  }
  var perimeter = (pts) => courses(pts).reduce((m, c) => m + (c.kind === "line" ? c.dist : c.L), 0);
  var ROW_TOL = 0.01;
  function flattenOutline(pts, sag) {
    const out = [];
    for (const c of courses(pts)) {
      out.push({ x: c.from.x, y: c.from.y });
      if (c.kind !== "curve") continue;
      const step = 2 * Math.acos(Math.max(-1, 1 - sag / c.R));
      const n = Math.min(2e3, Math.max(2, Math.ceil(c.delta / Math.max(step, 1e-4))));
      const a0 = Math.atan2(c.from.y - c.c.y, c.from.x - c.c.x);
      for (let k = 1; k < n; k++) {
        const a = a0 + c.turn * c.delta * k / n;
        out.push({ x: c.c.x + c.R * Math.cos(a), y: c.c.y + c.R * Math.sin(a) });
      }
    }
    return out;
  }
  function crosses(q) {
    const n = q.length, seg = q.map((a, i) => {
      const b = q[(i + 1) % n];
      return { i, a, b, x0: Math.min(a.x, b.x), x1: Math.max(a.x, b.x), y0: Math.min(a.y, b.y), y1: Math.max(a.y, b.y) };
    }).sort((u4, v2) => u4.x0 - v2.x0);
    const side = (a, b, p) => {
      const v2 = (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x), e = 1e-9 * (Math.hypot(b.x - a.x, b.y - a.y) || 1);
      return v2 > e ? 1 : v2 < -e ? -1 : 0;
    };
    for (let i = 0; i < n; i++) {
      const s = seg[i];
      for (let j = i + 1; j < n && seg[j].x0 <= s.x1; j++) {
        const o = seg[j], gap = Math.abs(s.i - o.i);
        if (gap === 1 || gap === n - 1 || o.y0 > s.y1 || o.y1 < s.y0) continue;
        if (side(s.a, s.b, o.a) * side(s.a, s.b, o.b) < 0 && side(o.a, o.b, s.a) * side(o.a, o.b, s.b) < 0) return true;
      }
    }
    return false;
  }
  function rightOfWay(al, { left, right, sta0 = null, sta1 = null, tol = ROW_TOL } = {}) {
    const no = (code, extra = {}) => __spreadValues({ ok: false, code }, extra);
    if (!(al == null ? void 0 : al.ok)) return no("alignment");
    if (!fin10(left) || !fin10(right) || left < 0 || right < 0 || left > 1e6 || right > 1e6 || !(left + right > 0)) return no("width");
    if (!fin10(tol) || !(tol > 0)) return no("tol");
    let a = sta0 != null ? sta0 : al.start, b = sta1 != null ? sta1 : al.end;
    const slack = 51e-4;
    if (!fin10(a) || !fin10(b) || a < al.start - slack || b > al.end + slack || a > al.end || b < al.start) return no("range", { start: al.start, end: al.end });
    a = Math.max(a, al.start);
    b = Math.min(b, al.end);
    if (!(b - a > 1e-6)) return no("empty");
    const pieces = [];
    for (const e of al.elements) {
      const s0 = Math.max(0, a - e.sta), s1 = Math.min(e.len, b - e.sta);
      if (s1 - s0 > 1e-7) pieces.push({ e, s0, s1 });
    }
    if (!pieces.length) return no("empty");
    const at = (p, s) => al.pointAt(p.e.sta + s);
    const own = (p, s) => {
      const e = p.e;
      if (e.type === "line") return { x: e.p0.x + Math.cos(e.dir) * s, y: e.p0.y + Math.sin(e.dir) * s, dir: e.dir };
      if (e.type === "arc") {
        const g = e.a0 + (e.ccw ? 1 : -1) * s / e.r;
        return { x: e.c.x + Math.cos(g) * e.r, y: e.c.y + Math.sin(g) * e.r, dir: g + (e.ccw ? Math.PI / 2 : -Math.PI / 2) };
      }
      return at(p, Math.max(s, 1e-9));
    };
    const off = (q, d) => ({ x: q.x - d * Math.sin(q.dir), y: q.y + d * Math.cos(q.dir), b: 0 });
    for (const [side, d] of [["left", left], ["right", -right]]) {
      for (const p of pieces) {
        const e = p.e;
        if (e.type === "arc" && (e.ccw ? d : -d) >= e.r - 1e-6) return no("radius", { side, width: Math.abs(d), radius: e.r, sta: e.sta + p.s0 });
        if (e.type !== "spiral" || !d) continue;
        const N = 200, h = Math.min(1e-3, (p.s1 - p.s0) / 4);
        for (let k = 0; k <= N; k++) {
          const s = Math.min(p.s1 - h, Math.max(p.s0 + h, p.s0 + (p.s1 - p.s0) * k / N));
          let turn = own(p, s + h).dir - own(p, s - h).dir;
          turn = Math.atan2(Math.sin(turn), Math.cos(turn));
          const curvature = turn / (2 * h);
          if (curvature * d >= 1 - 1e-6) return no("radius", { side, width: Math.abs(d), radius: Math.abs(1 / curvature), sta: e.sta + s });
        }
      }
    }
    const spirals = pieces.filter((p) => p.e.type === "spiral").map((p) => ({ sta: p.e.sta + p.s0, left: 0, right: 0, piece: p }));
    let corners = 0;
    const sideLine = (side, d) => {
      const chains = [];
      for (const p of pieces) {
        const e = p.e, v2 = [];
        if (e.type === "line") v2.push(off(own(p, p.s0), d), off(own(p, p.s1), d));
        else if (e.type === "arc") {
          const sweep = (p.s1 - p.s0) / e.r, n = Math.max(1, Math.ceil(sweep / Math.PI - 1e-9)), bulge = (e.ccw ? 1 : -1) * Math.tan(sweep / n / 4);
          for (let k = 0; k <= n; k++) {
            const q = off(own(p, p.s0 + (p.s1 - p.s0) * k / n), d);
            if (k < n) q.b = bulge;
            v2.push(q);
          }
        } else {
          const pt = (s) => off(own(p, s), d);
          const split = (s, t2, q0, q1, depth) => {
            if (v2.length > MAX_CORNERS * 4) return;
            const dx = q1.x - q0.x, dy = q1.y - q0.y, len2 = Math.hypot(dx, dy) || 1e-12;
            const far = [0.25, 0.5, 0.75].some((f) => {
              const m = pt(s + (t2 - s) * f);
              return Math.abs((m.x - q0.x) * dy - (m.y - q0.y) * dx) / len2 > tol;
            });
            if (far && depth < 24) {
              const m = (s + t2) / 2, qm = pt(m);
              split(s, m, q0, qm, depth + 1);
              split(m, t2, qm, q1, depth + 1);
            } else v2.push(q1);
          };
          const n = Math.max(2, Math.ceil(e.delta / 0.2));
          v2.push(pt(p.s0));
          for (let k = 0; k < n; k++) {
            const s = p.s0 + (p.s1 - p.s0) * k / n, t2 = p.s0 + (p.s1 - p.s0) * (k + 1) / n;
            split(s, t2, pt(s), pt(t2), 0);
          }
          const rec = spirals.find((x) => x.piece === p);
          rec[side] = v2.length - 1;
        }
        corners += v2.length - 1;
        chains.push(v2);
      }
      const trimmed = chains.map(() => 0);
      for (let i = 1; i < pieces.length; i++) {
        const p = pieces[i - 1], q = pieces[i], end = own(p, p.s1), start = own(q, q.s0);
        const bend = Math.atan2(Math.sin(start.dir - end.dir), Math.cos(start.dir - end.dir));
        if (Math.abs(bend) < 1e-6 || !d) continue;
        const sta = q.e.sta + q.s0;
        if (p.e.type !== "line" || q.e.type !== "line" || Math.abs(bend) > 170 * Math.PI / 180) return { error: no("kink", { sta }) };
        const cut = Math.abs(d) * Math.tan(Math.abs(bend) / 2);
        if (d * bend > 0) {
          trimmed[i - 1] += cut;
          trimmed[i] += cut;
          if (trimmed[i - 1] >= p.s1 - p.s0 - 1e-9 || cut >= q.s1 - q.s0 - 1e-9) return { error: no("tight", { side, sta }) };
        }
        const n1 = { x: -Math.sin(end.dir), y: Math.cos(end.dir) }, n2 = { x: -Math.sin(start.dir), y: Math.cos(start.dir) };
        const k = d / (1 + n1.x * n2.x + n1.y * n2.y), m = { x: start.x + (n1.x + n2.x) * k, y: start.y + (n1.y + n2.y) * k, b: 0 };
        chains[i - 1][chains[i - 1].length - 1] = m;
        chains[i][0] = __spreadValues({}, m);
      }
      const out = [];
      for (const v2 of chains) {
        const last = out[out.length - 1];
        if (last && Math.hypot(last.x - v2[0].x, last.y - v2[0].y) < 1e-6) out.pop();
        for (const q of v2) out.push(q);
      }
      return { pts: out };
    };
    const R2 = sideLine("right", -right);
    if (R2.error) return R2.error;
    const L = sideLine("left", left);
    if (L.error) return L.error;
    const back = [];
    for (let k = L.pts.length - 1; k >= 0; k--) back.push({ x: L.pts[k].x, y: L.pts[k].y, b: k ? -L.pts[k - 1].b : 0 });
    const all = [...R2.pts, ...back].map((q) => q.b ? { x: q.x, y: q.y, b: q.b } : { x: q.x, y: q.y });
    if (all.length > MAX_CORNERS || corners > MAX_CORNERS * 4) return no("corners", { n: all.length, max: MAX_CORNERS });
    const area5 = signedParcelArea(all);
    if (!(area5 > 0) || crosses(flattenOutline(all, Math.max((left + right) / 20, 1e-3)))) return no("cross");
    return { ok: true, pts: all, spirals: spirals.map((s) => ({ sta: s.sta, left: s.left, right: s.right })), sta0: a, sta1: b, area: area5 };
  }
  var lenWord = (units) => units === "m" ? t("pc.lw.m") : t("pc.lw.ft");
  function areaWords(a, units) {
    return units === "m" ? t("pc.area.m", { a: grouped(a, 0), ha: fixed(a / 1e4, 4) }) : t("pc.area.ft", { a: grouped(a, 0), ac: fixed(a / 43560, 3) });
  }
  function legalDescription(parcel, { units = "ft", pob = null } = {}) {
    const pts = parcel.pts, cs = courses(pts), L = lenWord(units), d = (v2) => fixed(v2, 2) + " " + L;
    const start = pob || t("pc.pob.at", { n: fixed(pts[0].y, 3), e: fixed(pts[0].x, 3) });
    const parts2 = cs.map((c, i) => {
      const last = i === cs.length - 1;
      const s = c.kind === "line" ? t("pc.call.line", { b: bearing(c.dir), d: d(c.dist) }) : t(c.turn > 0 ? "pc.call.left" : "pc.call.right", { r: d(c.R), l: d(c.L), delta: dms(c.delta * 180 / Math.PI), cb: bearing(c.chordDir), cd: d(c.chord) });
      return t("pc.thence", { call: s }) + (last ? " " + t("pc.to.pob") + "." : ";");
    });
    return [parcel.name, "", t("pc.begin", { at: start }) + ";", ...parts2, "", t("pc.containing", { area: areaWords(parcelArea(pts), units) })].join("\n");
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/textin.js
  var V8_MAX_STRING = 536870888;
  var PART_BYTES = 4 << 20;
  var TextParts = class {
    constructor(parts2 = [], encoding = "utf-8") {
      this.parts = parts2;
      this.encoding = encoding;
      this.length = parts2.reduce((n, p) => n + p.length, 0);
    }
    string() {
      if (this.length > V8_MAX_STRING) throw new RangeError("this text is " + this.length + " characters, more than one string can hold: read its parts (linesOf, partsOf)");
      return this.parts.length === 1 ? this.parts[0] : this.parts.join("");
    }
    blob(type = "text/plain") {
      return new Blob(this.parts, { type });
    }
    [Symbol.iterator]() {
      return this.parts[Symbol.iterator]();
    }
  };
  var isTextParts = (x) => x instanceof TextParts || !!x && typeof x === "object" && !Array.isArray(x) && Array.isArray(x.parts) && typeof x.length === "number";
  function partsOf(x) {
    if (typeof x === "string") return [x];
    if (isTextParts(x)) return x.parts;
    if (Array.isArray(x)) return x;
    throw new TypeError("a string, TextParts or an array of strings is expected");
  }
  var isParts = (x) => isTextParts(x) || Array.isArray(x);
  var JOIN_UP_TO = 400 * 1048576;

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/xml.js
  var XmlError = class extends Error {
  };
  var ENT = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'" };
  function decode(s) {
    if (s.indexOf("&") < 0) return s;
    return s.replace(/&(#x[0-9a-fA-F]+|#\d+|[a-zA-Z]+);/g, (m, e) => {
      var _a;
      if (e[0] === "#") {
        const cp = e[1] === "x" ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
        try {
          return String.fromCodePoint(cp);
        } catch (e2) {
          return "";
        }
      }
      return (_a = ENT[e]) != null ? _a : m;
    });
  }
  var local = (n) => {
    const i = n.indexOf(":");
    return i < 0 ? n : n.slice(i + 1);
  };
  function parseXml(text, { maxDepth = 256 } = {}) {
    const parts2 = typeof text === "string" ? [text] : isParts(text) ? partsOf(text) : [String(text)];
    let pi = 1;
    let s = parts2.length ? parts2[0] : "";
    const canMore = () => {
      while (pi < parts2.length && !parts2[pi]) pi++;
      return pi < parts2.length;
    };
    const more = () => {
      if (!canMore()) return false;
      s += parts2[pi++];
      return true;
    };
    const idx = (str7, from) => {
      for (; ; ) {
        const k = s.indexOf(str7, from);
        if (k >= 0) return k;
        const had = s.length;
        if (!more()) return -1;
        from = Math.max(from, had - str7.length + 1);
      }
    };
    const has2 = (str7, at) => {
      if (s.startsWith(str7, at)) return true;
      if (s.length - at < str7.length && str7.startsWith(s.slice(at)) && more()) return s.startsWith(str7, at);
      return false;
    };
    const NEED = /* @__PURE__ */ Symbol("need more text");
    let i = 0;
    const root = { name: "#doc", attrs: {}, children: [], text: "" };
    const stack = [root];
    function startTag(lt) {
      const n = s.length;
      let j = lt + 1;
      while (j < n && !/[\s/>]/.test(s[j])) j++;
      if (j >= n && canMore()) return NEED;
      const el = { name: local(s.slice(lt + 1, j)), attrs: /* @__PURE__ */ Object.create(null), children: [], text: "" };
      if (!el.name) throw new XmlError(t("xml.err.empty"));
      for (; ; ) {
        while (j < n && /\s/.test(s[j])) j++;
        if (j >= n) {
          if (canMore()) return NEED;
          throw new XmlError(t("xml.err.tag", { tag: "<" + el.name + ">" }));
        }
        if (s[j] === ">") return { el, j: j + 1, open: true };
        if (s[j] === "/") {
          if (j + 1 >= n && canMore()) return NEED;
          if (s[j + 1] === ">") return { el, j: j + 2, open: false };
        }
        let k = j;
        while (k < n && !/[\s=/>]/.test(s[k])) k++;
        const an = s.slice(j, k);
        while (k < n && /\s/.test(s[k])) k++;
        if (k >= n && canMore()) return NEED;
        if (s[k] !== "=") throw new XmlError(t("xml.err.novalue", { tag: "<" + el.name + ">" }));
        k++;
        while (k < n && /\s/.test(s[k])) k++;
        if (k >= n && canMore()) return NEED;
        const q = s[k];
        if (q !== '"' && q !== "'") throw new XmlError(t("xml.err.unquoted", { tag: "<" + el.name + ">" }));
        const e = s.indexOf(q, k + 1);
        if (e < 0) {
          if (canMore()) return NEED;
          throw new XmlError(t("xml.err.attr", { tag: "<" + el.name + ">" }));
        }
        if (!an.startsWith("xmlns")) el.attrs[local(an)] = decode(s.slice(k + 1, e));
        j = e + 1;
      }
    }
    const nextWindow = () => {
      if (!canMore()) return false;
      s = parts2[pi++];
      i = 0;
      return true;
    };
    for (; ; ) {
      if (i >= s.length) {
        if (!nextWindow()) break;
        continue;
      }
      const top = stack[stack.length - 1];
      let lt = s.indexOf("<", i);
      if (lt < 0) {
        if (!canMore()) {
          appendText(top, s.slice(i));
          break;
        }
        const tail = s.slice(i);
        if (tail.indexOf("&") < 0) {
          appendText(top, tail);
          nextWindow();
          continue;
        }
        lt = idx("<", i);
        if (lt < 0) {
          appendText(top, s.slice(i));
          break;
        }
      }
      if (lt > i) appendText(top, s.slice(i, lt));
      if (has2("<!--", lt)) {
        const e = idx("-->", lt + 4);
        if (e < 0) throw new XmlError(t("xml.err.comment"));
        i = e + 3;
        continue;
      }
      if (has2("<![CDATA[", lt)) {
        const e = idx("]]>", lt + 9);
        if (e < 0) throw new XmlError(t("xml.err.cdata"));
        top.text += s.slice(lt + 9, e);
        i = e + 3;
        continue;
      }
      if (has2("<?", lt)) {
        const e = idx("?>", lt + 2);
        if (e < 0) throw new XmlError(t("xml.err.pi"));
        i = e + 2;
        continue;
      }
      if (has2("<!", lt)) {
        let j = lt + 2, depth = 0;
        for (; ; j++) {
          if (j >= s.length && !more()) break;
          const c = s[j];
          if (c === "[") depth++;
          else if (c === "]") depth--;
          else if (c === ">" && depth <= 0) break;
        }
        i = j + 1;
        continue;
      }
      if (s[lt + 1] === void 0 && more()) {
        i = lt;
        continue;
      }
      if (s[lt + 1] === "/") {
        const e = idx(">", lt);
        if (e < 0) throw new XmlError(t("xml.err.endtag"));
        const name = local(s.slice(lt + 2, e).trim());
        const el = stack.pop();
        if (!el || el === root || el.name !== name) throw new XmlError(el && el !== root ? t("xml.err.mismatch.open", { tag: "</" + name + ">", open: "<" + el.name + ">" }) : t("xml.err.mismatch", { tag: "</" + name + ">" }));
        i = e + 1;
        continue;
      }
      let r = startTag(lt);
      while (r === NEED) {
        more();
        r = startTag(lt);
      }
      top.children.push(r.el);
      if (r.open) {
        stack.push(r.el);
        if (stack.length > maxDepth) throw new XmlError(t("xml.err.deep"));
      }
      i = r.j;
    }
    if (stack.length !== 1) throw new XmlError(t("xml.err.ends", { tag: "<" + stack[stack.length - 1].name + ">" }));
    const docEl = root.children[0];
    if (!docEl) throw new XmlError(t("xml.err.none"));
    return docEl;
  }
  function appendText(el, t2) {
    if (el.name !== "#doc") el.text += decode(t2);
  }
  var kids = (el, name) => el ? el.children.filter((c) => c.name === name) : [];
  var kid = (el, name) => el ? el.children.find((c) => c.name === name) || null : null;
  var textOf = (el) => el ? el.text.trim() : "";
  var BAD = /[\u0000-\u0008\u000b\u000c\u000e-\u001f￾￿]/g;
  var esc = (s) => String(s != null ? s : "").replace(BAD, "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landxml-lists.js
  var MAXEL = 65536;
  var nums = (s) => {
    const t2 = String(s || "").trim();
    return t2 ? t2.split(/[\s,]+/).map(Number) : [];
  };
  var localName = (n) => {
    const i = n.indexOf(":");
    return i < 0 ? n : n.slice(i + 1);
  };
  var ATTR = /\s+([^\s=/>]+)\s*=\s*(?:"([^"<&]*)"|'([^'<&]*)')/y;
  var ELEM = { P: /\s*<P((?:\s+[^\s=/>]+\s*=\s*(?:"[^"<&]*"|'[^'<&]*'))*)\s*>([^<&]*)<\/P\s*>/y, F: /\s*<F((?:\s+[^\s=/>]+\s*=\s*(?:"[^"<&]*"|'[^'<&]*'))*)\s*>([^<&]*)<\/F\s*>/y };
  var END = { Pnts: /\s*<\/Pnts\s*>/y, Faces: /\s*<\/Faces\s*>/y };
  function attrsOf(s) {
    var _a;
    const out = /* @__PURE__ */ Object.create(null);
    ATTR.lastIndex = 0;
    for (let m; ATTR.lastIndex < s.length && (m = ATTR.exec(s)); ) {
      const n = m[1];
      if (!n.startsWith("xmlns")) out[localName(n)] = (_a = m[2]) != null ? _a : m[3];
    }
    return out;
  }
  function cutLists(text) {
    const parts2 = typeof text === "string" ? [text] : Array.isArray(text) ? text : Array.isArray(text == null ? void 0 : text.parts) ? text.parts : null;
    if (!parts2) return null;
    const tag = Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
    const rest = [], blocks = [];
    let pi = 0, s = "", i = 0, last = "";
    const more = () => {
      while (pi < parts2.length) {
        const p = parts2[pi++];
        if (p) {
          s = s.slice(i) + p;
          i = 0;
          return true;
        }
      }
      return false;
    };
    const find = (str7, from) => {
      for (; ; ) {
        const k = s.indexOf(str7, from);
        if (k >= 0) return k;
        if (pi >= parts2.length) return -1;
        from -= i;
        flushTo(i);
        const had = s.length;
        if (!more()) return -1;
        from = Math.max(0, Math.min(from, had - str7.length + 1));
      }
    };
    let out = "";
    const flushTo = (k) => {
      if (k > 0) {
        out += s.slice(0, k);
        s = s.slice(k);
        i -= k;
      }
      if (out.length > 1 << 22) {
        rest.push(out);
        out = "";
      }
    };
    for (; ; ) {
      const lt = s.indexOf("<", i);
      if (lt < 0) {
        for (let k2 = s.length - 1; k2 >= i; k2--) if (!/\s/.test(s[k2])) {
          last = s[k2];
          break;
        }
        i = s.length;
        flushTo(i);
        if (!more()) break;
        continue;
      }
      for (let k2 = lt - 1; k2 >= i; k2--) if (!/\s/.test(s[k2])) {
        last = s[k2];
        break;
      }
      if (s.length - lt < 16 && pi < parts2.length) {
        i = lt;
        flushTo(i);
        more();
        continue;
      }
      if (s.startsWith("<!--", lt)) {
        const e = find("-->", lt + 4);
        if (e < 0) return null;
        i = e + 3;
        last = ">";
        continue;
      }
      if (s.startsWith("<![CDATA[", lt)) {
        const e = find("]]>", lt + 9);
        if (e < 0) return null;
        i = e + 3;
        last = ">";
        continue;
      }
      if (s.startsWith("<?", lt) || s.startsWith("<!", lt)) {
        const e = find(">", lt + 2);
        if (e < 0) return null;
        i = e + 1;
        last = ">";
        continue;
      }
      const kind = s.startsWith("<Pnts>", lt) ? "Pnts" : s.startsWith("<Faces>", lt) ? "Faces" : null;
      if (!kind || last !== ">") {
        const e = find(">", lt + 1);
        if (e < 0) return null;
        i = e + 1;
        last = ">";
        continue;
      }
      i = lt;
      flushTo(i);
      const open = kind.length + 2;
      const k = blocks.length, el = ELEM[kind === "Pnts" ? "P" : "F"], end = END[kind];
      const b = kind === "Pnts" ? { kind, ids: [], pts: [] } : { kind, hidden: 0, faces: [] };
      let j = open, ok = false, plain = true;
      for (; ; ) {
        end.lastIndex = j;
        const me = end.exec(s);
        if (me) {
          j = end.lastIndex;
          ok = true;
          break;
        }
        el.lastIndex = j;
        const m = el.exec(s);
        if (m) {
          j = el.lastIndex;
          const a = m[1] ? attrsOf(m[1]) : null, body = m[2].trim();
          if (kind === "Pnts") {
            const v2 = nums(body);
            if (v2.length < 3 || v2.some((x) => !Number.isFinite(x))) continue;
            b.ids.push(a ? a.id : void 0);
            b.pts.push({ x: v2[1], y: v2[0], z: v2[2] });
          } else {
            if (a && a.i === "1") {
              b.hidden++;
              continue;
            }
            const w = body.split(/\s+/);
            if (w.length < 3) continue;
            b.faces.push(w[0], w[1], w[2]);
          }
          continue;
        }
        const left = s.length - j;
        if (pi < parts2.length && (left < MAXEL || /^\s*$/.test(s.slice(j)))) {
          s = s.slice(j);
          j = 0;
          i = 0;
          if (!more()) return null;
          continue;
        }
        plain = false;
        break;
      }
      if (!plain) return null;
      if (!ok) return null;
      blocks.push(b);
      out += "<" + kind + ' ccfast="' + tag + ":" + k + '"></' + kind + ">";
      s = s.slice(j);
      i = 0;
      last = ">";
    }
    if (out) rest.push(out);
    return blocks.length ? { rest, blocks, tag } : null;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/chunks.js
  var FLUSH = 1 << 20;
  var V8_MAX_STRING2 = 536870888;
  var BLOB_FROM = 300 * 1048576;
  var TextChunks = class {
    constructor(separator = "\n") {
      this.sep = separator;
      this.parts = [];
      this.cur = [];
      this.curLen = 0;
      this.length = 0;
      this.lines = 0;
      this.done = false;
    }
    add(line3) {
      if (this.curLen >= FLUSH) {
        this.parts.push(this.cur.join(this.sep) + this.sep);
        this.cur = [];
        this.curLen = 0;
      }
      const s = typeof line3 === "string" ? line3 : String(line3);
      this.cur.push(s);
      this.curLen += s.length + this.sep.length;
      this.length += s.length + (this.lines ? this.sep.length : 0);
      this.lines++;
      return this;
    }
    /** Array-style: a writer that built `const L = []; L.push(a, b)` and ended `L.join(sep)` becomes `const L = new TextChunks(sep)` and `L.finish()`. */
    push(...lines) {
      for (let i = 0; i < lines.length; i++) this.add(lines[i]);
      return this.lines;
    }
    addAll(lines) {
      for (let i = 0; i < lines.length; i++) this.add(lines[i]);
      return this;
    }
    /** Close the text: the last part, with a trailing separator if `trailing`. Safe to call twice. */
    finish(trailing = false) {
      if (this.done) return this;
      this.done = true;
      if (this.cur.length || !this.parts.length) {
        this.parts.push(this.cur.join(this.sep) + (trailing && this.lines ? this.sep : ""));
      } else if (trailing && this.parts.length) this.parts.push(this.sep);
      if (trailing && this.lines) this.length += this.sep.length;
      this.cur = [];
      this.curLen = 0;
      return this;
    }
    blob(type = "text/plain") {
      this.finish();
      return new Blob(this.parts, { type });
    }
    string() {
      this.finish();
      if (this.length > V8_MAX_STRING2) throw new RangeError("this text is " + this.length + " characters, more than one string can hold: use blob() or pipe()");
      return this.parts.join("");
    }
    pipe(write) {
      return __async(this, null, function* () {
        this.finish();
        for (const p of this.parts) yield write(p);
      });
    }
    /** For a save or a download: the string, as before, while the text has at most `blobFrom` characters; a Blob of the parts past that. */
    output(type = "text/plain", { blobFrom = BLOB_FROM } = {}) {
      this.finish();
      return this.length > Math.min(blobFrom, V8_MAX_STRING2) ? this.blob(type) : this.string();
    }
  };

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landxml.js
  var SPI_TYPES = { clothoid: "clothoid", cubic: "cubicParabola", bloss: "bloss", helmert: "biquadratic", sinehalf: "cosine", sine: "sinusoid" };
  var SPI_READ = Object.fromEntries(Object.entries(SPI_TYPES).map(([k, v2]) => [v2.toLowerCase(), k]));
  var NS = "http://www.landxml.org/schema/LandXML-1.2";
  var num = (v2, d = 6) => {
    if (!Number.isFinite(v2)) return "0";
    const s = (Math.abs(v2) < 0.5 * __pow(10, -d) ? 0 : v2).toFixed(d);
    return s.includes(".") ? s.replace(/0+$/, "").replace(/\.$/, "") : s;
  };
  function csSpirals(e) {
    const pieces = e.k1 * e.k2 < 0 ? [[0, e.k1 / (e.k1 - e.k2)], [e.k1 / (e.k1 - e.k2), 1]] : [[0, 1]];
    return pieces.map(([f0, f1]) => {
      const s0 = e.len * f0, s1 = e.len * f1, a = spiralAt(e, s0), b = spiralAt(e, s1), ka = e.k1 + (e.k2 - e.k1) * s0 / e.len, kb = e.k1 + (e.k2 - e.k1) * s1 / e.len;
      const turn = AN(b.dir - a.dir), sgn = (Math.abs(ka) > Math.abs(kb) ? ka : kb) > 0 ? 1 : -1;
      const rad2 = (k) => Math.abs(k) < 1e-12 ? "INF" : alignmentNum(1 / Math.abs(k));
      const ux = Math.cos(a.dir), uy = Math.sin(a.dir), vx = Math.cos(b.dir), vy = Math.sin(b.dir), den = ux * vy - uy * vx, dx = b.x - a.x, dy = b.y - a.y;
      const t1 = Math.abs(den) > 1e-12 ? (dx * vy - dy * vx) / den : Math.hypot(dx, dy) / 2, pi = { x: a.x + ux * t1, y: a.y + uy * t1 }, t2 = Math.hypot(b.x - pi.x, b.y - pi.y);
      const lx = dx * ux + dy * uy, ly = -(dx * uy - dy * ux) * sgn;
      const c = Math.abs(kb - ka) > 1e-15 ? Math.sqrt(Math.abs((s1 - s0) / (kb - ka))) : 0;
      return `        <Spiral rot="${sgn > 0 ? "ccw" : "cw"}" spiType="clothoid" length="${alignmentNum(s1 - s0)}" radiusStart="${rad2(ka)}" radiusEnd="${rad2(kb)}" staStart="${alignmentNum(e.sta + s0)}" theta="${num(Math.abs(turn) * 180 / Math.PI, 8)}" totalX="${alignmentNum(lx)}" totalY="${alignmentNum(ly)}" tanLong="${alignmentNum(Math.max(t1, t2))}" tanShort="${alignmentNum(Math.min(t1, t2))}"${c > 0 ? ` constant="${alignmentNum(c)}"` : ""}><Start>${alignmentNE(a)}</Start><PI>${alignmentNE(pi)}</PI><End>${alignmentNE(b)}</End></Spiral>`;
    });
  }
  var AN = (x) => {
    x %= 2 * Math.PI;
    if (x <= -Math.PI) x += 2 * Math.PI;
    if (x > Math.PI) x -= 2 * Math.PI;
    return x;
  };
  var ne = (p, d) => num(p.y, d) + " " + num(p.x, d);
  var ALIGNMENT_DECIMALS = 10;
  var alignmentNum = (v2) => num(v2, ALIGNMENT_DECIMALS);
  var alignmentNE = (p) => ne(p, ALIGNMENT_DECIMALS);
  var nez = (p, d) => ne(p, d) + " " + num(p.z, d);
  function cantXml({ name = "", plan, rail, units = "m", speed = null, speedUnit = null, alignment = null }) {
    var _a, _b;
    const cs = ((plan == null ? void 0 : plan.curves) || []).filter((c) => c.cant && c.rampIn && c.rampOut);
    if (!cs.length || !rail) return "";
    const m = units === "m", mm = (v2) => num(m ? v2 : v2 / 25.4, 3), gauge = m ? rail.gauge / 1e3 : rail.gauge / 1e3 / (1200 / 3937);
    const lo = (_a = alignment == null ? void 0 : alignment.start) != null ? _a : -Infinity, hi = (_b = alignment == null ? void 0 : alignment.end) != null ? _b : Infinity, L = [];
    L.push(`      <Cant name="${esc(name)}" gauge="${num(gauge, 4)}" rotationPoint="${rail.pivot === "centre" ? "center" : "insideRail"}">`);
    if (speed > 0) L.push(`        <SpeedStation station="${num(Number.isFinite(lo) ? lo : cs[0].rampIn.from)}" speed="${num(m || speedUnit === "km/h" ? speed : speed / 1.609344, 2)}"/>`);
    for (const c of cs) {
      const rot = c.dir === "left" ? "ccw" : "cw", adverse = c.cant < 0 ? ' adverse="true"' : "";
      const st = (sta, e, ramp, full) => {
        if (sta < lo - 1e-9 || sta > hi + 1e-9) return;
        const tt = (ramp == null ? void 0 : ramp.onTransition) && SPI_TYPES[c.tr] ? ` transitionType="${SPI_TYPES[c.tr]}"` : "";
        const eq = full && c.eq !== null ? ` equilibriumCant="${mm(c.eq)}" cantDeficiency="${mm(c.deficiency)}"${c.excess !== null ? ` cantExcess="${mm(c.excess)}"` : ""}` : "";
        const grad = full && ramp && Number.isFinite(ramp.gradient) ? ` rateOfChangeOfAppliedCantOverLength="${num(m ? ramp.gradient : ramp.gradient / 25.4 * (1200 / 3937), 4)}"${ramp.rate !== null ? ` rateOfChangeOfAppliedCantOverTime="${mm(ramp.rate)}"` : ""}` : "";
        L.push(`        <CantStation station="${num(sta)}" appliedCant="${mm(Math.abs(e))}"${eq}${grad}${tt} curvature="${rot}"${adverse}/>`);
      };
      st(c.rampIn.from, 0, c.rampIn, false);
      st(c.rampIn.to, c.cant, c.rampIn, true);
      st(c.rampOut.from, c.cant, c.rampOut, true);
      st(c.rampOut.to, 0, c.rampOut, false);
    }
    L.push("      </Cant>");
    return L.join("\n");
  }
  function writeLandXml(o) {
    return writeLandXmlChunks(o).string();
  }
  function writeLandXmlChunks({ name = "CivilCraft project", units = "ft", points = [], surfaces = [], alignments = [], networks = [], features = [], date = /* @__PURE__ */ new Date(), crs: crs2 = null }) {
    var _a, _b, _c, _d, _e, _f, _g, _h, _i, _j, _k, _l;
    const L = new TextChunks("\n");
    const pad = (x) => String(x).padStart(2, "0");
    const ds = date.getFullYear() + "-" + pad(date.getMonth() + 1) + "-" + pad(date.getDate());
    const ts = pad(date.getHours()) + ":" + pad(date.getMinutes()) + ":" + pad(date.getSeconds());
    L.push('<?xml version="1.0" encoding="UTF-8"?>');
    L.push(`<LandXML xmlns="${NS}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="${NS} http://www.landxml.org/schema/LandXML-1.2/LandXML-1.2.xsd" version="1.2" date="${ds}" time="${ts}">`);
    L.push("  <Units>");
    if (units === "m") L.push('    <Metric areaUnit="squareMeter" linearUnit="meter" volumeUnit="cubicMeter" temperatureUnit="celsius" pressureUnit="milliBars" diameterUnit="millimeter" angularUnit="decimal degrees" directionUnit="decimal degrees"/>');
    else L.push('    <Imperial areaUnit="squareFoot" linearUnit="USSurveyFoot" volumeUnit="cubicYard" temperatureUnit="fahrenheit" pressureUnit="inHG" diameterUnit="inch" angularUnit="decimal degrees" directionUnit="decimal degrees"/>');
    L.push("  </Units>");
    if (crs2 && crs2.name) {
      const l = crs2.local;
      const desc = l ? `Coordinates are ${l.rotation ? "local (assumed)" : "ground"} coordinates, not grid: grid = (${num(l.to[0], 4)}, ${num(l.to[1], 4)}) + ${num(l.scale, 10)} \xD7 rotate ${num(l.rotation, 8)}\xB0 \xD7 (point \u2212 (${num(l.from[0], 4)}, ${num(l.from[1], 4)}))` : "";
      const wkt = crs2.code == null && /^(PROJCS|GEOGCS)\[/i.test(crs2.proj4 || "") ? crs2.proj4 : "";
      L.push(`  <CoordinateSystem name="${esc(crs2.name)}"` + (crs2.code ? ` epsgCode="${esc(String(crs2.code))}"` : "") + (wkt ? ` ogcWktCode="${esc(wkt)}"` : "") + (desc ? ` desc="${esc(desc)}"` : "") + "/>");
    }
    L.push(`  <Project name="${esc(name)}"/>`);
    L.push('  <Application name="CivilCraft" manufacturer="CadCraft" version="lab" manufacturerURL="https://getcadcraft.com"/>');
    if (points.length) {
      L.push("  <CgPoints>");
      for (const p of points) {
        const code = groupKey(p.d);
        const attrs = `name="${esc(p.n)}"` + (p.d ? ` desc="${esc(p.d)}" code="${esc(code)}"` : "");
        L.push(`    <CgPoint ${attrs}>${p.z === null || p.z === void 0 ? ne(p) : nez(p)}</CgPoint>`);
      }
      L.push("  </CgPoints>");
    }
    if (alignments.length) {
      L.push(`  <Alignments name="${esc(name)}">`);
      for (const a of alignments) {
        const al = a.alignment;
        if (!(al == null ? void 0 : al.ok)) continue;
        L.push(`    <Alignment name="${esc(a.name)}" length="${alignmentNum(al.length)}" staStart="${alignmentNum(al.start)}">`);
        L.push("      <CoordGeom>");
        for (const [i, e] of al.elements.entries()) {
          const p0 = i === 0 ? (_b = (_a = al.pis) == null ? void 0 : _a[0]) != null ? _b : e.p0 : e.p0;
          const p1 = i + 1 === al.elements.length ? (_d = (_c = al.pis) == null ? void 0 : _c.at(-1)) != null ? _d : e.p1 : e.p1;
          if (e.type === "line") {
            L.push(`        <Line staStart="${alignmentNum(e.sta)}" length="${alignmentNum(e.len)}"><Start>${alignmentNE(p0)}</Start><End>${alignmentNE(p1)}</End></Line>`);
          } else if (e.type === "spiral" && e.io === "cs") {
            for (const x of csSpirals(e)) L.push(x);
          } else if (e.type === "spiral") {
            const inn = e.io === "in";
            L.push(`        <Spiral rot="${e.ccw ? "ccw" : "cw"}" spiType="${SPI_TYPES[e.tr] || "clothoid"}" length="${alignmentNum(e.len)}" radiusStart="${inn ? "INF" : alignmentNum(e.r)}" radiusEnd="${inn ? alignmentNum(e.r) : "INF"}" staStart="${alignmentNum(e.sta)}" theta="${num(e.theta * 180 / Math.PI, 8)}" totalX="${alignmentNum(e.Xc)}" totalY="${alignmentNum(e.Yc)}" tanLong="${alignmentNum(e.tanLong)}" tanShort="${alignmentNum(e.tanShort)}"${!e.tr || e.tr === "clothoid" ? ` constant="${alignmentNum(Math.sqrt(e.r * e.Ls))}"` : ""}><Start>${alignmentNE(p0)}</Start><PI>${alignmentNE(e.pi)}</PI><End>${alignmentNE(p1)}</End></Spiral>`);
          } else {
            L.push(`        <Curve rot="${e.ccw ? "ccw" : "cw"}" crvType="arc" radius="${alignmentNum(e.r)}" length="${alignmentNum(e.len)}" staStart="${alignmentNum(e.sta)}" chord="${alignmentNum(e.chord)}" delta="${num(e.delta * 180 / Math.PI, 8)}" tangent="${alignmentNum(e.T)}" external="${alignmentNum(e.E)}" midOrd="${alignmentNum(e.M)}"><Start>${alignmentNE(p0)}</Start><Center>${alignmentNE(e.c)}</Center><End>${alignmentNE(p1)}</End><PI>${alignmentNE(e.pi)}</PI></Curve>`);
          }
        }
        L.push("      </CoordGeom>");
        if ((_e = a.cant) == null ? void 0 : _e.plan) {
          const cx = cantXml({ name: a.name, plan: a.cant.plan, rail: a.cant.rail, units, speed: a.cant.speed, alignment: al });
          if (cx) L.push(cx);
        }
        const eg = a.eg, fg0 = a.profile;
        if (eg && ((_f = eg.pts) == null ? void 0 : _f.length) || ((_h = (_g = fg0 == null ? void 0 : fg0.profile) == null ? void 0 : _g.pvis) == null ? void 0 : _h.length) || (a.profiles || []).some((q) => {
          var _a2, _b2;
          return (_b2 = (_a2 = q.profile) == null ? void 0 : _a2.pvis) == null ? void 0 : _b2.length;
        })) {
          L.push(`      <Profile name="${esc(a.name)}">`);
          if (eg && ((_i = eg.pts) == null ? void 0 : _i.length)) {
            const runs = [];
            let cur = [];
            for (const p of eg.pts) {
              if (p.z === null) {
                if (cur.length) runs.push(cur);
                cur = [];
              } else cur.push(p);
            }
            if (cur.length) runs.push(cur);
            for (const r of runs) if (r.length >= 2) L.push(`        <ProfSurf name="${esc(eg.name)}"><PntList2D>${r.map((p) => num(p.sta, 4) + " " + num(p.z, 4)).join(" ")}</PntList2D></ProfSurf>`);
          }
          for (const fg of a.profiles && a.profiles.length ? a.profiles : fg0 ? [fg0] : []) if ((_k = (_j = fg == null ? void 0 : fg.profile) == null ? void 0 : _j.pvis) == null ? void 0 : _k.length) {
            L.push(`        <ProfAlign name="${esc(fg.name)}">`);
            const circAt = /* @__PURE__ */ new Map();
            for (const q of fg.profile.curves || []) if (q.circ && !circAt.has(q.i)) circAt.set(q.i, q);
            fg.profile.pvis.forEach((v2, i) => {
              const curve = i > 0 && i < fg.profile.pvis.length - 1 && v2.L > 0;
              const cc2 = v2.R > 0 ? circAt.get(i) || null : null;
              if (cc2 && curve) {
                L.push(`          <CircCurve length="${num(cc2.R * Math.abs(Math.atan(cc2.g2) - Math.atan(cc2.g1)))}" radius="${num(cc2.R)}">${num(v2.sta)} ${num(v2.z)}</CircCurve>`);
                return;
              }
              L.push(curve ? `          <ParaCurve length="${num(v2.L)}">${num(v2.sta)} ${num(v2.z)}</ParaCurve>` : `          <PVI>${num(v2.sta)} ${num(v2.z)}</PVI>`);
            });
            L.push("        </ProfAlign>");
          }
          L.push("      </Profile>");
        }
        L.push("    </Alignment>");
      }
      L.push("  </Alignments>");
    }
    if (surfaces.length) {
      L.push(`  <Surfaces name="${esc(name)}">`);
      for (const s of surfaces) {
        const sf = s.surface;
        if (!sf) continue;
        const st = sf.stats();
        L.push(`    <Surface name="${esc(s.name)}"${s.desc ? ` desc="${esc(s.desc)}"` : ""}>`);
        const bls = (s.breaklines || []).filter((b) => b.pts.length >= 2);
        const bnd = s.boundary && s.boundary.length >= 3 ? s.boundary : null;
        if (bls.length || bnd) {
          L.push("      <SourceData>");
          if (bls.length) {
            L.push("        <Breaklines>");
            for (const b of bls) L.push(`          <Breakline brkType="standard" name="${esc(b.name)}"><PntList3D>${b.pts.map((p) => nez(p)).join(" ")}</PntList3D></Breakline>`);
            L.push("        </Breaklines>");
          }
          if (bnd) {
            L.push("        <Boundaries>");
            L.push(`          <Boundary name="Outer" bndType="outer" edgeTrim="true"><PntList2D>${[...bnd, bnd[0]].map((p) => ne(p)).join(" ")}</PntList2D></Boundary>`);
            L.push("        </Boundaries>");
          }
          L.push("      </SourceData>");
        }
        const { pts, faces: faces2 } = sf.toFaces();
        L.push(`      <Definition surfType="TIN" area2DSurf="${num(st.area2d, 4)}" area3DSurf="${num(st.area3d, 4)}" elevMax="${num(st.maxZ)}" elevMin="${num(st.minZ)}">`);
        L.push("        <Pnts>");
        pts.forEach((p, i) => L.push(`          <P id="${i + 1}">${nez(p)}</P>`));
        L.push("        </Pnts>");
        L.push("        <Faces>");
        for (const f of faces2) L.push(`          <F>${f[0] + 1} ${f[1] + 1} ${f[2] + 1}</F>`);
        L.push("        </Faces>");
        L.push("      </Definition>");
        L.push("    </Surface>");
      }
      L.push("  </Surfaces>");
    }
    for (const n of networks) {
      const used = new Set(n.pipes.flatMap((p) => [p.from, p.to]));
      const structs = n.structures.filter((x) => used.has(x.id));
      const pipes = n.pipes.filter((p) => Number.isFinite(p.invUp) && Number.isFinite(p.invDn));
      if (structs.length < 2 || !pipes.length) continue;
      const sName = new Map(structs.map((x) => [x.id, x.name]));
      L.push(`  <PipeNetworks name="${esc(name)}">`);
      L.push(`    <PipeNetwork name="${esc(n.name)}" pipeNetType="${n.type === "sanitary" ? "sanitary" : n.type === "water" ? "water" : "storm"}">`);
      L.push("      <Structs>");
      const invOf = /* @__PURE__ */ new Map(), structAt = /* @__PURE__ */ new Map(), typeAt = /* @__PURE__ */ new Map();
      const addInv = (id, s) => {
        const l = invOf.get(id);
        if (l) l.push(s);
        else invOf.set(id, [s]);
      };
      for (const p of pipes) {
        addInv(p.from, `<Invert elev="${num(p.invUp)}" flowDir="out" refPipe="${esc(p.name)}"/>`);
        addInv(p.to, `<Invert elev="${num(p.invDn)}" flowDir="in" refPipe="${esc(p.name)}"/>`);
      }
      for (const x of structs) if (!structAt.has(x.id)) structAt.set(x.id, x);
      for (const q of n.types || []) if (!typeAt.has(q.id)) typeAt.set(q.id, q);
      for (const x of structs) {
        const inv = (invOf.get(x.id) || []).slice();
        if (!inv.length) inv.push(`<Invert elev="${num((_l = x.sump) != null ? _l : 0)}" flowDir="both" refPipe=""/>`);
        const rim = Number.isFinite(x.rimShown) ? ` elevRim="${num(x.rimShown)}"` : "";
        const sump = Number.isFinite(x.sump) ? ` elevSump="${num(x.sump)}"` : "";
        const k = x.type ? typeAt.get(x.type) || null : null;
        const shapeEl = !k ? `<CircStruct diameter="${num(x.dia)}"/>` : k.shape === "rect" ? `<RectStruct length="${num(k.l)}" width="${num(k.w)}" thickness="${num(k.wall || 0)}" desc="${esc(k.name)}"/>` : `<CircStruct diameter="${num(k.dia)}" thickness="${num(k.wall || 0)}" desc="${esc(k.name)}"/>`;
        L.push(`        <Struct name="${esc(x.name)}"${x.desc ? ` desc="${esc(x.desc)}"` : ""}${rim}${sump}><Center>${ne(x)}</Center>${shapeEl}${inv.join("")}</Struct>`);
      }
      L.push("      </Structs>");
      L.push("      <Pipes>");
      for (const p of pipes) {
        const a = structAt.get(p.from), b = structAt.get(p.to);
        const len2 = Math.hypot(b.x - a.x, b.y - a.y);
        L.push(`        <Pipe name="${esc(p.name)}" refStart="${esc(sName.get(p.from))}" refEnd="${esc(sName.get(p.to))}" length="${num(len2)}" slope="${num(len2 ? (p.invUp - p.invDn) / len2 : 0, 8)}"><CircPipe diameter="${num(p.dia)}"/></Pipe>`);
      }
      L.push("      </Pipes>");
      L.push("    </PipeNetwork>");
      L.push("  </PipeNetworks>");
    }
    const fls = features.filter((f) => {
      var _a2;
      return ((_a2 = f == null ? void 0 : f.pts) == null ? void 0 : _a2.length) >= 2;
    });
    if (fls.length) {
      L.push(`  <PlanFeatures name="${esc(name)}">`);
      for (const f of fls) {
        L.push(`    <PlanFeature name="${esc(f.name)}">`);
        L.push("      <CoordGeom>");
        const n = f.pts.length, m = f.closed ? n : n - 1;
        for (let i = 0; i < m; i++) {
          const a = f.pts[i], b = f.pts[(i + 1) % n], A = arcGeom(a, b);
          if (!A) {
            L.push(`        <Line length="${num(Math.hypot(b.x - a.x, b.y - a.y))}"><Start>${nez(a)}</Start><End>${nez(b)}</End></Line>`);
            continue;
          }
          L.push(`        <Curve rot="${A.sweep > 0 ? "ccw" : "cw"}" crvType="arc" radius="${num(A.r)}" length="${num(A.L)}" chord="${num(Math.hypot(b.x - a.x, b.y - a.y))}" delta="${num(Math.abs(A.sweep) * 180 / Math.PI, 8)}"><Start>${nez(a)}</Start><Center>${ne({ x: A.cx, y: A.cy })}</Center><End>${nez(b)}</End></Curve>`);
        }
        L.push("      </CoordGeom>");
        L.push(`      <Feature code="CivilCraft"><Property label="use" value="${esc(f.use || "eg")}"/><Property label="closed" value="${f.closed ? 1 : 0}"/></Feature>`);
        L.push("    </PlanFeature>");
      }
      L.push("  </PlanFeatures>");
    }
    L.push("</LandXML>");
    return L.finish(true);
  }
  var nums2 = (s) => {
    const t2 = String(s || "").trim();
    return t2 ? t2.split(/[\s,]+/).map(Number) : [];
  };
  function readLandXml(text, { fast = true, cut: given = null } = {}) {
    var _a, _b, _c, _d, _e;
    const cut = given || (fast ? cutLists(text) : null);
    const root = parseXml(cut ? cut.rest : text);
    const blockOf = (el) => {
      const a = cut && el.attrs.ccfast;
      if (!a) return null;
      const c = a.lastIndexOf(":");
      return a.slice(0, c) === cut.tag ? cut.blocks[Number(a.slice(c + 1))] || null : null;
    };
    if (root.name !== "LandXML") throw new Error(t("lx.err.root", { tag: "<" + root.name + ">" }));
    const notes = [], noted = /* @__PURE__ */ new Set();
    const note = (m) => {
      if (noted.has(m)) return;
      noted.add(m);
      notes.push(m);
    };
    const out = { units: null, linearUnit: null, name: "", points: [], surfaces: [], alignments: [], notes };
    const U3 = kid(root, "Units");
    const unitEl = U3 && (kid(U3, "Imperial") || kid(U3, "Metric"));
    if (unitEl) {
      out.linearUnit = unitEl.attrs.linearUnit || (unitEl.name === "Metric" ? "meter" : "foot");
      out.units = METRES_PER[out.linearUnit] !== void 0 && METRES_PER[out.linearUnit] > 0.5 ? "m" : "ft";
      if (!(out.linearUnit in METRES_PER)) note(t(out.units === "m" ? "lx.unit.m" : "lx.unit.ft", { unit: out.linearUnit }));
    }
    out.name = ((_a = kid(root, "Project")) == null ? void 0 : _a.attrs.name) || "";
    const csEl = kid(root, "CoordinateSystem");
    out.coordinateSystem = null;
    if (csEl) {
      const a = csEl.attrs, code = String(a.epsgCode || "").match(/^\s*(?:EPSG:)?(\d{3,6})\s*$/i);
      const wkt = String(a.ogcWktCode || "").trim();
      out.coordinateSystem = { name: String(a.name || a.projectedCoordinateSystemName || a.horizontalCoordinateSystemName || "").slice(0, 200), epsgCode: code ? Number(code[1]) : null, ogcWktCode: wkt && wkt.length <= 2e4 ? wkt : null, desc: String(a.desc || "").slice(0, 500) };
      if (!out.coordinateSystem.epsgCode && !out.coordinateSystem.ogcWktCode && !out.coordinateSystem.name) out.coordinateSystem = null;
    }
    const seen = /* @__PURE__ */ new Set();
    const walkPts = (el) => {
      for (const c of el.children) {
        if (c.name === "CgPoints") walkPts(c);
        else if (c.name === "CgPoint") {
          if (c.attrs.pntRef && !textOf(c)) {
            note(t("lx.pntref"));
            continue;
          }
          const v2 = nums2(textOf(c));
          if (v2.length < 2 || v2.some((x) => !Number.isFinite(x))) {
            note(t("lx.pts.bad"));
            continue;
          }
          let n = c.attrs.name || c.attrs.oID || String(out.points.length + 1);
          if (seen.has(n)) {
            note(t("lx.pts.twice"));
            continue;
          }
          seen.add(n);
          out.points.push({ n, x: v2[1], y: v2[0], z: v2.length >= 3 ? v2[2] : null, d: (c.attrs.desc || c.attrs.code || "").slice(0, 200) });
        }
      }
    };
    for (const c of kids(root, "CgPoints")) walkPts(c);
    for (const ss of kids(root, "Surfaces")) for (const s of kids(ss, "Surface")) {
      const def = kid(s, "Definition");
      const rec = { name: s.attrs.name || t("lx.def.surface"), desc: s.attrs.desc || "", pts: [], faces: [], breaklines: [], boundary: null };
      if (def && def.attrs.surfType && def.attrs.surfType !== "TIN") {
        note(t("lx.surf.type", { name: rec.name, type: def.attrs.surfType }));
        continue;
      }
      const src = kid(s, "SourceData");
      for (const bs of kids(src, "Breaklines")) for (const b of kids(bs, "Breakline")) {
        const l3 = kid(b, "PntList3D");
        if (!l3) {
          note(t("lx.bl.no3d"));
          continue;
        }
        const v2 = nums2(textOf(l3)), pts = [];
        for (let i = 0; i + 2 < v2.length; i += 3) pts.push({ x: v2[i + 1], y: v2[i], z: v2[i + 2] });
        if (pts.length >= 2) rec.breaklines.push({ name: b.attrs.name || b.attrs.desc || t("lx.def.breakline"), pts });
      }
      for (const bs of kids(src, "Boundaries")) for (const b of kids(bs, "Boundary")) {
        if ((b.attrs.bndType || "outer") !== "outer") {
          note(t("lx.bndy.outer"));
          continue;
        }
        const l2 = kid(b, "PntList2D"), l3 = kid(b, "PntList3D");
        const v2 = nums2(textOf(l2 || l3)), k = l2 ? 2 : 3, pts = [];
        for (let i = 0; i + k - 1 < v2.length; i += k) pts.push({ x: v2[i + 1], y: v2[i] });
        if (pts.length > 1 && Math.hypot(pts[0].x - pts[pts.length - 1].x, pts[0].y - pts[pts.length - 1].y) < 1e-9) pts.pop();
        if (pts.length >= 3) rec.boundary = pts;
      }
      if (def) {
        const id = /* @__PURE__ */ new Map();
        const pend = [];
        const ensureMap = () => {
          for (const [b, at0] of pend) for (let k = 0; k < b.ids.length; k++) id.set(b.ids[k], at0 + k);
          pend.length = 0;
        };
        let only2 = null, others = 0;
        for (const pnts of kids(def, "Pnts")) {
          const b = blockOf(pnts);
          if (b) {
            if (!rec.pts.length && !others && !only2) only2 = b;
            else others++;
            pend.push([b, rec.pts.length]);
            for (let k = 0; k < b.pts.length; k++) rec.pts.push(b.pts[k]);
            continue;
          }
          others++;
          ensureMap();
          for (const p of kids(pnts, "P")) {
            const v2 = nums2(textOf(p));
            if (v2.length < 3 || v2.some((x) => !Number.isFinite(x))) continue;
            id.set(p.attrs.id, rec.pts.length);
            rec.pts.push({ x: v2[1], y: v2[0], z: v2[2] });
          }
        }
        let hidden = 0;
        const at = (k) => {
          if (pend.length) ensureMap();
          return id.has(k) ? id.get(k) : -1;
        };
        for (const fs of kids(def, "Faces")) {
          const b = blockOf(fs);
          if (b && b.resolved && only2 && !others && cut.blocks[b.against] === only2) {
            hidden += b.hidden;
            const r = b.resolved;
            for (let k = 0; k < r.length; k += 3) rec.faces.push([r[k], r[k + 1], r[k + 2]]);
            continue;
          }
          if (b) {
            hidden += b.hidden;
            const w = b.faces;
            for (let k = 0; k < w.length; k += 3) rec.faces.push([at(w[k]), at(w[k + 1]), at(w[k + 2])]);
            continue;
          }
          for (const f of kids(fs, "F")) {
            if (f.attrs.i === "1") {
              hidden++;
              continue;
            }
            const ids = textOf(f).split(/\s+/);
            if (ids.length < 3) continue;
            rec.faces.push(ids.slice(0, 3).map(at));
          }
        }
        if (hidden) note(t("lx.faces.hidden", { n: hidden }));
      }
      if (!rec.faces.length && !rec.breaklines.length) {
        note(t("lx.surf.nofaces", { name: rec.name }));
        continue;
      }
      out.surfaces.push(rec);
    }
    const angularUnit = ((_b = unitEl == null ? void 0 : unitEl.attrs.angularUnit) != null ? _b : "radians").trim().toLowerCase();
    const metresPerSourceUnit = Object.hasOwn(METRES_PER, out.linearUnit) ? METRES_PER[out.linearUnit] : Infinity;
    const refinementLimit = Math.max(3e-6, 0.025 / Math.max(1, metresPerSourceUnit) + ALIGNMENT_FIT_EPSILON);
    const declarationStep = 0.1 / (Number.isFinite(metresPerSourceUnit) ? Math.max(1, metresPerSourceUnit) : 1);
    const materialLimit = Number.isFinite(metresPerSourceUnit) ? Math.hypot(0.1, 0.1) / metresPerSourceUnit : Infinity;
    for (const as of kids(root, "Alignments")) for (const a of kids(as, "Alignment")) {
      const name = a.attrs.name || t("scene.al.default");
      const cg = kid(a, "CoordGeom");
      if (!cg) {
        note(t("lx.al.nogeom", { name }));
        continue;
      }
      const els = cg.children.filter((c) => ["Line", "Curve", "Spiral", "IrregularLine", "Chain"].includes(c.name));
      if (els.some((e) => e.name !== "Line" && e.name !== "Curve" && e.name !== "Spiral")) {
        note(t("lx.al.spirals", { name }));
        continue;
      }
      const odd = els.find((e) => e.name === "Spiral" && !SPI_READ[String(e.attrs.spiType || "clothoid").toLowerCase()]);
      if (odd) {
        note(t("lx.al.spitype", { name, type: odd.attrs.spiType }));
        continue;
      }
      if (badCoordGeomMeasure(a) || els.some(badCoordGeomMeasure)) {
        note(t("lx.al.precision", { name }));
        continue;
      }
      const printedPoint = (el, tag) => {
        const v2 = nums2(textOf(kid(el, tag)));
        return Number.isFinite(v2[0]) && Number.isFinite(v2[1]) ? { x: v2[1], y: v2[0] } : null;
      };
      const sourceBound = coordGeomBound(els);
      const bound = Math.min(sourceBound, materialLimit) + ALIGNMENT_FIT_EPSILON;
      const decimetre = sourceBound > materialLimit && sourceBound <= 2.5 * declarationStep + ALIGNMENT_FIT_EPSILON;
      const repairLimit = Number.isFinite(metresPerSourceUnit) ? 0.02 / metresPerSourceUnit + ALIGNMENT_FIT_EPSILON : bound;
      const { gap, joined, sharedLineRepair } = coordGeomJoins(els, printedPoint, bound, declarationStep, repairLimit);
      if (gap) {
        const knownUnit = Number.isFinite(metresPerSourceUnit);
        const unit3 = knownUnit ? out.units : out.linearUnit;
        const distance = knownUnit ? gap.d * (metresPerSourceUnit / METRES_PER[unit3]) : gap.d;
        const at = gap.at.x.toFixed(3) + ", " + gap.at.y.toFixed(3);
        note(t("lx.al.gap", { name, n: gap.n, at, gap: distance < 1e-3 ? num(distance, ALIGNMENT_DECIMALS) : distance.toFixed(3), unit: unit3 }));
        continue;
      }
      const pt = (el, tag) => {
        var _a2, _b2;
        return (_b2 = (_a2 = joined.get(el)) == null ? void 0 : _a2[tag]) != null ? _b2 : printedPoint(el, tag);
      };
      const alternatives = /* @__PURE__ */ new Map(), standalone = standaloneCurveIndex(els, pt);
      const lineJoinPIs = sharedLineRepair ? /* @__PURE__ */ new Map() : null;
      let pis = readCoordGeom(els, pt, alternatives, standalone, lineJoinPIs);
      if (!pis || pis.length < 2) {
        note(t("lx.al.unread", { name }));
        continue;
      }
      if (!coordGeomDeclarationsAgree(a.attrs, els, declarationStep, angularUnit)) {
        note(t("lx.al.precision", { name }));
        continue;
      }
      const length = a.attrs.length;
      if (!coordGeomTotalReachesEndpoints(length, els, declarationStep)) {
        note(t(sharedLineRepair ? "lx.al.joinFit" : "lx.al.precision", { name }));
        continue;
      }
      const start = (_c = coordGeomMeasure(a.attrs.staStart)) != null ? _c : 0;
      let geo = buildAlignment({ pis, start }), residual = coordGeomResidual(els, geo, pt, length, bound, standalone);
      if (residual > ALIGNMENT_FIT_FLOOR && alternatives.size) {
        for (const kind of [0, 1, 2]) {
          if (kind && residual <= bound) break;
          const trial = pis.map((p, i) => {
            var _a2;
            return ((_a2 = alternatives.get(i)) == null ? void 0 : _a2[kind]) || p;
          });
          if (trial.every((p, i) => p === pis[i])) continue;
          const fitted = buildAlignment({ pis: trial, start });
          const error = coordGeomResidual(els, fitted, pt, length, bound, standalone);
          if (error <= bound && error < residual) {
            pis = trial;
            geo = fitted;
            residual = error;
          }
        }
      }
      if (residual > bound && bound <= refinementLimit && alternatives.size > 0 && alternatives.size <= 4) {
        const assess = (trial) => {
          const fitted = buildAlignment({ pis: trial, start });
          const observations = [];
          const error = coordGeomResidual(els, fitted, pt, length, bound, standalone, observations);
          return { pis: trial, geo: fitted, residual: error, observations };
        };
        const result = refineCoordGeom(pis, alternatives, assess, bound);
        if (result.residual <= bound) ({ pis, geo, residual } = result);
      }
      const canFit = alternatives.size <= 4 && Number.isFinite(metresPerSourceUnit);
      const needsSourceFit = canFit && decimetre && alternatives.size > 0 && residual > ALIGNMENT_FIT_FLOOR;
      const tryRoundedFit = canFit && (needsSourceFit || !(residual <= bound) && bound <= refinementLimit);
      const rounded = sharedLineRepair || tryRoundedFit ? fitRoundedCoordGeom(els, a.attrs, {
        pis,
        start,
        alternatives,
        pt,
        bound,
        standalone,
        lineJoinPIs,
        maxStep: sharedLineRepair || decimetre ? declarationStep : declarationStep / 10,
        physicalLimit: decimetre ? materialLimit : 0.025 / metresPerSourceUnit
      }) : null;
      if (rounded) ({ pis, geo } = rounded);
      if (sharedLineRepair && !rounded) {
        note(t("lx.al.joinFit", { name }));
        continue;
      }
      if (!geo.ok) {
        note(t("lx.al.unread", { name }));
        continue;
      }
      if (rounded) note(t(sharedLineRepair ? "lx.al.adjusted" : "lx.al.rounded", { name }));
      else if (needsSourceFit || !(residual <= bound)) {
        note(t("lx.al.precision", { name }));
        continue;
      } else if (residual > ALIGNMENT_FIT_FLOOR) note(t("lx.al.adjusted", { name }));
      if (kid(a, "StaEquation")) note(t("lx.al.equations", { name }));
      const rec = { name, start, pis, profiles: [], surfProfiles: [] };
      const cantEl = kid(a, "Cant");
      if (cantEl) {
        const metric = out.units !== "ft", g = Number(cantEl.attrs.gauge), gmm = Number.isFinite(g) && g > 0 ? Math.round((metric ? g : g * (1200 / 3937)) * 1e3) : null;
        const sp = kids(cantEl, "SpeedStation").map((x) => Number(x.attrs.speed)).filter((v2) => v2 > 0);
        rec.cant = { gauge: gmm, pivot: String(cantEl.attrs.rotationPoint || "").toLowerCase() === "center" ? "centre" : "low", speed: sp.length ? Math.max(...sp) : null, speedUnit: metric ? "km/h" : "mph" };
        const stations2 = kids(cantEl, "CantStation").map((x) => ({ sta: Number(x.attrs.station), e: Number(x.attrs.appliedCant) * (metric ? 1 : 25.4) * (String(x.attrs.adverse) === "true" ? -1 : 1) })).filter((x) => Number.isFinite(x.sta) && Number.isFinite(x.e));
        for (const c of geo.curves) {
          let best = 0;
          for (const q of stations2) if (q.sta >= c.ts - 1e-3 && q.sta <= c.st + 1e-3 && Math.abs(q.e) > Math.abs(best)) best = q.e;
          if (best && Math.abs(best) <= 300) pis[c.piIndex].cant = Math.round(best * 1e3) / 1e3;
        }
      }
      for (const pr of kids(a, "Profile")) {
        for (const pa of kids(pr, "ProfAlign")) {
          const pvis = [];
          for (const c of pa.children) {
            const v2 = nums2(textOf(c));
            if (c.name === "PVI" && v2.length >= 2) pvis.push({ sta: v2[0], z: v2[1], L: 0 });
            else if (c.name === "ParaCurve" && v2.length >= 2) pvis.push({ sta: v2[0], z: v2[1], L: Number(c.attrs.length) || 0 });
            else if (c.name === "CircCurve" && v2.length >= 2 && Number(c.attrs.radius) > 0) pvis.push({ sta: v2[0], z: v2[1], L: 0, R: Number(c.attrs.radius) });
            else if (c.name === "CircCurve" || c.name === "UnsymParaCurve") note(t("lx.vc.other")), v2.length >= 2 && pvis.push({ sta: v2[0], z: v2[1], L: 0 });
          }
          if (pvis.length >= 2) rec.profiles.push({ name: pa.attrs.name || t("lx.def.profile"), pvis });
        }
        for (const ps of kids(pr, "ProfSurf")) {
          const v2 = nums2(textOf(kid(ps, "PntList2D"))), pts = [];
          for (let i = 0; i + 1 < v2.length; i += 2) pts.push({ sta: v2[i], z: v2[i + 1] });
          if (pts.length) rec.surfProfiles.push({ name: ps.attrs.name || t("lx.def.surface"), pts });
        }
      }
      out.alignments.push(rec);
    }
    out.networks = [];
    for (const pns of kids(root, "PipeNetworks")) for (const pn of kids(pns, "PipeNetwork")) {
      const net = { name: pn.attrs.name || t("lx.def.network"), type: pn.attrs.pipeNetType === "sanitary" ? "sanitary" : pn.attrs.pipeNetType === "water" ? "water" : "storm", structures: [], pipes: [] };
      if (!["storm", "sanitary", "water"].includes(pn.attrs.pipeNetType)) note(pn.attrs.pipeNetType ? t("lx.net.type", { name: net.name, type: pn.attrs.pipeNetType }) : t("lx.net.untyped", { name: net.name }));
      const byName = /* @__PURE__ */ new Map(), inv = /* @__PURE__ */ new Map();
      let k = 0;
      for (const sts of kids(pn, "Structs")) for (const st of kids(sts, "Struct")) {
        const c = nums2(textOf(kid(st, "Center")));
        if (c.length < 2) {
          note(t("lx.st.nocentre"));
          continue;
        }
        const shape = kid(st, "CircStruct") || kid(st, "RectStruct") || kid(st, "InletStruct") || kid(st, "OutletStruct");
        const rec = { id: "s" + ++k, name: st.attrs.name || "S" + k, x: c[1], y: c[0], rim: Number.isFinite(Number(st.attrs.elevRim)) && st.attrs.elevRim !== void 0 ? Number(st.attrs.elevRim) : null, sumpElev: st.attrs.elevSump !== void 0 ? Number(st.attrs.elevSump) : null, dia: Number(shape == null ? void 0 : shape.attrs.diameter) || 0, sumpDepth: 0 };
        const thick = Number(shape == null ? void 0 : shape.attrs.thickness);
        if ((shape == null ? void 0 : shape.name) === "RectStruct" && Number(shape.attrs.length) > 0 && Number(shape.attrs.width) > 0) {
          rec.shapeIn = { shape: "rect", l: Number(shape.attrs.length), w: Number(shape.attrs.width), wall: thick >= 0 ? thick : 0, name: shape.attrs.desc || "" };
          rec.dia = rec.shapeIn.w;
        } else if ((shape == null ? void 0 : shape.name) === "CircStruct" && rec.dia > 0 && Number.isFinite(thick) && shape.attrs.thickness !== void 0) rec.shapeIn = { shape: "round", dia: rec.dia, wall: thick >= 0 ? thick : 0, name: shape.attrs.desc || "" };
        else if (shape && shape.name !== "CircStruct") note(t("lx.st.round"));
        byName.set(rec.name, rec);
        net.structures.push(rec);
        for (const iv of kids(st, "Invert")) inv.set(rec.name + "|" + iv.attrs.refPipe + "|" + iv.attrs.flowDir, Number(iv.attrs.elev));
      }
      let q = 0;
      for (const ps of kids(pn, "Pipes")) for (const p of kids(ps, "Pipe")) {
        const a = byName.get(p.attrs.refStart), b = byName.get(p.attrs.refEnd);
        if (!a || !b) {
          note(t("lx.pipe.missing"));
          continue;
        }
        const circ = kid(p, "CircPipe");
        if (!circ) note(t("lx.pipe.round"));
        const name = p.attrs.name || "P" + (q + 1);
        const up = (_d = inv.get(a.name + "|" + name + "|out")) != null ? _d : inv.get(a.name + "|" + name + "|both");
        const dn = (_e = inv.get(b.name + "|" + name + "|in")) != null ? _e : inv.get(b.name + "|" + name + "|both");
        net.pipes.push({ id: "q" + ++q, name, from: a.id, to: b.id, dia: Number(circ == null ? void 0 : circ.attrs.diameter) || 0, invUp: Number.isFinite(up) ? up : null, invDn: Number.isFinite(dn) ? dn : null });
      }
      for (const st of net.structures) {
        const v2 = [];
        for (const p of net.pipes) {
          if (p.from === st.id && Number.isFinite(p.invUp)) v2.push(p.invUp);
          if (p.to === st.id && Number.isFinite(p.invDn)) v2.push(p.invDn);
        }
        if (Number.isFinite(st.sumpElev) && v2.length) st.sumpDepth = Math.max(0, Math.min(...v2) - st.sumpElev);
        delete st.sumpElev;
      }
      if (net.pipes.length) out.networks.push(net);
    }
    out.features = [];
    for (const pfs of kids(root, "PlanFeatures")) for (const pf of kids(pfs, "PlanFeature")) {
      const pts = [];
      let gaps = 0, noZ = false;
      const P4 = (el) => {
        const v2 = nums2(textOf(el));
        if (v2.length < 2 || !v2.every(Number.isFinite)) return null;
        if (v2.length < 3) noZ = true;
        return { x: v2[1], y: v2[0], z: v2.length >= 3 ? v2[2] : 0 };
      };
      const join = (a) => {
        const last2 = pts[pts.length - 1];
        if (!last2) {
          pts.push(a);
          return pts[0];
        }
        if (Math.hypot(a.x - last2.x, a.y - last2.y) > 1e-6) {
          gaps++;
          pts.push(a);
        }
        return pts[pts.length - 1];
      };
      for (const cg of kids(pf, "CoordGeom")) for (const c of cg.children) {
        if (c.name === "Line" || c.name === "Curve") {
          const a = P4(kid(c, "Start")), b = P4(kid(c, "End"));
          if (!a || !b) {
            note(t("lx.fl.bad", { name: pf.attrs.name || "" }));
            continue;
          }
          const from = join(a);
          if (c.name === "Curve") {
            const cc2 = P4(kid(c, "Center"));
            const bulge = cc2 ? curveBulge(from, cc2, b, c.attrs.rot) : 0;
            if (bulge) from.b = bulge;
            else note(t("lx.fl.bad", { name: pf.attrs.name || "" }));
          }
          pts.push(b);
        } else if (c.name === "IrregularLine") {
          const v2 = nums2(kid(c, "PntList3D") ? textOf(kid(c, "PntList3D")) : textOf(kid(c, "PntList2D")));
          const three = !!kid(c, "PntList3D"), k = three ? 3 : 2;
          if (!three) noZ = true;
          for (let i = 0; i + k - 1 < v2.length; i += k) {
            const q = { x: v2[i + 1], y: v2[i], z: three ? v2[i + 2] : 0 };
            if (i === 0) join(q);
            else pts.push(q);
          }
        } else if (c.name === "Spiral") note(t("lx.fl.spiral"));
      }
      if (pts.length < 2) continue;
      const props = {};
      for (const ft of kids(pf, "Feature")) if (ft.attrs.code === "CivilCraft") for (const pr of kids(ft, "Property")) props[pr.attrs.label] = pr.attrs.value;
      const first = pts[0], last = pts[pts.length - 1];
      let closed = props.closed === "1";
      if (pts.length >= 3 && Math.hypot(first.x - last.x, first.y - last.y) < 1e-6) {
        pts.pop();
        closed = true;
      }
      if (gaps) note(t("lx.fl.gaps", { name: pf.attrs.name || "", n: gaps }));
      if (noZ) note(t("lx.fl.noz", { name: pf.attrs.name || "" }));
      out.features.push({ name: pf.attrs.name || "", pts, closed, use: ["eg", "design", "off"].includes(props.use) ? props.use : null });
    }
    for (const k of ["Parcels", "Roadways", "GradeModel", "Survey"]) if (kid(root, k)) note(t("lx.notyet", { what: k }));
    return out;
  }
  function arcGeom(a, b) {
    const bb2 = Number.isFinite(a.b) && a.b !== 0 && Math.abs(a.b) < 100 ? a.b : 0, dx = b.x - a.x, dy = b.y - a.y, c = Math.hypot(dx, dy);
    if (!bb2 || !(c > 1e-12)) return null;
    const k = (1 - bb2 * bb2) / (4 * bb2), r = c * (1 + bb2 * bb2) / (4 * Math.abs(bb2)), sweep = 4 * Math.atan(bb2);
    return { cx: (a.x + b.x) / 2 - k * dy, cy: (a.y + b.y) / 2 + k * dx, r, sweep, L: r * Math.abs(sweep) };
  }
  var ALIGNMENT_FIT_FLOOR = 1e-7;
  var ALIGNMENT_FIT_EPSILON = 1e-9;
  var COORD_GEOM_NUMBER = /^[+-]?(?:\d+(?:\.(\d*))?|\.(\d+))(?:e([+-]?\d+))?$/i;
  var coordGeomMeasure = (v2) => COORD_GEOM_NUMBER.test(v2 == null ? void 0 : v2.trim()) && Number.isFinite(Number(v2)) ? Number(v2) : void 0;
  function coordGeomStep(token) {
    const m = token == null ? void 0 : token.trim().match(COORD_GEOM_NUMBER);
    return m ? __pow(10, Number(m[3] || 0) - (m[1] || m[2] || "").length) : Infinity;
  }
  function roundedCoordGeomMeasure(token) {
    const value = coordGeomMeasure(token);
    const step = coordGeomStep(token);
    return value === void 0 ? null : { value, rounding: Number.isFinite(step) ? Math.min(step, 1e-6) / 2 : 0 };
  }
  function writtenCoordGeomMeasure(token, maxStep) {
    const value = coordGeomMeasure(token);
    if (value === void 0) return null;
    const step = coordGeomStep(token);
    const rounding = (step > 0 && step <= maxStep * (1 + ALIGNMENT_FIT_EPSILON) ? step : Math.min(step, 1e-6)) / 2;
    return { value, rounding: rounding + ALIGNMENT_FIT_FLOOR, step };
  }
  function coordGeomJoins(els, pt, bound, maxStep, repairLimit) {
    const joined = /* @__PURE__ */ new Map();
    let sharedLineRepair = false;
    const measure = (token) => writtenCoordGeomMeasure(token, maxStep);
    const disjoint = (a, b, delta) => {
      var _a, _b;
      return Math.abs(delta) > ((_a = a == null ? void 0 : a.rounding) != null ? _a : 0) + ((_b = b == null ? void 0 : b.rounding) != null ? _b : 0) + ALIGNMENT_FIT_EPSILON;
    };
    const shared = (a, b, delta) => {
      if (!a || !b) return null;
      if (!delta) return a.value;
      const [fine, other] = a.step <= b.step ? [a, b] : [b, a];
      if (!(fine.step > 0 && other.step <= maxStep * (1 + ALIGNMENT_FIT_EPSILON)) || Math.abs(delta) > (a.step + b.step) / 2 + ALIGNMENT_FIT_EPSILON) return null;
      return Math.min(other.value + other.step / 2, Math.max(other.value - other.step / 2, fine.value));
    };
    for (let i = 1; i < els.length; i++) {
      const previous = els[i - 1], next2 = els[i];
      const end = pt(previous, "End"), start = pt(next2, "Start");
      if (!end || !start) continue;
      const dx = end.x - start.x, dy = end.y - start.y, d = Math.hypot(dx, dy);
      if (!d) continue;
      const conflict = { gap: { n: i + 1, d, at: end }, joined };
      const lineJoin = previous.name === "Line" && next2.name === "Line";
      if (d > bound && (d > repairLimit || !lineJoin)) return conflict;
      const a = coordGeomPointCells(previous, "End", measure), b = coordGeomPointCells(next2, "Start", measure);
      if (disjoint(a == null ? void 0 : a.x, b == null ? void 0 : b.x, dx) || disjoint(a == null ? void 0 : a.y, b == null ? void 0 : b.y, dy)) return conflict;
      if (lineJoin) sharedLineRepair = true;
      if (d <= bound) continue;
      const x = shared(a == null ? void 0 : a.x, b == null ? void 0 : b.x, dx), y = shared(a == null ? void 0 : a.y, b == null ? void 0 : b.y, dy);
      if (x === null || y === null) return conflict;
      const point = { x, y };
      joined.set(previous, __spreadProps(__spreadValues({}, joined.get(previous)), { End: point }));
      joined.set(next2, __spreadProps(__spreadValues({}, joined.get(next2)), { Start: point }));
    }
    return { gap: null, joined, sharedLineRepair };
  }
  function coordGeomPointCells(el, tag, measure) {
    const text = textOf(kid(el, tag));
    if (!text) return null;
    const [north, east] = text.split(/[\s,]+/);
    return { x: measure(east), y: measure(north) };
  }
  function intersectCoordGeomAxis(a, b) {
    const delta = b.value - a.value;
    const low = Math.max(-a.rounding, delta - b.rounding), high = Math.min(a.rounding, delta + b.rounding);
    if (low - high > ALIGNMENT_FIT_EPSILON) return null;
    return { value: a.value + (low + high) / 2, rounding: Math.max(0, (high - low) / 2) };
  }
  function coordGeomDistanceRange(start, end) {
    if (!(start == null ? void 0 : start.x) || !start.y || !(end == null ? void 0 : end.x) || !end.y) return null;
    const axis = (a, b) => {
      const distance = Math.abs(a.value - b.value), allowance = a.rounding + b.rounding;
      return [Math.max(0, distance - allowance), distance + allowance];
    };
    const [nearX, farX] = axis(start.x, end.x), [nearY, farY] = axis(start.y, end.y);
    return [Math.hypot(nearX, nearY), Math.hypot(farX, farY)];
  }
  function coordGeomTotalReachesEndpoints(length, els, maxStep) {
    var _a, _b;
    const measure = (token) => writtenCoordGeomMeasure(token, maxStep);
    const total = measure(length);
    if (!total) return true;
    const start = coordGeomPointCells(els[0], "Start", measure), end = coordGeomPointCells(els.at(-1), "End", measure);
    const minChord = (_b = (_a = coordGeomDistanceRange(start, end)) == null ? void 0 : _a[0]) != null ? _b : 0;
    return total.value + total.rounding + ALIGNMENT_FIT_EPSILON >= minChord;
  }
  var RADIANS_PER_LANDXML_ANGLE = {
    radians: 1,
    grads: Math.PI / 200,
    "decimal degrees": Math.PI / 180,
    "decimal dd.mm.ss": Math.PI / 180
    // i18n-ignore: LandXML file tokens
  };
  function arcSweepRange(token, angularUnit) {
    var _a;
    const angle2 = coordGeomMeasure(token), step = coordGeomStep(token);
    if (angle2 === void 0 || !Number.isFinite(step)) return null;
    let magnitude = Math.abs(angle2), quantum = step;
    if (angularUnit === "decimal dd.mm.ss") {
      if (magnitude > 360) return null;
      const digits = Math.min(100, Math.max(0, -Math.round(Math.log10(step))));
      const [degrees, fraction = ""] = magnitude.toFixed(digits).split(".");
      const minutes = Number(fraction.slice(0, 2).padEnd(2, "0"));
      const seconds = Number(fraction.slice(2, 4).padEnd(2, "0") + "." + fraction.slice(4));
      if (minutes > 60 || seconds > 60) return null;
      magnitude = Number(degrees) + minutes / 60 + seconds / 3600;
      quantum = (_a = [1, 10 / 60, 1 / 60][digits]) != null ? _a : __pow(10, 4 - digits) / 3600;
    }
    if (!Object.hasOwn(RADIANS_PER_LANDXML_ANGLE, angularUnit)) return null;
    const factor = RADIANS_PER_LANDXML_ANGLE[angularUnit];
    magnitude *= factor;
    const rounding = quantum * factor / 2 + Number.EPSILON * Math.max(1, magnitude);
    const low = Math.max(0, magnitude - rounding), high = Math.min(2 * Math.PI, magnitude + rounding);
    return low <= high ? [low, high] : null;
  }
  function sourceLengthRange(el, start, end, measure, angularUnit) {
    if (el.name === "Line") return coordGeomDistanceRange(start, end);
    const { crvType, radius, delta } = el.attrs;
    if (el.name !== "Curve" || crvType !== void 0 && crvType.trim().toLowerCase() !== "arc") return null;
    const sweep = delta === void 0 ? null : arcSweepRange(delta, angularUnit);
    if (delta !== void 0 && !sweep) return false;
    const r = measure(radius);
    if ((r == null ? void 0 : r.value) > 0) return sweep ? [Math.max(0, r.value - r.rounding) * sweep[0], (r.value + r.rounding) * sweep[1]] : null;
    const center = coordGeomPointCells(el, "Center", measure);
    const startRadius = coordGeomDistanceRange(start, center), endRadius = coordGeomDistanceRange(end, center);
    if (!startRadius || !endRadius) return null;
    const low = Math.max(startRadius[0], endRadius[0]), high = Math.min(startRadius[1], endRadius[1]);
    if (low - high > ALIGNMENT_FIT_EPSILON) return false;
    return sweep ? [Math.min(low, high) * sweep[0], high * sweep[1]] : null;
  }
  function coordGeomDeclarationsAgree(attrs, els, maxStep, angularUnit) {
    var _a, _b;
    const measure = (token) => writtenCoordGeomMeasure(token, maxStep);
    const origin = measure(attrs.staStart);
    let startMin = origin ? origin.value - origin.rounding : -Infinity;
    let startMax = origin ? origin.value + origin.rounding : Infinity;
    let stationMin = startMin, stationMax = startMax;
    let lengthMin = 0, lengthMax = 0;
    let start = coordGeomPointCells(els[0], "Start", measure);
    for (const [i, el] of els.entries()) {
      const station = measure(el.attrs.staStart);
      if (station) {
        const low2 = station.value - station.rounding, high2 = station.value + station.rounding;
        stationMin = Math.max(stationMin, low2);
        stationMax = Math.min(stationMax, high2);
        startMin = Math.max(startMin, low2 - lengthMax);
        startMax = Math.min(startMax, high2 - lengthMin);
        if (stationMin - stationMax > ALIGNMENT_FIT_EPSILON || startMin - startMax > ALIGNMENT_FIT_EPSILON) return false;
      }
      const length = measure(el.attrs.length);
      let end = coordGeomPointCells(el, "End", measure), next2 = coordGeomPointCells(els[i + 1], "Start", measure);
      if ((end == null ? void 0 : end.x) && end.y && (next2 == null ? void 0 : next2.x) && next2.y) {
        const x = intersectCoordGeomAxis(end.x, next2.x), y = intersectCoordGeomAxis(end.y, next2.y);
        if (!x || !y) return false;
        end = next2 = { x, y };
      }
      const geometry2 = sourceLengthRange(el, start, end, measure, angularUnit);
      start = next2;
      if (geometry2 === false) return false;
      const low = Math.max(length ? length.value - length.rounding : 0, (_a = geometry2 == null ? void 0 : geometry2[0]) != null ? _a : 0);
      const high = Math.min(length ? length.value + length.rounding : Infinity, (_b = geometry2 == null ? void 0 : geometry2[1]) != null ? _b : Infinity);
      if (low - high > ALIGNMENT_FIT_EPSILON) return false;
      lengthMin += low;
      lengthMax += high;
      stationMin += low;
      stationMax += high;
    }
    const total = measure(attrs.length);
    if (!total) return true;
    return total.value + total.rounding + ALIGNMENT_FIT_EPSILON >= Math.max(lengthMin, stationMin - startMax) && total.value - total.rounding - ALIGNMENT_FIT_EPSILON <= Math.min(lengthMax, stationMax - startMin);
  }
  function badCoordGeomMeasure({ name, attrs }) {
    const badRadius = (v2) => v2 !== void 0 && !(coordGeomMeasure(v2) >= 0) && !(name === "Spiral" && /^inf$/i.test(v2.trim()));
    return attrs.staStart !== void 0 && coordGeomMeasure(attrs.staStart) === void 0 || attrs.length !== void 0 && !(coordGeomMeasure(attrs.length) >= 0) || name === "Curve" && badRadius(attrs.radius) || name === "Spiral" && (badRadius(attrs.radiusStart) || badRadius(attrs.radiusEnd));
  }
  function coordGeomBound(els) {
    let step = Infinity;
    const points = /* @__PURE__ */ new Set(), values = /* @__PURE__ */ new Set();
    for (const e of els) for (const tag of ["Start", "End"]) {
      const fields = textOf(kid(e, tag)).split(/[\s,]+/).slice(0, 2);
      if (fields.length !== 2 || fields.some((field) => coordGeomMeasure(field) === void 0)) continue;
      const pair = fields.map(Number);
      for (const [i, field] of fields.entries()) {
        const quantum = coordGeomStep(field);
        if (!(quantum > 0 && quantum < 1 && quantum <= step)) continue;
        if (quantum < step) {
          step = quantum;
          points.clear();
          values.clear();
        }
        points.add(pair.join(" "));
        values.add(pair[i]);
      }
    }
    if (step > 0.01 && (points.size < 2 || values.size < 2)) return ALIGNMENT_FIT_FLOOR;
    return Math.max(ALIGNMENT_FIT_FLOOR, 2.5 * step);
  }
  function standaloneCurveIndex(els, pt) {
    var _a;
    const i = ((_a = els[0]) == null ? void 0 : _a.name) === "Curve" ? 0 : 1, cv = els[i];
    if ((cv == null ? void 0 : cv.name) !== "Curve" || els.length > i + 2) return -1;
    const roundingLine = (line3, outer, join, arcJoin) => {
      const length = roundedCoordGeomMeasure(line3.attrs.length);
      if (line3.name !== "Line" || !length || length.value > ALIGNMENT_FIT_FLOOR) return false;
      const a = pt(line3, outer), b = pt(line3, join), c = pt(cv, arcJoin);
      if (!a || !b || !c || b.x !== c.x || b.y !== c.y) return false;
      const span = Math.hypot(a.x - b.x, a.y - b.y);
      return span <= ALIGNMENT_FIT_FLOOR && (length.value === 0 || Math.abs(length.value - span) <= length.rounding + ALIGNMENT_FIT_EPSILON);
    };
    if (i === 1 && !roundingLine(els[0], "Start", "End", "Start")) return -1;
    if (els[i + 1] && !roundingLine(els[i + 1], "End", "Start", "End")) return -1;
    return i;
  }
  var COORD_GEOM_KINDS = { Line: "line", Curve: "arc", Spiral: "spiral" };
  function coordGeomResidual(els, geo, pt, declaredLength, bound, standalone, observations, measure = roundedCoordGeomMeasure) {
    var _a, _b, _c;
    if (!geo.ok || !Number.isFinite(geo.end)) return Infinity;
    const distance = (a, b) => {
      if (!a || !b) return 0;
      const dx = a.x - b.x, dy = a.y - b.y;
      observations == null ? void 0 : observations.push(dx, dy);
      return Math.hypot(dx, dy);
    };
    const tangentDistance = (p, at, heading) => {
      const d = (p.x - at.x) * Math.sin(heading) - (p.y - at.y) * Math.cos(heading);
      observations == null ? void 0 : observations.push(d);
      return Math.abs(d);
    };
    const measured = (m, actual) => {
      if (!m) return 0;
      const d = m.value - actual;
      observations == null ? void 0 : observations.push(d);
      return Math.max(0, Math.abs(d) - m.rounding);
    };
    const smallTangent = (built, supplied) => (built == null ? void 0 : built.type) === "line" && (supplied == null ? void 0 : supplied.name) !== "Line" && built.len <= bound;
    const builtElements = geo.elements;
    const checked = standalone >= 0 ? [els[standalone]] : els;
    const first = builtElements.length > checked.length && smallTangent(builtElements[0], checked[0]) ? 1 : 0;
    const last = builtElements.length - (builtElements.length - first > checked.length && smallTangent(builtElements.at(-1), checked.at(-1)) ? 1 : 0);
    if (last - first !== checked.length) return Infinity;
    let residual = measured(measure(declaredLength), geo.length);
    if (standalone === 1) residual = Math.max(
      residual,
      distance(pt(els[0], "Start"), builtElements[0].p0),
      measured(measure(els[0].attrs.staStart), geo.start)
    );
    if (standalone >= 0 && standalone + 1 < els.length) {
      const end = els.at(-1);
      residual = Math.max(residual, distance(pt(end, "End"), builtElements.at(-1).p1), measured(measure(end.attrs.staStart), geo.end));
    }
    let priorEnd = null, nextStation = { value: geo.start, rounding: 0 };
    for (const [i, e] of checked.entries()) {
      const built = builtElements[i + first], start = pt(e, "Start"), end = pt(e, "End");
      if (COORD_GEOM_KINDS[e.name] !== built.type) return Infinity;
      if (built.type !== "line") {
        const rot = (_a = e.attrs.rot) == null ? void 0 : _a.trim().toLowerCase();
        if (rot === "cw" && built.ccw || rot === "ccw" && !built.ccw) return Infinity;
      }
      if (built.type === "arc") {
        residual = Math.max(residual, distance(pt(e, "Center"), built.c));
        const pi = pt(e, "PI");
        if (pi) residual = Math.max(residual, tangentDistance(pi, built.p0, built.dirIn), tangentDistance(pi, built.p1, built.dirOut));
      }
      if (built.type === "spiral") {
        const radius = measure(e.attrs[built.io === "in" ? "radiusEnd" : "radiusStart"]);
        residual = Math.max(residual, measured(radius, built.r));
      }
      residual = Math.max(residual, distance(start, built.p0), distance(end, built.p1), distance(priorEnd, start));
      const station = (_b = measure(e.attrs.staStart)) != null ? _b : nextStation;
      const length = measure(e.attrs.length);
      residual = Math.max(residual, measured(station, built.sta), measured(length, built.len));
      nextStation = station && length ? { value: station.value + length.value, rounding: station.rounding + length.rounding } : null;
      if (((_c = checked[i + 1]) == null ? void 0 : _c.attrs.staStart) === void 0) {
        residual = Math.max(residual, measured(nextStation, built.sta + built.len));
      }
      priorEnd = end;
    }
    return residual;
  }
  function refineCoordGeom(pis, alternatives, assess, bound, searchScale = bound) {
    let best = assess(pis);
    for (let kind = 0; kind < 3; kind++) {
      const trial = pis.map((p, i) => {
        var _a;
        return ((_a = alternatives.get(i)) == null ? void 0 : _a[kind]) || p;
      });
      const fit2 = assess(trial);
      if (fit2.residual < best.residual) best = fit2;
    }
    if (!(best.residual <= 24 * searchScale)) return best;
    const step = 1e-4;
    const seed = best.pis;
    const variables = [...alternatives.keys()].flatMap((i) => ["x", "y"].map((axis) => [i, axis]));
    for (const power of [0, 4, 8]) {
      if (best.residual <= bound) break;
      const { pis: pis2, observations } = best;
      const derivatives = variables.map(([i, axis]) => {
        const trial = pis2.slice();
        trial[i] = __spreadProps(__spreadValues({}, pis2[i]), { [axis]: pis2[i][axis] + step });
        return assess(trial).observations.map((v2, j) => (v2 - observations[j]) / step);
      });
      if (derivatives.some((col) => col.length !== observations.length)) break;
      const weights = observations.map((v2) => Math.max(0.01, __pow(Math.abs(v2) / (best.residual + 5e-7), power)));
      const dot3 = (a, b) => a.reduce((sum2, v2, i) => sum2 + v2 * b[i] * weights[i], 0);
      const system = derivatives.map((col) => [...derivatives.map((other) => dot3(col, other)), -dot3(col, observations)]);
      if (!solveCoordGeomFit(system)) return best;
      for (const fraction of [1, 0.5, 0.25]) {
        const trial = pis2.map((p) => __spreadValues({}, p));
        variables.forEach(([i, axis], j) => {
          trial[i][axis] += fraction * system[j].at(-1);
        });
        if (trial.some((p, i) => Math.hypot(p.x - seed[i].x, p.y - seed[i].y) > 32 * searchScale)) continue;
        const fit2 = assess(trial);
        if (fit2.residual < best.residual) best = fit2;
      }
    }
    return best;
  }
  function fitRoundedCoordGeom(els, { staStart, length }, {
    pis,
    start,
    alternatives,
    pt,
    bound,
    standalone,
    lineJoinPIs,
    maxStep,
    physicalLimit
  }) {
    const measure = (token) => writtenCoordGeomMeasure(token, maxStep);
    const sharedLineRepair = Boolean(lineJoinPIs);
    const anchor = pis[0];
    const localPis = pis.map((p) => __spreadProps(__spreadValues({}, p), { x: p.x - anchor.x, y: p.y - anchor.y }));
    const point = (el, tag) => {
      const position = coordGeomPointCells(el, tag, measure);
      if (!position) return null;
      const { x, y } = position;
      if (x) x.value -= anchor.x;
      if (y) y.value -= anchor.y;
      return { x, y };
    };
    const source = els.map((el) => {
      var _a;
      return {
        kind: COORD_GEOM_KINDS[el.name],
        rot: (_a = el.attrs.rot) == null ? void 0 : _a.trim().toLowerCase(),
        start: point(el, "Start"),
        end: point(el, "End"),
        center: point(el, "Center"),
        pi: point(el, "PI"),
        length: measure(el.attrs.length),
        station: measure(el.attrs.staStart),
        radii: [el.attrs.radius, el.attrs.radiusStart, el.attrs.radiusEnd].map(measure).filter((m) => m && m.value > 0)
      };
    });
    if (source.some((e) => !e.start || !e.end || [e.start, e.end, e.center, e.pi].some((p) => p && (!p.x || !p.y)))) return null;
    const origin = measure(staStart), total = measure(length);
    const shifts = /* @__PURE__ */ new Map();
    for (const [piIndex, sourceIndex] of lineJoinPIs != null ? lineJoinPIs : []) {
      const a = source[sourceIndex].end, b = source[sourceIndex + 1].start;
      if (a.x.value === b.x.value && a.y.value === b.y.value) continue;
      const x = intersectCoordGeomAxis(a.x, b.x), y = intersectCoordGeomAxis(a.y, b.y);
      if (x && y) shifts.set(piIndex, { x: x.value - localPis[piIndex].x, y: y.value - localPis[piIndex].y });
    }
    const variables = sharedLineRepair ? [...shifts.keys()].flatMap((i) => [[i, "x"], [i, "y"]]) : [...alternatives.keys()].flatMap((i) => ["x", "y", "r", "ls1", "ls2"].filter((key) => key === "x" || key === "y" || pis[i][key] > 0).map((key) => [i, key]));
    const searchJoin = sharedLineRepair && els.length === 2;
    const last = pis.length - 1;
    variables.push([0, "x"], [0, "y"], [last, "x"], [last, "y"]);
    const stationIndex = variables.length;
    const build2 = (offsets) => {
      var _a;
      const trial = localPis.map((p) => __spreadValues({}, p));
      variables.forEach(([i, key], k) => {
        trial[i][key] += offsets[k];
      });
      const station = start + ((_a = offsets[stationIndex]) != null ? _a : 0);
      return { pis: trial, geo: buildAlignment({ pis: trial, start: station }) };
    };
    const assessSource = (offsets) => {
      const { geo: geo2 } = build2(offsets);
      if (!geo2.ok || !Number.isFinite(geo2.end) || geo2.elements.length !== source.length) return { score: Infinity, offsets };
      const deltas = [];
      const record = (m, v2) => {
        if (m) deltas.push((v2 - m.value) / m.rounding);
      };
      const xy4 = (p, q) => {
        if (p) {
          record(p.x, q == null ? void 0 : q.x);
          record(p.y, q == null ? void 0 : q.y);
        }
      };
      record(origin, geo2.start);
      record(total, geo2.length);
      for (const [i, e] of source.entries()) {
        const g = geo2.elements[i];
        if (e.kind !== g.type || g.type !== "line" && e.rot && e.rot !== (g.ccw ? "ccw" : "cw")) return { score: Infinity, offsets };
        xy4(e.start, g.p0);
        xy4(e.end, g.p1);
        xy4(e.center, g.c);
        xy4(e.pi, g.pi);
        record(e.station, g.sta);
        record(e.length, g.len);
        for (const radius of e.radii) record(radius, g.r);
      }
      const score = deltas.reduce((worst, error) => Math.max(worst, Math.abs(error)), 0);
      return { score: Number.isFinite(score) ? score : Infinity, deltas, offsets };
    };
    const assessSeed = (offsets) => {
      if (origin) offsets.push(0);
      return assessSource(offsets);
    };
    const seeds = (sharedLineRepair ? [-1] : [-1, 0, 1, 2]).map((kind) => {
      const offsets = variables.map(([i, key]) => {
        var _a;
        const guide = (key === "x" || key === "y") && ((_a = alternatives.get(i)) == null ? void 0 : _a[kind]);
        return guide ? guide[key] - pis[i][key] : 0;
      });
      return assessSeed(offsets);
    });
    if (shifts.size) seeds.push(assessSeed(variables.map(([i, axis]) => {
      var _a, _b;
      return (_b = (_a = shifts.get(i)) == null ? void 0 : _a[axis]) != null ? _b : 0;
    })));
    const translation = searchJoin && shifts.get(1);
    if (translation) seeds.push(assessSeed(variables.map(([, axis]) => translation[axis])));
    const seed = seeds.reduce((a, b) => a.score < b.score ? a : b);
    const sourceFit = sharedLineRepair && !searchJoin ? seed : refineSourceCells(assessSource, seed);
    if (!(sourceFit.score <= 1)) return null;
    if (sharedLineRepair) {
      const geo2 = buildAlignment({ pis, start });
      return coordGeomResidual(els, geo2, pt, length, bound, standalone) <= bound ? { pis, geo: geo2 } : null;
    }
    const witness = build2(sourceFit.offsets);
    const fittedPis = witness.pis.map((p) => __spreadProps(__spreadValues({}, p), { x: p.x + anchor.x, y: p.y + anchor.y }));
    const anchored = [pis[0], ...fittedPis.slice(1, last), pis[last]];
    const endpointShift = Math.max(...[0, last].map((i) => Math.hypot(fittedPis[i].x - pis[i].x, fittedPis[i].y - pis[i].y)));
    const fittedGeo = buildAlignment({ pis: fittedPis, start: witness.geo.start });
    const sourceError = coordGeomResidual(els, fittedGeo, pt, length, bound, standalone, void 0, measure);
    if (!Number.isFinite(sourceError)) return null;
    const fitScale = Math.max(bound, sourceError, endpointShift);
    const guides = new Map([...alternatives].map(([i, fits2]) => [i, fits2.map((p) => p && __spreadProps(__spreadValues({}, anchored[i]), { x: p.x, y: p.y }))]));
    const assessAnchors = (trial) => {
      const geo2 = buildAlignment({ pis: trial, start: witness.geo.start });
      const observations = [];
      const residual = coordGeomResidual(els, geo2, pt, length, bound, standalone, observations, measure);
      return { pis: trial, geo: geo2, residual, observations };
    };
    const direct = assessAnchors(anchored);
    const anchorEffect = Number.isFinite(direct.residual) ? direct.residual : 0;
    const searchScale = Math.max(fitScale, Math.min(anchorEffect, physicalLimit));
    const result = guides.size ? refineCoordGeom(anchored, guides, assessAnchors, fitScale, searchScale) : direct;
    if (!(result.residual <= Math.min(Math.max(8 * fitScale, anchorEffect), physicalLimit))) return null;
    const geo = buildAlignment({ pis: result.pis, start });
    return geo.ok && Number.isFinite(geo.end) ? { pis: result.pis, geo } : null;
  }
  function refineSourceCells(assess, best) {
    if (!Number.isFinite(best.score) || !best.offsets.length) return best;
    const dot3 = (a, b) => a.reduce((sum2, v2, i) => sum2 + v2 * b[i], 0);
    const step = 1e-4;
    for (let pass = 0; pass < 4 && best.score > 1; pass++) {
      const { offsets, deltas } = best;
      const columns = offsets.map((_, i) => {
        const plus = offsets.slice(), minus = offsets.slice();
        plus[i] += step;
        minus[i] -= step;
        const a = assess(plus).deltas, b = assess(minus).deltas;
        return a && b ? a.map((v2, j) => (v2 - b[j]) / (2 * step)) : [];
      });
      if (columns.some((col) => col.length !== deltas.length || col.some((v2) => !Number.isFinite(v2)))) break;
      const size = columns.length;
      const system = columns.map((col, i) => [
        ...columns.map((other) => dot3(col, other)),
        ...columns.map((_, j) => Number(i === j)),
        -dot3(col, deltas)
      ]);
      if (!solveCoordGeomFit(system)) break;
      if (pass === 0) {
        for (const fraction of [1, 0.5, 0.25, 0.125]) {
          const trial2 = assess(offsets.map((v2, i) => v2 + fraction * system[i].at(-1)));
          if (trial2.score < best.score) best = trial2;
        }
        continue;
      }
      const inverse = system.map((row) => row.slice(size, 2 * size));
      const rows = deltas.map((_, i) => columns.map((col) => col[i]));
      const directions2 = rows.map((row) => {
        const vector = inverse.map((col) => dot3(col, row));
        const scale2 = dot3(row, vector);
        return scale2 > 0 ? vector.map((v2) => v2 / scale2) : null;
      });
      const change = offsets.map(() => 0), linear2 = deltas.slice();
      for (let sweep = 0; sweep < 450; sweep++) {
        const index = linear2.reduce((worst, v2, i) => Math.abs(v2) > Math.abs(linear2[worst]) ? i : worst, 0);
        const error = linear2[index], direction = directions2[index];
        if (Math.abs(error) <= 0.997 || !direction) break;
        const amount = 1.6 * (Math.sign(error) * 0.996 - error);
        direction.forEach((v2, i) => {
          change[i] += amount * v2;
        });
        rows.forEach((row, i) => {
          linear2[i] += amount * dot3(row, direction);
        });
      }
      const trial = assess(offsets.map((v2, i) => v2 + change[i]));
      if (!(trial.score < best.score)) break;
      best = trial;
    }
    return best;
  }
  function solveCoordGeomFit(system) {
    for (let i = 0; i < system.length; i++) {
      let pivot = i;
      for (let j = i + 1; j < system.length; j++) if (Math.abs(system[j][i]) > Math.abs(system[pivot][i])) pivot = j;
      [system[i], system[pivot]] = [system[pivot], system[i]];
      const row = system[i], scale2 = row[i];
      if (!(Math.abs(scale2) > 1e-12)) return false;
      for (let k = i; k < row.length; k++) row[k] /= scale2;
      for (const [j, target] of system.entries()) if (j !== i) {
        const factor = target[i];
        for (let k = i; k < target.length; k++) target[k] -= factor * row[k];
      }
    }
    return true;
  }
  function coordGeomFits(cv, rec, left, right, pt, meet2) {
    var _a;
    if (!cv || (left == null ? void 0 : left.name) !== "Line" || (right == null ? void 0 : right.name) !== "Line") return [];
    const a = pt(left, "Start"), b = pt(left, "End"), c = pt(right, "Start"), d = pt(right, "End");
    if (!a || !b || !c || !d || a.x === b.x && a.y === b.y || c.x === d.x && c.y === d.y) return [];
    const angle2 = (p, q) => Math.atan2(q.y - p.y, q.x - p.x);
    const direction = (h) => ({ x: Math.cos(h), y: Math.sin(h) });
    const fit2 = (entry3, exit2) => meet2(a, direction(entry3), d, direction(exit2));
    const fits2 = [fit2(angle2(a, b), angle2(c, d))];
    const center = pt(cv, "Center"), rot = (_a = cv.attrs.rot) == null ? void 0 : _a.trim().toLowerCase();
    if (!center || !(rec.r > 0) || rot !== "cw" && rot !== "ccw") return fits2;
    const sign = rot === "cw" ? -1 : 1;
    const r = rec.r, entry2 = spiralConstants(r, rec.ls1, rec.tr), exit = spiralConstants(r, rec.ls2, rec.tr);
    const arcStart = pt(cv, "Start"), arcEnd = pt(cv, "End");
    fits2.push(arcStart && arcEnd ? fit2(
      angle2(center, arcStart) + sign * (Math.PI / 2 - entry2.th),
      angle2(center, arcEnd) + sign * (Math.PI / 2 + exit.th)
    ) : null);
    const length = coordGeomMeasure(cv.attrs.length);
    const turn = sign * (length / r + entry2.th + exit.th);
    if (!(length > 0 && Math.abs(turn) < Math.PI)) return fits2;
    const tangent = (p, offset, back) => {
      const dist5 = Math.hypot(center.x - p.x, center.y - p.y);
      const along = Math.sqrt((dist5 - Math.abs(offset)) * (dist5 + Math.abs(offset)));
      return { heading: angle2(p, center) - Math.atan2(offset, back ? -along : along), weight: __pow(along, 2) };
    };
    const inTangent = tangent(a, sign * (r + entry2.p), false);
    const outTangent = tangent(d, sign * (r + exit.p), true);
    const correction = outTangent.heading - turn - inTangent.heading;
    const wrap3 = Math.atan2(Math.sin(correction), Math.cos(correction));
    const heading = inTangent.heading + wrap3 * outTangent.weight / (inTangent.weight + outTangent.weight);
    fits2.push(fit2(heading, heading + turn));
    return fits2;
  }
  function readCoordGeom(els, pt, alternatives, standalone, lineJoinPIs) {
    var _a, _b, _c, _d;
    const inf = (v2) => String(v2).trim().toUpperCase() === "INF" || !Number.isFinite(Number(v2)) || Number(v2) === 0;
    const isIn = (e) => e.name === "Spiral" && inf(e.attrs.radiusStart) && !inf(e.attrs.radiusEnd);
    const isOut = (e) => e.name === "Spiral" && !inf(e.attrs.radiusStart) && inf(e.attrs.radiusEnd);
    const tangent = (p, c, rot) => {
      const vx = p.x - c.x, vy = p.y - c.y;
      return rot === "cw" ? { x: vy, y: -vx } : { x: -vy, y: vx };
    };
    const meet2 = (p1, d1, p2, d2) => {
      const den = d1.x * d2.y - d1.y * d2.x;
      if (Math.abs(den) <= 1e-12 * Math.hypot(d1.x, d1.y) * Math.hypot(d2.x, d2.y)) return null;
      const a = ((p2.x - p1.x) * d2.y - (p2.y - p1.y) * d2.x) / den;
      return { x: p1.x + d1.x * a, y: p1.y + d1.y * a };
    };
    if (!els.length) return null;
    const s0 = pt(els[0], "Start"), last = pt(els.at(-1), "End");
    if (!s0 || !last) return null;
    const pis = [{ x: s0.x, y: s0.y, r: 0 }];
    let i = 0;
    while (i < els.length) {
      const e = els[i];
      if (e.name === "Line") {
        const en = pt(e, "End");
        if (!en) return null;
        if (((_a = els[i + 1]) == null ? void 0 : _a.name) === "Line") {
          lineJoinPIs == null ? void 0 : lineJoinPIs.set(pis.length, i);
          pis.push({ x: en.x, y: en.y, r: 0 });
        }
        i++;
        continue;
      }
      let j = i, sIn = null, cv = null, sOut = null;
      if (e.name === "Spiral") {
        if (!isIn(e)) return null;
        sIn = e;
        j++;
      }
      if (((_b = els[j]) == null ? void 0 : _b.name) === "Curve") {
        cv = els[j];
        j++;
      }
      if (els[j] && isOut(els[j])) {
        sOut = els[j];
        j++;
      }
      if (!cv && !(sIn && sOut)) return null;
      if (!sIn && !sOut) {
        const s = pt(cv, "Start"), en = pt(cv, "End"), c = pt(cv, "Center");
        if (!s || !en) return null;
        let pi = pt(cv, "PI");
        const r = Number(cv.attrs.radius) || (c ? Math.hypot(s.x - c.x, s.y - c.y) : 0);
        if (!pi && c) pi = tangentsMeet(s, en, c);
        if (!pi || !s || !en) return null;
        pis.push({ x: pi.x, y: pi.y, r });
        if (standalone === i && c && Number(cv.attrs.radius) > 0 && Number.isFinite(r)) {
          const rot = (_c = cv.attrs.rot) == null ? void 0 : _c.trim().toLowerCase();
          const dx = last.x - s0.x, dy = last.y - s0.y, chord = Math.hypot(dx, dy);
          if ((rot === "ccw" || rot === "cw") && chord > 0 && chord / 2 < r) {
            const half = chord / 2, height = Math.sqrt((r - half) * (r + half));
            const normal = half / height / 2, sign = rot === "ccw" ? 1 : -1;
            const fitAt = (offset) => ({ x: s0.x + (dx / 2 + sign * offset * dy), y: s0.y + (dy / 2 - sign * offset * dx), r });
            const fit2 = fitAt(normal);
            if (Number.isFinite(fit2.x) && Number.isFinite(fit2.y)) {
              const scale2 = Math.max(Math.abs(s0.x), Math.abs(s0.y), Math.abs(last.x), Math.abs(last.y));
              const inward = fitAt(Math.max(0, normal - Number.EPSILON * scale2 / chord));
              alternatives.set(pis.length - 1, [fit2, inward]);
            }
          }
        }
      } else {
        const c = cv ? pt(cv, "Center") : null, rot = (_d = cv == null ? void 0 : cv.attrs.rot) == null ? void 0 : _d.trim().toLowerCase();
        let p1, d1, p2, d2;
        if (sIn) {
          const s = pt(sIn, "Start"), pi2 = pt(sIn, "PI");
          if (!s || !pi2) return null;
          p1 = s;
          d1 = { x: pi2.x - s.x, y: pi2.y - s.y };
        } else {
          const s = pt(cv, "Start");
          if (!s || !c) return null;
          p1 = s;
          d1 = tangent(s, c, rot);
        }
        if (sOut) {
          const en = pt(sOut, "End"), pi2 = pt(sOut, "PI");
          if (!en || !pi2) return null;
          p2 = en;
          d2 = { x: en.x - pi2.x, y: en.y - pi2.y };
        } else {
          const en = pt(cv, "End");
          if (!en || !c) return null;
          p2 = en;
          d2 = tangent(en, c, rot);
        }
        const pi = meet2(p1, d1, p2, d2);
        const r = Number(cv == null ? void 0 : cv.attrs.radius) || Number((sIn || sOut).attrs.radiusEnd) || Number(sOut == null ? void 0 : sOut.attrs.radiusStart);
        if (!pi || !(r > 0)) return null;
        const rec2 = { x: pi.x, y: pi.y, r };
        const tr = SPI_READ[String((sIn || sOut).attrs.spiType || "clothoid").toLowerCase()] || "clothoid";
        const lsOf = (e2) => {
          const v2 = Number(e2.attrs.length) || 0;
          return tr === "cubic" && v2 > 0 ? cubicParamFor(r, v2) : v2;
        };
        if (sIn) rec2.ls1 = lsOf(sIn);
        if (sOut) rec2.ls2 = lsOf(sOut);
        if (tr !== "clothoid") rec2.tr = tr;
        pis.push(rec2);
      }
      const rec = pis.at(-1);
      const fits2 = coordGeomFits(cv, rec, els[i - 1], els[j], pt, meet2).map((p) => p && Number.isFinite(p.x) && Number.isFinite(p.y) ? __spreadValues(__spreadValues({}, rec), p) : null);
      if (fits2.some(Boolean)) alternatives.set(pis.length - 1, fits2);
      i = j;
    }
    pis.push({ x: last.x, y: last.y, r: 0 });
    return pis;
  }
  function curveBulge(s, c, e, rot) {
    const a0 = Math.atan2(s.y - c.y, s.x - c.x), a1 = Math.atan2(e.y - c.y, e.x - c.x), ccw2 = rot !== "cw";
    let sw = ccw2 ? a1 - a0 : a0 - a1;
    sw = (sw % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI);
    if (sw < 1e-12) return 0;
    return (ccw2 ? 1 : -1) * Math.tan(sw / 4);
  }
  function tangentsMeet(s, e, c) {
    const a = { x: -(s.y - c.y), y: s.x - c.x }, b = { x: -(e.y - c.y), y: e.x - c.x };
    const den = a.x * b.y - a.y * b.x;
    if (Math.abs(den) < 1e-12) return null;
    const t2 = ((e.x - s.x) * b.y - (e.y - s.y) * b.x) / den;
    return { x: s.x + a.x * t2, y: s.y + a.y * t2 };
  }
  function scaleImport(d, k) {
    if (k === 1) return d;
    const p = (q) => q ? __spreadValues(__spreadProps(__spreadValues({}, q), { x: q.x * k, y: q.y * k }), q.z !== void 0 && q.z !== null ? { z: q.z * k } : {}) : q;
    d.points = d.points.map(p);
    for (const s of d.surfaces) {
      s.pts = s.pts.map(p);
      s.breaklines = s.breaklines.map((b) => __spreadProps(__spreadValues({}, b), { pts: b.pts.map(p) }));
      s.boundary = s.boundary && s.boundary.map(p);
    }
    for (const a of d.alignments) {
      a.start *= k;
      a.pis = a.pis.map((q) => __spreadValues(__spreadValues(__spreadValues(__spreadProps(__spreadValues({}, p(q)), { r: q.r * k }), q.ls1 ? { ls1: q.ls1 * k } : {}), q.ls2 ? { ls2: q.ls2 * k } : {}), q.tr ? { tr: q.tr } : {}));
      for (const pr of a.profiles) pr.pvis = pr.pvis.map((v2) => ({ sta: v2.sta * k, z: v2.z * k, L: v2.L * k }));
      for (const ps of a.surfProfiles) ps.pts = ps.pts.map((v2) => ({ sta: v2.sta * k, z: v2.z * k }));
    }
    for (const f of d.features || []) f.pts = f.pts.map(p);
    for (const n of d.networks || []) {
      n.structures = n.structures.map((x) => __spreadProps(__spreadValues({}, x), { x: x.x * k, y: x.y * k, rim: x.rim === null ? null : x.rim * k, sumpDepth: x.sumpDepth * k }));
      n.pipes = n.pipes.map((p2) => __spreadProps(__spreadValues({}, p2), { invUp: p2.invUp === null ? null : p2.invUp * k, invDn: p2.invDn === null ? null : p2.invDn * k }));
    }
    return d;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/thin.js
  var Thinner = class {
    constructor({ cell, mode = "nearest", origin = [0, 0], classes = null, region = null, max = Infinity } = {}) {
      if (!(cell > 0) || !Number.isFinite(cell)) throw new Error(t("thin.spacing"));
      if (!["lowest", "nearest", "average"].includes(mode)) throw new Error("Unknown thinning: " + mode);
      this.cell = cell;
      this.mode = mode;
      this.ox = origin[0];
      this.oy = origin[1];
      this.classes = classes;
      this.region = region;
      this.max = max;
      this.map = /* @__PURE__ */ new Map();
      this.cap = 1024;
      this.X = new Float64Array(this.cap);
      this.Y = new Float64Array(this.cap);
      this.Z = new Float64Array(this.cap);
      this.W = new Float64Array(this.cap);
      this.count = 0;
      this.seen = 0;
      this.filtered = 0;
      this.outside = 0;
      this.capped = false;
      this.dropped = 0;
    }
    grow() {
      const n = this.cap * 2;
      for (const k of ["X", "Y", "Z", "W"]) {
        const a = new Float64Array(n);
        a.set(this[k]);
        this[k] = a;
      }
      this.cap = n;
    }
    add(x, y, z, cls) {
      this.seen++;
      if (this.classes && !this.classes.has(cls)) {
        this.filtered++;
        return false;
      }
      const r = this.region;
      if (r && (x < r.minX || x > r.maxX || y < r.minY || y > r.maxY)) {
        this.outside++;
        return false;
      }
      if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) return false;
      const fx = (x - this.ox) / this.cell, fy = (y - this.oy) / this.cell;
      const ix = Math.floor(fx), iy = Math.floor(fy);
      if (Math.abs(ix) >= 2097152 || Math.abs(iy) >= 2147483647) {
        this.outside++;
        return false;
      }
      const key = ix * 4294967296 + (iy + 2147483648);
      let k = this.map.get(key);
      if (k === void 0) {
        if (this.count >= this.max) {
          this.capped = true;
          this.dropped++;
          return false;
        }
        k = this.count++;
        if (k >= this.cap) this.grow();
        this.map.set(key, k);
        this.X[k] = x;
        this.Y[k] = y;
        this.Z[k] = z;
        this.W[k] = this.mode === "average" ? 1 : this.mode === "nearest" ? __pow(fx - ix - 0.5, 2) + __pow(fy - iy - 0.5, 2) : 0;
        return true;
      }
      if (this.mode === "lowest") {
        if (z < this.Z[k]) {
          this.X[k] = x;
          this.Y[k] = y;
          this.Z[k] = z;
        }
      } else if (this.mode === "nearest") {
        const d = __pow(fx - ix - 0.5, 2) + __pow(fy - iy - 0.5, 2);
        if (d < this.W[k]) {
          this.X[k] = x;
          this.Y[k] = y;
          this.Z[k] = z;
          this.W[k] = d;
        }
      } else {
        this.X[k] += x;
        this.Y[k] += y;
        this.Z[k] += z;
        this.W[k] += 1;
      }
      return true;
    }
    points() {
      const out = new Array(this.count), avg = this.mode === "average";
      for (let k = 0; k < this.count; k++) out[k] = avg ? { x: this.X[k] / this.W[k], y: this.Y[k] / this.W[k], z: this.Z[k] / this.W[k] } : { x: this.X[k], y: this.Y[k], z: this.Z[k] };
      return out;
    }
  };

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/ground-surface.js
  var finite = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  function levelOf(line3) {
    if (finite(line3 == null ? void 0 : line3.z)) return line3.z;
    const pts = (line3 == null ? void 0 : line3.pts) || [];
    if (!pts.length || !pts.every((p) => finite(p.z))) return null;
    const z = pts[0].z;
    if (!pts.every((p) => Math.abs(p.z - z) < 1e-9)) return null;
    return z === 0 ? null : z;
  }
  function segCross2(p, q, r, s) {
    const d = (q.x - p.x) * (s.y - r.y) - (q.y - p.y) * (s.x - r.x);
    if (Math.abs(d) < 1e-14) return null;
    const t2 = ((r.x - p.x) * (s.y - r.y) - (r.y - p.y) * (s.x - r.x)) / d;
    const u4 = ((r.x - p.x) * (q.y - p.y) - (r.y - p.y) * (q.x - p.x)) / d;
    if (t2 <= 1e-9 || t2 >= 1 - 1e-9 || u4 <= 1e-9 || u4 >= 1 - 1e-9) return null;
    return { x: p.x + t2 * (q.x - p.x), y: p.y + t2 * (q.y - p.y) };
  }
  var closedPts = (l) => l.closed && l.pts.length > 2 && (l.pts[0].x !== l.pts[l.pts.length - 1].x || l.pts[0].y !== l.pts[l.pts.length - 1].y) ? [...l.pts, l.pts[0]] : l.pts;
  function checkContours(lines, { interval = 0, base = 0, tol = 1e-6, maxIssues = 500 } = {}) {
    const issues = [], push = (i) => {
      if (issues.length < maxIssues) issues.push(i);
    };
    const levels2 = lines.map(levelOf);
    lines.forEach((l, i) => {
      if ((l.pts || []).length < 2) push({ code: "short", a: i });
      else if (levels2[i] === null) push({ code: "noz", a: i });
      else if (interval > 0) {
        const k = (levels2[i] - base) / interval;
        if (Math.abs(k - Math.round(k)) > 1e-6) push({ code: "offgrid", a: i, z: levels2[i] });
      }
    });
    const sig = /* @__PURE__ */ new Map();
    lines.forEach((l, i) => {
      if ((l.pts || []).length < 2) return;
      const r = (v2) => Math.round(v2 / Math.max(tol, 1e-9));
      const f = l.pts.map((p) => r(p.x) + "," + r(p.y)), b = f.slice().reverse();
      const key = (f.join(";") < b.join(";") ? f : b).join(";");
      if (sig.has(key)) push({ code: "duplicate", a: i, b: sig.get(key) });
      else sig.set(key, i);
    });
    const segs = [];
    lines.forEach((l, i) => {
      const pts = closedPts(l);
      for (let k = 0; k + 1 < ((pts == null ? void 0 : pts.length) || 0); k++) segs.push({ i, k, p: pts[k], q: pts[k + 1] });
    });
    if (segs.length) {
      let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity, len2 = 0;
      for (const s of segs) {
        minX = Math.min(minX, s.p.x, s.q.x);
        minY = Math.min(minY, s.p.y, s.q.y);
        maxX = Math.max(maxX, s.p.x, s.q.x);
        maxY = Math.max(maxY, s.p.y, s.q.y);
        len2 += Math.hypot(s.q.x - s.p.x, s.q.y - s.p.y);
      }
      const cell = Math.max(len2 / segs.length * 2, (Math.max(maxX - minX, maxY - minY) || 1) / 2e3, 1e-9);
      const grid = /* @__PURE__ */ new Map();
      const cells = (s, f) => {
        const x0 = Math.floor((Math.min(s.p.x, s.q.x) - minX) / cell), x1 = Math.floor((Math.max(s.p.x, s.q.x) - minX) / cell);
        const y0 = Math.floor((Math.min(s.p.y, s.q.y) - minY) / cell), y1 = Math.floor((Math.max(s.p.y, s.q.y) - minY) / cell);
        if ((x1 - x0 + 1) * (y1 - y0 + 1) > 4096) {
          f("big");
          return;
        }
        for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) f(x + "," + y);
      };
      segs.forEach((s, n) => cells(s, (c) => {
        let a = grid.get(c);
        if (!a) grid.set(c, a = []);
        a.push(n);
      }));
      const seen = /* @__PURE__ */ new Set(), pairSeen = /* @__PURE__ */ new Set();
      for (const list2 of grid.values()) {
        for (let a = 0; a < list2.length; a++) for (let b = a + 1; b < list2.length; b++) {
          const A = segs[list2[a]], B2 = segs[list2[b]];
          if (A.i === B2.i && Math.abs(A.k - B2.k) < 2) continue;
          const pk = list2[a] + "_" + list2[b];
          if (seen.has(pk)) continue;
          seen.add(pk);
          const x = segCross2(A.p, A.q, B2.p, B2.q);
          if (!x) continue;
          const lo = Math.min(A.i, B2.i), hi = Math.max(A.i, B2.i), key = lo + "_" + hi;
          if (pairSeen.has(key)) continue;
          pairSeen.add(key);
          const same = levels2[A.i] !== null && levels2[A.i] === levels2[B2.i];
          push({ code: same && A.i !== B2.i ? "samelevel" : "crossing", a: lo, b: hi, x: x.x, y: x.y, z: levels2[lo], zb: levels2[hi] });
        }
      }
    }
    return issues;
  }
  function simplifyLine(pts, tol) {
    if (!(tol > 0) || pts.length < 3) return pts.slice();
    const keep = new Uint8Array(pts.length);
    keep[0] = keep[pts.length - 1] = 1;
    const stack = [[0, pts.length - 1]];
    while (stack.length) {
      const [i, j] = stack.pop();
      let best = -1, bd2 = tol;
      const a = pts[i], b = pts[j], dx = b.x - a.x, dy = b.y - a.y, L = Math.hypot(dx, dy);
      for (let k = i + 1; k < j; k++) {
        const d = L > 0 ? Math.abs((pts[k].x - a.x) * dy - (pts[k].y - a.y) * dx) / L : Math.hypot(pts[k].x - a.x, pts[k].y - a.y);
        if (d > bd2) {
          bd2 = d;
          best = k;
        }
      }
      if (best > 0) {
        keep[best] = 1;
        stack.push([i, best], [best, j]);
      }
    }
    return pts.filter((_, k) => keep[k]);
  }
  function fixFlatTriangles(surface, { interval = 0, constrained = null } = {}) {
    const { X, Y, Z: Z2, tris, ox, oy } = surface;
    const nT = tris.length / 3, eps = 1e-9;
    const key = (a, b) => a < b ? a + "_" + b : b + "_" + a;
    const edgeTris = /* @__PURE__ */ new Map();
    for (let t2 = 0; t2 < nT; t2++) for (let e = 0; e < 3; e++) {
      const k = key(tris[3 * t2 + e], tris[3 * t2 + (e + 1) % 3]);
      const l = edgeTris.get(k);
      if (l) l.push(t2);
      else edgeTris.set(k, [t2]);
    }
    const con = new Set((constrained || surface.constrainedEdges || []).map(([a, b]) => key(a, b)));
    const flat = (t2) => Math.abs(Z2[tris[3 * t2]] - Z2[tris[3 * t2 + 1]]) < eps && Math.abs(Z2[tris[3 * t2 + 1]] - Z2[tris[3 * t2 + 2]]) < eps;
    const dist5 = (p, a, b) => {
      const dx = X[b] - X[a], dy = Y[b] - Y[a];
      return Math.abs((X[p] - X[a]) * dy - (Y[p] - Y[a]) * dx) / (Math.hypot(dx, dy) || 1);
    };
    const out = [];
    for (let t2 = 0; t2 < nT; t2++) {
      if (!flat(t2)) continue;
      const v2 = [tris[3 * t2], tris[3 * t2 + 1], tris[3 * t2 + 2]], z0 = Z2[v2[0]];
      const area22 = Math.abs((X[v2[1]] - X[v2[0]]) * (Y[v2[2]] - Y[v2[0]]) - (X[v2[2]] - X[v2[0]]) * (Y[v2[1]] - Y[v2[0]]));
      if (area22 < 1e-12) continue;
      const ests = [];
      for (let e = 0; e < 3; e++) {
        const a = v2[e], b = v2[(e + 1) % 3], c = v2[(e + 2) % 3], k = key(a, b);
        if (!con.has(k)) continue;
        const other = (edgeTris.get(k) || []).find((u4) => u4 !== t2);
        if (other === void 0 || flat(other)) continue;
        const apex = [tris[3 * other], tris[3 * other + 1], tris[3 * other + 2]].find((q) => q !== a && q !== b);
        const hn = dist5(apex, a, b);
        if (!(hn > 0)) continue;
        ests.push(z0 - (Z2[apex] - z0) / hn * (dist5(c, a, b) / 3));
      }
      if (!ests.length) continue;
      let z = ests.reduce((s, q) => s + q, 0) / ests.length;
      if (interval > 0) z = Math.max(z0 - interval / 2, Math.min(z0 + interval / 2, z));
      out.push({ x: (X[v2[0]] + X[v2[1]] + X[v2[2]]) / 3 + ox, y: (Y[v2[0]] + Y[v2[1]] + Y[v2[2]]) / 3 + oy, z });
    }
    return out;
  }
  function buildGround({ points = [], breaklines = [], boundary = null, maxEdge = 0, spacing = 0, mode = "nearest", fixFlat = false, interval = 0, passes = 3, maxPoints = Infinity } = {}) {
    let pts = points, thinned = null;
    if (spacing > 0 && points.length) {
      const th = new Thinner({ cell: spacing, mode, max: maxPoints });
      for (const p of points) th.add(p.x, p.y, p.z, p.cls);
      pts = th.points();
      thinned = { seen: th.seen, kept: th.count, capped: th.capped };
    }
    let r = buildSurface({ points: pts, breaklines, boundary, maxEdge });
    const extra = [];
    if (fixFlat && r.surface) {
      for (let pass = 0; pass < passes; pass++) {
        const add = fixFlatTriangles(r.surface, { interval });
        if (!add.length) break;
        extra.push(...add);
        r = buildSurface({ points: [...pts, ...extra], breaklines, boundary, maxEdge });
        if (!r.surface) break;
      }
    }
    r.report.flatPoints = extra.length;
    return { surface: r.surface, report: r.report, extra, thinned };
  }
  function groundFromContours(lines, { interval = 0, base = 0, simplify: simplify3 = 0, dropCrossing = false, fixFlat = interval > 0, boundary = null, maxEdge = 0, extraPoints = [] } = {}) {
    const issues = checkContours(lines, { interval, base });
    const bad = new Set(issues.filter((i) => i.code === "short" || i.code === "noz").map((i) => i.a));
    for (const i of issues) if (i.code === "duplicate") bad.add(i.a);
    if (dropCrossing) {
      const pairs = issues.filter((i) => (i.code === "crossing" || i.code === "samelevel") && !bad.has(i.a) && !bad.has(i.b)).map((i) => [i.a, i.b]);
      for (; ; ) {
        const deg = /* @__PURE__ */ new Map();
        for (const [a, b] of pairs) if (!bad.has(a) && !bad.has(b)) {
          deg.set(a, (deg.get(a) || 0) + 1);
          deg.set(b, (deg.get(b) || 0) + 1);
        }
        let worst = -1, wd = 0;
        for (const [k, d] of deg) if (d > wd || d === wd && k > worst) {
          worst = k;
          wd = d;
        }
        if (worst < 0) break;
        bad.add(worst);
      }
    }
    const breaklines = [], used = [], dropped = [];
    lines.forEach((l, i) => {
      if (bad.has(i)) {
        dropped.push(i);
        return;
      }
      const z = levelOf(l), pts = simplifyLine(closedPts(l), simplify3).map((p) => ({ x: p.x, y: p.y, z }));
      breaklines.push({ name: l.name || "contour " + (i + 1), pts });
      used.push(i);
    });
    const g = buildGround({ points: extraPoints, breaklines, boundary, maxEdge, fixFlat, interval });
    return { surface: g.surface, report: g.report, issues, breaklines, used, dropped, extra: g.extra };
  }

  // vendor/civilcraft/ground.js
  var U = "m";
  var xyz = (p) => [p.x, p.y, p.z];
  var xy2 = (p) => ({ x: p[0], y: p[1] });
  var P3 = (a) => ({ x: a[0], y: a[1], z: a[2] });
  var faces = (pts, tris) => surfaceFromFaces({ pts: pts.map(P3), faces: tris }).surface;
  var grounds = /* @__PURE__ */ new Map();
  var alignmentOf = (r) => buildAlignment({ pis: r.pis, start: Number(r.start) || 0 });
  var listed = (m) => Object.fromEntries([...m]);

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/swept-envelope.js
  var sorted = (a) => a.sort((p, q) => p[0] - q[0]);
  function sweptEnvelope(polys, opts = {}) {
    const P4 = (polys || []).filter((p) => Array.isArray(p) && p.length >= 3);
    if (!P4.length) return { loops: [], area: 0, cell: 0, cells: 0, error: 0 };
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity, narrow = Infinity;
    for (const p of P4) {
      let a = Infinity, b = -Infinity, c = Infinity, d = -Infinity;
      for (const q of p) {
        if (q.x < a) a = q.x;
        if (q.x > b) b = q.x;
        if (q.y < c) c = q.y;
        if (q.y > d) d = q.y;
      }
      minX = Math.min(minX, a);
      maxX = Math.max(maxX, b);
      minY = Math.min(minY, c);
      maxY = Math.max(maxY, d);
      narrow = Math.min(narrow, Math.hypot(p[1].x - p[0].x, p[1].y - p[0].y), Math.hypot(p[2].x - p[1].x, p[2].y - p[1].y));
    }
    const maxRuns = opts.maxRuns > 0 ? opts.maxRuns : 6e6;
    let h = opts.cell > 0 ? opts.cell : (opts.tol > 0 ? opts.tol : Math.min(0.1, Math.max(narrow, 1e-6) * 0.04)) / 2.2;
    const rowsOf = (hh) => {
      let n = 0;
      for (const p of P4) {
        let a = Infinity, b = -Infinity;
        for (const q of p) {
          if (q.y < a) a = q.y;
          if (q.y > b) b = q.y;
        }
        n += Math.ceil((b - a) / hh) + 1;
      }
      return n;
    };
    while (rowsOf(h) > maxRuns) h *= 1.5;
    const x0 = minX - h, y0 = minY - h;
    const rows = /* @__PURE__ */ new Map();
    for (const p of P4) {
      let a = Infinity, b = -Infinity;
      for (const q of p) {
        if (q.y < a) a = q.y;
        if (q.y > b) b = q.y;
      }
      const j0 = Math.ceil((a - y0) / h - 0.5), j1 = Math.floor((b - y0) / h - 0.5);
      for (let j = j0; j <= j1; j++) {
        const yc = y0 + (j + 0.5) * h, xs = [];
        for (let k = 0; k < p.length; k++) {
          const u4 = p[k], w = p[(k + 1) % p.length];
          if (u4.y <= yc !== w.y <= yc) xs.push(u4.x + (yc - u4.y) * (w.x - u4.x) / (w.y - u4.y));
        }
        if (xs.length < 2) continue;
        xs.sort((m, o) => m - o);
        for (let k = 0; k + 1 < xs.length; k += 2) {
          const i0 = Math.ceil((xs[k] - x0) / h - 0.5), i1 = Math.floor((xs[k + 1] - x0) / h - 0.5);
          if (i1 < i0) continue;
          let r = rows.get(j);
          if (!r) rows.set(j, r = []);
          r.push([i0, i1 + 1]);
        }
      }
    }
    let cells = 0;
    for (const [j, r] of rows) {
      sorted(r);
      const m = [r[0].slice()];
      for (let k = 1; k < r.length; k++) {
        const l = m[m.length - 1];
        if (r[k][0] <= l[1]) {
          if (r[k][1] > l[1]) l[1] = r[k][1];
        } else m.push(r[k].slice());
      }
      rows.set(j, m);
      for (const x of m) cells += x[1] - x[0];
    }
    const out = /* @__PURE__ */ new Map();
    const key = (i, j) => i * 4294967296 + (j + 2147483648);
    const add = (ai, aj, bi, bj) => {
      const k = key(ai, aj);
      const l = out.get(k);
      if (l) l.push([bi, bj]);
      else out.set(k, [[bi, bj]]);
    };
    const uncovered = (a, b, other) => {
      const res = [];
      let c = a;
      for (const [s, e] of other || []) {
        if (e <= c) continue;
        if (s >= b) break;
        if (s > c) res.push([c, s]);
        c = Math.max(c, e);
        if (c >= b) break;
      }
      if (c < b) res.push([c, b]);
      return res;
    };
    for (const [j, r] of rows) {
      for (const [a, b] of r) {
        add(a, j + 1, a, j);
        add(b, j, b, j + 1);
        for (const [s, e] of uncovered(a, b, rows.get(j - 1))) add(s, j, e, j);
        for (const [s, e] of uncovered(a, b, rows.get(j + 1))) add(e, j + 1, s, j + 1);
      }
    }
    const loops = [];
    for (const [k0, list2] of out) {
      while (list2.length) {
        const si2 = Math.floor(k0 / 4294967296), sj = k0 - si2 * 4294967296 - 2147483648;
        const loop = [[si2, sj]];
        let cur = list2.pop(), prev2 = [si2, sj];
        while (!(cur[0] === si2 && cur[1] === sj)) {
          loop.push(cur);
          const l2 = out.get(key(cur[0], cur[1]));
          if (!l2 || !l2.length) break;
          let pick = 0;
          if (l2.length > 1) {
            const dx = cur[0] - prev2[0], dy = cur[1] - prev2[1];
            pick = l2.findIndex((q) => (q[0] - cur[0]) * -dy + (q[1] - cur[1]) * dx > 0);
            if (pick < 0) pick = 0;
          }
          prev2 = cur;
          cur = l2.splice(pick, 1)[0];
        }
        if (loop.length >= 4) loops.push(loop);
      }
    }
    const tolS = h * 1.5;
    const result = loops.map((L) => simplify(dropCollinear(L).map(([i, j]) => ({ x: x0 + i * h, y: y0 + j * h })), tolS));
    return { loops: result, area: cells * h * h, cell: h, cells, error: h * Math.SQRT1_2 + tolS };
  }
  function dropCollinear(L) {
    const n = L.length, o = [];
    for (let i = 0; i < n; i++) {
      const a = L[(i + n - 1) % n], b = L[i], c = L[(i + 1) % n];
      if ((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) !== 0) o.push(b);
    }
    return o.length >= 3 ? o : L;
  }
  function simplify(P4, tol) {
    if (P4.length < 8) return P4;
    const keep = new Uint8Array(P4.length);
    let b = 0, best = -1;
    for (let i = 0; i < P4.length; i++) {
      const d = __pow(P4[i].x - P4[0].x, 2) + __pow(P4[i].y - P4[0].y, 2);
      if (d > best) {
        best = d;
        b = i;
      }
    }
    keep[0] = keep[b] = 1;
    const stack = [[0, b], [b, P4.length]];
    while (stack.length) {
      const [i, j] = stack.pop();
      const p = P4[i], q = P4[j % P4.length], dx = q.x - p.x, dy = q.y - p.y, L = Math.hypot(dx, dy) || 1;
      let far = -1, fd = tol;
      for (let k = i + 1; k < j; k++) {
        const d = Math.abs((P4[k].x - p.x) * dy - (P4[k].y - p.y) * dx) / L;
        if (d > fd) {
          fd = d;
          far = k;
        }
      }
      if (far >= 0) {
        keep[far] = 1;
        stack.push([i, far], [far, j]);
      }
    }
    return P4.filter((_, i) => keep[i]);
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/links.js
  var HEX = /^[0-9A-F]{1,16}$/;
  var IDS = /^[A-Za-z0-9_.:-]{1,64}$/;
  var FP = /^[0-9a-f]{8}$/;
  function cleanLink(raw) {
    if (!raw || typeof raw !== "object") return null;
    const as = raw.as === "outline" ? "outline" : "line", at = FP.test(raw.at || "") ? raw.at : "";
    if (raw.src === "feature" && IDS.test(String(raw.feature || ""))) return { src: "feature", as, at, feature: String(raw.feature) };
    if (raw.src === "gis" && raw.gis && IDS.test(String(raw.gis.layer || "")) && Number.isInteger(raw.gis.i) && raw.gis.i >= 0) {
      const h = String(raw.gis.handle || "").toUpperCase();
      return { src: "gis", as, at, gis: __spreadProps(__spreadValues({ layer: String(raw.gis.layer), i: raw.gis.i }, HEX.test(h) ? { handle: h } : {}), { fp: FP.test(raw.gis.fp || "") ? raw.gis.fp : at }) };
    }
    if (raw.src === "member" && IDS.test(String(raw.member || "")) && HEX.test(String(raw.handle || "").toUpperCase())) return { src: "member", as, at, member: String(raw.member), handle: String(raw.handle).toUpperCase() };
    return null;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/featureline.js
  var fin11 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var segLen = (a, b) => Math.hypot(b.x - a.x, b.y - a.y);
  var okBulge = (b) => fin11(b) && b !== 0 && Math.abs(b) < 100 ? b : 0;
  function arcOf2(a, b, bulge) {
    const bb2 = okBulge(bulge), dx = b.x - a.x, dy = b.y - a.y, c = Math.hypot(dx, dy);
    if (!bb2 || !(c > 1e-12)) return null;
    const k = (1 - bb2 * bb2) / (4 * bb2);
    const cx = (a.x + b.x) / 2 - k * dy, cy = (a.y + b.y) / 2 + k * dx;
    const r = c * (1 + bb2 * bb2) / (4 * Math.abs(bb2)), sweep = 4 * Math.atan(bb2);
    return { cx, cy, r, a0: Math.atan2(a.y - cy, a.x - cx), sweep, L: r * Math.abs(sweep) };
  }
  function pointOnSeg(a, b, bulge, u4) {
    const A = arcOf2(a, b, bulge);
    if (!A) return { x: a.x + (b.x - a.x) * u4, y: a.y + (b.y - a.y) * u4, dir: Math.atan2(b.y - a.y, b.x - a.x) };
    const th = A.a0 + A.sweep * u4;
    return { x: A.cx + A.r * Math.cos(th), y: A.cy + A.r * Math.sin(th), dir: th + (A.sweep > 0 ? Math.PI / 2 : -Math.PI / 2) };
  }
  function offsetFeature(f, dist5, { dz = null, slope = null } = {}) {
    var _a, _b;
    if (!fin11(dist5) || dist5 === 0) return { f: null, problem: t("fl.offset.zero") };
    const raiseBy = fin11(dz) ? dz : fin11(slope) ? Math.abs(dist5) * slope : 0;
    const P4 = f.pts, n = P4.length;
    const right = (dir) => ({ x: Math.sin(dir), y: -Math.cos(dir) });
    const norm2 = (a, b) => {
      if (!(segLen(a, b) > 1e-12)) return null;
      const p0 = pointOnSeg(a, b, a.b, 0), p1 = pointOnSeg(a, b, a.b, 1);
      return { s: right(p0.dir), e: right(p1.dir) };
    };
    const segN = [];
    const m = f.closed ? n : n - 1;
    for (let i = 0; i < m; i++) segN.push(norm2(P4[i], P4[(i + 1) % n]));
    if (segN.some((v2) => !v2)) return { f: null, problem: t("fl.offset.repeat") };
    for (let i = 0; i < m; i++) {
      const A = arcOf2(P4[i], P4[(i + 1) % n], P4[i].b);
      if (A && A.r + Math.sign(A.sweep) * dist5 <= 1e-9 * Math.max(1, A.r)) return { f: null, problem: t("fl.offset.fold") };
    }
    const out = [];
    for (let i = 0; i < n; i++) {
      const nIn = (_a = f.closed ? segN[(i - 1 + m) % m] : segN[i - 1]) == null ? void 0 : _a.e, nOut = (_b = f.closed ? segN[i % m] : segN[i]) == null ? void 0 : _b.s;
      let ox, oy;
      if (!nIn) {
        ox = nOut.x * dist5;
        oy = nOut.y * dist5;
      } else if (!nOut) {
        ox = nIn.x * dist5;
        oy = nIn.y * dist5;
      } else {
        const bx = nIn.x + nOut.x, by = nIn.y + nOut.y, c = (bx * nOut.x + by * nOut.y) / Math.hypot(bx, by);
        if (Math.hypot(bx, by) < 1e-9 || c < 0.1) return { f: null, problem: t("fl.offset.sharp") };
        const L = Math.hypot(bx, by);
        ox = bx / L * (dist5 / c);
        oy = by / L * (dist5 / c);
      }
      const q = { x: P4[i].x + ox, y: P4[i].y + oy, z: P4[i].z + raiseBy };
      if (okBulge(P4[i].b)) q.b = P4[i].b;
      out.push(q);
    }
    for (let i = 0; i < m; i++) {
      const a = P4[i], b = P4[(i + 1) % n], c = out[i], d = out[(i + 1) % n];
      if ((b.x - a.x) * (d.x - c.x) + (b.y - a.y) * (d.y - c.y) <= 0) return { f: null, problem: t("fl.offset.fold") };
    }
    return { f: __spreadProps(__spreadValues({}, f), { id: null, pts: out }), problem: null };
  }
  var TAU5 = Math.PI * 2;

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/swept.js
  var fin12 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var D2R = Math.PI / 180;
  var MAX_TRAILERS = 3;
  function VEHICLES(units = "ft") {
    const ft = [
      { key: "car", name: t("sw.v.car"), width: 7, front: 3, wheelbase: 11, rear: 5, track: 6, maxSteer: 35, trailers: [] },
      { key: "su", name: t("sw.v.su"), width: 8, front: 4, wheelbase: 20, rear: 6, track: 6.8, maxSteer: 35, trailers: [] },
      { key: "bus", name: t("sw.v.bus"), width: 8.5, front: 7, wheelbase: 25, rear: 8, track: 7, maxSteer: 40, trailers: [] },
      {
        key: "semi",
        name: t("sw.v.semi"),
        width: 8.5,
        front: 4,
        wheelbase: 19,
        rear: 2,
        track: 7,
        maxSteer: 30,
        trailers: [{ hitch: 0, wheelbase: 41, front: 3, rear: 8, width: 8.5, track: 7, maxArticulation: 70 }]
      },
      {
        key: "cartrailer",
        name: t("sw.v.cartrailer"),
        width: 7,
        front: 3,
        wheelbase: 11,
        rear: 5,
        track: 6,
        maxSteer: 35,
        trailers: [{ hitch: 5, wheelbase: 12, front: 4, rear: 3, width: 7, track: 6, maxArticulation: 80 }]
      }
    ];
    if (units !== "m") return ft;
    const k = 0.3048, r = (v2) => Math.round(v2 * k * 100) / 100;
    return ft.map((v2) => __spreadProps(__spreadValues({}, v2), {
      width: r(v2.width),
      front: r(v2.front),
      wheelbase: r(v2.wheelbase),
      rear: r(v2.rear),
      track: r(v2.track),
      trailers: v2.trailers.map((tr) => __spreadProps(__spreadValues({}, tr), { hitch: r(tr.hitch), wheelbase: r(tr.wheelbase), front: r(tr.front), rear: r(tr.rear), width: r(tr.width), track: r(tr.track) }))
    }));
  }
  function cleanVehicle(o, units = "ft") {
    var _a;
    if (!o || typeof o !== "object") return null;
    const big2 = units === "m" ? 60 : 200;
    const len2 = (v3, min = 0) => fin12(v3) && v3 >= min && v3 < big2 ? v3 : null;
    const v2 = { name: String((_a = o.name) != null ? _a : "").replace(/[\u0000-\u001f\u007f]/g, " ").trim().slice(0, 80), width: len2(o.width, 1e-6), front: len2(o.front), wheelbase: len2(o.wheelbase, 1e-6), rear: len2(o.rear), track: len2(o.track, 0), maxSteer: fin12(o.maxSteer) && o.maxSteer > 0 && o.maxSteer < 89 ? o.maxSteer : null, trailers: [] };
    if ([v2.width, v2.front, v2.wheelbase, v2.rear, v2.track, v2.maxSteer].some((x) => x === null)) return null;
    v2.track = Math.min(v2.track, v2.width);
    for (const t0 of (Array.isArray(o.trailers) ? o.trailers : []).slice(0, MAX_TRAILERS)) {
      const tr = {
        hitch: fin12(t0 == null ? void 0 : t0.hitch) && Math.abs(t0.hitch) < big2 ? t0.hitch : null,
        wheelbase: len2(t0 == null ? void 0 : t0.wheelbase, 1e-6),
        front: len2(t0 == null ? void 0 : t0.front),
        rear: len2(t0 == null ? void 0 : t0.rear),
        width: len2(t0 == null ? void 0 : t0.width, 1e-6),
        track: len2(t0 == null ? void 0 : t0.track, 0),
        maxArticulation: fin12(t0 == null ? void 0 : t0.maxArticulation) && t0.maxArticulation > 0 && t0.maxArticulation <= 180 ? t0.maxArticulation : null
      };
      if (Object.values(tr).some((x) => x === null)) return null;
      tr.track = Math.min(tr.track, tr.width);
      v2.trailers.push(tr);
    }
    return v2;
  }
  var unitDims = (v2) => [
    { L: v2.wheelbase, front: v2.front, rear: v2.rear, width: v2.width, track: v2.track, steer: true },
    ...v2.trailers.map((tr) => ({ L: tr.wheelbase, front: tr.front, rear: tr.rear, width: tr.width, track: tr.track, hitch: tr.hitch, maxArt: tr.maxArticulation }))
  ];
  function tractrix(F, A, B2, L) {
    const dx = B2.x - A.x, dy = B2.y - A.y, d = Math.hypot(dx, dy);
    if (d < 1e-15) return F;
    const wx = dx / d, wy = dy / d;
    const bx = F.x - A.x, by = F.y - A.y, bl = Math.hypot(bx, by) || 1;
    const cosA = -(bx * wx + by * wy) / bl, sinA = (bx * wy - by * wx) / bl;
    let a = Math.atan2(sinA, cosA);
    const k = Math.exp(-d / L);
    if (Math.abs(Math.abs(a) - Math.PI) < 1e-12) a = Math.sign(a || 1) * (Math.PI - 1e-9);
    const a1 = 2 * Math.atan(Math.tan(a / 2) * k);
    const c = Math.cos(a1), s = Math.sin(a1);
    return { x: B2.x + L * (-wx * c + wy * s), y: B2.y + L * (-wy * c - wx * s) };
  }
  var angDiff = (a, b) => {
    let d = a - b;
    while (d > Math.PI) d -= 2 * Math.PI;
    while (d < -Math.PI) d += 2 * Math.PI;
    return d;
  };
  function simulate(vehicle, path, { mode = "forward", step = null } = {}) {
    const v2 = vehicle, U3 = unitDims(v2), n = U3.length;
    const P4 = (path || []).filter((p) => p && fin12(p.x) && fin12(p.y));
    const segs = [];
    for (let i = 1; i < P4.length; i++) {
      const a = P4[i - 1], b = P4[i], A = arcOf2(a, b, a.b), L = A ? A.L : Math.hypot(b.x - a.x, b.y - a.y);
      if (L > 1e-12) segs.push({ a, b, L });
    }
    const total = segs.reduce((m, q) => m + q.L, 0);
    const problems = [];
    if (!segs.length) return { frames: [], wheels: [], corners: [], maxSteer: 0, maxArt: [], problems: [{ kind: "short", s: 0, value: 0, limit: 0 }], length: 0, mode };
    const ds = step > 0 ? step : Math.max(1e-3, Math.min(v2.wheelbase, ...v2.trailers.map((tr) => tr.wheelbase)) / 40);
    const walk2 = [__spreadProps(__spreadValues({}, pointOnSeg(segs[0].a, segs[0].b, segs[0].a.b, 0)), { s: 0 })];
    let s = 0;
    for (const q of segs) {
      const k = Math.max(1, Math.ceil(q.L / ds));
      for (let j = 1; j <= k; j++) walk2.push(__spreadProps(__spreadValues({}, pointOnSeg(q.a, q.b, q.a.b, j / k)), { s: s + q.L * j / k }));
      s += q.L;
    }
    const t0 = walk2[0].dir, pts = [walk2[0]];
    const units = [];
    if (mode === "forward") {
      let lead = { x: pts[0].x, y: pts[0].y }, th = t0;
      for (let i = 0; i < n; i++) {
        const r = { x: lead.x - U3[i].L * Math.cos(th), y: lead.y - U3[i].L * Math.sin(th) };
        units.push(__spreadProps(__spreadValues({}, r), { th }));
        if (i + 1 < n) lead = { x: r.x - U3[i + 1].hitch * Math.cos(th), y: r.y - U3[i + 1].hitch * Math.sin(th) };
      }
    } else {
      const th = t0 + Math.PI;
      let r = { x: pts[0].x, y: pts[0].y };
      for (let i = n - 1; i >= 0; i--) {
        units[i] = __spreadProps(__spreadValues({}, r), { th });
        if (i > 0) {
          const h = { x: r.x + U3[i].L * Math.cos(th), y: r.y + U3[i].L * Math.sin(th) };
          r = { x: h.x + U3[i].hitch * Math.cos(th), y: h.y + U3[i].hitch * Math.sin(th) };
        }
      }
    }
    const frames = [];
    const rec = (sNow, steer) => frames.push({ s: sNow, units: units.map((u4) => __spreadValues({}, u4)), steer: steer / D2R, art: units.slice(1).map((u4, i) => angDiff(units[i].th, u4.th) / D2R) });
    rec(0, 0);
    let maxSteer = 0;
    const maxArt = new Array(n - 1).fill(0);
    const said = { steer: false, art: new Array(n - 1).fill(false), hitch: false };
    for (let k = 1; k < walk2.length; k++) {
      const A = walk2[k - 1], B2 = walk2[k];
      let steer = 0;
      const prev0 = __spreadValues({}, units[0]);
      if (mode === "forward") {
        const r0 = tractrix(units[0], A, B2, U3[0].L);
        const th0 = Math.atan2(B2.y - r0.y, B2.x - r0.x);
        let hOld = null, hNew = null;
        const before = units.map((u4) => __spreadValues({}, u4));
        units[0] = __spreadProps(__spreadValues({}, r0), { th: th0 });
        for (let i = 1; i < n; i++) {
          const c = U3[i].hitch, p = before[i - 1], q = units[i - 1];
          hOld = { x: p.x - c * Math.cos(p.th), y: p.y - c * Math.sin(p.th) };
          hNew = { x: q.x - c * Math.cos(q.th), y: q.y - c * Math.sin(q.th) };
          const r = tractrix(before[i], hOld, hNew, U3[i].L);
          units[i] = __spreadProps(__spreadValues({}, r), { th: Math.atan2(hNew.y - r.y, hNew.x - r.x) });
        }
      } else {
        const before = units.map((u4) => __spreadValues({}, u4));
        units[n - 1] = { x: B2.x, y: B2.y, th: B2.dir + Math.PI };
        for (let i = n - 1; i > 0; i--) {
          const L = U3[i].L, c = U3[i].hitch, p = before[i], q = units[i];
          const hOld = { x: p.x + L * Math.cos(p.th), y: p.y + L * Math.sin(p.th) }, hNew = { x: q.x + L * Math.cos(q.th), y: q.y + L * Math.sin(q.th) };
          let r, th;
          if (c < -1e-6 && !said.hitch) {
            problems.push({ kind: "hitch", unit: i, s: B2.s, value: c, limit: 0 });
            said.hitch = true;
          }
          if (c < 1e-6) {
            r = hNew;
            th = Math.hypot(hNew.x - hOld.x, hNew.y - hOld.y) > 1e-12 ? Math.atan2(hOld.y - hNew.y, hOld.x - hNew.x) : before[i - 1].th;
          } else {
            r = tractrix(before[i - 1], hOld, hNew, c);
            th = Math.atan2(r.y - hNew.y, r.x - hNew.x);
          }
          units[i - 1] = __spreadProps(__spreadValues({}, r), { th });
        }
      }
      {
        const q = units[0], dl = Math.hypot(q.x - prev0.x, q.y - prev0.y), along = (q.x - prev0.x) * Math.cos(q.th) + (q.y - prev0.y) * Math.sin(q.th);
        if (dl > 1e-12) steer = Math.atan(U3[0].L * angDiff(q.th, prev0.th) / (along < 0 ? -dl : dl));
      }
      const sd = Math.abs(steer) / D2R;
      if (sd > maxSteer) maxSteer = sd;
      if (sd > v2.maxSteer + 1e-9 && !said.steer) {
        problems.push({ kind: "steer", s: B2.s, value: sd, limit: v2.maxSteer });
        said.steer = true;
      }
      rec(B2.s, steer);
      const fr = frames[frames.length - 1];
      fr.art.forEach((a, i) => {
        const x = Math.abs(a);
        if (x > maxArt[i]) maxArt[i] = x;
        if (x > U3[i + 1].maxArt + 1e-9 && !said.art[i]) {
          problems.push({ kind: "articulation", unit: i + 1, s: B2.s, value: x, limit: U3[i + 1].maxArt });
          said.art[i] = true;
        }
      });
    }
    const wheels = [], corners = [];
    for (let i = 0; i < n; i++) {
      const u4 = U3[i], axles = i === 0 ? [0, u4.L] : [0];
      for (const ax of axles) for (const side of [-1, 1]) wheels.push(frames.map((f) => {
        const q = f.units[i], c = Math.cos(q.th), sn = Math.sin(q.th);
        return { x: q.x + ax * c - side * (u4.track / 2) * sn, y: q.y + ax * sn + side * (u4.track / 2) * c };
      }));
      for (let k = 0; k < 4; k++) corners.push(frames.map((f) => bodyOutline(v2, f, i)[k]));
    }
    return { frames, wheels, corners, maxSteer, maxArt, problems, length: total, mode };
  }
  function bodyOutline(v2, frame, i) {
    const u4 = unitDims(v2)[i], q = frame.units[i], c = Math.cos(q.th), s = Math.sin(q.th);
    const back = -u4.rear, fwd = i === 0 ? u4.L + u4.front : u4.L + u4.front;
    return [[back, -u4.width / 2], [fwd, -u4.width / 2], [fwd, u4.width / 2], [back, u4.width / 2]].map(([a, b]) => ({ x: q.x + a * c - b * s, y: q.y + a * s + b * c }));
  }
  function envelope(sim, v2, opts = {}) {
    if (!opts.grid) {
      if (!sim.frames.length) return { loops: [], area: 0, cell: 0, cells: 0 };
      const n = 1 + v2.trailers.length, polys = [];
      for (const f of sim.frames) for (let i = 0; i < n; i++) polys.push(bodyOutline(v2, f, i));
      return sweptEnvelope(polys, { cell: opts.cell || null, tol: opts.tol || null });
    }
    return envelopeGrid(sim, v2, opts);
  }
  function envelopeGrid(sim, v2, { cell = null, maxCells = 4e6 } = {}) {
    if (!sim.frames.length) return { loops: [], area: 0, cell: 0, cells: 0 };
    const n = 1 + v2.trailers.length;
    const polys = [];
    for (const f of sim.frames) for (let i = 0; i < n; i++) polys.push(bodyOutline(v2, f, i));
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const P4 of polys) for (const p of P4) {
      minX = Math.min(minX, p.x);
      minY = Math.min(minY, p.y);
      maxX = Math.max(maxX, p.x);
      maxY = Math.max(maxY, p.y);
    }
    let h = cell > 0 ? cell : Math.min(v2.width, ...v2.trailers.map((tr) => tr.width)) / 40;
    while (((maxX - minX) / h + 3) * ((maxY - minY) / h + 3) > maxCells) h *= 1.5;
    const W = Math.ceil((maxX - minX) / h) + 3, H = Math.ceil((maxY - minY) / h) + 3, x0 = minX - h, y0 = minY - h;
    const g = new Uint8Array(W * H);
    for (const P4 of polys) {
      let a = Infinity, b = -Infinity;
      for (const p of P4) {
        a = Math.min(a, p.y);
        b = Math.max(b, p.y);
      }
      const j0 = Math.max(0, Math.ceil((a - y0) / h - 0.5)), j1 = Math.min(H - 1, Math.floor((b - y0) / h - 0.5));
      for (let j = j0; j <= j1; j++) {
        const yc = y0 + (j + 0.5) * h, xs = [];
        for (let k = 0; k < 4; k++) {
          const p = P4[k], q = P4[(k + 1) % 4];
          if (p.y <= yc !== q.y <= yc) xs.push(p.x + (yc - p.y) * (q.x - p.x) / (q.y - p.y));
        }
        if (xs.length < 2) continue;
        xs.sort((m, o) => m - o);
        const i0 = Math.max(0, Math.ceil((xs[0] - x0) / h - 0.5)), i1 = Math.min(W - 1, Math.floor((xs[xs.length - 1] - x0) / h - 0.5));
        for (let i = i0; i <= i1; i++) g[j * W + i] = 1;
      }
    }
    let cells = 0;
    for (let i = 0; i < g.length; i++) cells += g[i];
    const loops = traceLoops(g, W, H).map((L) => simplify2(L.map(([i, j]) => ({ x: x0 + i * h, y: y0 + j * h })), h * 0.5));
    return { loops, area: cells * h * h, cell: h, cells };
  }
  function traceLoops(g, W, H) {
    const at = (i, j) => i >= 0 && j >= 0 && i < W && j < H ? g[j * W + i] : 0;
    const out = /* @__PURE__ */ new Map();
    const add = (a, b) => {
      const k = a[0] * (H + 1) + a[1];
      if (!out.has(k)) out.set(k, []);
      out.get(k).push(b);
    };
    for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {
      if (!at(i, j)) continue;
      if (!at(i, j - 1)) add([i, j], [i + 1, j]);
      if (!at(i + 1, j)) add([i + 1, j], [i + 1, j + 1]);
      if (!at(i, j + 1)) add([i + 1, j + 1], [i, j + 1]);
      if (!at(i - 1, j)) add([i, j + 1], [i, j]);
    }
    const loops = [];
    for (const [k0, list2] of out) {
      while (list2.length) {
        const start = [Math.floor(k0 / (H + 1)), k0 % (H + 1)], loop = [start];
        let cur = list2.pop(), prev2 = start;
        while (!(cur[0] === start[0] && cur[1] === start[1])) {
          loop.push(cur);
          const l2 = out.get(cur[0] * (H + 1) + cur[1]);
          if (!l2 || !l2.length) break;
          let pick = 0;
          if (l2.length > 1) {
            const dx = cur[0] - prev2[0], dy = cur[1] - prev2[1];
            pick = l2.findIndex((q) => (q[0] - cur[0]) * -dy + (q[1] - cur[1]) * dx > 0);
            if (pick < 0) pick = 0;
          }
          prev2 = cur;
          cur = l2.splice(pick, 1)[0];
        }
        if (loop.length >= 4) loops.push(loop);
      }
    }
    return loops;
  }
  function simplify2(P4, tol) {
    if (P4.length < 8) return P4;
    const keep = new Uint8Array(P4.length);
    let a = 0, b = 0, best = -1;
    for (let i = 0; i < P4.length; i++) {
      const d = __pow(P4[i].x - P4[0].x, 2) + __pow(P4[i].y - P4[0].y, 2);
      if (d > best) {
        best = d;
        b = i;
      }
    }
    keep[a] = keep[b] = 1;
    const stack = [[a, b], [b, P4.length]];
    while (stack.length) {
      const [i, j] = stack.pop();
      const p = P4[i], q = P4[j % P4.length], dx = q.x - p.x, dy = q.y - p.y, L = Math.hypot(dx, dy) || 1;
      let far = -1, fd = tol;
      for (let k = i + 1; k < j; k++) {
        const d = Math.abs((P4[k].x - p.x) * dy - (P4[k].y - p.y) * dx) / L;
        if (d > fd) {
          fd = d;
          far = k;
        }
      }
      if (far >= 0) {
        keep[far] = 1;
        stack.push([i, far], [far, j]);
      }
    }
    return P4.filter((_, i) => keep[i]);
  }
  function alignmentPath(al) {
    var _a;
    if (!((_a = al == null ? void 0 : al.elements) == null ? void 0 : _a.length)) return [];
    const out = [];
    for (const e2 of al.pieces()) {
      out.push(e2.type === "arc" ? { x: e2.p0.x, y: e2.p0.y, b: (e2.ccw ? 1 : -1) * Math.tan(e2.delta / 4) } : { x: e2.p0.x, y: e2.p0.y });
    }
    const e = al.pieces()[al.pieces().length - 1];
    out.push({ x: e.p1.x, y: e.p1.y });
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/offset-alignment.js
  var fin13 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var GX2 = [-0.9602898564975363, -0.7966664774136267, -0.525532409916329, -0.1834346424956498, 0.1834346424956498, 0.525532409916329, 0.7966664774136267, 0.9602898564975363];
  var GW2 = [0.1012285362903763, 0.2223810344533745, 0.3137066458778873, 0.362683783378362, 0.362683783378362, 0.3137066458778873, 0.2223810344533745, 0.1012285362903763];
  function gauss2(f, a, b, panels = 8) {
    let s = 0;
    const h = (b - a) / panels;
    for (let p = 0; p < panels; p++) {
      const m = a + h * (p + 0.5);
      for (let k = 0; k < 8; k++) s += GW2[k] * f(m + h / 2 * GX2[k]);
    }
    return s * h / 2;
  }
  function kappaEl(al, e, psta) {
    var _a;
    if (!e || e.type === "line") return 0;
    if (e.type === "arc") return (e.ccw ? 1 : -1) / e.r;
    const sg = e.ccw ? 1 : -1, s = Math.min(e.len, Math.max(0, psta - e.sta));
    if (e.io === "cs") return e.k1 + (e.k2 - e.k1) * s / e.len;
    if (e.tr === "cubic") {
      const h = e.len * 1e-4, c = Math.min(e.len - h, Math.max(h, s));
      return (al.pointAt(e.sta + c + h).dir - al.pointAt(e.sta + c - h).dir) / (2 * h);
    }
    const Ls = (_a = e.Lp) != null ? _a : e.Ls, u4 = e.io === "in" ? s / Ls : (e.len - s) / Ls;
    return sg * transitionShape(e.tr).f(Math.min(1, Math.max(0, u4))) / e.r;
  }
  function expand(hz, errors) {
    const E = [];
    hz.forEach((q, i) => {
      if (i > 0 && q.widen > 0) {
        E.push({ s: q.sta, o: hz[i - 1].off, tr: "taper" });
        E.push({ s: q.sta + q.widen, o: q.off, tr: q.tr || "taper" });
      } else E.push({ s: q.sta, o: q.off, tr: i === 0 ? "taper" : q.tr || "taper" });
    });
    const out = [];
    for (const e of E) {
      const last = out[out.length - 1];
      if (last && e.s < last.s - 1e-9) {
        errors.push(t("oa.err.order", { sta: last.s }));
        continue;
      }
      if (last && e.s - last.s < 1e-9) {
        if (Math.abs(e.o - last.o) > 1e-12) errors.push(t("oa.err.same", { sta: last.s }));
        continue;
      }
      out.push(e);
    }
    return out;
  }
  var OffsetAlignment = class {
    constructor(rec, al, prof) {
      this.rec = rec;
      this.id = rec.id;
      this.name = rec.name;
      this.parent = rec.parent;
      this.errors = [];
      this.al = al;
      this.pp = prof && prof.ok ? prof : null;
      this.pieces = [];
      this.length = 0;
      this.S0 = 0;
      this.S1 = 0;
      this.start = 0;
      this.end = 0;
      this.E = [];
      this.slopes = [];
      this.zs = [];
      this.own = null;
      this._al = null;
      if (!al || !al.ok) {
        this.errors.push(t("oa.err.parent"));
        return;
      }
      const E = this.E = expand(rec.hz, this.errors);
      if (!E.length) {
        this.errors.push(t("oa.err.none"));
        return;
      }
      this.S0 = Math.max(al.start, fin13(rec.from) ? rec.from : al.start);
      this.S1 = Math.min(al.end, fin13(rec.to) ? rec.to : al.end);
      if (!(this.S1 - this.S0 > 1e-9)) {
        this.errors.push(t("oa.err.range"));
        return;
      }
      this.slopes = (rec.vt || []).filter((q) => fin13(q.slope));
      this.zs = (rec.vt || []).filter((q) => fin13(q.z));
      if (this.zs.length === 1) this.errors.push(t("oa.err.onez"));
      for (let i = 1; i < this.zs.length; i++) if (this.zs[i].sta - this.zs[i - 1].sta < 1e-6) this.errors.push(t("oa.err.zsame", { sta: this.zs[i].sta }));
      for (let i = 1; i < this.slopes.length; i++) if (this.slopes[i].sta - this.slopes[i - 1].sta < 1e-9) this.errors.push(t("oa.err.slopesame", { sta: this.slopes[i].sta }));
      if (this.zs.length >= 2 && !this.errors.length) {
        this.own = buildProfile(this.zs.map((q) => ({ sta: q.sta, z: q.z, L: q.L || 0 })));
        if (!this.own.ok) {
          this.errors.push(...this.own.errors);
          this.own = null;
        }
      }
      if (this.errors.length) return;
      this._build();
    }
    get ok() {
      return !this.errors.length && this.pieces.length > 0;
    }
    // the offset and its slope at a parent station (the entries' own rule)
    _seg(s) {
      const E = this.E;
      if (s <= E[0].s || E.length === 1) return { o0: E[0].o, o1: E[0].o, s0: E[0].s, s1: E[0].s, tr: "taper", flat: true };
      if (s >= E[E.length - 1].s) return { o0: E[E.length - 1].o, o1: E[E.length - 1].o, s0: E[E.length - 1].s, s1: E[E.length - 1].s, tr: "taper", flat: true };
      let lo = 0, hi = E.length - 1;
      while (hi - lo > 1) {
        const m = lo + hi >> 1;
        if (E[m].s <= s) lo = m;
        else hi = m;
      }
      return { o0: E[lo].o, o1: E[hi].o, s0: E[lo].s, s1: E[hi].s, tr: E[hi].tr, flat: false };
    }
    /** [offset, d offset / d station] */
    _off(s, g = this._seg(s)) {
      if (g.flat || g.o0 === g.o1) return [g.o0, 0];
      const L = g.s1 - g.s0, u4 = Math.min(1, Math.max(0, (s - g.s0) / L)), d = g.o1 - g.o0;
      if (g.tr === "curve") return [g.o0 + d * u4 * u4 * (3 - 2 * u4), d * 6 * u4 * (1 - u4) / L];
      return [g.o0 + d * u4, d / L];
    }
    /** The signed offset from the parent at parent station `psta` (right +). A 'straight' run is the chord, so this is the chord's distance from the parent there. */
    offsetAt(psta) {
      const g = this._seg(psta);
      if (g.tr === "straight" && !g.flat) {
        const q = this._chordAt(g, psta);
        return this._asOffset(q.x, q.y, psta);
      }
      return this._off(psta, g)[0];
    }
    _asOffset(x, y, psta) {
      const p = this.al.pointAt(psta);
      return (x - p.x) * Math.sin(p.dir) - (y - p.y) * Math.cos(p.dir);
    }
    _chordAt(g, psta) {
      const k = g._k || (g._k = (() => {
        const a = this.al.pointAt(g.s0), b = this.al.pointAt(g.s1);
        const q0 = { x: a.x + g.o0 * Math.sin(a.dir), y: a.y - g.o0 * Math.cos(a.dir) }, q1 = { x: b.x + g.o1 * Math.sin(b.dir), y: b.y - g.o1 * Math.cos(b.dir) };
        return { q0, q1, len: Math.hypot(q1.x - q0.x, q1.y - q0.y), dir: Math.atan2(q1.y - q0.y, q1.x - q0.x) };
      })());
      const u4 = (psta - g.s0) / (g.s1 - g.s0);
      return { x: k.q0.x + (k.q1.x - k.q0.x) * u4, y: k.q0.y + (k.q1.y - k.q0.y) * u4, dir: k.dir, speed: k.len / (g.s1 - g.s0) };
    }
    _build() {
      const al = this.al, E = this.E, S0 = this.S0, S1 = this.S1;
      const cuts = [];
      for (const e of al.elements) {
        const b = e.sta + e.len;
        if (b > S0 + 1e-9 && b < S1 - 1e-9) cuts.push(b);
      }
      const segs = [];
      segs.push({ a: -Infinity, b: E[0].s, g: { o0: E[0].o, o1: E[0].o, s0: E[0].s, s1: E[0].s, tr: "taper", flat: true } });
      for (let i = 0; i + 1 < E.length; i++) segs.push({ a: E[i].s, b: E[i + 1].s, g: { o0: E[i].o, o1: E[i + 1].o, s0: E[i].s, s1: E[i + 1].s, tr: E[i + 1].tr, flat: false } });
      const L = E[E.length - 1];
      segs.push({ a: L.s, b: Infinity, g: { o0: L.o, o1: L.o, s0: L.s, s1: L.s, tr: "taper", flat: true } });
      const pieces = [];
      for (const sg of segs) {
        const a = Math.max(sg.a, S0), b = Math.min(sg.b, S1);
        if (!(b - a > 1e-9)) continue;
        if (sg.g.tr === "straight" && !sg.g.flat) {
          pieces.push({ a, b, kind: "chord", g: sg.g });
          continue;
        }
        const br = [a, ...cuts.filter((c) => c > a + 1e-9 && c < b - 1e-9), b];
        for (let i = 0; i + 1 < br.length; i++) pieces.push({ a: br[i], b: br[i + 1], kind: "off", g: sg.g, el: al.elementAt((br[i] + br[i + 1]) / 2) });
      }
      let cum = 0, minF = Infinity, minAt = 0;
      for (const p of pieces) {
        p.cum0 = cum;
        if (p.kind === "chord") {
          p.speed = this._chordAt(p.g, (p.a + p.b) / 2).speed;
          p.len = p.speed * (p.b - p.a);
        } else {
          const k0 = kappaEl(al, p.el, (p.a + p.b) / 2), oa0 = this._off((p.a + p.b) / 2, p.g)[1];
          p.constSpeed = p.el.type === "line" || p.el.type === "arc" ? p.g.flat || p.g.o0 === p.g.o1 || k0 === 0 && p.g.tr !== "curve" : false;
          if (p.constSpeed) p.speed = Math.hypot(1 + k0 * this._off((p.a + p.b) / 2, p.g)[0], oa0);
          p.len = p.constSpeed ? p.speed * (p.b - p.a) : gauss2((x) => this._speed(p, x), p.a, p.b, 8);
          for (let k = 0; k <= 16; k++) {
            const x = p.a + (p.b - p.a) * k / 16, f = 1 + kappaEl(al, p.el, x) * this._off(x, p.g)[0];
            if (f < minF) {
              minF = f;
              minAt = x;
            }
          }
        }
        cum += p.len;
      }
      if (minF <= 1e-9) {
        this.errors.push(t("oa.err.inside", { sta: Number(minAt.toFixed(3)) }));
        return;
      }
      this.pieces = pieces;
      this.length = cum;
      this.start = fin13(this.rec.start) ? this.rec.start : S0;
      this.end = this.start + cum;
    }
    _speed(p, x) {
      const [o, d] = this._off(x, p.g);
      return Math.hypot(1 + kappaEl(this.al, p.el, x) * o, d);
    }
    _pieceAt(psta) {
      const P4 = this.pieces;
      if (psta <= P4[0].a) return P4[0];
      for (let i = 0; i < P4.length; i++) if (psta <= P4[i].b + 1e-12) return P4[i];
      return P4[P4.length - 1];
    }
    /** Own station of parent station `psta` (clamped to the range). */
    stationOfParent(psta) {
      if (!this.ok) return null;
      const x = Math.min(this.S1, Math.max(this.S0, psta)), p = this._pieceAt(x);
      return this.start + p.cum0 + (p.speed !== void 0 && (p.constSpeed || p.kind === "chord") ? p.speed * (x - p.a) : gauss2((q) => this._speed(p, q), p.a, x, 8));
    }
    /** The parent station that is at own station `sta` (solved to 1e-13 of the length). */
    parentStationOf(sta) {
      if (!this.ok) return null;
      const d = Math.min(this.length, Math.max(0, sta - this.start));
      let p = this.pieces[this.pieces.length - 1];
      for (const q of this.pieces) if (d <= q.cum0 + q.len + 1e-12) {
        p = q;
        break;
      }
      const want = d - p.cum0;
      if (p.constSpeed || p.kind === "chord") return p.a + want / p.speed;
      let x = p.a + want / p.len * (p.b - p.a), lo = p.a, hi = p.b;
      for (let i = 0; i < 60; i++) {
        const f = gauss2((q) => this._speed(p, q), p.a, x, 8) - want;
        if (Math.abs(f) < 1e-13 * Math.max(1, p.len)) break;
        if (f > 0) hi = x;
        else lo = x;
        const nx = x - f / this._speed(p, x);
        x = nx > lo && nx < hi ? nx : (lo + hi) / 2;
      }
      return x;
    }
    _geom(p, psta) {
      if (p.kind === "chord") {
        const q = this._chordAt(p.g, psta);
        return { x: q.x, y: q.y, dir: q.dir, off: this._asOffset(q.x, q.y, psta) };
      }
      const [o, d] = this._off(psta, p.g), P4 = this.al.pointAt(psta), k = kappaEl(this.al, p.el, psta);
      return { x: P4.x + o * Math.sin(P4.dir), y: P4.y - o * Math.cos(P4.dir), dir: P4.dir - Math.atan2(d, 1 + k * o), off: o };
    }
    /** At parent station `psta` (the stations of the tables): the point, direction, own station, offset from the parent, elevation and cross slope. */
    atParentStation(psta) {
      if (!this.ok) return null;
      const x = Math.min(this.S1, Math.max(this.S0, psta)), g = this._geom(this._pieceAt(x), x);
      return { x: g.x, y: g.y, dir: g.dir, sta: this.stationOfParent(x), psta: x, off: g.off, z: this.elevationAtParent(x), slope: this.slopeAtParent(x), outside: psta < this.S0 - 1e-9 || psta > this.S1 + 1e-9 };
    }
    /** At own station `sta`: { x, y, dir, psta, off (from the parent), z }. */
    pointAt(sta) {
      if (!this.ok) return null;
      const ps = this.parentStationOf(sta), g = this._geom(this._pieceAt(ps), ps);
      return { x: g.x, y: g.y, dir: g.dir, psta: ps, off: g.off, z: this.elevationAtParent(ps) };
    }
    // ---- profile
    slopeAtParent(psta) {
      if (this.zs.length >= 2 && this.own && psta >= this.zs[0].sta - 1e-9 && psta <= this.zs[this.zs.length - 1].sta + 1e-9) {
        const z = this.own.elevationAt(psta), pz = this.pp ? this.pp.elevationAt(psta) : null, o = this.offsetAt(psta);
        return z === null || pz === null || Math.abs(o) < 1e-12 ? null : (z - pz) / o;
      }
      const S = this.slopes;
      if (!S.length) return 0;
      if (psta <= S[0].sta) return S[0].slope;
      if (psta >= S[S.length - 1].sta) return S[S.length - 1].slope;
      let i = 0;
      while (S[i + 1].sta < psta) i++;
      const a = S[i], b = S[i + 1];
      return a.slope + (b.slope - a.slope) * (psta - a.sta) / (b.sta - a.sta);
    }
    /** Elevation at a parent station: its own profile where the elevation entries cover it, else the parent's profile + slope × offset. */
    elevationAtParent(psta) {
      if (!this.ok) return null;
      if (this.zs.length >= 2 && this.own && psta >= this.zs[0].sta - 1e-9 && psta <= this.zs[this.zs.length - 1].sta + 1e-9) return this.own.elevationAt(psta);
      const pz = this.pp ? this.pp.elevationAt(psta) : null;
      if (pz === null || pz === void 0) return null;
      const s = this.slopeAtParent(psta);
      return s === null ? null : pz + s * this.offsetAt(psta);
    }
    elevationAt(sta) {
      const ps = this.ok ? this.parentStationOf(sta) : null;
      return ps === null ? null : this.elevationAtParent(ps);
    }
    // ---- plan
    /** [{ x, y, sta }] with arcs as chords no longer than maxSeg and no more turn than maxTurn (radians) apiece. */
    polyline(maxSeg = Infinity, maxTurn = Math.PI / 360) {
      if (!this.ok) return [];
      const out = [];
      for (const p of this.pieces) {
        const a = this._geom(p, p.a), b = this._geom(p, p.b);
        if (!out.length) out.push({ x: a.x, y: a.y, sta: this.start + p.cum0 });
        let n = 1;
        if (p.kind !== "chord") {
          const m = this._geom(p, (p.a + p.b) / 2), turn = Math.abs(angDiff2(m.dir, a.dir)) + Math.abs(angDiff2(b.dir, m.dir));
          n = Math.max(1, Math.ceil(turn / maxTurn), Number.isFinite(maxSeg) ? Math.ceil(p.len / maxSeg) : 1);
        } else if (Number.isFinite(maxSeg)) n = Math.max(1, Math.ceil(p.len / maxSeg));
        for (let k = 1; k <= n; k++) {
          const x = p.a + (p.b - p.a) * k / n, g = k === n ? b : this._geom(p, x);
          out.push({ x: g.x, y: g.y, sta: this.start + p.cum0 + (k === n ? p.len : p.constSpeed || p.kind === "chord" ? p.speed * (x - p.a) : gauss2((q) => this._speed(p, q), p.a, x, 8)) });
        }
      }
      return out;
    }
    /**
     * An Alignment (alignment.js) of the same line for everything that draws or samples an alignment: a constant offset round a line or
     * arc parent is the exact line or concentric arc; everything else is chords of no more than 1/2880 radian of turn (a chord's sag
     * is under 2e-5 of the radius), each as long as the exact length of its piece so the stations stay the exact ones.
     */
    toAlignment() {
      var _a;
      if (this._al) return this._al;
      if (!this.ok) return this._al = new Alignment([], this.start, this.errors.length ? this.errors : [t("oa.err.parent")]);
      const els = [];
      for (const p of this.pieces) {
        const sta = this.start + p.cum0;
        if (p.kind === "off" && p.g.o0 === p.g.o1 && (p.el.type === "line" || p.el.type === "arc")) {
          const a2 = this._geom(p, p.a), b2 = this._geom(p, p.b);
          if (p.el.type === "line") {
            els.push({ type: "line", p0: { x: a2.x, y: a2.y }, p1: { x: b2.x, y: b2.y }, dir: a2.dir, sta, len: p.len });
            continue;
          }
          const e = p.el, o = p.g.o0, r = e.ccw ? e.r + o : e.r - o, c = e.c, a0 = Math.atan2(a2.y - c.y, a2.x - c.x), delta = p.len / r;
          els.push({ type: "arc", p0: { x: a2.x, y: a2.y }, p1: { x: b2.x, y: b2.y }, c, r, ccw: e.ccw, delta, a0, sta, len: p.len, pi: { x: a2.x, y: a2.y }, piIndex: e.piIndex, T: r * Math.tan(delta / 2), E: r * (1 / Math.cos(delta / 2) - 1), M: r * (1 - Math.cos(delta / 2)), chord: 2 * r * Math.sin(delta / 2), dirIn: a2.dir, dirOut: b2.dir });
          continue;
        }
        const a = this._geom(p, p.a), b = this._geom(p, p.b);
        if (p.kind === "chord" || ((_a = p.el) == null ? void 0 : _a.type) === "line" && p.g.tr !== "curve") {
          els.push({ type: "line", p0: { x: a.x, y: a.y }, p1: { x: b.x, y: b.y }, dir: Math.atan2(b.y - a.y, b.x - a.x), sta, len: p.len });
          continue;
        }
        const m = this._geom(p, (p.a + p.b) / 2), turn = Math.abs(angDiff2(m.dir, a.dir)) + Math.abs(angDiff2(b.dir, m.dir)), n = Math.max(1, Math.ceil(turn / (Math.PI / 2880)));
        let q = a, cs = sta;
        for (let k = 1; k <= n; k++) {
          const x = p.a + (p.b - p.a) * k / n, g = k === n ? b : this._geom(p, x), end = k === n ? sta + p.len : sta + (p.constSpeed ? p.speed * (x - p.a) : gauss2((z) => this._speed(p, z), p.a, x, 8));
          els.push({ type: "line", p0: { x: q.x, y: q.y }, p1: { x: g.x, y: g.y }, dir: Math.atan2(g.y - q.y, g.x - q.x), sta: cs, len: end - cs });
          q = g;
          cs = end;
        }
      }
      const al = new Alignment(els, this.start, [], []);
      al.curves = [];
      al.offset = true;
      return this._al = al;
    }
    /** The nearest place on the offset line to (x, y). */
    stationOffsetAt(x, y) {
      if (!this.ok) return null;
      const r = this.toAlignment().stationOffset(x, y);
      if (!r) return null;
      const h = Math.max(this.length * 1e-3, 1e-6), f = (s2) => {
        const g2 = this.pointAt(s2);
        return (g2.x - x) * Math.cos(g2.dir) + (g2.y - y) * Math.sin(g2.dir);
      };
      let lo = Math.max(this.start, r.sta - h), hi = Math.min(this.end, r.sta + h), s = r.sta;
      if (f(lo) < 0 && f(hi) > 0) {
        for (let i = 0; i < 80; i++) {
          s = (lo + hi) / 2;
          if (f(s) < 0) lo = s;
          else hi = s;
        }
        s = (lo + hi) / 2;
      }
      const g = this.pointAt(s), parentOff = this._asOffset(x, y, g.psta);
      const off = (x - g.x) * Math.sin(g.dir) - (y - g.y) * Math.cos(g.dir);
      const along = (x - g.x) * Math.cos(g.dir) + (y - g.y) * Math.sin(g.dir);
      return { sta: s, psta: g.psta, off, parentOff, x: g.x, y: g.y, dir: g.dir, z: g.z, dist: Math.hypot(x - g.x, y - g.y), outside: s <= this.start + 1e-9 && along < -1e-9 || s >= this.end - 1e-9 && along > 1e-9 };
    }
    /** The stations the tables name (parent stations), with the parent's own range ends. */
    keyStations() {
      if (!this.ok) return [];
      const s = /* @__PURE__ */ new Set([this.S0, this.S1]);
      for (const q of this.E) if (q.s > this.S0 && q.s < this.S1) s.add(q.s);
      for (const q of this.rec.vt || []) if (q.sta > this.S0 && q.sta < this.S1) s.add(q.sta);
      return [...s].sort((a, b) => a - b).map((psta) => ({ psta, sta: this.stationOfParent(psta) }));
    }
    /** Stations to draw a profile at: every key station, every `step` of parent station, and along each own vertical curve. */
    profileSamples(step = 0) {
      if (!this.ok) return [];
      const st = step > 0 ? step : Math.max((this.S1 - this.S0) / 200, 1e-3), s = new Set(this.keyStations().map((q) => q.psta));
      for (let x = this.S0; x < this.S1; x += st) s.add(Number(x.toFixed(9)));
      if (this.own) for (const c of this.own.curves) for (let k = 0; k <= 16; k++) {
        const x = c.bvc + c.L * k / 16;
        if (x > this.S0 && x < this.S1) s.add(x);
      }
      return [...s].sort((a, b) => a - b).map((psta) => ({ psta, sta: this.stationOfParent(psta), z: this.elevationAtParent(psta) }));
    }
    /** A Profile (profile.js) of the samples with a z, as grade breaks: for the profile view and for sampling. Null when the parent has no profile. */
    toProfile() {
      if (this._prof !== void 0) return this._prof;
      const pts = this.profileSamples().filter((q) => q.z !== null).map((q) => ({ sta: q.sta, z: q.z, L: 0 }));
      return this._prof = pts.length >= 2 ? buildProfile(pts) : null;
    }
    facts() {
      if (!this.ok) return null;
      const offs = this.keyStations().map((q) => this.offsetAt(q.psta));
      return { length: this.length, start: this.start, end: this.end, S0: this.S0, S1: this.S1, minOff: Math.min(...offs), maxOff: Math.max(...offs), parentLength: this.S1 - this.S0, hasProfile: this.elevationAtParent((this.S0 + this.S1) / 2) !== null };
    }
  };
  var angDiff2 = (a, b) => {
    let d = a - b;
    while (d > Math.PI) d -= 2 * Math.PI;
    while (d < -Math.PI) d += 2 * Math.PI;
    return d;
  };
  function buildOffsetAlignment(rec, parentAl, parentProf) {
    return new OffsetAlignment(rec, parentAl, parentProf);
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/staking.js
  var EPS = 1e-9;
  var fin14 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  function stakeStations(al, { from = al.start, to = al.end, step = 50, keys = true } = {}) {
    const a = Math.max(al.start, Math.min(from, to)), b = Math.min(al.end, Math.max(from, to));
    const set = /* @__PURE__ */ new Set([a, b]);
    if (step > 0) for (let k = Math.ceil((a - EPS) / step); k * step <= b + EPS; k++) set.add(Math.min(b, Math.max(a, k * step)));
    if (keys) {
      for (const e of al.elements || []) for (const s of [e.sta, e.sta + e.len]) if (s > a + EPS && s < b - EPS) set.add(s);
    }
    return [...set].sort((x, y) => x - y).filter((s, i, arr) => i === 0 || s - arr[i - 1] > 1e-6);
  }
  function place(al, sta, off) {
    const p = al.pointAt(sta);
    return { x: p.x + off * Math.sin(p.dir), y: p.y - off * Math.cos(p.dir) };
  }
  function stakeRows(al, { stations: stations2, offsets = [0], design = () => null, ground: ground2 = () => null, first = 1, prefix = "" }) {
    const rows = [];
    let n = first;
    for (const sta of stations2) for (const off of offsets) {
      const { x, y } = place(al, sta, off);
      const d = design(sta, off, x, y), g = ground2(x, y);
      rows.push({ id: prefix + n++, sta, off, x, y, design: fin14(d) ? d : null, ground: fin14(g) ? g : null, cf: fin14(d) && fin14(g) ? g - d : null });
    }
    return rows;
  }
  function pointRows(al, points, { design = () => null, ground: ground2 = null } = {}) {
    const rows = [];
    let outside = 0;
    for (const p of points) {
      const so = al.stationOffset(p.x, p.y);
      if (!so || so.outside) {
        outside++;
        continue;
      }
      const d = design(so.sta, so.off, p.x, p.y), g = fin14(p.z) ? p.z : ground2 ? ground2(p.x, p.y) : null;
      rows.push({ id: p.n, sta: so.sta, off: so.off, x: p.x, y: p.y, design: fin14(d) ? d : null, ground: fin14(g) ? g : null, cf: fin14(d) && fin14(g) ? g - d : null });
    }
    rows.sort((a, b) => a.sta - b.sta || a.off - b.off);
    return { rows, outside };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/route.js
  var Heap = class {
    constructor() {
      this.k = [];
      this.v = [];
    }
    get size() {
      return this.k.length;
    }
    push(key, val) {
      const K3 = this.k, V = this.v;
      let i = K3.length;
      K3.push(key);
      V.push(val);
      while (i > 0) {
        const p = i - 1 >> 1;
        if (K3[p] <= key) break;
        K3[i] = K3[p];
        V[i] = V[p];
        i = p;
      }
      K3[i] = key;
      V[i] = val;
    }
    pop() {
      const K3 = this.k, V = this.v, rv = V[0], lk = K3.pop(), lv = V.pop(), n = K3.length;
      if (n) {
        let i = 0;
        for (; ; ) {
          let c = 2 * i + 1;
          if (c >= n) break;
          if (c + 1 < n && K3[c + 1] < K3[c]) c++;
          if (K3[c] >= lk) break;
          K3[i] = K3[c];
          V[i] = V[c];
          i = c;
        }
        K3[i] = lk;
        V[i] = lv;
      }
      return rv;
    }
  };
  var gcd = (a, b) => b ? gcd(b, a % b) : Math.abs(a);
  var inPoly = (poly, x, y) => pointInPolygon(x, y, poly);
  function directions(K3) {
    const out = [];
    for (let dy = -K3; dy <= K3; dy++) for (let dx = -K3; dx <= K3; dx++) if ((dx || dy) && gcd(dx, dy) === 1) out.push({ dx, dy, a: Math.atan2(dy, dx), n: Math.hypot(dx, dy) });
    out.sort((p, q) => p.a - q.a);
    return out;
  }
  function findRoute(ground2, from, to, opts = {}) {
    var _a, _b, _c, _d, _e, _f, _g, _h;
    const o = {
      maxGrade: (_a = opts.maxGrade) != null ? _a : 0.08,
      minRadius: (_b = opts.minRadius) != null ? _b : 0,
      width: (_c = opts.width) != null ? _c : 0,
      sideSlope: (_d = opts.sideSlope) != null ? _d : 3,
      unitCost: (_e = opts.unitCost) != null ? _e : 1,
      earthCost: (_f = opts.earthCost) != null ? _f : 0,
      gradeWeight: (_g = opts.gradeWeight) != null ? _g : 1,
      maxStates: (_h = opts.maxStates) != null ? _h : 8e6
    };
    const dist5 = Math.hypot(to.x - from.x, to.y - from.y);
    if (!(dist5 > 0)) return { found: false, reason: "same" };
    let c = opts.cell > 0 ? opts.cell : dist5 / 120;
    let K3 = o.minRadius > 0 ? Math.min(6, Math.max(1, Math.ceil(Math.sqrt(o.minRadius / c)))) : 2;
    const dirs = directions(K3), H = dirs.length;
    const pad = Math.max(c * (K3 + 1), dist5 * 0.5);
    const b = opts.bounds || { minX: Math.min(from.x, to.x) - pad, minY: Math.min(from.y, to.y) - pad, maxX: Math.max(from.x, to.x) + pad, maxY: Math.max(from.y, to.y) + pad };
    let nx = Math.ceil((b.maxX - b.minX) / c), ny = Math.ceil((b.maxY - b.minY) / c);
    while (nx * ny * H > o.maxStates) {
      c *= 1.25;
      nx = Math.ceil((b.maxX - b.minX) / c);
      ny = Math.ceil((b.maxY - b.minY) / c);
    }
    const N = nx * ny, z = new Float32Array(N), fac = new Float32Array(N).fill(1);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const x = b.minX + (i + 0.5) * c, y = b.minY + (j + 0.5) * c, v2 = ground2.elevationAt(x, y);
      z[j * nx + i] = v2 === null || v2 === void 0 || !Number.isFinite(v2) ? NaN : v2;
    }
    const mark = (list2, fn) => {
      for (const it of list2 || []) {
        const poly = it.poly || it;
        if (!poly || poly.length < 3) continue;
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) if (inPoly(poly, b.minX + (i + 0.5) * c, b.minY + (j + 0.5) * c)) fn(j * nx + i, it);
      }
    };
    mark(opts.avoid, (k, it) => {
      fac[k] *= it.factor || 2;
    });
    mark(opts.prefer, (k, it) => {
      fac[k] *= it.factor || 0.5;
    });
    mark(opts.forbid, (k) => {
      fac[k] = Infinity;
    });
    const ex = new Uint8Array(N);
    mark(opts.existing, (k) => {
      ex[k] = 1;
    });
    const cellOf = (p) => {
      const i = Math.floor((p.x - b.minX) / c), j = Math.floor((p.y - b.minY) / c);
      return i >= 0 && j >= 0 && i < nx && j < ny ? j * nx + i : -1;
    };
    const s0 = cellOf(from), t0 = cellOf(to);
    if (s0 < 0 || t0 < 0 || Number.isNaN(z[s0]) || Number.isNaN(z[t0])) return { found: false, reason: "off-ground" };
    if (!Number.isFinite(fac[s0]) || !Number.isFinite(fac[t0])) return { found: false, reason: "forbidden-end" };
    const maxTurn = (l1, l2) => o.minRadius > 0 ? (l1 + l2) / (2 * o.minRadius) + 1e-9 : Math.PI / 2 + 1e-9;
    const turns = dirs.map((d1) => {
      const list2 = [];
      dirs.forEach((d2, k) => {
        let da2 = Math.abs(d2.a - d1.a);
        if (da2 > Math.PI) da2 = 2 * Math.PI - da2;
        if (da2 <= maxTurn(d1.n * c, d2.n * c)) list2.push(k);
      });
      return list2;
    });
    const minFac = Math.min(1, ...[...opts.prefer || []].map((p) => p.factor || 0.5));
    const tx = b.minX + (t0 % nx + 0.5) * c, ty = b.minY + (Math.floor(t0 / nx) + 0.5) * c;
    const hOf = (k) => o.unitCost * minFac * Math.hypot(b.minX + (k % nx + 0.5) * c - tx, b.minY + (Math.floor(k / nx) + 0.5) * c - ty);
    const g = new Float32Array(N * H).fill(Infinity), prev2 = new Int32Array(N * H).fill(-1), heap = new Heap();
    for (let h = 0; h < H; h++) {
      g[s0 * H + h] = 0;
      heap.push(hOf(s0), s0 * H + h);
    }
    const zAt2 = (x, y) => {
      const v2 = ground2.elevationAt(x, y);
      return v2 === null || v2 === void 0 ? NaN : v2;
    };
    const endTol = K3 * c * 1.0001;
    let goal = -1, expanded = 0;
    while (heap.size) {
      const s = heap.pop(), cell = s / H | 0, h = s - cell * H, gs = g[s];
      const cx = b.minX + (cell % nx + 0.5) * c, cy = b.minY + (Math.floor(cell / nx) + 0.5) * c;
      if (Math.hypot(cx - to.x, cy - to.y) <= Math.max(endTol * 0.5, c * 0.75) && Number.isFinite(gs)) {
        goal = s;
        break;
      }
      expanded++;
      const ci = cell % nx, cj = (cell - ci) / nx;
      for (const k2 of turns[h]) {
        const d = dirs[k2], ni = ci + d.dx, nj = cj + d.dy;
        if (ni < 0 || nj < 0 || ni >= nx || nj >= ny) continue;
        const nc = nj * nx + ni;
        if (Number.isNaN(z[nc]) || !Number.isFinite(fac[nc])) continue;
        const len2 = d.n * c, grade = Math.abs(z[nc] - z[cell]) / len2;
        if (grade > o.maxGrade) continue;
        const f = (fac[cell] + fac[nc]) / 2;
        let cost = len2 * o.unitCost * f * (1 + o.gradeWeight * __pow(grade / o.maxGrade, 2));
        if (o.width > 0 && o.earthCost > 0 && !(ex[cell] && ex[nc])) {
          const mx = (cx + b.minX + (ni + 0.5) * c) / 2, my = (cy + b.minY + (nj + 0.5) * c) / 2, ux = -d.dy / d.n, uy = d.dx / d.n, w = o.width / 2;
          const zl = zAt2(mx + ux * w, my + uy * w), zr = zAt2(mx - ux * w, my - uy * w);
          if (Number.isFinite(zl) && Number.isFinite(zr)) {
            const s2 = Math.abs(zl - zr) / o.width, den = 1 - o.sideSlope * s2;
            const area5 = den > 0.05 ? o.width * o.width * s2 / 4 / den : o.width * o.width * 0.05 / 4 / 0.05;
            cost += area5 * len2 * o.earthCost;
          }
        }
        const ns = nc * H + k2, ng = gs + cost;
        if (ng < g[ns]) {
          g[ns] = ng;
          prev2[ns] = s;
          heap.push(ng + hOf(nc), ns);
        }
      }
    }
    if (goal < 0) return { found: false, reason: expanded >= N * H * 0.98 ? "unreachable" : o.minRadius > 0 ? "unreachable-curve" : "unreachable", expanded, cell: c, K: K3 };
    const cells = [];
    for (let s = goal; s >= 0; s = prev2[s]) cells.push(s / H | 0);
    cells.reverse();
    const pts = [{ x: from.x, y: from.y }];
    for (let k = 1; k < cells.length - 1; k++) pts.push({ x: b.minX + (cells[k] % nx + 0.5) * c, y: b.minY + (Math.floor(cells[k] / nx) + 0.5) * c });
    const last = pts[pts.length - 1], snapped = Math.hypot(to.x - last.x, to.y - last.y);
    pts.push({ x: to.x, y: to.y });
    const path = [];
    for (const p of pts) {
      const zz = zAt2(p.x, p.y), q = { x: p.x, y: p.y, z: Number.isFinite(zz) ? zz : z[cellOf(p)] };
      if (path.length >= 2) {
        const a = path[path.length - 2], m = path[path.length - 1];
        if (Math.abs((m.x - a.x) * (q.y - a.y) - (m.y - a.y) * (q.x - a.x)) < 1e-9 * c * c) {
          path[path.length - 1] = q;
          continue;
        }
      }
      path.push(q);
    }
    const st = routeStats(path, ground2, __spreadProps(__spreadValues({}, o), { existing: opts.existing }));
    return __spreadValues({ found: true, path, cost: g[goal], snapped, cell: c, K: K3, expanded }, st);
  }
  function routeStats(path, ground2, o = {}) {
    var _a, _b;
    let length = 0, maxGrade = 0, cut = 0, fill2 = 0;
    for (let i = 1; i < path.length; i++) {
      const a = path[i - 1], b = path[i], l = Math.hypot(b.x - a.x, b.y - a.y);
      length += l;
      if (l > 0) maxGrade = Math.max(maxGrade, Math.abs(b.z - a.z) / l);
      if (o.width > 0 && l > 0) {
        const n = Math.max(1, Math.ceil(l / Math.max(o.width, l / 50))), ux = -(b.y - a.y) / l, uy = (b.x - a.x) / l, w = o.width / 2;
        for (let s = 0; s < n; s++) {
          const t2 = (s + 0.5) / n, x = a.x + (b.x - a.x) * t2, y = a.y + (b.y - a.y) * t2;
          if ((_a = o.existing) == null ? void 0 : _a.some((poly) => poly.length >= 3 && inPoly(poly, x, y))) continue;
          const zl = ground2.elevationAt(x + ux * w, y + uy * w), zr = ground2.elevationAt(x - ux * w, y - uy * w), zc = ground2.elevationAt(x, y);
          if (![zl, zr, zc].every((v2) => v2 !== null && v2 !== void 0 && Number.isFinite(v2))) continue;
          const s2 = Math.abs(zl - zr) / o.width, den = Math.max(0.05, 1 - ((_b = o.sideSlope) != null ? _b : 3) * s2), area5 = o.width * o.width * s2 / 4 / den;
          if (zc >= a.z + (b.z - a.z) * t2) cut += area5 * l / n;
          else fill2 += area5 * l / n;
        }
      }
    }
    return { length, maxGrade, minRadius: minRadiusOf(path), earthwork: cut + fill2, cut, fill: fill2 };
  }
  function routeCurves(path) {
    const out = [];
    let d = 0;
    for (let i = 1; i < path.length - 1; i++) {
      const a = path[i - 1], b = path[i], c = path[i + 1], l1 = Math.hypot(b.x - a.x, b.y - a.y), l2 = Math.hypot(c.x - b.x, c.y - b.y);
      d += l1;
      const t1 = Math.atan2(b.y - a.y, b.x - a.x), t2 = Math.atan2(c.y - b.y, c.x - b.x);
      let turn = t2 - t1;
      while (turn > Math.PI) turn -= 2 * Math.PI;
      while (turn < -Math.PI) turn += 2 * Math.PI;
      if (Math.abs(turn) < 1e-9) continue;
      out.push({ at: d, x: b.x, y: b.y, turn, radius: (l1 + l2) / (2 * Math.abs(turn)) });
    }
    return out;
  }
  var minRadiusOf = (path) => {
    const cs = routeCurves(path);
    return cs.length ? Math.min(...cs.map((c) => c.radius)) : Infinity;
  };
  function routeProfile(path) {
    const out = [];
    let d = 0;
    for (let i = 0; i < path.length; i++) {
      if (i) d += Math.hypot(path[i].x - path[i - 1].x, path[i].y - path[i - 1].y);
      out.push({ d, z: path[i].z });
    }
    return out;
  }

  // vendor/civilcraft/host-road.js
  var host_road_default = {
    vehicles() {
      return VEHICLES(U);
    },
    /** The way of a vehicle along a road or a line. */
    swept({ vehicle, road = null, line: line3 = [], mode = "forward", bodies = 12 }) {
      const v2 = cleanVehicle(vehicle, U), path = road ? alignmentPath(alignmentOf(road)) : line3.map(xy2);
      if (!v2) return { ok: false };
      const step = Math.min(v2.wheelbase, ...v2.trailers.map((t2) => t2.wheelbase)) / 16;
      const sim = simulate(v2, path, { mode, step }), env = envelope(sim, v2, { tol: 0.1 }), n = 1 + v2.trailers.length, every = Math.max(1, Math.floor(sim.frames.length / Math.max(1, bodies)));
      return {
        ok: sim.frames.length > 0,
        length: sim.length,
        area: env.area,
        loops: env.loops.map((l) => l.map((p) => [p.x, p.y])),
        wheels: sim.wheels.map((w) => w.map((p) => [p.x, p.y])),
        maxSteer: sim.maxSteer,
        maxArt: sim.maxArt,
        problems: sim.problems.map((p) => ({ kind: p.kind, s: p.s, value: p.value, limit: p.limit })),
        bodies: sim.frames.filter((f, i) => i % every === 0).map((f) => Array.from({ length: n }, (_, i) => bodyOutline(v2, f, i).map((p) => [p.x, p.y])))
      };
    },
    /** A line beside a road, by a table of stations and distances (right +), with its own fall from the road's level. */
    offset({ road, hz, vt = [], from = null, to = null, step = 2 }) {
      const al = alignmentOf(road), pr = buildProfile(road.pvis || []);
      const oa = buildOffsetAlignment(__spreadValues(__spreadValues(__spreadValues({ id: "oa1", name: "", parent: "a1", hz }, vt.length ? { vt } : {}), from !== null ? { from } : {}), to !== null ? { to } : {}), al, pr);
      if (!oa.ok) return { ok: false, problems: oa.errors };
      const n = Math.max(1, Math.ceil((oa.S1 - oa.S0) / step)), pts = [];
      for (let i = 0; i <= n; i++) {
        const q = oa.atParentStation(oa.S0 + (oa.S1 - oa.S0) * i / n);
        if (q) pts.push([q.x, q.y, Number.isFinite(q.z) ? q.z : null, q.psta, q.off]);
      }
      return { ok: true, length: oa.length, pts };
    },
    /** The stakes of a road: every so many metres and at its curves, at the distances given. */
    stakes({ key, built, road, step = 20, offsets = [0], first = 1, prefix = "" }) {
      const al = alignmentOf(road), eg = grounds.get(key), fg = grounds.get(built);
      if (!al.ok) return { ok: false, problems: al.errors };
      return { ok: true, rows: stakeRows(al, { stations: stakeStations(al, { step }), offsets, first, prefix, design: (s, o, x, y) => fg.elevationAt(x, y, 1e-6), ground: (x, y) => eg.elevationAt(x, y, 1e-6) }) };
    },
    /** Where points measured are along a road. */
    pointsAlong({ built, road, points }) {
      const fg = grounds.get(built);
      return pointRows(alignmentOf(road), points.map((p) => ({ n: p[0], x: p[1], y: p[2], z: p[3] })), { design: (s, o, x, y) => fg.elevationAt(x, y, 1e-6) });
    },
    /** The cheapest way over the ground between two places, no steeper than asked. */
    route({ key, from, to, opts }) {
      const r = findRoute(grounds.get(key), xy2(from), xy2(to), __spreadProps(__spreadValues({}, opts), { forbid: (opts.forbid || []).map((p) => p.map(xy2)), avoid: (opts.avoid || []).map((a) => ({ poly: a.pts.map(xy2), factor: a.factor })) }));
      return r.found ? __spreadProps(__spreadValues({}, r), { path: r.path.map((p) => [p.x, p.y, p.z]), profile: routeProfile(r.path).map((q) => [q.d, q.z]) }) : { found: false, reason: r.reason };
    },
    /** How the lanes of a road turn through its curves. */
    superelevation({ road, step = 5 }) {
      const al = alignmentOf(road), c = road.corridor, lane = c.parts.L[0], plan = superPlan(al, { super: __spreadProps(__spreadValues({}, c.super), { on: true }), nc: lane.slope, lane: lane.w }), rows = [];
      const at = /* @__PURE__ */ new Set([al.start, al.end]);
      for (let s = al.start; s < al.end; s += step) at.add(s);
      for (const q of plan.curves) for (const s of Object.values(q.stations)) if (s > al.start && s < al.end) at.add(s);
      for (const s of [...at].sort((a, b) => a - b)) {
        const q = slopesAt(plan, s, lane.slope);
        rows.push([s, q.L, q.R]);
      }
      return { rows, curves: plan.curves, problems: plan.problems };
    }
  };

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/pipes.js
  var DIA_UNIT = { ft: { name: "in", perUnit: 12 }, m: { name: "mm", perUnit: 1e3 } };
  function analyzeNetwork(net, surface, units = "ft") {
    var _a, _b, _c, _d, _e;
    const problems = [], structs = /* @__PURE__ */ new Map(), pipes = /* @__PURE__ */ new Map();
    const D3 = (dia) => (Number(dia) || 0) / DIA_UNIT[units === "m" ? "m" : "ft"].perUnit;
    const R2 = net.rules || {};
    for (const s of net.structures) {
      const g = surface ? surface.elevationAt(s.x, s.y, 1e-6) : null;
      const rim = Number.isFinite(s.rim) ? s.rim : g;
      structs.set(s.id, { s, rim, rimFrom: Number.isFinite(s.rim) ? "set" : g !== null ? "surface" : null, ins: [], outs: [], sump: null });
      if (rim === null) problems.push({ id: s.id, kind: "structure", msg: t("pipes.p.offsurf", { name: s.name }) });
    }
    for (const p of net.pipes) {
      const a = structs.get(p.from), b = structs.get(p.to);
      if (!a || !b || p.from === p.to) {
        problems.push({ id: p.id, kind: "pipe", msg: t("pipes.p.unconnected", { name: p.name }) });
        continue;
      }
      a.outs.push(p.id);
      b.ins.push(p.id);
      const len2 = Math.hypot(b.s.x - a.s.x, b.s.y - a.s.y);
      const info = { p, len: len2, slope: null, cover: null, coverAt: null, ground: [] };
      pipes.set(p.id, info);
      if (!Number.isFinite(p.invUp) || !Number.isFinite(p.invDn)) {
        problems.push({ id: p.id, kind: "pipe", msg: t("pipes.p.noinv", { name: p.name }) });
        continue;
      }
      info.slope = len2 > 0 ? (p.invUp - p.invDn) / len2 : 0;
      if (info.slope <= 0) problems.push({ id: p.id, kind: "pipe", msg: t(info.slope < 0 ? "pipes.p.uphill" : "pipes.p.flat", { name: p.name, slope: pctTxt(info.slope) }) });
      else if (R2.minSlope > 0 && info.slope < R2.minSlope - 1e-9) problems.push({ id: p.id, kind: "pipe", msg: t("pipes.p.flatter", { name: p.name, slope: pctTxt(info.slope), min: pctTxt(R2.minSlope) }) });
      const n = Math.max(2, Math.min(200, Math.ceil(len2 / 2)));
      let minC = Infinity, at = null, off = 0;
      for (let k = 0; k <= n; k++) {
        const t2 = k / n, x = a.s.x + (b.s.x - a.s.x) * t2, y = a.s.y + (b.s.y - a.s.y) * t2;
        let g = surface ? surface.elevationAt(x, y, 1e-6) : null;
        if (k === 0 && a.rimFrom === "set") g = a.rim;
        if (k === n && b.rimFrom === "set") g = b.rim;
        const crown = p.invUp + (p.invDn - p.invUp) * t2 + D3(p.dia);
        info.ground.push({ t: t2, g, crown });
        if (g === null) {
          off++;
          continue;
        }
        if (g - crown < minC) {
          minC = g - crown;
          at = t2;
        }
      }
      if (Number.isFinite(minC)) {
        info.cover = minC;
        info.coverAt = at;
      }
      if (off) problems.push({ id: p.id, kind: "pipe", msg: t("pipes.p.partoff", { name: p.name }) });
      if (Number.isFinite(minC) && R2.minCover > 0 && minC < R2.minCover - 1e-9) problems.push({ id: p.id, kind: "pipe", msg: at <= 0 ? t("pipes.p.cover.up", { name: p.name, cover: minC.toFixed(2), min: R2.minCover }) : at >= 1 ? t("pipes.p.cover.down", { name: p.name, cover: minC.toFixed(2), min: R2.minCover }) : t("pipes.p.cover.along", { name: p.name, cover: minC.toFixed(2), at: Math.round(at * len2), min: R2.minCover }) });
    }
    for (const [id, st] of structs) {
      const inv = [];
      for (const pid of st.ins) {
        const p = (_a = pipes.get(pid)) == null ? void 0 : _a.p;
        if (Number.isFinite(p == null ? void 0 : p.invDn)) inv.push(p.invDn);
      }
      for (const pid of st.outs) {
        const p = (_b = pipes.get(pid)) == null ? void 0 : _b.p;
        if (Number.isFinite(p == null ? void 0 : p.invUp)) inv.push(p.invUp);
      }
      st.sump = inv.length ? Math.min(...inv) - (Number(st.s.sumpDepth) || 0) : null;
      if (st.outs.length > 1) problems.push({ id, kind: "structure", msg: t("pipes.s.outs", { name: st.s.name, n: st.outs.length }) });
      for (const o of st.outs) {
        const po = (_c = pipes.get(o)) == null ? void 0 : _c.p;
        if (!Number.isFinite(po == null ? void 0 : po.invUp)) continue;
        for (const i of st.ins) {
          const pi = (_d = pipes.get(i)) == null ? void 0 : _d.p;
          if (!Number.isFinite(pi == null ? void 0 : pi.invDn)) continue;
          if (po.invUp > pi.invDn - (R2.minDrop || 0) + 1e-9) problems.push({ id, kind: "structure", msg: po.invUp > pi.invDn ? t("pipes.s.drop.above", { name: st.s.name, out: po.name, outInv: po.invUp.toFixed(2), in: pi.name, inInv: pi.invDn.toFixed(2) }) : t("pipes.s.drop.less", { name: st.s.name, out: po.name, outInv: po.invUp.toFixed(2), drop: R2.minDrop, in: pi.name, inInv: pi.invDn.toFixed(2) }) });
        }
      }
      if (st.rim !== null) for (const pid of [...st.ins, ...st.outs]) {
        const p = (_e = pipes.get(pid)) == null ? void 0 : _e.p;
        if (!p) continue;
        const inv2 = st.ins.includes(pid) ? p.invDn : p.invUp;
        if (Number.isFinite(inv2) && inv2 + D3(p.dia) > st.rim + 1e-9) problems.push({ id, kind: "structure", msg: t("pipes.s.crown", { pipe: p.name, name: st.s.name }) });
      }
    }
    if (hasCycle(net)) problems.push({ id: null, kind: "network", msg: t("pipes.loop") });
    return { structs, pipes, problems };
  }
  function hasCycle(net) {
    const out = /* @__PURE__ */ new Map();
    for (const p of net.pipes) {
      if (!out.has(p.from)) out.set(p.from, []);
      out.get(p.from).push(p.to);
    }
    const state3 = /* @__PURE__ */ new Map();
    const visit = (v2) => {
      if (state3.get(v2) === 1) return true;
      if (state3.get(v2) === 2) return false;
      state3.set(v2, 1);
      for (const w of out.get(v2) || []) if (visit(w)) return true;
      state3.set(v2, 2);
      return false;
    };
    return net.structures.some((s) => visit(s.id));
  }
  function flowOrder(net) {
    const into = /* @__PURE__ */ new Map();
    for (const p of net.pipes) {
      if (!into.has(p.to)) into.set(p.to, []);
      into.get(p.to).push(p);
    }
    const done = /* @__PURE__ */ new Set(), order2 = [], busy = /* @__PURE__ */ new Set();
    const visit = (p) => {
      if (done.has(p.id)) return true;
      if (busy.has(p.id)) return false;
      busy.add(p.id);
      for (const q of into.get(p.from) || []) if (!visit(q)) return false;
      busy.delete(p.id);
      done.add(p.id);
      order2.push(p);
      return true;
    };
    for (const p of net.pipes) if (!visit(p)) return null;
    return order2;
  }
  function autoInverts(net, surface, units = "ft", { only: only2 = null } = {}) {
    const order2 = flowOrder(net);
    if (!order2) return { pipes: net.pipes, problems: [t("pipes.loop.inv")] };
    const R2 = net.rules || {}, c = Number(R2.minCover) || 0, s = Number(R2.minSlope) || 0, drop = Number(R2.minDrop) || 0;
    const per = DIA_UNIT[units === "m" ? "m" : "ft"].perUnit;
    const byId = new Map(net.structures.map((x) => [x.id, x]));
    const ground2 = (x, y, st) => st && Number.isFinite(st.rim) ? st.rim : surface ? surface.elevationAt(x, y, 1e-6) : null;
    const res = new Map(net.pipes.map((p) => [p.id, __spreadValues({}, p)]));
    const problems = [];
    for (const p0 of order2) {
      const p = res.get(p0.id);
      if (only2 && !only2.has(p.id)) continue;
      const a = byId.get(p.from), b = byId.get(p.to);
      if (!a || !b) continue;
      const Dm = (Number(p.dia) || 0) / per, len2 = Math.hypot(b.x - a.x, b.y - a.y);
      const ga = ground2(a.x, a.y, a);
      const incoming = net.pipes.filter((q) => q.to === p.from).map((q) => res.get(q.id).invDn).filter(Number.isFinite);
      let up = ga === null ? null : ga - c - Dm;
      if (incoming.length) {
        const v2 = Math.min(...incoming) - drop;
        up = up === null ? v2 : Math.min(up, v2);
      }
      if (up === null) {
        problems.push(t("pipes.noground", { name: p.name, at: a.name }));
        continue;
      }
      let dn = up - s * len2;
      const n = Math.max(2, Math.min(200, Math.ceil(len2 / 2)));
      for (let k = 1; k <= n; k++) {
        const t2 = k / n, x = a.x + (b.x - a.x) * t2, y = a.y + (b.y - a.y) * t2;
        const g = k === n ? ground2(b.x, b.y, b) : ground2(x, y, null);
        if (g === null) continue;
        const lim = up + (g - c - Dm - up) / t2;
        if (lim < dn) dn = lim;
      }
      p.invUp = round2(up);
      p.invDn = round2(Math.min(dn, up - s * len2));
      if (p.invDn > p.invUp - s * len2 + 1e-9) p.invDn = round2(p.invUp - s * len2);
    }
    return { pipes: net.pipes.map((p) => res.get(p.id)), problems };
  }
  var round2 = (v2) => Math.floor(v2 * 100 + 1e-7) / 100;
  var pctTxt = (g) => (g * 100).toFixed(2) + "%";

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/rulesets.js
  var MAX_ROWS = 200;
  var MAX_MATS = 40;
  var fin15 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var str = (v2, n) => String(v2 != null ? v2 : "").replace(/[\u0000-\u001f\u007f]/g, " ").trim().slice(0, n);
  var KEY_RE = /^[a-z][a-z0-9_]{0,23}$/;
  var proof = (o) => typeof (o == null ? void 0 : o.src) === "string" && str(o.src, 300) ? { src: str(o.src, 300) } : (o == null ? void 0 : o.entered) === true ? { entered: true } : null;
  function cleanRuleset(o, units = "ft") {
    const dropped = [];
    if (!o || typeof o !== "object") return { rs: null, dropped };
    const rainfall = [], materials = [];
    (Array.isArray(o.rainfall) ? o.rainfall.slice(0, MAX_ROWS) : []).forEach((r, i) => {
      const pr = proof(r);
      const form = (r == null ? void 0 : r.form) === "montana" ? "montana" : "idf";
      if (!r || typeof r !== "object" || !fin15(r.ret) || !(r.ret > 0 && r.ret <= 1e4) || !fin15(r.tMin) || !fin15(r.tMax) || !(r.tMin >= 0 && r.tMax > r.tMin && r.tMax <= 1e5) || !fin15(r.a) || !(r.a > 0 && r.a < 1e7) || !fin15(r.c) || !(r.c > 0 && r.c < 10) || form === "idf" && !(fin15(r.b) && r.b >= 0 && r.b < 1e3)) {
        dropped.push({ group: "rainfall", at: i + 1, why: "bad" });
        return;
      }
      if (!pr) {
        dropped.push({ group: "rainfall", at: i + 1, why: "nosource" });
        return;
      }
      rainfall.push(__spreadValues({ ret: r.ret, tMin: r.tMin, tMax: r.tMax, form, a: r.a, b: form === "montana" ? 0 : r.b, c: r.c }, pr));
    });
    (Array.isArray(o.materials) ? o.materials.slice(0, MAX_MATS) : []).forEach((m, i) => {
      const pr = proof(m);
      if (!m || typeof m !== "object" || !KEY_RE.test(String(m.key)) || materials.some((x) => x.key === m.key) || !fin15(m.n) || !(m.n > 0 && m.n < 1)) {
        dropped.push({ group: "materials", at: i + 1, why: "bad" });
        return;
      }
      if (!pr) {
        dropped.push({ group: "materials", at: i + 1, why: "nosource" });
        return;
      }
      materials.push(__spreadValues({ key: m.key, name: str(m.name, 60) || m.key, n: m.n }, pr));
    });
    let limits = null;
    if (o.limits && typeof o.limits === "object") {
      const pr = proof(o.limits), L = {};
      for (const k of ["minSlope", "minCover", "minDrop"]) if (fin15(o.limits[k]) && o.limits[k] >= 0 && o.limits[k] < (k === "minSlope" ? 1 : 1e3)) L[k] = o.limits[k];
      if (Object.keys(L).length) {
        if (pr) limits = __spreadValues(__spreadValues({}, L), pr);
        else dropped.push({ group: "limits", at: 1, why: "nosource" });
      }
    }
    if (!rainfall.length && !materials.length && !limits) return { rs: null, dropped };
    const rs = __spreadValues({ name: str(o.name, 80) || "Rule set", note: str(o.note, 500), rainfall, materials }, limits ? { limits } : {});
    if (typeof o.id === "string" && /^rs[0-9]{1,9}$/.test(o.id)) rs.id = o.id;
    return { rs, dropped };
  }
  var materialN = (rs, key) => {
    var _a, _b;
    return (_b = (_a = ((rs == null ? void 0 : rs.materials) || []).find((m) => m.key === key)) == null ? void 0 : _a.n) != null ? _b : null;
  };
  function rainfallFor(rs, ret, tc) {
    const rows = ((rs == null ? void 0 : rs.rainfall) || []).filter((r) => r.ret === ret);
    if (!rows.length) return null;
    const hit = rows.find((r) => tc >= r.tMin && tc <= r.tMax);
    if (hit) return { a: hit.a, b: hit.b, c: hit.c, row: hit, outside: false };
    const near = rows.reduce((b, r) => {
      const d = tc < r.tMin ? r.tMin - tc : tc - r.tMax;
      return !b || d < b.d ? { r, d } : b;
    }, null).r;
    return { a: near.a, b: near.b, c: near.c, row: near, outside: true };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/inlet.js
  var fin16 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var U2 = (units) => units === "m" ? "m" : "ft";
  var KC = { m: 0.376, ft: 0.56 };
  var KINDS2 = ["grate", "curb", "slotted", "combined"];
  var INLET_DEFAULTS = (units = "ft") => U2(units) === "m" ? { kind: "grate", location: "grade", L: 0.6, W: 0.6, Vo: 0.8, open: 0.5, h: 0.15, Lc: 0.6, clog: 0, gutter: { Sx: 0.02, SL: 0.02, n: 0.016, W: 0, a: 0 } } : { kind: "grate", location: "grade", L: 2, W: 2, Vo: 2.5, open: 0.5, h: 0.5, Lc: 2, clog: 0, gutter: { Sx: 0.02, SL: 0.02, n: 0.016, W: 0, a: 0 } };
  function profile(d0, Sx, g) {
    const W = g.W > 0 && g.a > 0 ? g.W : 0, Sw = W ? Sx + g.a / W : Sx;
    return { W, Sw, depthAt: (x) => x <= W ? d0 - Sw * x : d0 - Sw * W - Sx * (x - W), dWedge: d0 - Sw * W };
  }
  var p83 = (x) => Math.pow(Math.max(x, 0), 8 / 3);
  function stripFlow(d0, x1, x2, Sx, SL, n, g, units) {
    const pr = profile(d0, Sx, g), k = KC[U2(units)] / n * Math.sqrt(SL);
    let q = 0;
    const seg = (a, b, S) => {
      if (b > a) q += k * (p83(Math.max(pr.depthAt(a), 0)) - p83(Math.max(pr.depthAt(b), 0))) / S;
    };
    if (pr.W) seg(x1, Math.min(x2, pr.W), pr.Sw);
    seg(Math.max(x1, pr.W), x2, Sx);
    return q;
  }
  var spreadOfDepth = (d0, Sx, g) => {
    const pr = profile(d0, Sx, g);
    if (pr.W && pr.dWedge <= 0) return d0 / pr.Sw;
    return pr.W + pr.dWedge / Sx;
  };
  function gutterFlow(T, Sx, SL, n, g = {}, units = "ft") {
    const gg = { W: g.W || 0, a: g.a || 0 }, pr = __spreadValues({}, gg);
    if (pr.W > 0 && pr.a > 0) {
      const Sw = Sx + pr.a / pr.W;
      if (T <= pr.W) return stripFlow(T * Sw, 0, T, Sx, SL, n, gg, units);
      return stripFlow(T * Sx + pr.a, 0, T, Sx, SL, n, gg, units);
    }
    return KC[U2(units)] / n * Math.pow(Sx, 5 / 3) * Math.sqrt(SL) * Math.pow(T, 8 / 3);
  }
  var kerbDepth = (T, Sx, g) => g.W > 0 && g.a > 0 ? T <= g.W ? T * (Sx + g.a / g.W) : T * Sx + g.a : T * Sx;
  function gutter(Q, Sx, SL, n, g = {}, units = "ft") {
    if (g && g.units) units = g.units;
    const W = fin16(g.W) && g.W > 0 ? g.W : 0;
    let a = fin16(g.a) && g.a > 0 ? g.a : 0;
    if (!a && W && fin16(g.Sw) && g.Sw > Sx) a = W * (g.Sw - Sx);
    const gg = { W: a ? W : 0, a };
    if (!(Q > 0)) return { T: 0, d: 0, A: 0, V: 0, Eo: 0, Sw: gg.W ? Sx + a / W : Sx, Q: 0 };
    if (!(Sx > 0) || !(SL > 0) || !(n > 0)) return null;
    let lo = 0, hi = 1;
    while (gutterFlow(hi, Sx, SL, n, gg, units) < Q && hi < 1e5) hi *= 2;
    for (let i = 0; i < 100; i++) {
      const m = (lo + hi) / 2;
      if (gutterFlow(m, Sx, SL, n, gg, units) < Q) lo = m;
      else hi = m;
    }
    const T = (lo + hi) / 2, d = kerbDepth(T, Sx, gg), A = areaOf(T, d, Sx, gg);
    return { T, d, A, V: A > 0 ? Q / A : 0, Eo: gg.W ? stripFlow(d, 0, Math.min(T, gg.W), Sx, SL, n, gg, units) / Q : 0, Sw: gg.W ? Sx + a / W : Sx, Q };
  }
  function areaOf(T, d0, Sx, g) {
    const pr = profile(d0, Sx, g);
    const tri = (x1, x2) => {
      const a = Math.max(pr.depthAt(x1), 0), b = Math.max(pr.depthAt(x2), 0);
      return (a + b) / 2 * (x2 - x1);
    };
    return pr.W ? tri(0, Math.min(T, pr.W)) + (T > pr.W ? tri(pr.W, T) : 0) : d0 * T / 2;
  }
  function frontalFlow(Wf, T, Sx, SL, n, g = {}, units = "ft") {
    const gg = { W: g.W > 0 && g.a > 0 ? g.W : 0, a: gg0(g) };
    const d0 = kerbDepth(T, Sx, gg);
    return stripFlow(d0, 0, Math.min(Wf, T), Sx, SL, n, gg, units);
  }
  var gg0 = (g) => g.W > 0 && g.a > 0 ? g.a : 0;
  var cap = (v2) => Math.max(0, v2);
  function curbLT(Q, SL, n, Se, units) {
    return (U2(units) === "m" ? 0.817 : 0.6) * Math.pow(Q, 0.42) * Math.pow(SL, 0.3) * Math.pow(1 / (n * Se), 0.6);
  }
  function inletOnGrade(kind, sizes, g, Q, { units = "ft" } = {}) {
    const u4 = U2(units), s = __spreadValues(__spreadValues({}, INLET_DEFAULTS(u4)), sizes), clog = fin16(s.clog) ? Math.min(Math.max(s.clog, 0), 1) : 0;
    const gt = gutter(Q, g.Sx, g.SL, g.n, g, u4);
    if (!gt) return null;
    if (!(Q > 0)) return { Q: 0, T: 0, d: 0, captured: 0, bypass: 0, E: 1, form: kind, V: 0 };
    const gg = { W: g.W > 0 && g.a > 0 ? g.W : 0, a: g.W > 0 && g.a > 0 ? g.a : 0 };
    const grate = (q, gtq) => {
      const Eo = Math.min(1, frontalFlow(s.W, gtq.T, g.Sx, g.SL, g.n, gg, u4) / q);
      const Rf = gtq.V > s.Vo ? Math.max(0, 1 - (u4 === "m" ? 0.09 : 0.295) * (gtq.V - s.Vo)) : 1;
      const Rs = 1 / (1 + (u4 === "m" ? 0.15 : 0.0828) * Math.pow(gtq.V, 1.8) / (g.Sx * Math.pow(s.L, 2.3)));
      const E = Rf * Eo + Rs * (1 - Eo);
      return { E, Eo, Rf, Rs, captured: q * E };
    };
    const curb = (q, gtq, L, depressed) => {
      const Se = g.Sx + (gg.W && depressed ? gg.a / gg.W * gtq.Eo : 0);
      const LT = curbLT(q, g.SL, g.n, Se, u4);
      const E = L >= LT ? 1 : 1 - Math.pow(1 - L / LT, 1.8);
      return { E, LT, Se, captured: q * E };
    };
    let r;
    if (kind === "grate") {
      const x = grate(Q, gt);
      r = __spreadProps(__spreadValues({}, x), { form: "grate" });
    } else if (kind === "curb" || kind === "slotted") {
      const x = curb(Q, gt, s.L, kind === "curb");
      r = __spreadProps(__spreadValues({}, x), { form: kind });
    } else if (kind === "combined") {
      const Lg = s.L, Lc = s.Lc;
      if (!(Lc > Lg + 1e-9)) {
        const x = grate(Q, gt);
        r = __spreadProps(__spreadValues({}, x), { form: "combined-grate" });
      } else {
        const c = curb(Q, gt, Lc - Lg, true), left = Q - c.captured, g2 = left > 0 ? gutter(left, g.Sx, g.SL, g.n, g, u4) : null;
        const x = g2 ? grate(left, g2) : { captured: 0, Eo: 0, Rf: 1, Rs: 1 };
        r = { captured: c.captured + x.captured, E: (c.captured + x.captured) / Q, Eo: x.Eo, Rf: x.Rf, Rs: x.Rs, LT: c.LT, form: "combined-sweeper" };
      }
    } else return null;
    const captured = Math.min(Q, cap(r.captured) * (1 - clog));
    return { Q, T: gt.T, d: gt.d, V: gt.V, captured, bypass: Q - captured, E: captured / Q, form: r.form, Eo: r.Eo, Rf: r.Rf, Rs: r.Rs, LT: r.LT };
  }
  var CW = { gm: { m: 1.66, ft: 3 }, cm: { m: 1.6, ft: 3 }, cmd: { m: 1.25, ft: 2.3 } };
  var GR = (units) => U2(units) === "m" ? 9.81 : 32.174;
  function sagCapacity(kind, s, g, d, units) {
    const u4 = U2(units), gr = GR(u4), depressed = g.W > 0 && g.a > 0;
    const grate = () => {
      const P4 = 2 * s.W + s.L, Qw = CW.gm[u4] * P4 * Math.pow(d, 1.5), Qo = 0.67 * s.open * s.W * s.L * Math.sqrt(2 * gr * d);
      return Qw <= Qo ? { Q: Qw, form: "weir" } : { Q: Qo, form: "orifice" };
    };
    const curb = (L) => {
      const Qw = depressed ? CW.cmd[u4] * (L + 1.8 * (g.W || 0)) * Math.pow(d, 1.5) : CW.cm[u4] * L * Math.pow(d, 1.5);
      const Qo = d > s.h / 2 ? 0.67 * s.h * L * Math.sqrt(2 * gr * (d - s.h / 2)) : 0;
      return d <= s.h / 2 || Qw <= Qo ? { Q: Qw, form: "weir" } : { Q: Qo, form: "orifice" };
    };
    if (kind === "grate") return grate();
    if (kind === "curb" || kind === "slotted") return curb(s.L);
    const a = grate(), c = curb(Math.max(s.Lc, s.L));
    return { Q: a.Q + c.Q, form: a.form === c.form ? a.form : "weir+orifice" };
  }
  function inletInSag(kind, sizes, g, Q, { units = "ft" } = {}) {
    const u4 = U2(units), s = __spreadValues(__spreadValues({}, INLET_DEFAULTS(u4)), sizes), clog = fin16(s.clog) ? Math.min(Math.max(s.clog, 0), 1) : 0;
    if (!KINDS2.includes(kind) || !(g.Sx > 0)) return null;
    if (!(Q > 0)) return { Q: 0, T: 0, d: 0, captured: 0, bypass: 0, E: 1, form: "weir" };
    const f = (d2) => sagCapacity(kind, s, g, d2, u4).Q * (1 - clog);
    if (!(f(1e-3) >= 0) || clog >= 1) return null;
    let lo = 0, hi = 0.01;
    while (f(hi) < Q && hi < 1e4) hi *= 2;
    for (let i = 0; i < 100; i++) {
      const m = (lo + hi) / 2;
      if (f(m) < Q) lo = m;
      else hi = m;
    }
    const d = (lo + hi) / 2, gg = { W: g.W > 0 && g.a > 0 ? g.W : 0, a: g.W > 0 && g.a > 0 ? g.a : 0 };
    return { Q, T: spreadOfDepth(d, g.Sx, gg), d, captured: Q, bypass: 0, E: 1, form: sagCapacity(kind, s, g, d, u4).form };
  }
  function runInlet(inlet, Q, units = "ft") {
    const g = inlet.gutter || {};
    if (!(g.Sx > 0) || !(g.n > 0)) return null;
    const sag = inlet.location === "sag" || !(g.SL > 0);
    return sag ? inletInSag(inlet.kind, inlet, g, Q, { units }) : inletOnGrade(inlet.kind, inlet, g, Q, { units });
  }
  function bypassLoop(structures) {
    const to = new Map((structures || []).filter((s) => {
      var _a;
      return (_a = s.inlet) == null ? void 0 : _a.to;
    }).map((s) => [s.id, s.inlet.to]));
    for (const id of to.keys()) {
      const seen = /* @__PURE__ */ new Set([id]);
      let c = to.get(id);
      while (c) {
        if (seen.has(c)) return c;
        seen.add(c);
        c = to.get(c);
      }
    }
    return null;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/hydro.js
  function HYDRO_DEFAULTS(units = "ft") {
    return units === "m" ? { idf: { a: 1700, b: 12, c: 0.8 }, n: 0.013, kj: 0.5, tailwater: null, minTc: 10, vAssumed: 1 } : { idf: { a: 60, b: 10, c: 0.75 }, n: 0.013, kj: 0.5, tailwater: null, minTc: 10, vAssumed: 3 };
  }
  var PIPE_SIZES = { ft: [12, 15, 18, 21, 24, 27, 30, 36, 42, 48, 54, 60, 66, 72], m: [300, 375, 450, 525, 600, 675, 750, 900, 1050, 1200, 1350, 1500, 1650, 1800] };
  var fin17 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  function rsPart(o) {
    const c = o.rs ? cleanRuleset(o.rs).rs : null;
    if (!c) return {};
    return { rs: c, rsId: typeof o.rsId === "string" && /^rs[0-9]{1,9}$/.test(o.rsId) ? o.rsId : null, ret: fin17(o.ret) && o.ret > 0 ? o.ret : null };
  }
  function cleanHydro(o, units = "ft") {
    var _a, _b, _c;
    const d = HYDRO_DEFAULTS(units);
    if (!o || typeof o !== "object") return __spreadProps(__spreadValues({}, d), { idf: __spreadValues({}, d.idf) });
    const pos3 = (v2, dv, max) => fin17(v2) && v2 > 0 && v2 < max ? v2 : dv;
    return __spreadValues(__spreadValues({
      idf: { a: pos3((_a = o.idf) == null ? void 0 : _a.a, d.idf.a, 1e6), b: fin17((_b = o.idf) == null ? void 0 : _b.b) && o.idf.b >= 0 && o.idf.b < 1e3 ? o.idf.b : d.idf.b, c: pos3((_c = o.idf) == null ? void 0 : _c.c, d.idf.c, 5) },
      n: pos3(o.n, d.n, 1),
      kj: fin17(o.kj) && o.kj >= 0 && o.kj <= 10 ? o.kj : d.kj,
      tailwater: fin17(o.tailwater) && Math.abs(o.tailwater) < 1e6 ? o.tailwater : null,
      minTc: pos3(o.minTc, d.minTc, 1e3),
      vAssumed: d.vAssumed
    }, fin17(o.spreadLimit) && o.spreadLimit > 0 && o.spreadLimit < 1e3 ? { spreadLimit: o.spreadLimit } : {}), rsPart(o));
  }
  function catchmentArea(pts, units = "ft") {
    let a = 0;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) a += (pts[j].x + pts[i].x) * (pts[j].y - pts[i].y);
    a = Math.abs(a) / 2;
    return units === "m" ? a / 1e4 : a / 43560;
  }
  function idf(tc, h) {
    const r = h.rs && h.ret ? rainfallFor(h.rs, h.ret, tc) : null;
    const k = r || h.idf;
    return k.a / Math.pow(tc + k.b, k.c);
  }
  var nOf = (p, h) => {
    var _a;
    return (_a = h.rs && (p == null ? void 0 : p.mat) ? materialN(h.rs, p.mat) : null) != null ? _a : h.n;
  };
  var K = (units) => units === "m" ? 1 : 1.486;
  var G2 = (units) => units === "m" ? 9.81 : 32.174;
  var diaOf = (p, units) => (Number(p.dia) || 0) / DIA_UNIT[units === "m" ? "m" : "ft"].perUnit;
  function manningFull(D3, S, n, units = "ft") {
    if (!(D3 > 0) || !(S > 0) || !(n > 0)) return { Q: 0, V: 0, A: Math.PI * D3 * D3 / 4 };
    const A = Math.PI * D3 * D3 / 4, R2 = D3 / 4;
    const Q = K(units) / n * A * Math.pow(R2, 2 / 3) * Math.sqrt(S);
    return { Q, V: Q / A, A };
  }
  function partFull(y, D3) {
    const yy = Math.max(0, Math.min(D3, y));
    const th = 2 * Math.acos(Math.max(-1, Math.min(1, 1 - 2 * yy / D3)));
    return { A: D3 * D3 / 8 * (th - Math.sin(th)), P: D3 * th / 2, T: D3 * Math.sin(th / 2) };
  }
  var qAt = (y, D3, S, n, units) => {
    const { A, P: P4 } = partFull(y, D3);
    return P4 > 0 ? K(units) / n * A * Math.pow(A / P4, 2 / 3) * Math.sqrt(S) : 0;
  };
  function normalDepth(Q, D3, S, n, units = "ft") {
    if (!(Q > 0)) return 0;
    if (!(S > 0)) return null;
    let hi = D3, best = 0;
    for (let k = 0; k <= 200; k++) {
      const y = D3 * k / 200, q = qAt(y, D3, S, n, units);
      if (q > best) {
        best = q;
        hi = y;
      }
    }
    if (Q > best) return null;
    let lo = 0;
    for (let it = 0; it < 80; it++) {
      const m = (lo + hi) / 2;
      if (qAt(m, D3, S, n, units) < Q) lo = m;
      else hi = m;
    }
    return (lo + hi) / 2;
  }
  function order(net) {
    const ins = /* @__PURE__ */ new Map();
    for (const p of net.pipes) {
      if (!ins.has(p.to)) ins.set(p.to, []);
      ins.get(p.to).push(p);
    }
    const done = /* @__PURE__ */ new Set(), out = [];
    while (out.length < net.pipes.length) {
      let moved = false;
      for (const p of net.pipes) {
        if (done.has(p.id)) continue;
        if ((ins.get(p.from) || []).every((q) => done.has(q.id))) {
          done.add(p.id);
          out.push(p);
          moved = true;
        }
      }
      if (!moved) return null;
    }
    return out;
  }
  function inletFlows(net, own, h, units, problems) {
    const res = /* @__PURE__ */ new Map(), out = /* @__PURE__ */ new Map(), inn = /* @__PURE__ */ new Map(), sts = ((net == null ? void 0 : net.structures) || []).filter((s) => s.inlet);
    if (!sts.length) return { res, out, in: inn };
    const loop = bypassLoop(sts), byId = new Map(sts.map((s) => [s.id, s]));
    if (loop) problems.push({ id: loop, kind: "structure", msg: t("in.loop") });
    const done = /* @__PURE__ */ new Set(), q = (s) => {
      const o = own.get(s.id);
      return o ? (units === "m" ? 1 / 360 : 1) * o.CA * idf(Math.max(o.tc, h.minTc), h) : 0;
    };
    const feeds = /* @__PURE__ */ new Map();
    for (const s of sts) if (s.inlet.to && !loop) {
      if (!feeds.has(s.inlet.to)) feeds.set(s.inlet.to, []);
      feeds.get(s.inlet.to).push(s.id);
    }
    const go = (s, guard = 0) => {
      if (done.has(s.id) || guard > 1e3) return;
      for (const id of feeds.get(s.id) || []) if (byId.has(id)) go(byId.get(id), guard + 1);
      const own0 = q(s), bin = inn.get(s.id) || 0, arriving = own0 + bin;
      const r = runInlet(s.inlet, arriving, units);
      done.add(s.id);
      if (!r) {
        problems.push({ id: s.id, kind: "structure", msg: t("in.bad.gutter", { name: s.name }) });
        return;
      }
      const over2 = h.spreadLimit && r.T > h.spreadLimit;
      res.set(s.id, __spreadProps(__spreadValues({}, r), { arriving, own: own0, bypassIn: bin, over: !!over2, kind: s.inlet.kind, location: s.inlet.location }));
      if (over2) problems.push({ id: s.id, kind: "structure", msg: t("in.over", { name: s.name }) });
      if (r.bypass > 0) {
        out.set(s.id, r.bypass);
        if (s.inlet.to && !loop) inn.set(s.inlet.to, (inn.get(s.inlet.to) || 0) + r.bypass);
      }
    };
    for (const s of sts) go(s);
    return { res, out, in: inn };
  }
  function rationalFlows(net, units = "ft", { velocity = null } = {}) {
    var _a;
    const h = cleanHydro(net == null ? void 0 : net.hydro, units), problems = [];
    const structs = new Map(((net == null ? void 0 : net.structures) || []).map((s) => [s.id, { CA: 0, tc: 0 }])), own = /* @__PURE__ */ new Map();
    for (const c of (net == null ? void 0 : net.catchments) || []) {
      const s = structs.get(c.to);
      if (!s) {
        problems.push({ id: c.id, kind: "catchment", msg: t("hy.no.outlet", { name: c.name }) });
        continue;
      }
      s.CA += c.C * catchmentArea(c.pts, units);
      s.tc = Math.max(s.tc, c.tc);
      const o = own.get(c.to) || { CA: 0, tc: 0 };
      o.CA += c.C * catchmentArea(c.pts, units);
      o.tc = Math.max(o.tc, c.tc);
      own.set(c.to, o);
    }
    const pipes = /* @__PURE__ */ new Map(), byId = new Map(((net == null ? void 0 : net.structures) || []).map((x) => [x.id, x]));
    const ord = order(net || { pipes: [] });
    if (!ord) {
      problems.push({ id: null, kind: "network", msg: t("hy.loop") });
      return { structs, pipes, problems, hydro: h };
    }
    const inl = inletFlows(net, own, h, units, problems), adjAt = /* @__PURE__ */ new Map();
    for (const p of ord) {
      const up = structs.get(p.from), dn = structs.get(p.to);
      if (!up || !dn) continue;
      const tc = Math.max(up.tc, h.minTc), i = idf(tc, h), Qr = units === "m" ? up.CA * i / 360 : up.CA * i;
      const adj = (adjAt.get(p.from) || 0) + (inl.out.get(p.from) || 0) - (inl.in.get(p.from) || 0), Q = adj ? Math.max(0, Qr - adj) : Qr;
      if (adj) adjAt.set(p.to, (adjAt.get(p.to) || 0) + adj);
      const a = byId.get(p.from), b = byId.get(p.to), len2 = Math.hypot(b.x - a.x, b.y - a.y);
      const S = fin17(p.invUp) && fin17(p.invDn) && len2 > 0 ? (p.invUp - p.invDn) / len2 : 0;
      const v2 = (_a = velocity == null ? void 0 : velocity(p)) != null ? _a : S > 0 ? manningFull(diaOf(p, units), S, nOf(p, h), units).V : 0;
      const travel = len2 / Math.max(v2 > 0 ? v2 : h.vAssumed, 1e-6) / 60;
      pipes.set(p.id, __spreadValues({ CA: up.CA, tc, i, Q, travel, len: len2, S }, adj ? { Qr } : {}));
      dn.CA += up.CA;
      dn.tc = Math.max(dn.tc, tc + travel);
    }
    return __spreadValues({ structs, pipes, problems, hydro: h }, inl.res.size ? { inlets: inl.res } : {});
  }
  function sizePipes(net, flows, units = "ft", { sizes = PIPE_SIZES[units === "m" ? "m" : "ft"] } = {}) {
    const per = DIA_UNIT[units === "m" ? "m" : "ft"].perUnit, h = flows.hydro || cleanHydro(net.hydro, units);
    const out = [];
    for (const p of net.pipes) {
      const f = flows.pipes.get(p.id);
      if (!f) continue;
      if (!(f.S > 0)) {
        out.push({ id: p.id, dia: p.dia, Q: f.Q, cap: 0, ok: false, flat: true });
        continue;
      }
      let pick = null;
      for (const d of sizes) {
        const cap2 = manningFull(d / per, f.S, nOf(p, h), units).Q;
        if (cap2 >= f.Q) {
          pick = { dia: d, cap: cap2 };
          break;
        }
      }
      if (!pick) {
        const d = sizes[sizes.length - 1];
        pick = { dia: d, cap: manningFull(d / per, f.S, nOf(p, h), units).Q, none: true };
      }
      out.push({ id: p.id, dia: pick.dia, Q: f.Q, cap: pick.cap, ok: !pick.none });
    }
    return out;
  }
  function hydraulicGrade(net, flows, units = "ft", surface = null) {
    var _a, _b, _c;
    const h = flows.hydro || cleanHydro(net.hydro, units), g = G2(units), problems = [];
    const pipes = /* @__PURE__ */ new Map(), structs = /* @__PURE__ */ new Map();
    const ord = order(net);
    if (!ord) return { pipes, structs, problems: [{ id: null, kind: "network", msg: t("hy.loop") }] };
    const sById = new Map(net.structures.map((s) => [s.id, s]));
    const rimOf = (s) => fin17(s.rim) ? s.rim : surface ? surface.elevationAt(s.x, s.y, 1e-6) : null;
    for (const p of ord.slice().reverse()) {
      const f = flows.pipes.get(p.id);
      if (!f || !fin17(p.invUp) || !fin17(p.invDn)) continue;
      const D3 = diaOf(p, units), nn = nOf(p, h), full = manningFull(D3, f.S, nn, units);
      const below = structs.get(p.to);
      const outlet = !net.pipes.some((q) => q.from === p.to);
      const yn = f.S > 0 ? normalDepth(f.Q, D3, f.S, nn, units) : null;
      const surch = yn === null;
      const startDn = Math.max(p.invDn + (surch ? D3 : yn), outlet ? (_a = h.tailwater) != null ? _a : -Infinity : (_b = below == null ? void 0 : below.hgl) != null ? _b : -Infinity);
      const A = full.A, R2 = D3 / 4, Sf = A > 0 ? Math.pow(f.Q * nn / (K(units) * A * Math.pow(R2, 2 / 3)), 2) : 0;
      const fullFlow = surch || startDn > p.invDn + D3 + 1e-9;
      let hglDn = startDn, hglUp;
      if (fullFlow) hglUp = Math.max(hglDn + Sf * f.len, p.invUp + D3);
      else hglUp = p.invUp + yn;
      const aFlow = fullFlow ? A : partFull(yn, D3).A, V = aFlow > 0 ? f.Q / aFlow : 0, hv = V * V / (2 * g);
      pipes.set(p.id, { hglUp, hglDn, eglUp: hglUp + hv, eglDn: hglDn + hv, yn, full: fullFlow, V, Sf });
      if (fullFlow) problems.push({ id: p.id, kind: "pipe", msg: t("hy.full", { name: p.name }) });
      const sh = hglUp + h.kj * hv;
      const prev2 = structs.get(p.from);
      if (!prev2 || sh > prev2.hgl) structs.set(p.from, { hgl: sh, egl: sh + hv, rim: rimOf(sById.get(p.from)) });
      if (!structs.has(p.to) && outlet) structs.set(p.to, { hgl: hglDn, egl: hglDn + hv, rim: rimOf(sById.get(p.to)) });
    }
    for (const [id, s] of structs) if (fin17(s.rim) && s.hgl > s.rim + 1e-9) problems.push({ id, kind: "structure", msg: t("hy.flood", { name: ((_c = sById.get(id)) == null ? void 0 : _c.name) || id, by: (s.hgl - s.rim).toFixed(2) }) });
    return { pipes, structs, problems };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/sewer.js
  var fin18 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var GAL_FT3 = 0.133680556;
  var SEWER_SIZES = { ft: [8, 10, 12, 15, 18, 21, 24, 27, 30, 36, 42, 48, 54, 60], m: [200, 250, 300, 375, 450, 525, 600, 675, 750, 825, 900, 1050, 1200, 1350, 1500] };
  function SEWER_DEFAULTS(units = "ft") {
    return units === "m" ? { perCap: 350, infil: 0.2, peak: "harmon", pfMin: 1.5, pfMax: 4, n: 0.013, vMin: 0.6, vMax: 3, maxFull: 0.8 } : { perCap: 100, infil: 200, peak: "harmon", pfMin: 1.5, pfMax: 4, n: 0.013, vMin: 2, vMax: 10, maxFull: 0.8 };
  }
  function cleanSewer(o, units = "ft") {
    const d = SEWER_DEFAULTS(units);
    if (!o || typeof o !== "object") return __spreadValues({}, d);
    const pos3 = (v2, dv, max) => fin18(v2) && v2 > 0 && v2 < max ? v2 : dv;
    const non = (v2, dv, max) => fin18(v2) && v2 >= 0 && v2 < max ? v2 : dv;
    const pfMin = pos3(o.pfMin, d.pfMin, 100), pfMax = pos3(o.pfMax, d.pfMax, 100);
    return {
      perCap: non(o.perCap, d.perCap, 1e5),
      infil: non(o.infil, d.infil, 1e6),
      peak: o.peak === "babbitt" ? "babbitt" : "harmon",
      pfMin: Math.min(pfMin, pfMax),
      pfMax: Math.max(pfMin, pfMax),
      n: pos3(o.n, d.n, 1),
      vMin: non(o.vMin, d.vMin, 100),
      vMax: pos3(o.vMax, d.vMax, 100),
      maxFull: fin18(o.maxFull) && o.maxFull > 0 && o.maxFull <= 1 ? o.maxFull : d.maxFull
    };
  }
  function cleanSewLoad(o) {
    if (!o || typeof o !== "object") return null;
    const pop = fin18(o.pop) && o.pop >= 0 && o.pop < 1e9 ? o.pop : 0, area5 = fin18(o.area) && o.area >= 0 && o.area < 1e9 ? o.area : 0;
    return pop || area5 ? { pop, area: area5 } : null;
  }
  function peakingFactor(pop, sw) {
    const P4 = Math.max(0, pop) / 1e3;
    const f = !(P4 > 0) ? sw.pfMax : sw.peak === "babbitt" ? 5 / Math.pow(P4, 0.2) : 1 + 14 / (4 + Math.sqrt(P4));
    return Math.min(sw.pfMax, Math.max(sw.pfMin, f));
  }
  var domFlow = (pop, sw, units) => units === "m" ? pop * sw.perCap / 1e3 / 86400 : pop * sw.perCap * GAL_FT3 / 86400;
  var infFlow = (area5, sw, units) => units === "m" ? area5 * sw.infil / 1e3 : area5 * sw.infil * GAL_FT3 / 86400;
  var diaOf2 = (p, units) => (Number(p.dia) || 0) / DIA_UNIT[units === "m" ? "m" : "ft"].perUnit;
  function sewerFlows(net, units = "ft") {
    const sw = cleanSewer(net == null ? void 0 : net.sewer, units), problems = [];
    const structs = new Map(((net == null ? void 0 : net.structures) || []).map((s) => {
      const l = cleanSewLoad(s.sew);
      return [s.id, { P: (l == null ? void 0 : l.pop) || 0, area: (l == null ? void 0 : l.area) || 0 }];
    }));
    const pipes = /* @__PURE__ */ new Map();
    const ord = flowOrder(net || { pipes: [] });
    if (!ord) {
      problems.push({ id: null, kind: "network", msg: t("hy.loop") });
      return { structs, pipes, problems, sewer: sw };
    }
    const byId = new Map(((net == null ? void 0 : net.structures) || []).map((x) => [x.id, x]));
    for (const p of ord) {
      const up = structs.get(p.from), dn = structs.get(p.to);
      if (!up || !dn) continue;
      const a = byId.get(p.from), b = byId.get(p.to), len2 = Math.hypot(b.x - a.x, b.y - a.y);
      const S = fin18(p.invUp) && fin18(p.invDn) && len2 > 0 ? (p.invUp - p.invDn) / len2 : 0;
      const pf = peakingFactor(up.P, sw), qDom = domFlow(up.P, sw, units) * pf, qInf = infFlow(up.area, sw, units), Q = qDom + qInf;
      const D3 = diaOf2(p, units), full = manningFull(D3, S, sw.n, units);
      const r = { P: up.P, area: up.area, pf, qDom, qInf, Q, S, len: len2, cap: full.Q, vFull: full.V, ratio: full.Q > 0 ? Q / full.Q : null, yn: null, V: null };
      const name = p.name || p.id;
      if (!(S > 0)) problems.push({ id: p.id, kind: "pipe", msg: t("san.p.flat", { name }) });
      else if (Q > 0) {
        r.yn = normalDepth(Q, D3, S, sw.n, units);
        if (r.yn === null) problems.push({ id: p.id, kind: "pipe", msg: t("san.p.over", { name, pct: Math.round(r.ratio * 100), max: Math.round(sw.maxFull * 100) }) });
        else {
          r.V = Q / partFull(r.yn, D3).A;
          if (Q > sw.maxFull * full.Q + 1e-12) problems.push({ id: p.id, kind: "pipe", msg: t("san.p.over", { name, pct: Math.round(r.ratio * 100), max: Math.round(sw.maxFull * 100) }) });
          if (r.V < sw.vMin) problems.push({ id: p.id, kind: "pipe", msg: t("san.p.slow", { name, v: r.V.toFixed(2), min: sw.vMin }) });
          if (r.V > sw.vMax) problems.push({ id: p.id, kind: "pipe", msg: t("san.p.fast", { name, v: r.V.toFixed(2), max: sw.vMax }) });
        }
      }
      pipes.set(p.id, r);
      dn.P += up.P;
      dn.area += up.area;
    }
    return { structs, pipes, problems, sewer: sw };
  }
  function sizeSewers(net, flows, units = "ft", { sizes = SEWER_SIZES[units === "m" ? "m" : "ft"] } = {}) {
    const per = DIA_UNIT[units === "m" ? "m" : "ft"].perUnit, sw = flows.sewer || cleanSewer(net.sewer, units), out = [];
    for (const p of net.pipes) {
      const f = flows.pipes.get(p.id);
      if (!f || !(f.S > 0)) {
        out.push({ id: p.id, dia: p.dia, ok: false });
        continue;
      }
      const d = sizes.find((x) => manningFull(x / per, f.S, sw.n, units).Q * sw.maxFull >= f.Q);
      out.push(d === void 0 ? { id: p.id, dia: sizes[sizes.length - 1], ok: false } : { id: p.id, dia: d, ok: true });
    }
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/water-objects.js
  var fin19 = Number.isFinite;
  var num2 = (v2, d = null) => typeof v2 === "number" && fin19(v2) ? v2 : d;
  var str2 = (v2, n = 120) => String(v2 != null ? v2 : "").replace(/[\u0000-\u001f\u007f]/g, " ").trim().slice(0, n);
  var FITTING_KINDS = ["hydrant", "valve", "airvalve", "blowoff", "meter"];
  var MAX_FITTINGS = 5e3;
  function cleanFittings(list2, water) {
    const nodes = new Set(((water == null ? void 0 : water.nodes) || []).map((n) => n.id)), pipes = new Set(((water == null ? void 0 : water.pipes) || []).map((p) => p.id)), seen = /* @__PURE__ */ new Set(), out = [];
    for (const f of (Array.isArray(list2) ? list2 : []).slice(0, MAX_FITTINGS)) {
      if (!f || typeof f !== "object" || !FITTING_KINDS.includes(f.kind)) continue;
      const id = /^wf\d{1,16}$/.test(String(f.id)) ? String(f.id) : null;
      if (!id || seen.has(id)) continue;
      const h = f.host || {};
      let host = null;
      if (typeof h.node === "string" && nodes.has(h.node)) host = { node: h.node };
      else if (typeof h.pipe === "string" && pipes.has(h.pipe)) host = { pipe: h.pipe, t: Math.min(1, Math.max(0, num2(h.t, 0.5))) };
      if (!host) continue;
      if (f.kind === "hydrant" && !host.node) continue;
      seen.add(id);
      out.push(__spreadProps(__spreadValues({ id, kind: f.kind, host }, num2(f.dia) > 0 ? { dia: f.dia } : {}), { name: str2(f.name, 60), note: str2(f.note, 200) }));
    }
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/water.js
  var G3 = 9.80665;
  var FT = 0.3048;
  var INCH = 0.0254;
  var GPM = 630902e-10;
  var LS = 1e-3;
  var MM = 1e-3;
  var PSI_PER_FT = 0.433527;
  var KPA_PER_M = 9.80665;
  var LIMITS = { nodes: 5e3, pipes: 8e3, text: 120, pattern: 1e3, curve: 3 };
  var si = (units) => units === "m" ? { len: 1, dia: MM, q: LS, p: KPA_PER_M } : { len: FT, dia: INCH, q: GPM, p: PSI_PER_FT / FT };
  var str3 = (v2, n = LIMITS.text) => String(v2 != null ? v2 : "").replace(/[\u0000-\u001f]/g, " ").trim().slice(0, n);
  var num3 = (v2, d = null) => {
    const x = typeof v2 === "number" ? v2 : typeof v2 === "string" && v2.trim() !== "" ? Number(v2) : NaN;
    return Number.isFinite(x) ? x : d;
  };
  var pos = (v2, d = null) => {
    const x = num3(v2);
    return x != null && x > 0 ? x : d;
  };
  var defaults = (units) => units === "m" ? { minP: 140, maxP: 700, vMax: 3, c: 130, step: 3600, duration: 24, pattern: [] } : { minP: 20, maxP: 100, vMax: 10, c: 130, step: 3600, duration: 24, pattern: [] };
  var emptyWater = (units) => ({ nodes: [], pipes: [], settings: defaults(units) });
  function cleanWater(raw, units) {
    var _a;
    const out = emptyWater(units);
    if (!raw || typeof raw !== "object") return out;
    const d = defaults(units), s = raw.settings || {};
    out.settings = {
      minP: pos(s.minP, d.minP),
      maxP: pos(s.maxP, d.maxP),
      vMax: pos(s.vMax, d.vMax),
      c: Math.min(200, pos(s.c, d.c)),
      step: Math.max(60, Math.min(86400, Math.round(pos(s.step, d.step)))),
      duration: Math.max(1, Math.min(720, pos(s.duration, d.duration))),
      pattern: (Array.isArray(s.pattern) ? s.pattern : []).slice(0, LIMITS.pattern).map((v2) => Math.max(0, num3(v2, 1)))
    };
    const ids = /* @__PURE__ */ new Set();
    for (const n of (Array.isArray(raw.nodes) ? raw.nodes : []).slice(0, LIMITS.nodes)) {
      if (!n || typeof n !== "object") continue;
      const id = str3(n.id, 40);
      if (!id || ids.has(id)) continue;
      const x = num3(n.x), y = num3(n.y);
      if (x == null || y == null) continue;
      const kind = n.kind === "reservoir" || n.kind === "tank" ? n.kind : "junction";
      const node = { id, name: str3(n.name), x, y, z: num3(n.z, null), demand: Math.max(0, num3(n.demand, 0)), kind };
      if (kind === "reservoir") node.head = num3(n.head, null);
      if (kind === "tank") {
        node.level = Math.max(0, num3(n.level, 0));
        node.minLevel = Math.max(0, num3(n.minLevel, 0));
        node.maxLevel = Math.max(node.minLevel, num3(n.maxLevel, Math.max(node.level, node.minLevel + 1)));
        node.level = Math.min(node.maxLevel, Math.max(node.minLevel, node.level));
        node.diameter = pos(n.diameter, units === "m" ? 10 : 30);
      }
      ids.add(id);
      out.nodes.push(node);
    }
    const pids = /* @__PURE__ */ new Set();
    for (const p of (Array.isArray(raw.pipes) ? raw.pipes : []).slice(0, LIMITS.pipes)) {
      if (!p || typeof p !== "object") continue;
      const id = str3(p.id, 40), a = str3(p.a, 40), b = str3(p.b, 40);
      if (!id || pids.has(id) || !ids.has(a) || !ids.has(b) || a === b) continue;
      const kind = p.kind === "pump" || p.kind === "prv" ? p.kind : "pipe";
      const q = { id, name: str3(p.name), a, b, kind, status: p.status === "closed" ? "closed" : "open" };
      q.length = pos(p.length, null);
      q.d = pos(p.d, null);
      q.c = Math.min(200, (_a = pos(p.c, null)) != null ? _a : 0) || null;
      q.minor = Math.max(0, num3(p.minor, 0));
      if (kind === "pipe") q.check = p.check === true;
      if (kind === "prv") q.setting = Math.max(0, num3(p.setting, 0));
      if (kind === "pump") {
        const cv = (Array.isArray(p.curve) ? p.curve : []).slice(0, LIMITS.curve).map((r) => Array.isArray(r) ? [num3(r[0]), num3(r[1])] : null).filter((r) => r && r[0] != null && r[1] != null && r[0] >= 0 && r[1] >= 0);
        q.curve = cv;
        q.pattern = (Array.isArray(p.pattern) ? p.pattern : []).slice(0, LIMITS.pattern).map((v2) => num3(v2, 1) > 0 ? 1 : 0);
      }
      pids.add(id);
      out.pipes.push(q);
    }
    const fit2 = cleanFittings(raw.fittings, out);
    if (fit2.length) out.fittings = fit2;
    return out;
  }
  function pumpCurve(curve) {
    const c = [...curve || []].sort((x, y) => x[0] - y[0]);
    if (c.length === 1) {
      const [q1, h1] = c[0];
      if (!(q1 > 0 && h1 > 0)) return null;
      const h0 = 1.33334 * h1, q2 = 2 * q1, h2 = 0;
      const n = Math.log((h0 - h2) / (h0 - h1)) / Math.log(q2 / q1);
      return { h0, r: (h0 - h1) / Math.pow(q1, n), n };
    }
    if (c.length === 3 && c[0][0] === 0) {
      const [, h0] = c[0], [q1, h1] = c[1], [q2, h2] = c[2];
      if (!(h0 > h1 && h1 > h2 && q2 > q1 && q1 > 0)) return null;
      const n = Math.log((h0 - h2) / (h0 - h1)) / Math.log(q2 / q1);
      return { h0, r: (h0 - h1) / Math.pow(q1, n), n };
    }
    if (c.length === 3) {
      const [q0, h0] = c[0], [q1, h1] = c[1], [q2, h2] = c[2];
      if (!(h0 > h1 && h1 > h2 && q2 > q1 && q1 > q0)) return null;
      const hh = h0 + (h0 - h1) * (q0 / Math.max(1e-12, q1 - q0)) * 0;
      const n = Math.log((hh - h2) / (hh - h1)) / Math.log(q2 / q1);
      return { h0: hh, r: (hh - h1) / Math.pow(q1, n), n };
    }
    return null;
  }
  function solve(water, units, opts = {}) {
    var _a, _b, _c, _d, _e, _f;
    const W = cleanWater(water, units), K3 = si(units), S = W.settings;
    const nodes = W.nodes, N = nodes.length;
    const idx = new Map(nodes.map((n, i) => [n.id, i]));
    const mult = (_a = opts.mult) != null ? _a : 1;
    const problems = [];
    const z = nodes.map((n) => n.z == null ? 0 : n.z * K3.len);
    nodes.forEach((n, i) => {
      if (n.z == null && n.kind !== "reservoir") problems.push({ code: "noelev", id: n.id });
    });
    const fixedHead = new Array(N).fill(null);
    nodes.forEach((n, i) => {
      var _a2, _b2, _c2, _d2;
      if (n.kind === "reservoir") fixedHead[i] = (n.head == null ? (_a2 = n.z) != null ? _a2 : 0 : n.head) * K3.len;
      else if (n.kind === "tank") fixedHead[i] = z[i] + ((_d2 = (_c2 = (_b2 = opts.levels) == null ? void 0 : _b2[n.id]) != null ? _c2 : n.level) != null ? _d2 : 0) * K3.len;
    });
    const dem = nodes.map((n) => n.kind === "junction" ? n.demand * mult * K3.q : 0);
    for (const [id, f] of Object.entries(opts.extra || {})) {
      const i = idx.get(id);
      if (i != null && nodes[i].kind === "junction") dem[i] += f * K3.q;
    }
    const L = [];
    for (const p of W.pipes) {
      const a = idx.get(p.a), b = idx.get(p.b);
      const k = { id: p.id, src: p, kind: p.kind, a, b, status: p.status === "closed" ? "closed" : "open", check: p.check === true };
      if (p.kind === "pump") {
        const off = opts.pumpOn && opts.pumpOn[p.id] === false;
        k.pc = pumpCurve((p.curve || []).map(([q, h]) => [q * K3.q, h * K3.len]));
        if (!k.pc) {
          problems.push({ code: "pumpcurve", id: p.id });
          k.status = "closed";
        }
        if (off) k.status = "closed";
        k.q0 = ((_d = (_c = p.curve) == null ? void 0 : _c[Math.min(1, (((_b = p.curve) == null ? void 0 : _b.length) || 1) - 1)]) == null ? void 0 : _d[0]) * K3.q || 1e-3;
      } else {
        const len2 = ((_e = p.length) != null ? _e : Math.hypot(nodes[a].x - nodes[b].x, nodes[a].y - nodes[b].y)) * K3.len;
        const D3 = ((_f = p.d) != null ? _f : 0) * K3.dia;
        if (!(D3 > 0)) {
          problems.push({ code: "nodiameter", id: p.id });
          k.status = "closed";
          k.D = 0.1;
        } else k.D = D3;
        if (!(len2 > 0)) {
          k.L = 1;
          if (p.kind === "pipe") problems.push({ code: "nolength", id: p.id });
        } else k.L = len2;
        k.C = p.c || S.c;
        k.r = 10.67 * k.L / (Math.pow(k.C, 1.852) * Math.pow(k.D, 4.871));
        k.m = 8 * (p.minor || 0) / (Math.PI * Math.PI * G3 * Math.pow(k.D, 4));
        k.q0 = Math.PI * k.D * k.D / 4 * 0.3;
        if (p.kind === "prv") {
          k.hs = (nodes[b].z == null ? 0 : nodes[b].z * K3.len) + (p.setting || 0) / K3.p;
          k.status = p.status === "closed" ? "closed" : "active";
        }
      }
      L.push(k);
    }
    const Q = L.map((k) => k.status === "closed" ? 0 : k.q0);
    const H = nodes.map((n, i) => fixedHead[i] != null ? fixedHead[i] : Math.max(...fixedHead.filter((h) => h != null), 0));
    const QMIN = 1e-7;
    const link = (k, q) => {
      if (k.status === "closed") return [q * 1e8, 1e8];
      if (k.kind === "pump") {
        const c = k.pc, qq = Math.max(q, QMIN);
        return [-(c.h0 - c.r * Math.pow(qq, c.n)), Math.max(c.r * c.n * Math.pow(qq, c.n - 1), 1e-6)];
      }
      const aq = Math.max(Math.abs(q), QMIN);
      const f = (k.r * Math.pow(aq, 0.852) + k.m * aq) * q;
      return [f, Math.max(1.852 * k.r * Math.pow(aq, 0.852) + 2 * k.m * aq, 1e-9)];
    };
    let converged = false, it = 0, statusChanged = true, reach = new Array(N).fill(false);
    const qprv = /* @__PURE__ */ new Map();
    for (it = 1; it <= 300; it++) {
      const fh = fixedHead.slice();
      for (const k of L) if (k.kind === "prv" && k.status === "active") fh[k.b] = k.hs;
      const P4 = new Array(L.length), Y = new Array(L.length);
      L.forEach((k, i) => {
        if (k.kind === "prv" && k.status === "active") {
          P4[i] = 0;
          Y[i] = 0;
          return;
        }
        const [f, g] = link(k, Q[i]);
        P4[i] = 1 / g;
        Y[i] = Q[i] - f / g;
        if (k.status === "closed") {
          P4[i] = 1e-8;
          Y[i] = Q[i];
        }
      });
      const adj = Array.from({ length: N }, () => []);
      L.forEach((k, i) => {
        if (P4[i] > 0 && !(k.status === "closed")) {
          adj[k.a].push(k.b);
          adj[k.b].push(k.a);
        }
      });
      reach = new Array(N).fill(false);
      const stack = [];
      for (let i = 0; i < N; i++) if (fh[i] != null) {
        reach[i] = true;
        stack.push(i);
      }
      while (stack.length) {
        const u4 = stack.pop();
        for (const v2 of adj[u4]) if (!reach[v2]) {
          reach[v2] = true;
          stack.push(v2);
        }
      }
      const unk = [];
      const pos0 = new Array(N).fill(-1);
      for (let i = 0; i < N; i++) if (fh[i] == null && reach[i]) {
        pos0[i] = unk.length;
        unk.push(i);
      }
      const M = unk.length;
      const diag = new Float64Array(M), rhs = new Float64Array(M), rows = Array.from({ length: M }, () => []);
      const extra = new Float64Array(N);
      for (const k of L) if (k.kind === "prv" && k.status === "active") {
        const qp = qprv.get(k.id) || 0;
        extra[k.a] += qp;
      }
      for (let j = 0; j < M; j++) rhs[j] = -(dem[unk[j]] + extra[unk[j]]);
      L.forEach((k, i) => {
        if (!(P4[i] > 0)) return;
        const ua = pos0[k.a], ub = pos0[k.b];
        if (ub >= 0) {
          diag[ub] += P4[i];
          rhs[ub] += Y[i];
          if (ua >= 0) rows[ub].push([ua, -P4[i]]);
          else if (fh[k.a] != null) rhs[ub] += P4[i] * fh[k.a];
        }
        if (ua >= 0) {
          diag[ua] += P4[i];
          rhs[ua] -= Y[i];
          if (ub >= 0) rows[ua].push([ub, -P4[i]]);
          else if (fh[k.b] != null) rhs[ua] += P4[i] * fh[k.b];
        }
      });
      const Hn = solveSpd(M, diag, rows, rhs, unk.map((i) => H[i]));
      for (let j = 0; j < M; j++) H[unk[j]] = Hn[j];
      for (let i = 0; i < N; i++) if (fh[i] != null) H[i] = fh[i];
      let dq = 0, sq = 0;
      L.forEach((k, i) => {
        let qn;
        if (k.kind === "prv" && k.status === "active") qn = null;
        else if (!reach[k.a] && !reach[k.b]) qn = 0;
        else if (k.status === "closed") qn = 0;
        else qn = P4[i] * (H[k.a] - H[k.b]) + Y[i];
        if (qn != null) {
          dq += Math.abs(qn - Q[i]);
          sq += Math.abs(qn);
          Q[i] = qn;
        }
      });
      for (const k of L) if (k.kind === "prv" && k.status === "active") {
        let qp = dem[k.b];
        L.forEach((o, i) => {
          if (o === k) return;
          if (o.a === k.b) qp += Q[i];
          if (o.b === k.b) qp -= Q[i];
        });
        dq += Math.abs(qp - (Q[L.indexOf(k)] || 0));
        sq += Math.abs(qp);
        Q[L.indexOf(k)] = qp;
        qprv.set(k.id, qp);
      }
      statusChanged = false;
      L.forEach((k, i) => {
        var _a2;
        if (k.src.status === "closed" || k.kind === "pump" && k.status === "closed" && (!k.pc || ((_a2 = opts.pumpOn) == null ? void 0 : _a2[k.id]) === false)) return;
        const dh = H[k.a] - H[k.b];
        if (k.kind === "pipe" && k.check) {
          if (k.status === "open" && Q[i] < -1e-9 && dh < 0) {
            k.status = "closed";
            Q[i] = 0;
            statusChanged = true;
          } else if (k.status === "closed" && dh > 1e-9) {
            k.status = "open";
            statusChanged = true;
          }
        } else if (k.kind === "pump") {
          if (k.status === "open" && Q[i] < -1e-9) {
            k.status = "closed";
            Q[i] = 0;
            statusChanged = true;
          } else if (k.status === "closed" && k.pc && dh + k.pc.h0 > 1e-6) {
            k.status = "open";
            Q[i] = k.q0;
            statusChanged = true;
          }
        } else if (k.kind === "prv") {
          if (k.status === "active" && Q[i] < -1e-9) {
            k.status = "closed";
            Q[i] = 0;
            statusChanged = true;
          } else if (k.status === "active" && H[k.a] < k.hs - 1e-6) {
            k.status = "open";
            Q[i] = k.q0;
            statusChanged = true;
          } else if (k.status === "open" && H[k.b] > k.hs + 1e-6) {
            k.status = "active";
            qprv.set(k.id, Math.max(0, Q[i]));
            statusChanged = true;
          } else if (k.status === "closed" && H[k.a] > k.hs + 1e-6 && H[k.b] < k.hs) {
            k.status = "active";
            qprv.set(k.id, 0);
            statusChanged = true;
          }
        }
      });
      if (!statusChanged && sq > 0 && dq / sq < 1e-7) {
        converged = true;
        break;
      }
      if (!statusChanged && sq === 0 && it > 1) {
        converged = true;
        break;
      }
    }
    if (!converged) problems.push({ code: "noconverge", iterations: it });
    const totals = { demand: 0, supplied: 0 };
    const outNodes = /* @__PURE__ */ new Map(), outPipes = /* @__PURE__ */ new Map();
    nodes.forEach((n, i) => {
      const connected = reach[i];
      const head = connected ? H[i] / K3.len : null;
      const pressure = connected && n.kind === "junction" ? (H[i] - z[i]) * K3.p : null;
      const d = dem[i] / K3.q;
      if (n.kind === "junction") totals.demand += d;
      if (n.kind === "junction" && !connected) problems.push({ code: "isolated", id: n.id });
      outNodes.set(n.id, { head, pressure, demand: d, kind: n.kind, z: n.z });
      if (pressure != null && pressure < S.minP && dem[i] >= 0) problems.push({ code: "lowp", id: n.id, value: pressure, limit: S.minP });
      if (pressure != null && pressure > S.maxP) problems.push({ code: "highp", id: n.id, value: pressure, limit: S.maxP });
      if (pressure != null && pressure < 0) problems.push({ code: "negp", id: n.id, value: pressure });
    });
    L.forEach((k, i) => {
      var _a2, _b2;
      const q = Q[i] / K3.q;
      let v2 = null, hl = (H[k.a] - H[k.b]) / K3.len, hl1000 = null;
      if (k.kind !== "pump") {
        v2 = Math.abs(Q[i]) / (Math.PI * k.D * k.D / 4) / K3.len;
        hl1000 = k.kind === "pipe" ? Math.abs(hl) / (k.L / K3.len / 1e3) : null;
        if (k.kind === "pipe" && v2 > S.vMax) problems.push({ code: "fast", id: k.id, value: v2, limit: S.vMax });
      }
      outPipes.set(k.id, { q, v: v2, hl, hl1000, status: k.status, kind: k.kind });
      if (k.kind === "pump" && k.pc && k.status === "open" && Q[i] > 2 * (((_b2 = (_a2 = k.src.curve) == null ? void 0 : _a2[Math.min(1, k.src.curve.length - 1)]) == null ? void 0 : _b2[0]) || Infinity) * K3.q) problems.push({ code: "pumpfar", id: k.id });
    });
    for (const n of nodes) if (n.kind === "reservoir" || n.kind === "tank") {
      let inflow = 0;
      const i = idx.get(n.id);
      L.forEach((k, j) => {
        if (k.b === i) inflow += Q[j];
        if (k.a === i) inflow -= Q[j];
      });
      outNodes.get(n.id).inflow = inflow / K3.q;
      if (inflow < 0) totals.supplied -= inflow / K3.q;
    }
    return { ok: converged && !problems.some((p) => p.code === "noconverge"), converged, iterations: it, nodes: outNodes, pipes: outPipes, problems, totals, units };
  }
  function solveSpd(M, diag, rows, rhs, x0) {
    if (M === 0) return [];
    if (M <= 250) {
      const A = Array.from({ length: M }, () => new Float64Array(M));
      for (let i = 0; i < M; i++) {
        A[i][i] = diag[i];
        for (const [j, v2] of rows[i]) A[i][j] += v2;
      }
      for (let j = 0; j < M; j++) {
        let s = A[j][j];
        for (let k = 0; k < j; k++) s -= A[j][k] * A[j][k];
        const d = Math.sqrt(Math.max(s, 1e-30));
        A[j][j] = d;
        for (let i = j + 1; i < M; i++) {
          let t2 = A[i][j];
          for (let k = 0; k < j; k++) t2 -= A[i][k] * A[j][k];
          A[i][j] = t2 / d;
        }
      }
      const y = new Float64Array(M), x2 = new Float64Array(M);
      for (let i = 0; i < M; i++) {
        let t2 = rhs[i];
        for (let k = 0; k < i; k++) t2 -= A[i][k] * y[k];
        y[i] = t2 / A[i][i];
      }
      for (let i = M - 1; i >= 0; i--) {
        let t2 = y[i];
        for (let k = i + 1; k < M; k++) t2 -= A[k][i] * x2[k];
        x2[i] = t2 / A[i][i];
      }
      return x2;
    }
    const mul = (v2, out) => {
      for (let i = 0; i < M; i++) {
        let s = diag[i] * v2[i];
        for (const [j, a] of rows[i]) s += a * v2[j];
        out[i] = s;
      }
    };
    const x = Float64Array.from(x0), r = new Float64Array(M), z = new Float64Array(M), p = new Float64Array(M), Ap = new Float64Array(M);
    mul(x, Ap);
    for (let i = 0; i < M; i++) r[i] = rhs[i] - Ap[i];
    for (let i = 0; i < M; i++) {
      z[i] = r[i] / diag[i];
      p[i] = z[i];
    }
    let rz = 0;
    for (let i = 0; i < M; i++) rz += r[i] * z[i];
    let bn = 0;
    for (let i = 0; i < M; i++) bn += rhs[i] * rhs[i];
    bn = Math.sqrt(bn) || 1;
    for (let k = 0; k < Math.max(2e3, M * 4); k++) {
      let rn = 0;
      for (let i = 0; i < M; i++) rn += r[i] * r[i];
      if (Math.sqrt(rn) < 1e-13 * bn) break;
      mul(p, Ap);
      let pAp = 0;
      for (let i = 0; i < M; i++) pAp += p[i] * Ap[i];
      if (!(pAp > 0)) break;
      const al = rz / pAp;
      for (let i = 0; i < M; i++) {
        x[i] += al * p[i];
        r[i] -= al * Ap[i];
        z[i] = r[i] / diag[i];
      }
      let rz2 = 0;
      for (let i = 0; i < M; i++) rz2 += r[i] * z[i];
      const be = rz2 / rz;
      rz = rz2;
      for (let i = 0; i < M; i++) p[i] = z[i] + be * p[i];
    }
    return x;
  }
  function fireFlow(water, units, nodeId, { flow, residual, mult = 1 } = {}) {
    const W = cleanWater(water, units), d = defaults(units);
    const target = residual != null ? residual : units === "m" ? 140 : 20;
    const lowest2 = (f) => {
      const r = solve(W, units, { mult, extra: { [nodeId]: f } });
      let m = Infinity, at = null;
      for (const [id, n] of r.nodes) if (n.pressure != null && n.pressure < m) {
        m = n.pressure;
        at = id;
      }
      return { r, min: m, at };
    };
    const node = W.nodes.find((n) => n.id === nodeId);
    if (!node || node.kind !== "junction") return { error: "node" };
    const atFlow = flow != null ? lowest2(flow) : null;
    let lo = 0, hi = units === "m" ? 200 : 3e3, hiR = lowest2(hi);
    let grow = 0;
    while (hiR.min >= target && grow++ < 6) {
      lo = hi;
      hi *= 2;
      hiR = lowest2(hi);
    }
    const base = lowest2(0);
    let available = null;
    if (base.min >= target) {
      for (let i = 0; i < 40; i++) {
        const mid = (lo + hi) / 2;
        if (lowest2(mid).min >= target) lo = mid;
        else hi = mid;
      }
      available = lo;
    }
    return { atFlow: atFlow && { flow, minPressure: atFlow.min, at: atFlow.at, nodePressure: atFlow.r.nodes.get(nodeId).pressure, problems: atFlow.r.problems }, available, residual: target, base: base.min, d };
  }
  function extended(water, units, { hours, step } = {}) {
    var _a;
    const W = cleanWater(water, units), K3 = si(units), S = W.settings;
    const dt = step || S.step, T = Math.round((hours != null ? hours : S.duration) * 3600 / dt);
    const levels2 = {};
    for (const n of W.nodes) if (n.kind === "tank") levels2[n.id] = n.level;
    const steps = [], problems = [];
    for (let s = 0; s <= T; s++) {
      const mult = S.pattern.length ? S.pattern[s % S.pattern.length] : 1;
      const pumpOn = {};
      for (const p of W.pipes) if (p.kind === "pump" && ((_a = p.pattern) == null ? void 0 : _a.length)) pumpOn[p.id] = p.pattern[s % p.pattern.length] > 0;
      const r = solve(W, units, { mult, levels: levels2, pumpOn });
      const tanks = {};
      for (const n of W.nodes) if (n.kind === "tank") tanks[n.id] = { level: levels2[n.id], inflow: r.nodes.get(n.id).inflow };
      steps.push({ t: s * dt, mult, nodes: r.nodes, pipes: r.pipes, tanks, ok: r.ok, problems: r.problems });
      if (s === T) break;
      for (const n of W.nodes) if (n.kind === "tank") {
        const inflow = (r.nodes.get(n.id).inflow || 0) * K3.q;
        const areaSI = Math.PI * Math.pow(n.diameter * K3.len, 2) / 4;
        let lv = levels2[n.id] + inflow * dt / areaSI / K3.len;
        if (lv > n.maxLevel) {
          problems.push({ code: "tankfull", id: n.id, t: (s + 1) * dt });
          lv = n.maxLevel;
        }
        if (lv < n.minLevel) {
          problems.push({ code: "tankempty", id: n.id, t: (s + 1) * dt });
          lv = n.minLevel;
        }
        levels2[n.id] = lv;
      }
    }
    return { steps, problems, dt };
  }
  function writeInp(water, units) {
    var _a, _b, _c, _d, _e;
    const W = cleanWater(water, units), M = units === "m", f = (v2, d = 4) => v2 == null ? "" : String(Math.round(v2 * __pow(10, d)) / __pow(10, d));
    const L = ["[TITLE]", "CadCraft water mains", "", "[JUNCTIONS]", ";ID  Elevation  Demand"];
    for (const n of W.nodes) if (n.kind === "junction") L.push(`${n.id}	${f((_a = n.z) != null ? _a : 0)}	${f(n.demand)}`);
    L.push("", "[RESERVOIRS]", ";ID  Head");
    for (const n of W.nodes) if (n.kind === "reservoir") L.push(`${n.id}	${f((_c = (_b = n.head) != null ? _b : n.z) != null ? _c : 0)}`);
    L.push("", "[TANKS]", ";ID  Elevation  InitLevel  MinLevel  MaxLevel  Diameter  MinVol");
    for (const n of W.nodes) if (n.kind === "tank") L.push(`${n.id}	${f((_d = n.z) != null ? _d : 0)}	${f(n.level)}	${f(n.minLevel)}	${f(n.maxLevel)}	${f(n.diameter)}	0`);
    L.push("", "[PIPES]", ";ID  Node1  Node2  Length  Diameter  Roughness  MinorLoss  Status");
    const pipeLen = (p) => {
      var _a2;
      return (_a2 = p.length) != null ? _a2 : Math.hypot(W.nodes.find((n) => n.id === p.a).x - W.nodes.find((n) => n.id === p.b).x, W.nodes.find((n) => n.id === p.a).y - W.nodes.find((n) => n.id === p.b).y);
    };
    for (const p of W.pipes) if (p.kind === "pipe") L.push(`${p.id}	${p.a}	${p.b}	${f(pipeLen(p))}	${f(p.d)}	${f((_e = p.c) != null ? _e : W.settings.c)}	${f(p.minor)}	${p.status === "closed" ? "Closed" : p.check ? "CV" : "Open"}`);
    L.push("", "[PUMPS]", ";ID  Node1  Node2  Parameters");
    const curves = [];
    for (const p of W.pipes) if (p.kind === "pump") {
      curves.push(p);
      L.push(`${p.id}	${p.a}	${p.b}	HEAD C_${p.id}`);
    }
    L.push("", "[VALVES]", ";ID  Node1  Node2  Diameter  Type  Setting  MinorLoss");
    for (const p of W.pipes) if (p.kind === "prv") L.push(`${p.id}	${p.a}	${p.b}	${f(p.d)}	PRV	${f(p.setting)}	${f(p.minor)}`);
    L.push("", "[CURVES]", ";ID  Flow  Head");
    for (const p of curves) for (const [q, h] of p.curve) L.push(`C_${p.id}	${f(q)}	${f(h)}`);
    if (W.settings.pattern.length) {
      L.push("", "[PATTERNS]");
      for (let i = 0; i < W.settings.pattern.length; i += 6) L.push("1	" + W.settings.pattern.slice(i, i + 6).map((v2) => f(v2)).join("	"));
    }
    L.push("", "[TIMES]", `Duration	${W.settings.duration}:00`, `Hydraulic Timestep	${Math.round(W.settings.step / 3600 * 100) / 100 >= 1 ? Math.round(W.settings.step / 3600) + ":00" : "0:" + String(Math.round(W.settings.step / 60)).padStart(2, "0")}`);
    L.push("", "[OPTIONS]", `Units	${M ? "LPS" : "GPM"}`, "Headloss	H-W", M ? "Pattern	1" : "Pattern	1", "", "[COORDINATES]", ";Node  X  Y");
    for (const n of W.nodes) L.push(`${n.id}	${f(n.x)}	${f(n.y)}`);
    L.push("", "[END]", "");
    return L.join("\n");
  }
  function readInp(text, units) {
    var _a;
    const notes = [];
    const src = String(text || "");
    if (src.length > 8 * 1024 * 1024) return { water: null, notes: ["too-big"] };
    const sec = {};
    let cur = null;
    for (const raw of src.split(/\r?\n/)) {
      const line3 = raw.replace(/;.*$/, "").trim();
      if (!line3) continue;
      const m = line3.match(/^\[(\w+)\]/);
      if (m) {
        cur = m[1].toUpperCase();
        sec[cur] = sec[cur] || [];
        continue;
      }
      if (cur) sec[cur].push(line3.split(/\s+/));
    }
    let fileUnits = "GPM";
    for (const r of sec.OPTIONS || []) if (/^units$/i.test(r[0])) fileUnits = String(r[1] || "").toUpperCase();
    for (const r of sec.OPTIONS || []) if (/^headloss$/i.test(r[0]) && !/^H-W$/i.test(r[1] || "")) notes.push("headloss:" + r[1]);
    const isSi = fileUnits === "LPS";
    if (!isSi && fileUnits !== "GPM") {
      notes.push("units:" + fileUnits);
      return { water: null, notes };
    }
    const u4 = isSi ? "m" : "ft";
    const W = emptyWater(u4);
    const xy4 = /* @__PURE__ */ new Map();
    for (const r of sec.COORDINATES || []) xy4.set(r[0], [num3(r[1], 0), num3(r[2], 0)]);
    const place3 = (id) => xy4.get(id) || [0, 0];
    for (const r of sec.JUNCTIONS || []) W.nodes.push({ id: r[0], name: "", x: place3(r[0])[0], y: place3(r[0])[1], z: num3(r[1], 0), demand: num3(r[2], 0), kind: "junction" });
    for (const r of sec.RESERVOIRS || []) W.nodes.push({ id: r[0], name: "", x: place3(r[0])[0], y: place3(r[0])[1], z: num3(r[1], 0), demand: 0, kind: "reservoir", head: num3(r[1], 0) });
    for (const r of sec.TANKS || []) W.nodes.push({ id: r[0], name: "", x: place3(r[0])[0], y: place3(r[0])[1], z: num3(r[1], 0), demand: 0, kind: "tank", level: num3(r[2], 0), minLevel: num3(r[3], 0), maxLevel: num3(r[4], 1), diameter: num3(r[5], 10) });
    for (const r of sec.PIPES || []) {
      const st = String(r[7] || "Open").toUpperCase();
      W.pipes.push({ id: r[0], name: "", a: r[1], b: r[2], kind: "pipe", length: num3(r[3]), d: num3(r[4]), c: num3(r[5]), minor: num3(r[6], 0), status: st === "CLOSED" ? "closed" : "open", check: st === "CV" });
    }
    const curves = /* @__PURE__ */ new Map();
    for (const r of sec.CURVES || []) {
      const c = curves.get(r[0]) || [];
      c.push([num3(r[1], 0), num3(r[2], 0)]);
      curves.set(r[0], c);
    }
    for (const r of sec.PUMPS || []) {
      const i = r.findIndex((x) => /^head$/i.test(x));
      if (i < 0) {
        notes.push("pump-power:" + r[0]);
        continue;
      }
      W.pipes.push({ id: r[0], name: "", a: r[1], b: r[2], kind: "pump", curve: curves.get(r[i + 1]) || [], status: "open", pattern: [] });
    }
    for (const r of sec.VALVES || []) {
      if (String(r[4]).toUpperCase() !== "PRV") {
        notes.push("valve:" + r[4]);
        continue;
      }
      W.pipes.push({ id: r[0], name: "", a: r[1], b: r[2], kind: "prv", d: num3(r[3]), setting: num3(r[5], 0), minor: num3(r[6], 0), status: "open" });
    }
    const pat = [];
    for (const r of sec.PATTERNS || []) pat.push(...r.slice(1).map((v2) => num3(v2, 1)));
    if (pat.length) W.settings.pattern = pat;
    let patStep = 0;
    for (const r of sec.TIMES || []) {
      const k = r[0].toLowerCase();
      const hh = (s) => {
        const m = String(s || "").match(/^(\d+):?(\d+)?/);
        return m ? Number(m[1]) + Number(m[2] || 0) / 60 : null;
      };
      if (k === "duration") W.settings.duration = hh(r[1]) || W.settings.duration;
      if (k === "hydraulic" && /timestep/i.test(r[1] || "")) {
        const h = hh(r[2]);
        if (h) W.settings.step = Math.round(h * 3600);
      }
      if (k === "pattern" && /timestep/i.test(r[1] || "")) {
        const h = hh(r[2]);
        if (h) patStep = Math.round(h * 3600);
      }
    }
    if (patStep && ((_a = W.settings.pattern) == null ? void 0 : _a.length) && patStep !== W.settings.step && patStep % W.settings.step === 0) {
      const n = patStep / W.settings.step;
      W.settings.pattern = W.settings.pattern.flatMap((v2) => Array(n).fill(v2));
    }
    return { water: cleanWater(W, u4), notes, units: u4 };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/rain.js
  var FT2 = 0.3048;
  function demFromSurface(surface, { cell, units = "ft", bounds = null, maxCells = 4e6, mask = null } = {}) {
    if (!surface) return null;
    const b = bounds || surface.stats().bounds;
    const W = b.maxX - b.minX, H = b.maxY - b.minY;
    if (!(W > 0 && H > 0)) return null;
    let c = cell > 0 ? cell : Math.sqrt(W * H / 4e4);
    while (W / c * (H / c) > maxCells) c *= 1.25;
    const unit3 = units === "m" ? 1 : 1 / FT2, f = units === "m" ? 1 : FT2;
    const nx = Math.max(1, Math.round(W / c)), ny = Math.max(1, Math.round(H / c));
    c = Math.max(W / nx, H / ny);
    const z = new Float64Array(nx * ny);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const x = b.minX + (i + 0.5) * c, y = b.minY + (j + 0.5) * c;
      const v2 = surface.elevationAt(x, y);
      z[j * nx + i] = v2 === null || v2 === void 0 ? NaN : v2 * f;
    }
    const dem = { nx, ny, cell: c, cellM: c * f, unit: unit3, x0: b.minX, y0: b.minY, z, block: new Uint8Array(nx * ny), n: null, loss: null };
    if (mask) {
      for (let k = 0; k < z.length; k++) if (!mask(dem.x0 + (k % nx + 0.5) * c, dem.y0 + (Math.floor(k / nx) + 0.5) * c)) z[k] = NaN;
    }
    return dem;
  }
  var Heap2 = class {
    constructor() {
      this.k = [];
      this.v = [];
    }
    get size() {
      return this.k.length;
    }
    push(key, val) {
      const K3 = this.k, V = this.v;
      let i = K3.length;
      K3.push(key);
      V.push(val);
      while (i > 0) {
        const p = i - 1 >> 1;
        if (K3[p] <= key) break;
        K3[i] = K3[p];
        V[i] = V[p];
        i = p;
      }
      K3[i] = key;
      V[i] = val;
    }
    pop() {
      const K3 = this.k, V = this.v, rv = V[0], lk = K3.pop(), lv = V.pop(), n = K3.length;
      if (n) {
        let i = 0;
        for (; ; ) {
          let c = 2 * i + 1;
          if (c >= n) break;
          if (c + 1 < n && K3[c + 1] < K3[c]) c++;
          if (K3[c] >= lk) break;
          K3[i] = K3[c];
          V[i] = V[c];
          i = c;
        }
        K3[i] = lk;
        V[i] = lv;
      }
      return rv;
    }
  };
  function findDepressions(dem, { minDepth = 5e-3 } = {}) {
    const { nx, ny, z, block } = dem, N = nx * ny;
    const F = new Float64Array(N).fill(Infinity), done = new Uint8Array(N), heap = new Heap2();
    const usable = (k) => !Number.isNaN(z[k]) && !block[k];
    const nb = [[-1, 0], [1, 0], [0, -1], [0, 1]];
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const k = j * nx + i;
      if (!usable(k)) continue;
      let edge = i === 0 || j === 0 || i === nx - 1 || j === ny - 1;
      if (!edge) {
        for (const [di, dj] of nb) if (Number.isNaN(z[k + dj * nx + di])) {
          edge = true;
          break;
        }
      }
      if (edge) {
        F[k] = z[k];
        done[k] = 1;
        heap.push(z[k], k);
      }
    }
    while (heap.size) {
      const k = heap.pop(), i = k % nx, j = (k - i) / nx;
      for (const [di, dj] of nb) {
        const a = i + di, b = j + dj;
        if (a < 0 || b < 0 || a >= nx || b >= ny) continue;
        const m = b * nx + a;
        if (done[m] || !usable(m)) continue;
        done[m] = 1;
        F[m] = Math.max(z[m], F[k]);
        heap.push(F[m], m);
      }
    }
    const label = new Int32Array(N).fill(-1), ponds = [];
    const stack = [];
    for (let k = 0; k < N; k++) {
      if (label[k] >= 0 || !done[k] || F[k] - z[k] <= minDepth) continue;
      const id = ponds.length, p = { id, cells: 0, area: 0, volume: 0, maxDepth: 0, sill: -Infinity, x: 0, y: 0, low: z[k] };
      stack.push(k);
      label[k] = id;
      while (stack.length) {
        const q = stack.pop(), i = q % nx, j = (q - i) / nx, d = F[q] - z[q];
        p.cells++;
        p.volume += d;
        if (d > p.maxDepth) p.maxDepth = d;
        if (F[q] > p.sill) p.sill = F[q];
        if (z[q] < p.low) {
          p.low = z[q];
          p.x = dem.x0 + (i + 0.5) * dem.cell;
          p.y = dem.y0 + (j + 0.5) * dem.cell;
        }
        for (const [di, dj] of nb) {
          const a = i + di, b = j + dj;
          if (a < 0 || b < 0 || a >= nx || b >= ny) continue;
          const m = b * nx + a;
          if (label[m] >= 0 || !done[m] || F[m] - z[m] <= minDepth) continue;
          label[m] = id;
          stack.push(m);
        }
      }
      p.area = p.cells * dem.cellM * dem.cellM;
      p.volume *= dem.cellM * dem.cellM;
      ponds.push(p);
    }
    return { filled: F, label, ponds };
  }
  function alternatingBlock(idf2, duration, step = 5) {
    const n = Math.max(1, Math.round(duration / step)), depths = [];
    let prev2 = 0;
    for (let k = 1; k <= n; k++) {
      const d = idf2(k * step) * k * step / 60;
      depths.push(d - prev2);
      prev2 = d;
    }
    const out = new Array(n);
    let lo = Math.floor((n - 1) / 2), hi = lo + 1, right = true;
    out[lo] = depths[0];
    lo--;
    for (let k = 1; k < n; k++) {
      if (right && hi < n) out[hi++] = depths[k];
      else if (lo >= 0) out[lo--] = depths[k];
      else out[hi++] = depths[k];
      right = !right;
    }
    return out.map((d, k) => ({ t: k * step, i: d * 60 / step }));
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/detention.js
  var G4 = 9.80665;
  function runoffDepth(P4, cn) {
    if (!(cn > 0 && cn <= 100)) return 0;
    const S = 25400 / cn - 254, Ia = 0.2 * S;
    return P4 > Ia ? __pow(P4 - Ia, 2) / (P4 + 0.8 * S) : 0;
  }
  var rainAt = (rain, t2) => {
    if (typeof rain === "number") return rain;
    let v2 = 0;
    for (const r of rain || []) {
      if (r.t <= t2 + 1e-9) v2 = r.i;
      else break;
    }
    return v2;
  };
  function scsHydrograph({ area: area5, cn, tc, rain, duration, dt = 5, tail = null } = {}) {
    const n = Math.max(1, Math.round(duration / dt)), incr = [];
    let cumP = 0, cumQ = 0;
    for (let k = 0; k < n; k++) {
      cumP += rainAt(rain, k * dt) * dt / 60;
      const q2 = runoffDepth(cumP, cn);
      incr.push(q2 - cumQ);
      cumQ = q2;
    }
    const tpH = (dt / 2 + 0.6 * tc) / 60, qp = 0.208 * (area5 / 1e6) / tpH, tpMin = tpH * 60, base = 2.67 * tpMin;
    const total = duration + base + (tail != null ? tail : 0), m = Math.ceil(total / dt) + 1;
    const uh = (t2) => t2 <= 0 || t2 >= base ? 0 : t2 < tpMin ? qp * t2 / tpMin : qp * (base - t2) / (base - tpMin);
    const q = new Array(m).fill(0);
    for (let i = 0; i < m; i++) {
      let s = 0;
      for (let k = 0; k < n; k++) if (incr[k] > 0) s += incr[k] * uh((i - k) * dt - 0);
      q[i] = s;
    }
    let vol = 0, peak = 0, tp = 0;
    for (let i = 0; i < m; i++) {
      vol += q[i] * dt * 60;
      if (q[i] > peak) {
        peak = q[i];
        tp = i * dt;
      }
    }
    return { dt, q, volume: vol, depth: cumQ, peak, tPeak: tp };
  }
  function rationalHydrograph({ c, area: area5, intensity, tc, duration, dt = 5 } = {}) {
    const qp = c * intensity * (area5 / 1e4) / 360, D3 = Math.max(duration, tc), total = D3 + tc, m = Math.ceil(total / dt) + 1, q = [];
    for (let i = 0; i < m; i++) {
      const t2 = i * dt;
      q.push(t2 <= tc ? qp * t2 / tc : t2 <= D3 ? qp : t2 < D3 + tc ? qp * (D3 + tc - t2) / tc : 0);
    }
    let vol = 0;
    for (const v2 of q) vol += v2 * dt * 60;
    return { dt, q, volume: vol, depth: vol / area5 * 1e3, peak: qp, tPeak: tc };
  }
  function stageStorage(def) {
    if (def.kind === "slopes") {
      const out2 = [], { bottom, area0, perimeter0, side, top, step } = def, m = side || 0;
      const n = Math.max(1, Math.ceil((top - bottom) / (step || (top - bottom) / 20) - 1e-9));
      for (let k = 0; k <= n; k++) {
        const h = Math.min(top - bottom, k * (top - bottom) / n);
        out2.push({ z: bottom + h, area: area0 + perimeter0 * m * h + Math.PI * m * m * h * h, storage: area0 * h + perimeter0 * m * h * h / 2 + Math.PI * m * m * __pow(h, 3) / 3 });
      }
      return out2;
    }
    const rows = [...def.rows || []].sort((a, b) => a.z - b.z), out = [];
    let s = 0;
    for (let k = 0; k < rows.length; k++) {
      if (k) {
        const a1 = rows[k - 1].area, a2 = rows[k].area, h = rows[k].z - rows[k - 1].z;
        s += h / 3 * (a1 + a2 + Math.sqrt(a1 * a2));
      }
      out.push({ z: rows[k].z, area: rows[k].area, storage: s });
    }
    return out;
  }
  function deviceFlow(d, z) {
    var _a, _b, _c, _d, _e, _f, _g, _h, _i, _j, _k, _l, _m, _n, _o;
    switch (d.kind) {
      case "orifice":
      case "pipe": {
        const D3 = (_a = d.diameter) != null ? _a : Math.sqrt(4 * d.area / Math.PI), A = (_b = d.area) != null ? _b : Math.PI * D3 * D3 / 4, head = z - d.invert, cd2 = (_c = d.cd) != null ? _c : 0.6;
        if (head <= 0) return 0;
        const full = cd2 * A * Math.sqrt(2 * G4 * (D3 / 2));
        return head < D3 ? full * __pow(head / D3, 1.5) : cd2 * A * Math.sqrt(2 * G4 * (head - D3 / 2));
      }
      case "weir":
      case "spillway": {
        const H = z - d.crest;
        if (H <= 0) return 0;
        const broad = d.kind === "spillway" || d.broad, cw = (_d = d.cw) != null ? _d : broad ? 1.66 : 1.84;
        return cw * (broad ? d.length : Math.max(0, d.length - 0.2 * ((_e = d.contractions) != null ? _e : 2) * H)) * __pow(H, 1.5);
      }
      case "vnotch": {
        const H = z - d.invert;
        if (H <= 0) return 0;
        return 8 / 15 * ((_f = d.cd) != null ? _f : 0.58) * Math.sqrt(2 * G4) * Math.tan(((_g = d.angle) != null ? _g : 90) * Math.PI / 360) * __pow(H, 2.5);
      }
      case "riser": {
        const H = z - d.crest;
        if (H <= 0) return 0;
        const per = (_i = d.perimeter) != null ? _i : Math.PI * ((_h = d.diameter) != null ? _h : 1), qw = ((_j = d.cw) != null ? _j : 1.66) * per * __pow(H, 1.5);
        const A = (_m = d.barrelArea) != null ? _m : Math.PI * __pow((_l = (_k = d.barrel) != null ? _k : d.diameter) != null ? _l : 0.5, 2) / 4, qo = ((_n = d.cd) != null ? _n : 0.6) * A * Math.sqrt(2 * G4 * Math.max(1e-9, z - ((_o = d.barrelInvert) != null ? _o : d.crest - 1)));
        return Math.min(qw, qo);
      }
      default:
        return 0;
    }
  }
  var outletFlow = (devices, z) => (devices || []).reduce((s, d) => s + Math.max(0, deviceFlow(d, z)), 0);
  function interp(xs, ys, x) {
    const n = xs.length;
    if (x <= xs[0]) return ys[0];
    if (x >= xs[n - 1]) return ys[n - 1] + (x - xs[n - 1]) * (ys[n - 1] - ys[n - 2]) / (xs[n - 1] - xs[n - 2] || 1);
    let lo = 0, hi = n - 1;
    while (hi - lo > 1) {
      const m = lo + hi >> 1;
      if (xs[m] <= x) lo = m;
      else hi = m;
    }
    return ys[lo] + (ys[hi] - ys[lo]) * (x - xs[lo]) / (xs[hi] - xs[lo] || 1);
  }
  function routeTable(inflow, dt, { s, o, s0 = 0 } = {}) {
    const T = dt * 60, ind = s.map((v2, k) => 2 * v2 / T + o[k]);
    const outS = [s0], outO = [interp(s, o, s0)];
    let ind1 = 2 * s0 / T - outO[0];
    for (let i = 1; i < inflow.length; i++) {
      const rhs = inflow[i - 1] + inflow[i] + ind1;
      const O2 = Math.max(0, interp(ind, o, rhs)), S2 = Math.max(0, (rhs - O2) * T / 2);
      outS.push(S2);
      outO.push(O2);
      ind1 = rhs - 2 * O2;
    }
    return { storage: outS, q: outO };
  }
  function routePond(inflow, dt, storage, devices, { z0 = null, tailEmpty = 1e-4 } = {}) {
    const zs = storage.map((r2) => r2.z), S = storage.map((r2) => r2.storage), O = zs.map((z2) => outletFlow(devices, z2));
    const zStart = z0 != null ? z0 : zs[0], s0 = interp(zs, S, zStart);
    const r = routeTable(inflow, dt, { s: S, o: O, s0 });
    const z = r.storage.map((v2) => interp(S, zs, v2));
    let peakOut = 0, tPeak = 0, peakIn = 0, zMax = -Infinity, sMax = 0;
    for (let i = 0; i < r.q.length; i++) {
      if (r.q[i] > peakOut) {
        peakOut = r.q[i];
        tPeak = i * dt;
      }
      if (inflow[i] > peakIn) peakIn = inflow[i];
      if (z[i] > zMax) zMax = z[i];
      if (r.storage[i] > sMax) sMax = r.storage[i];
    }
    let drawdown = null;
    const iMax = r.storage.indexOf(sMax);
    for (let i = iMax; i < r.storage.length; i++) if (r.storage[i] <= s0 + Math.max(1e-6, sMax * 1e-3)) {
      drawdown = (i - iMax) * dt;
      break;
    }
    return {
      dt,
      z,
      q: r.q,
      storage: r.storage,
      peakOut,
      peakIn,
      tPeak,
      zMax,
      sMax,
      attenuation: peakIn > 0 ? 1 - peakOut / peakIn : 0,
      drawdown,
      s0,
      volumeIn: inflow.reduce((a, v2, i) => a + (i ? (inflow[i - 1] + v2) / 2 * dt * 60 : 0), 0),
      volumeOut: r.q.reduce((a, v2, i) => a + (i ? (r.q[i - 1] + v2) / 2 * dt * 60 : 0), 0)
    };
  }
  function sizeOrifice(inflow, dt, storage, { target, z0 = null, base = null, cd: cd2 = 0.6, lo = 0.02, hi = 2, devices = [] } = {}) {
    const inv = base != null ? base : storage[0].z, run = (dia) => routePond(inflow, dt, storage, [...devices, { kind: "orifice", invert: inv, diameter: dia, cd: cd2 }], { z0 });
    if (run(lo).peakOut > target) return __spreadProps(__spreadValues({ diameter: lo }, pick(run(lo))), { met: false, reason: "too-small" });
    if (run(hi).peakOut < target) return __spreadProps(__spreadValues({ diameter: hi }, pick(run(hi))), { met: true, reason: "larger-ok" });
    let a = lo, b = hi;
    for (let k = 0; k < 50; k++) {
      const m = (a + b) / 2;
      if (run(m).peakOut > target) b = m;
      else a = m;
    }
    return __spreadProps(__spreadValues({ diameter: a }, pick(run(a))), { met: true });
    function pick(r) {
      return { peakOut: r.peakOut, zMax: r.zMax, sMax: r.sMax };
    }
  }
  function checkPond(res, { top = null, target = null, drawdownMax = 72 * 60, minAttenuation = 0.05 } = {}) {
    const out = [];
    if (top !== null && res.zMax > top + 1e-9) out.push({ code: "overtop", zMax: res.zMax, top, by: res.zMax - top });
    if (target !== null && res.peakOut > target * 1.0001) out.push({ code: "over-target", peakOut: res.peakOut, target });
    if (res.peakIn > 0 && res.attenuation < minAttenuation) out.push({ code: "no-attenuation", attenuation: res.attenuation });
    if (res.drawdown === null) out.push({ code: "draindown", drawdown: null, max: drawdownMax });
    else if (res.drawdown > drawdownMax) out.push({ code: "draindown", drawdown: res.drawdown, max: drawdownMax });
    if (res.sMax <= 1e-9) out.push({ code: "dry" });
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/terrain-section.js
  var EPS2 = 1e-12;
  function lineLength(line3) {
    let L = 0;
    for (let i = 1; i < ((line3 == null ? void 0 : line3.length) || 0); i++) L += Math.hypot(line3[i].x - line3[i - 1].x, line3[i].y - line3[i - 1].y);
    return L;
  }
  function pointAt(line3, d) {
    let acc = 0;
    for (let i = 1; i < line3.length; i++) {
      const p2 = line3[i - 1], q = line3[i], l = Math.hypot(q.x - p2.x, q.y - p2.y);
      if (l <= 0) continue;
      if (d <= acc + l || i === line3.length - 1) {
        const u4 = Math.max(0, Math.min(1, (d - acc) / l));
        return { x: p2.x + (q.x - p2.x) * u4, y: p2.y + (q.y - p2.y) * u4, dir: Math.atan2(q.y - p2.y, q.x - p2.x) };
      }
      acc += l;
    }
    const p = line3[0];
    return { x: p.x, y: p.y, dir: 0 };
  }
  function locateOn(line3, p) {
    let best = null, acc = 0;
    for (let i = 1; i < line3.length; i++) {
      const a = line3[i - 1], b = line3[i], dx = b.x - a.x, dy = b.y - a.y, l2 = dx * dx + dy * dy, l = Math.sqrt(l2);
      if (l2 <= 0) continue;
      const u4 = Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l2));
      const x = a.x + dx * u4, y = a.y + dy * u4, dist5 = Math.hypot(p.x - x, p.y - y);
      if (!best || dist5 < best.dist - 1e-12) {
        const cross3 = dx * (p.y - a.y) - dy * (p.x - a.x);
        best = { d: acc + u4 * l, off: cross3 > 0 ? -dist5 : dist5, x, y, dir: Math.atan2(dy, dx), dist: dist5 };
      }
      acc += l;
    }
    if (!best) return null;
    delete best.dist;
    return best;
  }
  function segCross4(px, py, rx, ry, qx, qy, sx, sy) {
    const den = rx * sy - ry * sx;
    if (Math.abs(den) < 1e-15) return null;
    const t2 = ((qx - px) * sy - (qy - py) * sx) / den, u4 = ((qx - px) * ry - (qy - py) * rx) / den;
    return t2 >= -EPS2 && t2 <= 1 + EPS2 && u4 >= -EPS2 && u4 <= 1 + EPS2 ? [Math.max(0, Math.min(1, t2)), Math.max(0, Math.min(1, u4))] : null;
  }
  function crossing(a, b) {
    let accA = 0;
    for (let i = 1; i < a.length; i++) {
      const p = a[i - 1], q = a[i], la = Math.hypot(q.x - p.x, q.y - p.y);
      let accB = 0, hit = null;
      for (let j = 1; j < b.length; j++) {
        const r = b[j - 1], s = b[j], lb = Math.hypot(s.x - r.x, s.y - r.y);
        const c = segCross4(p.x, p.y, q.x - p.x, q.y - p.y, r.x, r.y, s.x - r.x, s.y - r.y);
        if (c && (!hit || c[0] < hit.t)) hit = { t: c[0], da: accA + c[0] * la, db: accB + c[1] * lb, x: p.x + (q.x - p.x) * c[0], y: p.y + (q.y - p.y) * c[0] };
        accB += lb;
      }
      if (hit) {
        delete hit.t;
        return hit;
      }
      accA += la;
    }
    return null;
  }
  function squareAcross(line3, d, left, right) {
    const p = pointAt(line3, d);
    const rx = Math.sin(p.dir), ry = -Math.cos(p.dir);
    return [{ x: p.x - rx * left, y: p.y - ry * left }, { x: p.x + rx * right, y: p.y + ry * right }];
  }
  function segHitsBox2(ax, ay, bx, by, x0, y0, x1, y1) {
    let t0 = 0, t1 = 1;
    const dx = bx - ax, dy = by - ay;
    for (const [p, q] of [[-dx, ax - x0], [dx, x1 - ax], [-dy, ay - y0], [dy, y1 - ay]]) {
      if (p === 0) {
        if (q < 0) return false;
        continue;
      }
      const r = q / p;
      if (p < 0) {
        if (r > t1) return false;
        if (r > t0) t0 = r;
      } else {
        if (r < t0) return false;
        if (r < t1) t1 = r;
      }
    }
    return true;
  }
  function edgeParams(surface, ax, ay, bx, by) {
    const { X, Y, tris } = surface, out = [];
    const g = surface.grid();
    const clampI2 = (v2, n) => Math.max(0, Math.min(n - 1, Math.floor(v2)));
    const x0 = Math.min(ax, bx), x1 = Math.max(ax, bx), y0 = Math.min(ay, by), y1 = Math.max(ay, by);
    if (x1 < g.b.minX || x0 > g.b.maxX || y1 < g.b.minY || y0 > g.b.maxY) return out;
    const i0 = clampI2((x0 - g.b.minX) / g.cw, g.nx), i1 = clampI2((x1 - g.b.minX) / g.cw, g.nx);
    const j0 = clampI2((y0 - g.b.minY) / g.ch, g.ny), j1 = clampI2((y1 - g.b.minY) / g.ch, g.ny);
    const dx = bx - ax, dy = by - ay, seen = /* @__PURE__ */ new Set();
    for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
      const cx0 = g.b.minX + i * g.cw, cy0 = g.b.minY + j * g.ch;
      if (!segHitsBox2(ax, ay, bx, by, cx0, cy0, cx0 + g.cw, cy0 + g.ch)) continue;
      const k = j * g.nx + i;
      for (let s = g.start[k]; s < g.start[k + 1]; s++) {
        const tri = g.items[s];
        if (seen.has(tri)) continue;
        seen.add(tri);
        for (let e = 0; e < 3; e++) {
          const p = tris[3 * tri + e], q = tris[3 * tri + (e + 1) % 3];
          const c = segCross4(ax, ay, dx, dy, X[p], Y[p], X[q] - X[p], Y[q] - Y[p]);
          if (c) out.push(c[0]);
        }
      }
    }
    return out;
  }
  function cutSection(surface, line3, { origin = 0 } = {}) {
    const length = lineLength(line3);
    const res = { length, origin, runs: [], breaks: 0 };
    if (!surface || !Array.isArray(line3) || line3.length < 2 || !(length > 0)) return res;
    const { ox, oy } = surface;
    const cand = [];
    let acc = 0;
    for (let i = 1; i < line3.length; i++) {
      const a = line3[i - 1], b = line3[i], l = Math.hypot(b.x - a.x, b.y - a.y);
      if (!(l > 0)) continue;
      cand.push({ d: acc, x: a.x, y: a.y, k: i === 1 ? "end" : "vertex" });
      for (const t2 of edgeParams(surface, a.x - ox, a.y - oy, b.x - ox, b.y - oy)) {
        if (t2 <= EPS2 || t2 >= 1 - EPS2) continue;
        cand.push({ d: acc + t2 * l, x: a.x + (b.x - a.x) * t2, y: a.y + (b.y - a.y) * t2, k: "edge" });
      }
      acc += l;
    }
    const last = line3[line3.length - 1];
    cand.push({ d: length, x: last.x, y: last.y, k: "end" });
    cand.sort((u4, v2) => u4.d - v2.d);
    const tol = Math.max(1e-9 * length, 1e-12);
    let run = null, prev2 = -Infinity;
    for (const c of cand) {
      if (c.d - prev2 < tol) {
        const r = run == null ? void 0 : run[run.length - 1];
        if (r && c.k !== "edge") r.k = r.k === "end" || c.k === "end" ? "end" : "vertex";
        continue;
      }
      prev2 = c.d;
      const z = surface.elevationAt(c.x, c.y, 1e-7);
      if (z === null) {
        run = null;
        continue;
      }
      if (!run) res.runs.push(run = []);
      run.push({ d: c.d, o: c.d - origin, x: c.x, y: c.y, z, k: c.k });
      if (c.k === "edge") res.breaks++;
    }
    res.runs = res.runs.filter((r) => r.length >= 2);
    return res;
  }
  function lowest(runs) {
    let best = null;
    for (const r of runs) for (const p of r) if (!best || p.z < best.z) best = { o: p.o, z: p.z };
    return best;
  }
  function flatten(runs) {
    const out = [];
    for (const r of runs) for (const p of r) out.push({ o: p.o, z: p.z });
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/river.js
  var UNIT_CONST = { m: { k: 1, g: 9.80665 }, ft: { k: 1.486, g: 32.174 } };
  var MAX_SECTIONS2 = 500;
  var MAX_POINTS = 1e3;
  var MAX_PROFILES = 20;
  var MAX_CHANGES = 100;
  var BOUNDARY_TYPES = ["normal", "ws", "critical"];
  function RIVER_DEFAULTS(units = "m") {
    return units === "ft" ? { spacing: 200, left: 300, right: 300, bank: 30, n: 0.035, nOver: 0.08, cc: 0.1, ce: 0.3 } : { spacing: 50, left: 100, right: 100, bank: 10, n: 0.035, nOver: 0.08, cc: 0.1, ce: 0.3 };
  }
  var num4 = (v2) => typeof v2 === "number" && Number.isFinite(v2) ? v2 : null;
  var big = (v2) => num4(v2) !== null && Math.abs(v2) < 1e9;
  var xy3 = (p) => p && big(p.x) && big(p.y) ? { x: p.x, y: p.y } : null;
  var line = (a, max = 1e3) => Array.isArray(a) ? a.slice(0, max).map(xy3).filter(Boolean) : [];
  function cleanBoundary(b) {
    if (!b || !BOUNDARY_TYPES.includes(b.type)) return null;
    if (b.type === "normal") return num4(b.slope) > 0 && b.slope < 1 ? { type: "normal", slope: b.slope } : null;
    if (b.type === "ws") return big(b.wse) ? { type: "ws", wse: b.wse } : null;
    return { type: "critical" };
  }
  function cleanSection(s, i, units) {
    if (!s || typeof s !== "object" || !big(s.rs)) return null;
    const d = RIVER_DEFAULTS(units);
    const pts = (Array.isArray(s.pts) ? s.pts : []).slice(0, MAX_POINTS).filter((p) => p && big(p.o) && big(p.z)).map((p) => ({ o: p.o, z: p.z }));
    for (let k = 1; k < pts.length; k++) if (pts[k].o < pts[k - 1].o) return null;
    if (pts.length < 2) return null;
    const lo = pts[0].o, hi = pts[pts.length - 1].o;
    let banks = Array.isArray(s.banks) && big(s.banks[0]) && big(s.banks[1]) ? [s.banks[0], s.banks[1]] : [lo, hi];
    banks = [Math.max(lo, Math.min(hi, banks[0])), Math.max(lo, Math.min(hi, banks[1]))];
    if (banks[1] <= banks[0]) banks = [lo, hi];
    const n = (Array.isArray(s.n) ? s.n : []).slice(0, 50).filter((z) => z && big(z.o) && num4(z.n) > 0 && z.n < 1).map((z) => ({ o: z.o, n: z.n })).sort((a, b) => a.o - b.o);
    const reach = s.reach && typeof s.reach === "object" ? s.reach : {};
    const len2 = (v2) => num4(v2) !== null && v2 >= 0 && v2 < 1e7 ? v2 : null;
    return {
      id: typeof s.id === "string" && s.id ? s.id.slice(0, 40) : "xs" + (i + 1),
      rs: s.rs,
      name: typeof s.name === "string" ? s.name.slice(0, 80) : "",
      line: line(s.line, 50),
      lineAt0: big(s.lineAt0) ? s.lineAt0 : null,
      pts,
      banks,
      n: n.length ? n : [{ o: lo, n: d.nOver }, { o: banks[0], n: d.n }, { o: banks[1], n: d.nOver }],
      reach: { lob: len2(reach.lob), ch: len2(reach.ch), rob: len2(reach.rob) },
      cc: num4(s.cc) !== null && s.cc >= 0 && s.cc <= 1 ? s.cc : d.cc,
      ce: num4(s.ce) !== null && s.ce >= 0 && s.ce <= 1 ? s.ce : d.ce,
      alpha: num4(s.alpha) !== null && s.alpha >= 1 && s.alpha <= 5 ? s.alpha : null,
      gaps: s.gaps === true,
      ineff: cleanIneff(s.ineff, lo, hi),
      levees: cleanLevees(s.levees, lo, hi)
    };
  }
  function cleanIneff(a, lo, hi) {
    return (Array.isArray(a) ? a : []).slice(0, 20).filter((r) => r && big(r.o0) && big(r.o1)).map((r) => ({ o0: Math.max(lo, Math.min(r.o0, r.o1)), o1: Math.min(hi, Math.max(r.o0, r.o1)), trigger: big(r.trigger) ? r.trigger : null })).filter((r) => r.o1 > r.o0);
  }
  function cleanLevees(l, lo, hi) {
    const one = (v2) => v2 && big(v2.o) && big(v2.z) && v2.o >= lo && v2.o <= hi ? { o: v2.o, z: v2.z } : null;
    const left = one(l == null ? void 0 : l.left), right = one(l == null ? void 0 : l.right);
    return left || right ? { left, right } : null;
  }
  function ineffectiveOf(sec) {
    var _a, _b;
    const lo = sec.pts[0].o, hi = sec.pts[sec.pts.length - 1].o, out = (sec.ineff || []).map((r) => __spreadValues({}, r));
    if ((_a = sec.levees) == null ? void 0 : _a.left) out.push({ o0: lo, o1: sec.levees.left.o, trigger: sec.levees.left.z });
    if ((_b = sec.levees) == null ? void 0 : _b.right) out.push({ o0: sec.levees.right.o, o1: hi, trigger: sec.levees.right.z });
    return out.filter((r) => r.o1 > r.o0);
  }
  function cleanRiver(o) {
    if (!o || typeof o !== "object") return null;
    const units = o.units === "ft" ? "ft" : "m";
    const seen = /* @__PURE__ */ new Set();
    const sections = (Array.isArray(o.sections) ? o.sections : []).slice(0, MAX_SECTIONS2).map((s, i) => cleanSection(s, i, units)).filter((s) => {
      if (!s) return false;
      if (seen.has(s.id)) s.id += "-" + seen.size;
      seen.add(s.id);
      return true;
    });
    const profiles = (Array.isArray(o.profiles) ? o.profiles : []).slice(0, MAX_PROFILES).filter((p) => p && num4(p.q) > 0 && p.q < 1e8).map((p, i) => ({
      name: typeof p.name === "string" && p.name ? p.name.slice(0, 40) : "PF " + (i + 1),
      q: p.q,
      changes: (Array.isArray(p.changes) ? p.changes : []).slice(0, MAX_CHANGES).filter((c) => c && big(c.rs) && num4(c.q) > 0 && c.q < 1e8).map((c) => ({ rs: c.rs, q: c.q })),
      down: cleanBoundary(p.down),
      up: cleanBoundary(p.up)
    }));
    const structures = cleanStructures(o.structures, units);
    return __spreadValues(__spreadValues({
      format: "cc-river",
      v: 1,
      id: typeof o.id === "string" && o.id ? o.id.slice(0, 40) : "r1",
      name: typeof o.name === "string" ? o.name.slice(0, 80) : "",
      units,
      centreline: line(o.centreline, 5e3),
      sections,
      profiles,
      regime: ["sub", "super", "mixed"].includes(o.regime) ? o.regime : "sub",
      settings: cleanSettings(o.settings, units)
    }, typeof o.joinsTo === "string" && o.joinsTo && o.joinsTo !== o.id ? { joinsTo: o.joinsTo.slice(0, 40) } : {}), structures.length ? { structures } : {});
  }
  var posn = (v2, max = 1e5) => num4(v2) > 0 && v2 < max ? v2 : null;
  function cleanStructures(a, units = "m") {
    const out = [], seen = /* @__PURE__ */ new Set(), ft = units === "ft";
    const cd2 = { ke: 0.5, cdC: 0.6, cw: ft ? 3.1 : 1.7 };
    for (const s of (Array.isArray(a) ? a : []).slice(0, 50)) {
      if (!s || typeof s !== "object" || !big(s.rs)) continue;
      let id = typeof s.id === "string" && s.id ? s.id.slice(0, 40) : "st" + (out.length + 1);
      if (seen.has(id)) id += "-" + seen.size;
      seen.add(id);
      const base = { id, rs: s.rs, name: typeof s.name === "string" ? s.name.slice(0, 80) : "" };
      if (s.kind === "culvert") {
        const rise = posn(s.rise, 100), length = posn(s.length, 1e4);
        if (!rise || !length || !big(s.invUp) || !big(s.invDown)) continue;
        const shape = s.shape === "circle" ? "circle" : "box";
        const span = shape === "box" ? posn(s.span, 1e3) : rise;
        if (!span) continue;
        out.push(__spreadProps(__spreadValues({}, base), {
          kind: "culvert",
          shape,
          rise,
          span,
          barrels: Math.max(1, Math.min(20, s.barrels | 0 || 1)),
          length,
          invUp: s.invUp,
          invDown: s.invDown,
          n: num4(s.n) > 0 && s.n < 0.2 ? s.n : 0.013,
          ke: num4(s.ke) >= 0 && s.ke <= 2 ? s.ke : cd2.ke,
          cd: num4(s.cd) > 0 && s.cd <= 1 ? s.cd : cd2.cdC,
          cw: posn(s.cw, 10) || cd2.cw,
          roadCrest: big(s.roadCrest) ? s.roadCrest : null,
          roadLength: posn(s.roadLength, 1e5) || (ft ? 100 : 30),
          roadCw: posn(s.roadCw, 10) || cd2.cw
        }));
      } else if (s.kind === "bridge") {
        if (!big(s.abutL) || !big(s.abutR) || !(s.abutR > s.abutL) || !big(s.lowChord) || !big(s.deckTop) || !(s.deckTop >= s.lowChord)) continue;
        out.push(__spreadProps(__spreadValues({}, base), {
          kind: "bridge",
          abutL: s.abutL,
          abutR: s.abutR,
          lowChord: s.lowChord,
          deckTop: s.deckTop,
          deckWidth: posn(s.deckWidth, 1e4) || (ft ? 30 : 9),
          piers: (Array.isArray(s.piers) ? s.piers : []).slice(0, 30).filter((p) => p && big(p.o) && posn(p.w, 1e3)).map((p) => ({ o: p.o, w: p.w })),
          cd: num4(s.cd) > 0 && s.cd <= 1 ? s.cd : 0.8,
          cw: posn(s.cw, 10) || cd2.cw,
          cc: num4(s.cc) >= 0 && s.cc <= 1 ? s.cc : 0.3,
          ce: num4(s.ce) >= 0 && s.ce <= 1 ? s.ce : 0.5,
          weirLength: posn(s.weirLength, 1e5)
        }));
      }
    }
    return out;
  }
  function cleanSettings(v2, units) {
    const d = RIVER_DEFAULTS(units), out = {};
    for (const k of ["spacing", "left", "right", "bank"]) out[k] = v2 && num4(v2[k]) > 0 && v2[k] < 1e5 ? v2[k] : d[k];
    for (const k of ["n", "nOver"]) out[k] = v2 && num4(v2[k]) > 0 && v2[k] < 1 ? v2[k] : d[k];
    return out;
  }
  function newRiver({ id = "r1", name = "", units = "m", centreline = [] } = {}) {
    return cleanRiver({ id, name, units, centreline, sections: [], profiles: [] });
  }
  function sectionFromLine(surface, centreline, cut, opts = {}) {
    if (!Array.isArray(cut) || cut.length < 2) return null;
    const units = opts.units === "ft" ? "ft" : "m", d = __spreadValues(__spreadValues({}, RIVER_DEFAULTS(units)), opts);
    const L = lineLength(centreline);
    let ln = cut.map((p) => ({ x: p.x, y: p.y }));
    let hit = crossing(ln, centreline);
    if (!hit) return null;
    const first = locateOn(centreline, ln[0]);
    if (first && first.off > 0) {
      ln = ln.reverse();
      hit = crossing(ln, centreline);
    }
    const sec = cutSection(surface, ln, { origin: hit.da });
    if (!sec.runs.length) return null;
    const pts = flatten(sec.runs.length > 1 ? [sec.runs.reduce((a, b) => b.length > a.length ? b : a)] : sec.runs);
    const lo = pts[0].o, hi = pts[pts.length - 1].o, low = lowest([pts]);
    const banks = [Math.max(lo, low.o - d.bank), Math.min(hi, low.o + d.bank)];
    return {
      id: opts.id || "xs",
      rs: Number((L - hit.db).toFixed(6)),
      name: "",
      line: ln,
      lineAt0: hit.da,
      pts: pts.map((p) => ({ o: Number(p.o.toFixed(6)), z: p.z })),
      banks,
      n: [{ o: lo, n: d.nOver }, { o: banks[0], n: d.n }, { o: banks[1], n: d.nOver }],
      reach: { lob: null, ch: null, rob: null },
      cc: d.cc,
      ce: d.ce,
      alpha: null,
      gaps: sec.runs.length > 1
    };
  }
  function sectionsAlong(surface, centreline, opts = {}) {
    const units = opts.units === "ft" ? "ft" : "m", d = __spreadValues(__spreadValues({}, RIVER_DEFAULTS(units)), opts);
    const L = lineLength(centreline);
    if (!(L > 0) || !(d.spacing > 0)) return [];
    const ds = [];
    for (let k = 0; k * d.spacing < L - 1e-9 && ds.length < MAX_SECTIONS2 - 1; k++) ds.push(k * d.spacing);
    ds.push(L);
    const out = [];
    for (const at of ds) {
      const s = sectionFromLine(surface, centreline, squareAcross(centreline, at, d.left, d.right), __spreadProps(__spreadValues({}, d), { id: "xs" + (out.length + 1) }));
      if (s) {
        s.rs = Number((L - at).toFixed(6));
        out.push(s);
      }
    }
    return out;
  }
  function ordered(model) {
    return model.sections.slice().sort((a, b) => a.rs - b.rs);
  }
  function overbankMid(sec, side) {
    var _a;
    if (!((_a = sec.line) == null ? void 0 : _a.length) || sec.line.length < 2 || sec.lineAt0 === null) return null;
    const lo = sec.pts[0].o, hi = sec.pts[sec.pts.length - 1].o;
    const o = side === "lob" ? (lo + sec.banks[0]) / 2 : (sec.banks[1] + hi) / 2;
    const p = pointAt(sec.line, o + sec.lineAt0);
    return { x: p.x, y: p.y };
  }
  function setReachLengths(model) {
    const s = ordered(model);
    for (let i = 0; i < s.length; i++) {
      const me = s[i], dn = s[i - 1];
      if (!dn) {
        me.reach = { lob: 0, ch: 0, rob: 0 };
        continue;
      }
      const ch = me.rs - dn.rs;
      const side = (k) => {
        const a = overbankMid(me, k), b = overbankMid(dn, k);
        return a && b ? Math.hypot(a.x - b.x, a.y - b.y) : ch;
      };
      me.reach = { lob: side("lob"), ch, rob: side("rob") };
    }
    return model;
  }
  function flowAt(profile2, rs) {
    let q = profile2.q, best = Infinity;
    for (const c of profile2.changes || []) if (c.rs >= rs - 1e-9 && c.rs < best) {
      best = c.rs;
      q = c.q;
    }
    return q;
  }
  function nZonesFor(sec) {
    const lo = sec.pts[0].o, hi = sec.pts[sec.pts.length - 1].o;
    const z = (sec.n || []).slice().sort((a, b) => a.o - b.o);
    const out = [];
    for (let i = 0; i < z.length; i++) {
      const o0 = i === 0 ? lo : Math.max(lo, z[i].o), o1 = i + 1 < z.length ? Math.min(hi, z[i + 1].o) : hi;
      if (o1 > o0) out.push({ o0, o1, n: z[i].n });
    }
    return out.length ? out : [{ o0: lo, o1: hi, n: RIVER_DEFAULTS().n }];
  }
  function check(model) {
    var _a, _b;
    const out = [];
    if (!model) return [{ code: "nomodel" }];
    if (model.sections.length < 2) out.push({ code: "fewsections" });
    if (!model.profiles.length) out.push({ code: "noprofile" });
    const rs = /* @__PURE__ */ new Set();
    for (const s2 of model.sections) {
      if (rs.has(s2.rs)) out.push({ code: "samers", id: s2.id, rs: s2.rs });
      rs.add(s2.rs);
      if (!(s2.banks[1] > s2.banks[0])) out.push({ code: "banks", id: s2.id, rs: s2.rs });
      const zb = Math.min(...s2.pts.map((p) => p.z));
      if (!(s2.pts.some((p) => p.o > s2.banks[0] && p.o < s2.banks[1]) || s2.pts.some((p) => p.o >= s2.banks[0] && p.o <= s2.banks[1] && p.z === zb))) out.push({ code: "emptychannel", id: s2.id, rs: s2.rs });
      if (s2.gaps) out.push({ code: "gaps", id: s2.id, rs: s2.rs });
      if (((_a = s2.levees) == null ? void 0 : _a.left) && s2.levees.left.o > s2.banks[0] || ((_b = s2.levees) == null ? void 0 : _b.right) && s2.levees.right.o < s2.banks[1]) out.push({ code: "levee", id: s2.id, rs: s2.rs });
      if ((s2.ineff || []).some((r) => r.o0 < s2.banks[1] && r.o1 > s2.banks[0])) out.push({ code: "ineffchannel", id: s2.id, rs: s2.rs });
    }
    const s = ordered(model);
    for (let i = 1; i < s.length; i++) {
      const r = s[i].reach;
      if (!(r.ch > 0) || r.lob === null || r.rob === null) out.push({ code: "reach", id: s[i].id, rs: s[i].rs });
    }
    for (const p of model.profiles) {
      if (model.regime !== "super" && !p.down) out.push({ code: "nodown", profile: p.name });
      if (model.regime !== "sub" && !p.up) out.push({ code: "noup", profile: p.name });
    }
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/river-solve.js
  var TOL = 1e-6;
  function geometry(sec) {
    var _a;
    const zones = nZonesFor(sec);
    const [bL, bR] = sec.banks;
    const cuts = /* @__PURE__ */ new Set([bL, bR]);
    for (const z of zones) {
      cuts.add(z.o0);
      cuts.add(z.o1);
    }
    const ineff = ineffectiveOf(sec);
    for (const r of ineff) {
      cuts.add(r.o0);
      cuts.add(r.o1);
    }
    const lo = sec.pts[0].o, hi = sec.pts[sec.pts.length - 1].o;
    const edges = [...cuts].filter((o) => o >= lo && o <= hi).sort((a, b) => a - b);
    const pts = [];
    const zAtO = (o) => {
      for (let i = 1; i < sec.pts.length; i++) {
        const p = sec.pts[i - 1], q = sec.pts[i];
        if (o >= p.o - 1e-12 && o <= q.o + 1e-12) return q.o > p.o ? p.z + (q.z - p.z) * (o - p.o) / (q.o - p.o) : q.z;
      }
      return null;
    };
    let e = 0;
    for (let i = 0; i < sec.pts.length; i++) {
      const p = sec.pts[i];
      while (e < edges.length && edges[e] < p.o - 1e-12) {
        if (i > 0 && edges[e] > sec.pts[i - 1].o + 1e-12) {
          const z = zAtO(edges[e]);
          if (z !== null) pts.push({ o: edges[e], z });
        }
        e++;
      }
      while (e < edges.length && Math.abs(edges[e] - p.o) <= 1e-12) e++;
      pts.push({ o: p.o, z: p.z });
    }
    const elems = [];
    for (let i = 1; i < edges.length; i++) {
      const o0 = edges[i - 1], o1 = edges[i], mid = (o0 + o1) / 2;
      if (!(o1 > o0)) continue;
      const zone = zones.find((z) => mid >= z.o0 && mid <= z.o1) || zones[zones.length - 1];
      elems.push({ o0, o1, n: zone.n, reg: mid < bL ? "lob" : mid > bR ? "rob" : "ch" });
    }
    const segs = [];
    for (let i = 1; i < pts.length; i++) {
      const a = pts[i - 1], b = pts[i];
      const mid = b.o > a.o ? (a.o + b.o) / 2 : b.z < a.z ? a.o + 1e-9 : a.o - 1e-9;
      let k = elems.findIndex((el) => mid >= el.o0 - 1e-12 && mid <= el.o1 + 1e-12);
      if (k < 0) k = mid < bL ? 0 : elems.length - 1;
      segs.push({ a, b, k });
    }
    const zs = pts.map((p) => p.z);
    return { sec, pts, elems, segs, ineff, minZ: Math.min(...zs), maxZ: Math.max(...zs), zL: pts[0].z, zR: pts[pts.length - 1].z, alphaFix: (_a = sec.alpha) != null ? _a : null };
  }
  function hydraulics(geo, ws, units = "m") {
    const k = UNIT_CONST[units === "ft" ? "ft" : "m"].k;
    const el = geo.elems.map(() => ({ A: 0, P: 0, T: 0 }));
    let M1 = 0;
    const cut = (o) => geo.ineff.some((r) => o > r.o0 - 1e-12 && o < r.o1 + 1e-12 && (r.trigger === null || ws < r.trigger));
    for (const { a, b, k: i } of geo.segs) {
      const da2 = ws - a.z, db = ws - b.z, dx = b.o - a.o, e = el[i];
      if (da2 <= 0 && db <= 0) continue;
      if (cut(b.o > a.o ? (a.o + b.o) / 2 : b.z < a.z ? a.o + 1e-9 : a.o - 1e-9)) continue;
      if (da2 >= 0 && db >= 0) {
        e.A += (da2 + db) / 2 * dx;
        e.P += Math.hypot(dx, b.z - a.z);
        e.T += dx;
        M1 += dx * (da2 * da2 + da2 * db + db * db) / 6;
      } else {
        const dp = Math.max(da2, db), dn = Math.min(da2, db), f = dp / (dp - dn), w = f * dx;
        e.A += dp * w / 2;
        e.P += Math.hypot(w, dp);
        e.T += w;
        M1 += dp * dp * w / 6;
      }
    }
    let walls = false;
    if (ws > geo.zL && el.length && !cut(geo.pts[0].o + 1e-9)) {
      el[0].P += ws - geo.zL;
      walls = true;
    }
    if (ws > geo.zR && el.length && !cut(geo.pts[geo.pts.length - 1].o - 1e-9)) {
      el[el.length - 1].P += ws - geo.zR;
      walls = true;
    }
    const reg = { lob: { A: 0, P: 0, T: 0, K: 0 }, ch: { A: 0, P: 0, T: 0, K: 0 }, rob: { A: 0, P: 0, T: 0, K: 0 } };
    let chPn = 0;
    for (let i = 0; i < el.length; i++) {
      const r = reg[geo.elems[i].reg], e = el[i], n = geo.elems[i].n;
      r.A += e.A;
      r.P += e.P;
      r.T += e.T;
      if (geo.elems[i].reg === "ch") chPn += e.P * Math.pow(n, 1.5);
      else if (e.A > 0 && e.P > 0) r.K += k / n * e.A * Math.pow(e.A / e.P, 2 / 3);
    }
    if (reg.ch.A > 0 && reg.ch.P > 0) {
      const nc = Math.pow(chPn / reg.ch.P, 2 / 3);
      reg.ch.K = k / nc * reg.ch.A * Math.pow(reg.ch.A / reg.ch.P, 2 / 3);
      reg.ch.n = nc;
    }
    const A = reg.lob.A + reg.ch.A + reg.rob.A, K3 = reg.lob.K + reg.ch.K + reg.rob.K;
    let alpha = 1;
    if (geo.alphaFix) alpha = geo.alphaFix;
    else if (K3 > 0) {
      let s = 0;
      for (const r of [reg.lob, reg.ch, reg.rob]) if (r.A > 0) s += r.K * r.K * r.K / (r.A * r.A);
      alpha = Math.max(1, A * A * s / (K3 * K3 * K3));
    }
    return { A, P: reg.lob.P + reg.ch.P + reg.rob.P, T: reg.lob.T + reg.ch.T + reg.rob.T, K: K3, alpha, M1, walls, reg };
  }
  function brent(f, a, b, tol = TOL, maxIter = 200) {
    let fa = f(a), fb = f(b);
    if (fa === 0) return { x: a, ok: true, iter: 0 };
    if (fb === 0) return { x: b, ok: true, iter: 0 };
    if (fa * fb > 0) return { x: NaN, ok: false, iter: 0 };
    let c = a, fc = fa, d = b - a, e = d;
    for (let it = 1; it <= maxIter; it++) {
      if (fb * fc > 0) {
        c = a;
        fc = fa;
        d = e = b - a;
      }
      if (Math.abs(fc) < Math.abs(fb)) {
        a = b;
        b = c;
        c = a;
        fa = fb;
        fb = fc;
        fc = fa;
      }
      const tol1 = 2 * Number.EPSILON * Math.abs(b) + tol / 2, xm = (c - b) / 2;
      if (Math.abs(xm) <= tol1 || fb === 0) return { x: b, ok: true, iter: it };
      if (Math.abs(e) >= tol1 && Math.abs(fa) > Math.abs(fb)) {
        const s = fb / fa;
        let p, q;
        if (a === c) {
          p = 2 * xm * s;
          q = 1 - s;
        } else {
          const qq = fa / fc, r = fb / fc;
          p = s * (2 * xm * qq * (qq - r) - (b - a) * (r - 1));
          q = (qq - 1) * (r - 1) * (s - 1);
        }
        if (p > 0) q = -q;
        else p = -p;
        if (2 * p < Math.min(3 * xm * q - Math.abs(tol1 * q), Math.abs(e * q))) {
          e = d;
          d = p / q;
        } else {
          d = xm;
          e = d;
        }
      } else {
        d = xm;
        e = d;
      }
      a = b;
      fa = fb;
      b += Math.abs(d) > tol1 ? d : xm > 0 ? tol1 : -tol1;
      fb = f(b);
    }
    return { x: b, ok: false, iter: maxIter };
  }
  function golden(f, a, b, tol = TOL) {
    const r = (Math.sqrt(5) - 1) / 2;
    let c = b - r * (b - a), d = a + r * (b - a), fc = f(c), fd = f(d);
    for (let i = 0; i < 200 && Math.abs(b - a) > tol; i++) {
      if (fc < fd) {
        b = d;
        d = c;
        fd = fc;
        c = b - r * (b - a);
        fc = f(c);
      } else {
        a = c;
        c = d;
        fc = fd;
        d = a + r * (b - a);
        fd = f(d);
      }
    }
    return (a + b) / 2;
  }
  var G5 = (units) => UNIT_CONST[units === "ft" ? "ft" : "m"].g;
  function energy(geo, ws, q, units) {
    const h = hydraulics(geo, ws, units);
    return h.A > 0 ? ws + h.alpha * q * q / (2 * G5(units) * h.A * h.A) : Infinity;
  }
  function criticalWs(geo, q, units = "m") {
    const E = (ws) => energy(geo, ws, q, units);
    const lo = geo.minZ;
    let hi = Math.max(geo.maxZ, lo + 1e-3);
    for (let grow = 0; grow < 40; grow++) {
      const N = 200, step = (hi - lo) / N;
      let bi = 1, be = Infinity;
      for (let i = 1; i <= N; i++) {
        const v2 = E(lo + i * step);
        if (v2 < be) {
          be = v2;
          bi = i;
        }
      }
      if (bi < N) return golden(E, lo + Math.max(bi - 1, 0) * step + 1e-12, lo + (bi + 1) * step, TOL / 10);
      hi = lo + (hi - lo) * 2;
    }
    return hi;
  }
  function normalWs(geo, q, slope, units = "m") {
    if (!(slope > 0)) return null;
    const target = q / Math.sqrt(slope);
    const f = (ws) => hydraulics(geo, ws, units).K - target;
    let hi = Math.max(geo.maxZ, geo.minZ + 1e-3);
    for (let i = 0; i < 60 && f(hi) < 0; i++) hi = geo.minZ + (hi - geo.minZ) * 2;
    const r = brent(f, geo.minZ + 1e-12, hi);
    return r.ok ? r.x : null;
  }
  function state2(geo, ws, q, units) {
    const h = hydraulics(geo, ws, units);
    const hv = h.A > 0 ? h.alpha * q * q / (2 * G5(units) * h.A * h.A) : Infinity;
    const split = (r) => h.K > 0 ? q * r.K / h.K : 0;
    return { ws, h, hv, H: ws + hv, qLob: split(h.reg.lob), qCh: split(h.reg.ch), qRob: split(h.reg.rob), q };
  }
  function loss(up, u4, d) {
    var _a, _b, _c, _d, _e, _f;
    const r = up.reach || {};
    const ql = (u4.qLob + d.qLob) / 2, qc = (u4.qCh + d.qCh) / 2, qr = (u4.qRob + d.qRob) / 2, qt = ql + qc + qr;
    const L = qt > 0 ? (((_b = (_a = r.lob) != null ? _a : r.ch) != null ? _b : 0) * ql + ((_c = r.ch) != null ? _c : 0) * qc + ((_e = (_d = r.rob) != null ? _d : r.ch) != null ? _e : 0) * qr) / qt : (_f = r.ch) != null ? _f : 0;
    const Ks = u4.h.K + d.h.K;
    const sf = Ks > 0 ? Math.pow((u4.q + d.q) / Ks, 2) : Infinity;
    const C = d.hv > u4.hv ? up.cc : up.ce;
    const hf = L * sf, hce = C * Math.abs(u4.hv - d.hv);
    return { L, sf, hf, hce, he: hf + hce };
  }
  function boundaryWs(b, geo, q, units) {
    if (!b) return null;
    if (b.type === "ws") return b.wse;
    if (b.type === "critical") return criticalWs(geo, q, units);
    return normalWs(geo, q, b.slope, units);
  }
  function makeRow(sec, geo, st, crit, units, extra = {}) {
    const g = G5(units), h = st.h;
    const vch = h.reg.ch.A > 0 ? st.qCh / h.reg.ch.A : 0;
    const frCh = h.reg.ch.A > 0 && h.reg.ch.T > 0 ? vch / Math.sqrt(g * h.reg.ch.A / h.reg.ch.T) : 0;
    const v2 = h.A > 0 ? st.q / h.A : 0;
    const fr = h.A > 0 && h.T > 0 ? v2 / Math.sqrt(g * h.A / h.T) : 0;
    return __spreadValues({
      id: sec.id,
      rs: sec.rs,
      q: st.q,
      wse: st.ws,
      crit,
      egl: st.H,
      minZ: geo.minZ,
      depth: st.ws - geo.minZ,
      alpha: h.alpha,
      area: h.A,
      top: h.T,
      v: v2,
      vch,
      froude: fr,
      frCh,
      qLob: st.qLob,
      qCh: st.qCh,
      qRob: st.qRob,
      sf: h.K > 0 ? __pow(st.q / h.K, 2) : Infinity,
      k: h.K,
      specificForce: st.q * st.q / (g * h.A) + h.M1,
      length: 0,
      hf: 0,
      hce: 0,
      regime: "sub",
      flags: h.walls ? ["walls"] : []
    }, extra);
  }
  function runSub(secs, geos, profile2, units) {
    const rows = [];
    const n = secs.length;
    let prev2 = null;
    for (let i = 0; i < n; i++) {
      const sec = secs[i], geo = geos[i], q = flowAt(profile2, sec.rs);
      const crit = criticalWs(geo, q, units);
      let ws, flags = [], lossInfo = null;
      if (i === 0) {
        ws = boundaryWs(profile2.down, geo, q, units);
        if (ws === null || ws < crit) {
          flags.push("critical");
          ws = crit;
        }
      } else {
        const f = (w) => {
          const u4 = state2(geo, w, q, units);
          return u4.H - (prev2.H + loss(sec, u4, prev2).he);
        };
        const fc = f(crit);
        if (!(fc < 0)) {
          ws = crit;
          flags.push("critical");
        } else {
          let hi = Math.max(crit, prev2.H) + Math.max(1e-3, prev2.H - geo.minZ);
          for (let k = 0; k < 60 && !(f(hi) > 0); k++) hi = crit + (hi - crit) * 2;
          const r = brent(f, crit, hi);
          ws = r.ok ? r.x : crit;
          if (!r.ok) flags.push("noconv");
        }
      }
      const st = state2(geo, ws, q, units);
      if (prev2) lossInfo = loss(sec, st, prev2);
      const row = makeRow(sec, geo, st, crit, units, lossInfo ? { length: lossInfo.L, hf: lossInfo.hf, hce: lossInfo.hce } : {});
      row.flags.push(...flags);
      row.regime = flags.includes("critical") ? "crit" : "sub";
      if (row.regime === "sub" && row.frCh > 1 + 1e-6) row.flags.push("froude");
      if (prev2 && prev2.h.K > 0) {
        const kr = st.h.K / prev2.h.K;
        if (kr < 0.7 || kr > 1.4) row.flags.push("kratio");
      }
      rows.push(row);
      prev2 = st;
    }
    return rows;
  }
  function runSuper(secs, geos, profile2, units) {
    const rows = new Array(secs.length);
    const n = secs.length;
    let prev2 = null;
    for (let i = n - 1; i >= 0; i--) {
      const sec = secs[i], geo = geos[i], q = flowAt(profile2, sec.rs);
      const crit = criticalWs(geo, q, units);
      let ws, flags = [], lossInfo = null;
      if (i === n - 1) {
        ws = boundaryWs(profile2.up, geo, q, units);
        if (ws === null || ws > crit) {
          flags.push("critical");
          ws = crit;
        }
      } else {
        const up = secs[i + 1];
        const f = (w) => {
          const d = state2(geo, w, q, units);
          return d.H + loss(up, prev2, d).he - prev2.H;
        };
        const fc = f(crit);
        if (!(fc < 0)) {
          ws = crit;
          flags.push("critical");
        } else {
          let lo = geo.minZ + Math.max(1e-9, (crit - geo.minZ) * 1e-3);
          for (let k = 0; k < 60 && !(f(lo) > 0); k++) lo = geo.minZ + (lo - geo.minZ) / 4;
          const r = brent(f, lo, crit);
          ws = r.ok ? r.x : crit;
          if (!r.ok) flags.push("noconv");
        }
      }
      const st = state2(geo, ws, q, units);
      rows[i] = makeRow(sec, geo, st, crit, units);
      rows[i].flags.push(...flags);
      rows[i].regime = flags.includes("critical") ? "crit" : "super";
      if (rows[i].regime === "super" && rows[i].frCh < 1 - 1e-6) rows[i].flags.push("froude");
      if (prev2) {
        lossInfo = loss(secs[i + 1], prev2, st);
        Object.assign(rows[i + 1], { length: lossInfo.L, hf: lossInfo.hf, hce: lossInfo.hce });
        if (prev2.h.K > 0) {
          const kr = prev2.h.K / st.h.K;
          if (kr < 0.7 || kr > 1.4) rows[i + 1].flags.push("kratio");
        }
      }
      prev2 = st;
    }
    return rows;
  }
  function runMixed(secs, geos, profile2, units) {
    const sub = runSub(secs, geos, profile2, units), sup = runSuper(secs, geos, profile2, units);
    const rows = sub.map((r, i) => {
      const s = sup[i];
      const pickSuper = s.regime === "super" && (r.regime === "crit" || s.specificForce > r.specificForce);
      return __spreadProps(__spreadValues({}, pickSuper ? s : r), { flags: [...(pickSuper ? s : r).flags] });
    });
    for (let i = 1; i < rows.length; i++) if (rows[i].regime === "super" && rows[i - 1].regime !== "super") rows[i].flags.push("jump");
    return rows;
  }
  function solveProfile(model, profile2) {
    const units = model.units === "ft" ? "ft" : "m";
    const secs = ordered(model), geos = secs.map(geometry);
    const regime = model.regime || "sub";
    const rows = regime === "super" ? runSuper(secs, geos, profile2, units) : regime === "mixed" ? runMixed(secs, geos, profile2, units) : runSub(secs, geos, profile2, units);
    const flags = {};
    for (const r of rows) for (const f of r.flags) flags[f] = (flags[f] || 0) + 1;
    return { name: profile2.name, regime, rows, flags };
  }
  var BLOCKING = /* @__PURE__ */ new Set(["nomodel", "fewsections", "noprofile", "samers", "banks", "nodown", "noup", "reach"]);
  function solve2(model) {
    const issues = check(model);
    const units = (model == null ? void 0 : model.units) === "ft" ? "ft" : "m";
    if (issues.some((i) => BLOCKING.has(i.code))) return { units, issues, profiles: [] };
    return { units, issues, profiles: model.profiles.map((p) => solveProfile(model, p)) };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/river-structures.js
  var G6 = (u4) => UNIT_CONST[u4 === "ft" ? "ft" : "m"].g;
  var KC2 = (u4) => UNIT_CONST[u4 === "ft" ? "ft" : "m"].k;
  var clamp = (v2, a, b) => Math.max(a, Math.min(b, v2));
  function barrel(c) {
    const D3 = c.rise;
    if (c.shape === "circle") {
      const r = D3 / 2;
      return {
        D: D3,
        B: D3,
        full: Math.PI * r * r,
        R: D3 / 4,
        area: (y) => {
          if (y <= 0) return 0;
          if (y >= D3) return Math.PI * r * r;
          const th = 2 * Math.acos((r - y) / r);
          return r * r * (th - Math.sin(th)) / 2;
        },
        top: (y) => {
          if (y <= 0 || y >= D3) return 0;
          return 2 * Math.sqrt(Math.max(0, y * (D3 - y)));
        }
      };
    }
    const B2 = c.span;
    return { D: D3, B: B2, full: B2 * D3, R: B2 * D3 / (2 * (B2 + D3)), area: (y) => B2 * clamp(y, 0, D3), top: (y) => y > 0 && y < D3 ? B2 : 0 };
  }
  function barrelCritical(br, qb, g) {
    const f = (y) => qb * qb * br.top(y) - g * Math.pow(br.area(y), 3);
    const hi = br.D * 0.999;
    if (f(hi) > 0) return br.D;
    const r = brent(f, 1e-9 * br.D, hi, 1e-9 * br.D);
    return r.ok ? r.x : br.D;
  }
  function hwOfBarrelFlow(c, br, qb, tw, units) {
    const g = G6(units), k = KC2(units), D3 = br.D;
    const S0 = (c.invUp - c.invDown) / c.length;
    const hwW = Math.pow(qb / (c.cw * br.B), 2 / 3);
    const hwO = qb * qb / (c.cd * c.cd * br.full * br.full * 2 * g) + D3 / 2;
    const phi = clamp((hwO / D3 - 1) / 0.5, 0, 1);
    const hwIn = (1 - phi) * hwW + phi * hwO;
    const dc = barrelCritical(br, qb, g);
    const ho = Math.max(tw, (dc + D3) / 2);
    const v2 = qb / br.full;
    const kf = 2 * g * c.n * c.n * c.length / (k * k * Math.pow(br.R, 4 / 3));
    const hwOut = (1 + c.ke + kf) * (v2 * v2) / (2 * g) + ho - c.length * S0;
    return { hwIn, hwOut, dc, v: v2, hw: Math.max(hwIn, hwOut), control: hwIn >= hwOut ? "inlet" : "outlet" };
  }
  function culvertHeadwater(c, q, tw, units = "m") {
    const g = G6(units), br = barrel(c), nb = Math.max(1, c.barrels | 0), flags = [];
    const roadQ = (hw2) => {
      const over2 = c.invUp + hw2 - c.roadCrest;
      return Number.isFinite(c.roadCrest) && over2 > 0 ? c.roadCw * c.roadLength * Math.pow(over2, 1.5) : 0;
    };
    const qbOf = (hw2) => {
      let lo2 = 0, hi2 = Math.max(1e-6, q / nb);
      for (let i = 0; i < 80 && hwOfBarrelFlow(c, br, hi2, tw, units).hw < hw2; i++) hi2 *= 2;
      for (let i = 0; i < 70; i++) {
        const m = (lo2 + hi2) / 2;
        if (hwOfBarrelFlow(c, br, m, tw, units).hw < hw2) lo2 = m;
        else hi2 = m;
      }
      return (lo2 + hi2) / 2;
    };
    const total = (hw2) => nb * qbOf(hw2) + roadQ(hw2);
    let lo = 0, hi = br.D;
    for (let i = 0; i < 60 && total(hi) < q; i++) hi *= 2;
    for (let i = 0; i < 60; i++) {
      const m = (lo + hi) / 2;
      if (total(m) < q) lo = m;
      else hi = m;
    }
    const hw = (lo + hi) / 2, qRoad = roadQ(hw), qCulvert = Math.max(0, q - qRoad);
    const at = hwOfBarrelFlow(c, br, qCulvert / nb, tw, units);
    if (qRoad > 1e-9) flags.push("overtop");
    if (hw > 1.5 * br.D) flags.push("submerged");
    if (at.v > (units === "ft" ? 15 : 4.5)) flags.push("fast");
    void g;
    return { hw, control: at.control, qCulvert, qRoad, hwIn: at.hwIn, hwOut: at.hwOut, dc: at.dc, v: at.v, flags };
  }
  function openingSection(secD, b) {
    const lo = Math.max(secD.pts[0].o, b.abutL), hi = Math.min(secD.pts[secD.pts.length - 1].o, b.abutR);
    const zAt2 = (o) => {
      const p = secD.pts;
      for (let i = 1; i < p.length; i++) {
        if (o <= p[i].o + 1e-12 && p[i].o > p[i - 1].o) {
          const f = (o - p[i - 1].o) / (p[i].o - p[i - 1].o);
          return p[i - 1].z + f * (p[i].z - p[i - 1].z);
        }
      }
      return p[p.length - 1].z;
    };
    const pts = [{ o: lo, z: zAt2(lo) }];
    for (const p of secD.pts) if (p.o > lo + 1e-9 && p.o < hi - 1e-9) pts.push({ o: p.o, z: p.z });
    pts.push({ o: hi, z: zAt2(hi) });
    const bl = Math.max(lo, Math.min(hi, secD.banks[0])), br = Math.max(lo, Math.min(hi, secD.banks[1]));
    const banks = br > bl ? [bl, br] : [lo, hi];
    const ineff = (b.piers || []).map((p) => ({ o0: Math.max(lo, p.o - p.w / 2), o1: Math.min(hi, p.o + p.w / 2), trigger: null })).filter((r) => r.o1 > r.o0);
    const n = nZonesFor(secD).map((z) => ({ o: Math.max(lo, z.o0), n: z.n })).filter((z) => z.o < hi);
    return __spreadProps(__spreadValues({}, secD), { id: secD.id + "-bridge", pts, banks, n: n.length ? n : [{ o: lo, n: 0.035 }], ineff, levees: null, alpha: null });
  }
  function stateAt(geo, ws, q, units) {
    const h = hydraulics(geo, ws, units), g = G6(units);
    return { h, ws, vh: h.A > 0 ? h.alpha * q * q / (2 * g * h.A * h.A) : Infinity };
  }
  function bridgeUpstream(b, secD, secU, q, wsD, units = "m") {
    const g = G6(units), flags = [];
    const geoD = geometry(secD), geoU = geometry(secU), opening = openingSection(secD, b), geoB = geometry(opening);
    const dn = stateAt(geoD, wsD, q, units), eD = dn.ws + dn.vh;
    const critB = criticalWs(geoB, q, units), critU = criticalWs(geoU, q, units);
    const LB = Math.max(1e-6, b.rsB - b.rsD), LU = Math.max(1e-6, b.rsU - b.rsB);
    const fB = (w) => {
      const s = stateAt(geoB, w, q, units);
      const sf = Math.pow(q / (0.5 * (s.h.K + dn.h.K)), 2);
      return s.ws + s.vh - (eD + LB * sf + b.ce * Math.max(0, s.vh - dn.vh));
    };
    let wsB, choked = false;
    if (!(fB(critB) < 0)) {
      wsB = critB;
      choked = true;
      flags.push("choked");
    } else {
      let hi2 = Math.max(critB, eD) + Math.max(1e-3, eD - geoB.minZ);
      for (let k = 0; k < 60 && !(fB(hi2) > 0); k++) hi2 = critB + (hi2 - critB) * 2;
      const r = brent(fB, critB, hi2);
      wsB = r.ok ? r.x : critB;
      if (!r.ok) flags.push("noconv");
    }
    const sB = stateAt(geoB, wsB, q, units), eB = sB.ws + sB.vh;
    const fU = (w) => {
      const s = stateAt(geoU, w, q, units);
      const sf = Math.pow(q / (0.5 * (s.h.K + sB.h.K)), 2);
      return s.ws + s.vh - (eB + LU * sf + b.cc * Math.max(0, sB.vh - s.vh));
    };
    let hi = Math.max(critU, eB) + Math.max(1e-3, eB - geoU.minZ);
    for (let k = 0; k < 60 && !(fU(hi) > 0); k++) hi = critU + (hi - critU) * 2;
    const rU = fU(critU) < 0 ? brent(fU, critU, hi) : { ok: true, x: critU };
    let wsU = rU.ok ? rU.x : critU, mode = "low", qPress = q, qWeir = 0;
    const uS = (w) => stateAt(geoU, w, q, units);
    if (wsU > b.lowChord) {
      const An = hydraulics(geoB, b.lowChord, units).A, zb = geoB.minZ, Z2 = b.lowChord - zb;
      const Lw = Number.isFinite(b.weirLength) ? b.weirLength : secU.pts[secU.pts.length - 1].o - secU.pts[0].o;
      const flowAt2 = (w) => {
        const s = uS(w), egl = s.ws + s.vh;
        const head = wsD >= b.lowChord ? egl - wsD : egl - (zb + Z2 / 2);
        const qp = head > 0 ? b.cd * An * Math.sqrt(2 * g * head) : 0;
        const qw = egl > b.deckTop ? b.cw * Lw * Math.pow(egl - b.deckTop, 1.5) : 0;
        return { qp, qw };
      };
      const f = (w) => {
        const r2 = flowAt2(w);
        return r2.qp + r2.qw - q;
      };
      let top = Math.max(wsU, b.lowChord) + 1;
      for (let k = 0; k < 60 && !(f(top) > 0); k++) top = b.lowChord + (top - b.lowChord) * 2;
      const r = f(b.lowChord) < 0 ? brent(f, b.lowChord, top) : { ok: true, x: b.lowChord };
      if (r.ok && r.x > wsU) wsU = r.x;
      const fl = flowAt2(wsU);
      qPress = fl.qp;
      qWeir = fl.qw;
      mode = qWeir > 1e-9 ? "weir" : "pressure";
      flags.push(mode === "weir" ? "overtop" : "pressure");
      if (!r.ok) flags.push("noconv");
    }
    const sU = uS(wsU);
    return { wsU, wsB, egl: sU.ws + sU.vh, mode, qPress, qWeir, choked, flags, openingArea: hydraulics(geoB, Math.min(wsB, b.lowChord), units).A };
  }
  function between(secs, rs) {
    let d = -1;
    for (let i = 0; i < secs.length; i++) if (secs[i].rs < rs) d = i;
    return d >= 0 && d + 1 < secs.length && secs[d + 1].rs > rs ? d : -1;
  }
  function solveStructures(model) {
    const units = (model == null ? void 0 : model.units) === "ft" ? "ft" : "m", issues = [];
    const structs = ((model == null ? void 0 : model.structures) || []).slice().sort((a, b) => a.rs - b.rs);
    const secs = ordered(model);
    const profiles = [];
    if (model.regime && model.regime !== "sub") issues.push({ code: "structsub" });
    const cuts = [];
    for (const s of structs) {
      const d = between(secs, s.rs);
      if (d < 0) {
        issues.push({ code: "structplace", id: s.id });
        continue;
      }
      cuts.push({ s, d });
    }
    const reaches = [];
    let from = 0;
    for (const c of cuts) {
      reaches.push(secs.slice(from, c.d + 1));
      from = c.d + 1;
    }
    reaches.push(secs.slice(from));
    if (reaches.some((r) => r.length < 2)) {
      issues.push({ code: "structreach" });
      return { units, issues, profiles: [] };
    }
    for (const profile2 of model.profiles || []) {
      let down = profile2.down, rows = [];
      const out = [], flagsTotal = {};
      for (let j = 0; j < reaches.length; j++) {
        const sub = __spreadProps(__spreadValues({}, model), { regime: "sub", sections: reaches[j], structures: [] });
        const res = solveProfile(sub, __spreadProps(__spreadValues({}, profile2), { down }));
        rows.push(...res.rows);
        if (j >= cuts.length) break;
        const { s, d } = cuts[j];
        const dRow = res.rows[res.rows.length - 1], secD = secs[d], secU = secs[d + 1];
        const q = flowAt(profile2, s.rs), wsD = dRow.wse;
        let wsU, info;
        if (s.kind === "culvert") {
          const tw = Math.max(0, wsD - s.invDown), r = culvertHeadwater(s, q, tw, units);
          wsU = s.invUp + r.hw;
          info = { id: s.id, kind: "culvert", rs: s.rs, q, tw: wsD, hwWse: wsU, control: r.control, qCulvert: r.qCulvert, qRoad: r.qRoad, v: r.v, dc: r.dc, flags: r.flags };
        } else {
          const r = bridgeUpstream(__spreadProps(__spreadValues({}, s), { rsD: secD.rs, rsU: secU.rs, rsB: s.rs }), secD, secU, q, wsD, units);
          wsU = r.wsU;
          info = { id: s.id, kind: "bridge", rs: s.rs, q, tw: wsD, hwWse: wsU, control: r.mode, qCulvert: r.qPress, qRoad: r.qWeir, v: 0, dc: r.wsB, flags: r.flags };
        }
        out.push(info);
        for (const f of info.flags) flagsTotal[f] = (flagsTotal[f] || 0) + 1;
        down = { type: "ws", wse: wsU };
      }
      const fl = {};
      for (const r of rows) for (const f of r.flags) fl[f] = (fl[f] || 0) + 1;
      profiles.push({ name: profile2.name, regime: "sub", rows, flags: fl, structures: out });
    }
    return { units, issues, profiles };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/river-extent.js
  function corridor(model) {
    const secs = model.sections.filter((s) => {
      var _a;
      return ((_a = s.line) == null ? void 0 : _a.length) >= 2;
    }).sort((a, b) => b.rs - a.rs);
    if (secs.length < 2) return null;
    const left = secs.map((s) => s.line[0]), right = secs.map((s) => s.line[s.line.length - 1]).reverse();
    return [...left, ...right].map((p) => ({ x: p.x, y: p.y }));
  }
  function wsAt(model, rows, p) {
    const cl = model.centreline, L = lineLength(cl), at = locateOn(cl, p);
    if (!at || !(rows == null ? void 0 : rows.length)) return null;
    const past = (q, dir) => (p.x - q.x) * Math.cos(dir) + (p.y - q.y) * Math.sin(dir) > 1e-9;
    if (at.d <= 1e-9 && past(cl[0], at.dir + Math.PI)) return null;
    if (at.d >= L - 1e-9 && past(cl[cl.length - 1], at.dir)) return null;
    const rs = L - at.d;
    const r = rows.slice().sort((a, b) => a.rs - b.rs);
    if (rs < r[0].rs - 1e-9 || rs > r[r.length - 1].rs + 1e-9) return null;
    for (let i = 1; i < r.length; i++) {
      if (rs <= r[i].rs + 1e-9) {
        const a = r[i - 1], b = r[i], d = b.rs - a.rs;
        return d > 0 ? a.wse + (b.wse - a.wse) * (rs - a.rs) / d : b.wse;
      }
    }
    return r[0].wse;
  }
  function blockedAt(model, rows, p, ws) {
    var _a, _b;
    const cl = model.centreline, at = locateOn(cl, p);
    if (!at) return false;
    const rs = lineLength(cl) - at.d;
    const secs = model.sections.filter((s) => s.levees).sort((a, b) => a.rs - b.rs);
    if (!secs.length) return false;
    for (const side of ["left", "right"]) {
      const all = model.sections.slice().sort((a, b) => a.rs - b.rs);
      for (let i = 1; i < all.length; i++) {
        const a = all[i - 1], b = all[i];
        if (rs < a.rs - 1e-9 || rs > b.rs + 1e-9) continue;
        const la = (_a = a.levees) == null ? void 0 : _a[side], lb = (_b = b.levees) == null ? void 0 : _b[side];
        if (!la || !lb) continue;
        const f = b.rs > a.rs ? (rs - a.rs) / (b.rs - a.rs) : 0, o = la.o + (lb.o - la.o) * f, crest = la.z + (lb.z - la.z) * f;
        if ((side === "left" ? at.off < o : at.off > o) && ws < crest) return true;
      }
    }
    return false;
  }
  function floodExtent(surface, model, rows) {
    const out = { wet: [], edges: [], outline: [], area: 0, maxDepth: 0, triangles: 0 };
    if (!surface || !(rows == null ? void 0 : rows.length)) return out;
    const poly = corridor(model);
    const { X, Y, Z: Z2, tris, ox, oy } = surface;
    const depth = /* @__PURE__ */ new Map();
    const dOf = (v2) => {
      if (depth.has(v2)) return depth.get(v2);
      const ws = wsAt(model, rows, { x: X[v2] + ox, y: Y[v2] + oy });
      const d = ws === null ? null : ws - Z2[v2];
      depth.set(v2, d);
      return d;
    };
    const hasLevee = model.sections.some((s) => s.levees);
    const keyed = /* @__PURE__ */ new Map();
    const cross3 = (a, b) => {
      const k = a < b ? a + "," + b : b + "," + a;
      if (keyed.has(k)) return keyed.get(k);
      const da2 = dOf(a), db = dOf(b), u4 = da2 / (da2 - db);
      const p = { x: X[a] + ox + (X[b] - X[a]) * u4, y: Y[a] + oy + (Y[b] - Y[a]) * u4, k };
      keyed.set(k, p);
      return p;
    };
    const xMin = poly ? Math.min(...poly.map((p) => p.x)) : -Infinity, xMax = poly ? Math.max(...poly.map((p) => p.x)) : Infinity;
    const yMin = poly ? Math.min(...poly.map((p) => p.y)) : -Infinity, yMax = poly ? Math.max(...poly.map((p) => p.y)) : Infinity;
    for (let t2 = 0; t2 < tris.length; t2 += 3) {
      const v2 = [tris[t2], tris[t2 + 1], tris[t2 + 2]];
      const cx = (X[v2[0]] + X[v2[1]] + X[v2[2]]) / 3 + ox, cy = (Y[v2[0]] + Y[v2[1]] + Y[v2[2]]) / 3 + oy;
      if (cx < xMin || cx > xMax || cy < yMin || cy > yMax) continue;
      if (poly && !pointInPoly(cx, cy, poly)) continue;
      if (hasLevee) {
        const w = wsAt(model, rows, { x: cx, y: cy });
        if (w !== null && blockedAt(model, rows, { x: cx, y: cy }, w)) continue;
      }
      const d = v2.map(dOf);
      if (d.some((x) => x === null)) continue;
      out.triangles++;
      if (d.every((x) => x <= 0)) continue;
      const piece = [], line3 = [];
      for (let i = 0; i < 3; i++) {
        const a = v2[i], b = v2[(i + 1) % 3], da2 = d[i], db = d[(i + 1) % 3];
        if (da2 > 0) piece.push({ x: X[a] + ox, y: Y[a] + oy });
        if (da2 > 0 !== db > 0) {
          const p = cross3(a, b);
          piece.push({ x: p.x, y: p.y });
          line3.push(p);
        }
        if (da2 > out.maxDepth) out.maxDepth = da2;
      }
      if (piece.length >= 3) {
        out.wet.push(piece);
        let a2 = 0;
        for (let i = 0; i < piece.length; i++) {
          const p = piece[i], q = piece[(i + 1) % piece.length];
          a2 += p.x * q.y - q.x * p.y;
        }
        out.area += Math.abs(a2) / 2;
      }
      if (line3.length === 2) out.edges.push([line3[0], line3[1]]);
    }
    out.outline = chain2(out.edges);
    out.edges = out.edges.map(([p, q]) => [{ x: p.x, y: p.y }, { x: q.x, y: q.y }]);
    return out;
  }
  function chain2(edges) {
    const at = /* @__PURE__ */ new Map();
    edges.forEach((e, i) => {
      for (const p of e) {
        if (!at.has(p.k)) at.set(p.k, []);
        at.get(p.k).push(i);
      }
    });
    const used = new Uint8Array(edges.length), lines = [];
    const step = (k, from) => (at.get(k) || []).find((i) => i !== from && !used[i]);
    for (let s = 0; s < edges.length; s++) {
      if (used[s]) continue;
      used[s] = 1;
      const pts = [edges[s][0], edges[s][1]];
      for (const dir of [1, -1]) {
        let end = dir === 1 ? pts[pts.length - 1] : pts[0], cur = s;
        for (; ; ) {
          const i = step(end.k, cur);
          if (i === void 0) break;
          used[i] = 1;
          const nxt = edges[i][0].k === end.k ? edges[i][1] : edges[i][0];
          if (dir === 1) pts.push(nxt);
          else pts.unshift(nxt);
          end = nxt;
          cur = i;
        }
      }
      lines.push(pts.map((p) => ({ x: p.x, y: p.y })));
    }
    return lines;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/river-unsteady.js
  var LEVELS = 200;
  function table(geo, units) {
    const lo = geo.minZ, depth = Math.max(geo.maxZ - geo.minZ, 1e-3), h0 = lo + 5e-3 * depth, hi = geo.maxZ + depth;
    const h = [], A = [], K3 = [];
    for (let i = 0; i <= LEVELS; i++) {
      const w = h0 + (hi - h0) * __pow(i / LEVELS, 2), r = hydraulics(geo, w, units);
      h.push(w);
      A.push(r.A);
      K3.push(r.K);
    }
    const at = (arr, w) => {
      if (w <= h0) {
        const f = Math.max(w - lo, 1e-9) / (h0 - lo);
        return arr[0] * (arr === A ? f : Math.pow(f, 1.6667));
      }
      if (w >= hi) {
        const a = arr[LEVELS], b = arr[LEVELS - 1];
        return a + (w - hi) / (h[LEVELS] - h[LEVELS - 1]) * (a - b);
      }
      const i = Math.min(LEVELS - 1, Math.floor(LEVELS * Math.sqrt((w - h0) / (hi - h0))));
      const j = w < h[i] ? i - 1 : w > h[i + 1] ? i + 1 : i, k = Math.max(0, Math.min(LEVELS - 1, j));
      return arr[k] + (w - h[k]) / (h[k + 1] - h[k]) * (arr[k + 1] - arr[k]);
    };
    return { lo, h0, A: (w) => at(A, w), K: (w) => at(K3, w) };
  }
  var linear = (series, t2, key) => {
    if (!series.length) return 0;
    if (t2 <= series[0].t) return series[0][key];
    for (let i = 1; i < series.length; i++) if (t2 <= series[i].t) {
      const f = (t2 - series[i - 1].t) / (series[i].t - series[i - 1].t || 1);
      return series[i - 1][key] + f * (series[i][key] - series[i - 1][key]);
    }
    return series[series.length - 1][key];
  };
  function bandSolve(rows, c0, rhs) {
    const n = rhs.length, W = rows[0].length, KL = 2, REACH = 6;
    const get = (r, c) => {
      const j = c - c0[r];
      return j >= 0 && j < W ? rows[r][j] : 0;
    };
    const sub = (r, c, v2) => {
      const j = c - c0[r];
      if (j < 0 || j >= W) {
        if (v2 === 0) return;
        throw new Error("band overflow");
      }
      rows[r][j] -= v2;
    };
    for (let k = 0; k < n; k++) {
      let p = k, best = Math.abs(get(k, k));
      for (let i = k + 1; i <= Math.min(n - 1, k + KL); i++) {
        const v2 = Math.abs(get(i, k));
        if (v2 > best) {
          best = v2;
          p = i;
        }
      }
      if (!(best > 1e-300)) return null;
      if (p !== k) {
        [rows[k], rows[p]] = [rows[p], rows[k]];
        [c0[k], c0[p]] = [c0[p], c0[k]];
        [rhs[k], rhs[p]] = [rhs[p], rhs[k]];
      }
      const piv = get(k, k);
      for (let i = k + 1; i <= Math.min(n - 1, k + KL); i++) {
        const f = get(i, k) / piv;
        if (f === 0) continue;
        for (let c = k; c <= Math.min(n - 1, k + REACH); c++) sub(i, c, f * get(k, c));
        rhs[i] -= f * rhs[k];
      }
    }
    const x = new Float64Array(n);
    for (let k = n - 1; k >= 0; k--) {
      let s = rhs[k];
      for (let c = k + 1; c <= Math.min(n - 1, k + REACH); c++) s -= get(k, c) * x[c];
      x[k] = s / get(k, k);
    }
    return x;
  }
  function unsteady(model, opts = {}) {
    var _a, _b, _c;
    const units = (model == null ? void 0 : model.units) === "ft" ? "ft" : "m", g = UNIT_CONST[units].g, issues = [];
    const secs = ordered(model).slice().reverse();
    const N = secs.length;
    const inflow = (opts.inflow || []).filter((p) => Number.isFinite(p == null ? void 0 : p.t) && Number.isFinite(p == null ? void 0 : p.q) && p.q >= 0).sort((a, b) => a.t - b.t);
    const down = opts.down || { type: "normal", slope: 1e-3 };
    const dur = opts.duration, dt0 = opts.dt, theta = (_a = opts.theta) != null ? _a : 0.6;
    if (N < 2) issues.push({ code: "fewsections" });
    if (inflow.length < 2) issues.push({ code: "noinflow" });
    if (!(dur > 0) || !(dt0 > 0)) issues.push({ code: "badtime" });
    if (down.type === "normal" && !(down.slope > 0)) issues.push({ code: "nodown" });
    if (down.type === "stage" && !(((_b = down.series) == null ? void 0 : _b.length) >= 1)) issues.push({ code: "nodown" });
    if (!(theta > 0.5 && theta <= 1)) issues.push({ code: "badtheta" });
    if (N > 500 || dur / dt0 > 2e5) issues.push({ code: "toobig" });
    if ((_c = model.structures) == null ? void 0 : _c.length) issues.push({ code: "structures" });
    if (issues.some((i) => i.code !== "structures")) return { units, issues, nodes: [], steps: 0, frames: [], peaks: [], mass: null, flags: {} };
    const geos = secs.map(geometry), tabs = geos.map((gm) => table(gm, units));
    const dx = [];
    for (let i = 0; i + 1 < N; i++) dx.push(Math.max(1e-6, secs[i].rs - secs[i + 1].rs));
    const q0 = linear(inflow, 0, "q"), s0 = down.type === "normal" ? { type: "normal", slope: down.slope } : { type: "ws", wse: linear(down.series, 0, "h") };
    const st = solve2(__spreadProps(__spreadValues({}, model), { regime: "sub", structures: [], profiles: [{ name: "start", q: Math.max(q0, 1e-9), changes: [], down: s0, up: null }] }));
    if (!st.profiles.length) return { units, issues: [...issues, { code: "nostart" }], nodes: [], steps: 0, frames: [], peaks: [], mass: null, flags: {} };
    const rows0 = st.profiles[0].rows.slice().reverse();
    let h = Float64Array.from(rows0.map((r) => r.wse)), Q = Float64Array.from(rows0.map((r) => r.q));
    const Qref = Math.max(1e-6, ...inflow.map((p) => p.q)), Href = Math.max(1e-3, ...geos.map((gm) => gm.maxZ - gm.minZ));
    const flags = {};
    const flag = (c) => {
      flags[c] = (flags[c] || 0) + 1;
    };
    const Af = (i, w) => tabs[i].A(w), Kf = (i, w) => Math.max(tabs[i].K(w), 1e-12);
    const storage = (hh) => {
      let s = 0;
      for (let i = 0; i + 1 < N; i++) s += 0.5 * (Af(i, hh[i]) + Af(i + 1, hh[i + 1])) * dx[i];
      return s;
    };
    const nodes = secs.map((s, i) => ({ id: s.id, rs: s.rs, minZ: geos[i].minZ }));
    const peaks = nodes.map((nd, i) => ({ id: nd.id, rs: nd.rs, wse: h[i], q: Q[i], tWse: 0, tQ: 0 }));
    const frames = [{ t: 0, h: Array.from(h), q: Array.from(Q) }];
    const every = opts.every || dt0 * 10;
    const mass = { inflow: 0, outflow: 0, storage0: storage(h), storage1: 0, error: 0 };
    const interval = (i, hi, Qi, hj, Qj, hio, Qio, hjo, Qjo, dt) => {
      const Ai = Af(i, hi), Aj = Af(i + 1, hj), Aio = Af(i, hio), Ajo = Af(i + 1, hjo);
      const cont = (Ai + Aj - (Aio + Ajo)) / (2 * dt) + (theta * (Qj - Qi) + (1 - theta) * (Qjo - Qio)) / dx[i];
      const Fn = (q, a) => a > 0 ? q * Math.abs(q) / a : 0;
      const Ki = Kf(i, hi), Kj = Kf(i + 1, hj), Kio = Kf(i, hio), Kjo = Kf(i + 1, hjo);
      const sf = (q, k) => q * Math.abs(q) / (k * k);
      const Am = theta * 0.5 * (Ai + Aj) + (1 - theta) * 0.5 * (Aio + Ajo);
      const Sfm = theta * 0.5 * (sf(Qi, Ki) + sf(Qj, Kj)) + (1 - theta) * 0.5 * (sf(Qio, Kio) + sf(Qjo, Kjo));
      const mom = (Qi + Qj - (Qio + Qjo)) / (2 * dt) + (theta * (Fn(Qj, Aj) - Fn(Qi, Ai)) + (1 - theta) * (Fn(Qjo, Ajo) - Fn(Qio, Aio))) / dx[i] + g * Am * (theta * (hj - hi) + (1 - theta) * (hjo - hio)) / dx[i] + g * Am * Sfm;
      return [cont, mom];
    };
    let t2 = 0, steps = 0, newtonMax = 0, halved = 0, nextFrame = every;
    const dhEps = 1e-6 * Href, dqEps = 1e-6 * Qref;
    const attempt = (tNew, dt) => {
      const ho = h, Qo = Q;
      let hn = Float64Array.from(ho), Qn = Float64Array.from(Qo);
      const n = 2 * N;
      for (let it = 1; it <= 20; it++) {
        const F = new Float64Array(n);
        const rows = [], c0 = [];
        const addRow = (r) => {
          rows[r] = new Array(12).fill(0);
          c0[r] = Math.max(0, r - 3);
        };
        for (let r = 0; r < n; r++) addRow(r);
        const put = (r, c, v2) => {
          rows[r][c - c0[r]] = v2;
        };
        F[0] = Qn[0] - linear(inflow, tNew, "q");
        put(0, 1, 1);
        for (let i = 0; i + 1 < N; i++) {
          const base = [hn[i], Qn[i], hn[i + 1], Qn[i + 1]], r0 = interval(i, ...base, ho[i], Qo[i], ho[i + 1], Qo[i + 1], dt);
          F[2 * i + 1] = r0[0];
          F[2 * i + 2] = r0[1];
          for (let v2 = 0; v2 < 4; v2++) {
            const b = base.slice();
            const e = v2 % 2 === 0 ? dhEps : dqEps;
            b[v2] += e;
            const r1 = interval(i, ...b, ho[i], Qo[i], ho[i + 1], Qo[i + 1], dt), col = 2 * i + v2;
            put(2 * i + 1, col, (r1[0] - r0[0]) / e);
            put(2 * i + 2, col, (r1[1] - r0[1]) / e);
          }
        }
        const L = N - 1;
        if (down.type === "normal") {
          const k = Kf(L, hn[L]), sl = Math.sqrt(down.slope), e = dhEps;
          F[n - 1] = Qn[L] - k * sl;
          put(n - 1, 2 * L, -((Kf(L, hn[L] + e) - k) / e) * sl);
          put(n - 1, 2 * L + 1, 1);
        } else {
          F[n - 1] = hn[L] - linear(down.series, tNew, "h");
          put(n - 1, 2 * L, 1);
        }
        const rhs = Float64Array.from(F, (v2) => -v2);
        let du;
        try {
          du = bandSolve(rows, c0, rhs);
        } catch (e) {
          du = null;
        }
        if (!du) return null;
        let worst = 0;
        for (let i = 0; i < N; i++) {
          let dh = du[2 * i], dq = du[2 * i + 1];
          const cap2 = 0.5 * Href;
          if (Math.abs(dh) > cap2) dh = Math.sign(dh) * cap2;
          hn[i] = Math.max(tabs[i].lo + 1e-4 * Href, hn[i] + dh);
          Qn[i] += dq;
          worst = Math.max(worst, Math.abs(dh) / Href, Math.abs(dq) / Qref);
        }
        newtonMax = Math.max(newtonMax, it);
        if (worst < 1e-8) return { h: hn, Q: Qn };
      }
      return null;
    };
    while (t2 < dur - 1e-9) {
      let dt = Math.min(dt0, dur - t2), res = attempt(t2 + dt, dt), tries = 0;
      while (!res && tries < 4) {
        dt /= 2;
        tries++;
        halved++;
        res = attempt(t2 + dt, dt);
      }
      if (!res) {
        flag("noconv");
        break;
      }
      const L = N - 1;
      mass.inflow += dt * (theta * res.Q[0] + (1 - theta) * Q[0]);
      mass.outflow += dt * (theta * res.Q[L] + (1 - theta) * Q[L]);
      h = res.h;
      Q = res.Q;
      t2 += dt;
      steps++;
      for (let i = 0; i < N; i++) {
        if (h[i] > peaks[i].wse) {
          peaks[i].wse = h[i];
          peaks[i].tWse = t2;
        }
        if (Q[i] > peaks[i].q) {
          peaks[i].q = Q[i];
          peaks[i].tQ = t2;
        }
        const a = Af(i, h[i]), top = geos[i].maxZ;
        if (h[i] > top) flag("walls");
        if (a > 0) {
          const T = (Af(i, h[i] + 1e-3 * Href) - a) / (1e-3 * Href);
          if (T > 0 && Math.abs(Q[i]) / a > Math.sqrt(g * a / T)) flag("froude");
        }
      }
      if (t2 >= nextFrame - 1e-9 || t2 >= dur - 1e-9) {
        frames.push({ t: t2, h: Array.from(h), q: Array.from(Q) });
        nextFrame += every;
      }
    }
    mass.storage1 = storage(h);
    const scale2 = Math.max(mass.inflow, mass.outflow, Math.abs(mass.storage1 - mass.storage0), 1e-12);
    mass.error = (mass.inflow - mass.outflow - (mass.storage1 - mass.storage0)) / scale2;
    return { units, issues, nodes, steps, newtonMax, halved, frames, peaks, mass, flags };
  }

  // vendor/civilcraft/host-water.js
  var says = (prefix, list2, vars = (p) => p) => list2.map((p) => t(prefix + p.code, vars(p)));
  var round = (v2, n) => Number.isFinite(v2) ? Number(v2.toFixed(n)) : "\u2013";
  var host_water_default = {
    /** A network by gravity: its pipes sized, laid no shallower and no flatter than asked, and its water. */
    gravity({ key, net, kind, sizes = null, least = null }) {
      const s = grounds.get(key), storm = kind === "storm", list2 = (sizes || (storm ? PIPE_SIZES : SEWER_SIZES).m).filter((d) => !least || d >= least);
      let N = __spreadProps(__spreadValues({}, net), { pipes: net.pipes.map((p) => __spreadProps(__spreadValues({}, p), { dia: p.fixed || list2[0] })) }), flows = null;
      if (!flowOrder(N)) return { ok: false, problems: [t("pipes.loop.inv")] };
      const lay2 = () => {
        N = __spreadProps(__spreadValues({}, N), { pipes: autoInverts(N, s, U).pipes });
        flows = storm ? rationalFlows(N, U) : sewerFlows(N, U);
      };
      lay2();
      for (let k = 0; k < 6; k++) {
        const want = new Map((storm ? sizePipes(N, flows, U, { sizes: list2 }) : sizeSewers(N, flows, U, { sizes: list2 })).map((q) => [q.id, q.dia]));
        let same = true;
        N = __spreadProps(__spreadValues({}, N), { pipes: N.pipes.map((p) => {
          const d = p.fixed || Math.max(want.get(p.id) || p.dia, p.dia);
          if (d !== p.dia) same = false;
          return __spreadProps(__spreadValues({}, p), { dia: d });
        }) });
        for (const p of flowOrder(N)) {
          const up = Math.max(0, ...N.pipes.filter((q) => q.to === p.from).map((q) => q.dia));
          if (!p.fixed && up > p.dia) {
            N.pipes.find((q) => q.id === p.id).dia = up;
            same = false;
          }
        }
        if (same) break;
        lay2();
      }
      const an = analyzeNetwork(N, s, U), hg = storm ? hydraulicGrade(N, flows, U, s) : null, said = [...an.problems, ...flows.problems, ...hg ? hg.problems : []];
      const pipes = N.pipes.map((p) => {
        var _a, _b, _c, _d, _e, _f, _g, _h;
        const a = an.pipes.get(p.id), f = flows.pipes.get(p.id) || {}, h = hg && hg.pipes.get(p.id), D3 = p.dia / 1e3, full = manningFull(D3, Math.max(a.slope || 0, 1e-9), (N.hydro || N.sewer || {}).n || 0.013, U);
        const yn = h ? h.yn : f.yn;
        return {
          id: p.id,
          from: p.from,
          to: p.to,
          dia: p.dia,
          invUp: p.invUp,
          invDn: p.invDn,
          len: a.len,
          slope: a.slope,
          cover: a.cover,
          Q: (_a = f.Q) != null ? _a : null,
          cap: full.Q,
          V: h ? h.V : (_b = f.V) != null ? _b : null,
          part: Number.isFinite(yn) ? yn / D3 : null,
          full: !!(h == null ? void 0 : h.full),
          tc: (_c = f.tc) != null ? _c : null,
          area: (_e = (_d = f.CA) != null ? _d : f.area) != null ? _e : null,
          pop: (_f = f.P) != null ? _f : null,
          hglUp: (_g = h == null ? void 0 : h.hglUp) != null ? _g : null,
          hglDn: (_h = h == null ? void 0 : h.hglDn) != null ? _h : null,
          ground: a.ground.map((q) => [q.t, q.g])
        };
      });
      return {
        ok: true,
        pipes,
        structs: N.structures.map((q) => {
          const a = an.structs.get(q.id), h = hg && hg.structs.get(q.id);
          return { id: q.id, rim: a.rim, sump: a.sump, hgl: h ? h.hgl : null };
        }),
        inlets: flows.inlets ? listed(flows.inlets) : {},
        problems: [...new Set(said.map((p) => p.msg || String(p)))]
      };
    },
    hydroDefaults() {
      return { storm: HYDRO_DEFAULTS(U), sewer: SEWER_DEFAULTS(U) };
    },
    /** Mains under pressure: heads, pressures (kPa), flows (L/s), and the hours of a day. */
    mains({ water, hours = 0, sizes = null, vMax = 1.5, hydrant = null, hydrantFlow = 10 }) {
      const held = new Set(water.pipes.filter((p) => p.set).map((p) => p.id));
      let W = cleanWater(water, U), r = solve(W, U, {});
      for (let k = 0; sizes && k < 12; k++) {
        let same = true;
        W = __spreadProps(__spreadValues({}, W), { pipes: W.pipes.map((p) => {
          if (p.kind !== "pipe" || held.has(p.id)) return p;
          const q = Math.abs(r.pipes.get(p.id).q) / 1e3, d = sizes.find((s) => q / (Math.PI * __pow(s / 1e3, 2) / 4) <= vMax) || sizes[sizes.length - 1];
          if (d !== p.d) same = false;
          return __spreadProps(__spreadValues({}, p), { d });
        }) });
        r = solve(W, U, {});
        if (same) break;
      }
      const name = (id) => {
        var _a, _b;
        return ((_a = W.nodes.find((n) => n.id === id)) == null ? void 0 : _a.name) || ((_b = W.pipes.find((p) => p.id === id)) == null ? void 0 : _b.name) || id;
      };
      const words = (list2, u4) => list2.map((p) => {
        var _a;
        return t("wm.issue." + p.code, { id: name(p.id), value: round(p.value, 1), limit: round(p.limit, 1), n: (_a = p.iterations) != null ? _a : round((p.t || 0) / 3600, 0), u: p.code === "fast" ? "m/s" : "kPa" });
      });
      const day = hours ? extended(W, U, { hours }) : null;
      return {
        ok: r.ok,
        nodes: listed(r.nodes),
        pipes: Object.fromEntries([...r.pipes].map(([id, p]) => [id, __spreadProps(__spreadValues({}, p), { d: W.pipes.find((q) => q.id === id).d })])),
        totals: r.totals,
        problems: [...words(r.problems), ...day ? words(day.problems) : []],
        day: day && day.steps.map((s) => ({ t: s.t / 3600, mult: s.mult, tanks: s.tanks, low: Math.min(...[...s.nodes.values()].map((n) => n.pressure).filter((p) => p !== null && p !== void 0)) })),
        fire: hydrant ? fireFlow(W, U, hydrant, { flow: hydrantFlow }) : null,
        inp: writeInp(W, U)
      };
    },
    readInp({ text }) {
      return readInp(text, U);
    },
    /** A basin that holds a storm back: its inflow, how much it holds by level, its outlets, and the storm through it. */
    basin({ inflow, storage, devices, target = null, top = null, size = false }) {
      const hy = inflow.method === "scs" ? scsHydrograph(inflow) : rationalHydrograph(inflow), rows = stageStorage(storage), base = rows[0].z;
      let D3 = devices, sized = null;
      if (size && target) {
        sized = sizeOrifice(hy.q, hy.dt, rows, { target, base, devices: devices.filter((d) => d.kind !== "orifice") });
        D3 = [...devices.filter((d) => d.kind !== "orifice"), { kind: "orifice", invert: base, diameter: sized.diameter }];
      }
      const still = Array(Math.ceil(72 * 60 / hy.dt)).fill(0), r = routePond([...hy.q, ...still], hy.dt, rows, D3);
      let n = r.q.length;
      while (n > hy.q.length && r.q[n - 1] < Math.max(1e-4, r.peakOut * 0.01)) n--;
      const checks = checkPond(r, { top, target }).map((c) => t("eg.prob.pond." + c.code, { name: "", z: round(c.zMax, 2), by: round(c.by, 2), q: round((c.peakOut || 0) * 1e3, 1), tg: round((c.target || 0) * 1e3, 1), u: "m", fu: "L/s", h: c.drawdown ? round(c.drawdown / 60, 0) : "\u2013", max: round((c.max || 0) / 60, 0), a: round((c.attenuation || 0) * 100, 0) }).replace(/^: /, ""));
      return { ok: true, dt: hy.dt, inflow: Array.from({ length: n }, (_, i) => [i * hy.dt, hy.q[i] || 0]), out: r.q.slice(0, n).map((q, i) => [i * hy.dt, q]), z: r.z.slice(0, n).map((z, i) => [i * hy.dt, z]), rows, sized, peakIn: r.peakIn, peakOut: r.peakOut, tPeak: r.tPeak, zMax: r.zMax, sMax: r.sMax, attenuation: r.attenuation, drawdown: r.drawdown, volume: r.volumeIn, checks };
    },
    /** The ground as a grid of heights, and its low places, that fill before the water runs on. */
    grid({ key, cell }) {
      const dem = demFromSurface(grounds.get(key), { cell, units: U, maxCells: 4e4 });
      if (!dem) return { ok: false };
      const f = findDepressions(dem, { minDepth: 0.02 }), known = (v2) => Number.isNaN(v2) ? null : Number(v2.toFixed(4));
      return {
        ok: true,
        nx: dem.nx,
        ny: dem.ny,
        cell: dem.cell,
        x0: dem.x0,
        y0: dem.y0,
        z: Array.from(dem.z, known),
        filled: Array.from(f.filled, known),
        label: Array.from(f.label),
        ponds: f.ponds.map((q) => ({ x: q.x, y: q.y, area: q.area, volume: q.volume, maxDepth: q.maxDepth, sill: q.sill }))
      };
    },
    /** A storm by blocks from the rain of a place: a / (t + b)^c. */
    storm({ idf: idf2, duration, step }) {
      return alternatingBlock((m) => idf(m, { idf: idf2 }), duration, step).map((q) => [q.t, q.i]);
    },
    /** The water of a river at a flow, section by section, with a culvert or a bridge in it, and the flood on the ground. */
    river({ key, line: line3, q, slope, regime = "sub", opts, structures = [], flood = null }) {
      var _a;
      const s = grounds.get(key), centre = line3.map(xy2), model = newRiver({ units: U, centreline: centre });
      model.sections = sectionsAlong(s, centre, opts);
      if (model.sections.length < 2) return { ok: false, problems: [t("sx.su957.issue.fewsections")] };
      setReachLengths(model);
      model.regime = regime;
      model.structures = cleanStructures(structures, U).map((g) => model.sections.some((c) => Math.abs(c.rs - g.rs) < 0.05) ? __spreadProps(__spreadValues({}, g), { rs: g.rs + 0.1 }) : g);
      model.profiles = [{ name: "Q", q, changes: [], down: { type: "normal", slope }, up: { type: "normal", slope } }];
      const r = model.structures.length ? solveStructures(model) : solve2(model);
      if (!r.profiles.length) return { ok: false, problems: says("sx.su957.issue.", r.issues) };
      const P4 = r.profiles[0], rows = P4.rows, ext = floodExtent(s, model, rows), secs = ordered(model);
      let wave = null;
      if (flood) {
        let u4 = null;
        for (const [part, theta] of [[1, 0.6], [4, 0.6], [2, 0.8], [6, 1], [20, 1]]) {
          u4 = unsteady(__spreadProps(__spreadValues({}, model), { structures: [] }), { inflow: flood.inflow, down: { type: "normal", slope }, duration: flood.duration, dt: flood.dt / part, theta, every: flood.duration / 60 });
          if (!((_a = u4.flags) == null ? void 0 : _a.noconv)) break;
        }
        wave = { peaks: u4.peaks, problems: [...says("river.un.issue.", u4.issues), ...Object.keys(u4.flags || {}).filter((k) => u4.flags[k]).map((k) => t("river.un.flag." + k))], frames: u4.frames.map((f) => [f.t, f.q[0], f.q[f.q.length - 1]]) };
      }
      const notes = {};
      for (const w of rows) for (const c of w.flags || []) notes[c] = (notes[c] || 0) + 1;
      return {
        ok: true,
        rows: rows.map((w) => ({ rs: w.rs, q: w.q, wse: w.wse, crit: w.crit, egl: w.egl, minZ: w.minZ, depth: w.depth, area: w.area, top: w.top, v: w.v, froude: w.froude })),
        sections: secs.map((c) => ({ rs: c.rs, line: c.line ? c.line.map((p) => [p.x, p.y]) : [], at0: c.lineAt0 || 0, pts: c.pts ? c.pts.map((p) => [p.o, p.z]) : c.points.map((p) => [p.o, p.z]) })),
        wet: ext.wet.map((w) => w.map((p) => [p.x, p.y])),
        area: ext.area,
        maxDepth: ext.maxDepth,
        structures: (P4.structures || []).map((g) => ({ rs: g.rs, kind: g.kind, tw: g.tw, hw: g.hwWse, control: g.control, q: g.q, over: g.qRoad || 0, notes: (g.flags || []).map((c) => t("river.st.flag." + c)) })),
        notes: [...says("sx.su957.issue.", r.issues), ...Object.entries(notes).map(([c, n]) => t("sx.su957.flag." + c, { n }))],
        wave
      };
    },
    partFull({ y, D: D3 }) {
      return partFull(y, D3);
    }
  };

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/traverse.js
  var D2R2 = Math.PI / 180;
  var az2dir = (az) => (90 - az) * D2R2;
  function parseTraverse(text, mode = "angles") {
    const legs = [], errors = [];
    let closingAngle = null;
    String(text != null ? text : "").split(/\r?\n/).slice(0, 2e3).forEach((raw, i) => {
      const line3 = raw.replace(/\b(?:feet|foot|ft|meters?|metres?)\b\.?/gi, " ").replace(/[;,]/g, " ").trim();
      if (!line3 || line3.startsWith("#")) return;
      const n = i + 1;
      const cl = /^close\s+(.+)$/i.exec(line3);
      if (cl) {
        if (mode !== "angles") {
          errors.push({ line: n, msg: t("tv.err.closebearing") });
          return;
        }
        const a = parseAngle(cl[1]);
        if (a === null || a >= 360) {
          errors.push({ line: n, msg: t("tv.err.angle") });
          return;
        }
        closingAngle = a;
        return;
      }
      let ang, rest;
      if (mode === "bearings") {
        const m = /^(.*?[EW]|AZ(?:IMUTH)?\s*\S+)\s+(.+)$/i.exec(line3);
        if (!m) {
          errors.push({ line: n, msg: t("tv.err.read") });
          return;
        }
        ang = parseBearing(m[1]);
        rest = m[2];
        if (ang === null) {
          errors.push({ line: n, msg: t("tv.err.bearing") });
          return;
        }
      } else {
        const tok = line3.split(/\s+/);
        const three = tok.length >= 4 && tok.slice(0, 3).every((x) => /^\d+(?:\.\d+)?$/.test(x)) ? 3 : 1;
        ang = parseAngle(tok.slice(0, three).join(" "));
        rest = tok.slice(three).join(" ");
        if (ang === null || ang >= 360) {
          errors.push({ line: n, msg: t("tv.err.angle") });
          return;
        }
      }
      const m2 = /^(\d+(?:\.\d+)?)\s*'?\s*(.*)$/.exec(rest.trim());
      if (!m2 || !(Number(m2[1]) > 0)) {
        errors.push({ line: n, msg: t("tv.err.dist") });
        return;
      }
      const name = m2[2].replace(/[\u0000-\u001f\u007f]/g, " ").trim().slice(0, 40);
      legs.push(mode === "bearings" ? { dir: ang, dist: Number(m2[1]), name } : { angle: ang, dist: Number(m2[1]), name });
    });
    return { legs, errors, closingAngle };
  }
  function runTraverse({ start, mode = "angles", backsight = 0, legs, close = "loop", closingAngle = null }) {
    const problems = [];
    const n = legs.length;
    let dirs, angular = { misclosure: null, perAngle: 0 };
    if (mode === "angles") {
      const a = legs.map((l) => l.angle);
      if (close === "loop" && closingAngle !== null && n >= 2) {
        let az2 = backsight + a[0];
        for (let i = 1; i < n; i++) az2 += 180 + a[i];
        const again = az2 + 180 + closingAngle, first = backsight + a[0];
        const mis = ((again - first) % 360 + 540) % 360 - 180;
        angular = { misclosure: mis, perAngle: -mis / n };
      }
      dirs = [];
      let az = backsight + a[0];
      dirs.push(az2dir(az));
      for (let i = 1; i < n; i++) {
        az += 180 + a[i] + angular.perAngle;
        dirs.push(az2dir(az));
      }
    } else dirs = legs.map((l) => l.dir);
    const st = [];
    let x = start.x, y = start.y, length = 0;
    for (let i = 0; i < n; i++) {
      x += legs[i].dist * Math.cos(dirs[i]);
      y += legs[i].dist * Math.sin(dirs[i]);
      length += legs[i].dist;
      st.push({ name: legs[i].name || "", x, y, dir: dirs[i], dist: legs[i].dist, run: length });
    }
    const end = close === "loop" ? start : close;
    const dx = x - end.x, dy = y - end.y, dist5 = Math.hypot(dx, dy);
    for (const s of st) {
      s.cx = -dx * (s.run / length);
      s.cy = -dy * (s.run / length);
      s.ax = s.x + s.cx;
      s.ay = s.y + s.cy;
    }
    if (n < 2) problems.push(t("tv.few"));
    return { stations: st, angular, linear: { dx, dy, dist: dist5, dir: Math.atan2(dy, dx) }, length, precision: dist5 > 1e-12 ? length / dist5 : Infinity, problems, start, close };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/collector.js
  var D2R3 = Math.PI / 180;
  var num5 = (v2) => {
    const x = Number(String(v2).replace(/[^\d.+\-eE]/g, ""));
    return Number.isFinite(x) && String(v2).trim() !== "" ? x : NaN;
  };
  function dmsDotted(v2) {
    const s = Math.abs(v2), d = Math.floor(s), f = Math.round((s - d) * 1e6) / 1e6, m = Math.floor(f * 100 + 1e-7), sec = (f * 100 - m) * 100;
    return Math.sign(v2 || 1) * (d + m / 60 + sec / 3600) * D2R3;
  }
  var toRad = (v2, kind) => kind === "dms" ? dmsDotted(v2) : kind === "gon" ? v2 * Math.PI / 200 : v2 * D2R3;
  function parseRW5(text, o) {
    const setups = [], points = {}, problems = [];
    let cur = null, hi = 0, hr = 0, units = o.angle || "deg";
    const field = (parts2, key) => {
      const p = parts2.find((x) => x.startsWith(key));
      return p === void 0 ? null : p.slice(key.length).trim();
    };
    const coord = (parts2) => {
      var _a, _b, _c;
      return { n: num5((_a = field(parts2, "N ")) != null ? _a : field(parts2, "N")), e: num5((_b = field(parts2, "E ")) != null ? _b : field(parts2, "E")), z: num5((_c = field(parts2, "EL")) != null ? _c : "NaN") };
    };
    text.split(/\r?\n/).forEach((line3, i) => {
      const l = line3.trim();
      if (!l || l.startsWith("--")) return;
      const parts2 = l.split(","), tag = parts2[0].toUpperCase();
      if (tag === "MO") {
        const au = field(parts2, "AU");
        if (au === "1") units = "gon";
        else if (!o.angle && field(parts2, "AD") === "0") units = "dms";
        return;
      }
      if (tag === "SP") {
        const c = coord(parts2);
        const code = (parts2.find((x) => x.startsWith("--")) || "").slice(2);
        const id = field(parts2, "PN");
        if (id !== null && Number.isFinite(c.n) && Number.isFinite(c.e)) points[id] = __spreadProps(__spreadValues({}, c), { code });
        return;
      }
      if (tag === "OC") {
        const id = field(parts2, "OP"), c = coord(parts2);
        cur = { station: id, hi, coords: Number.isFinite(c.n) ? c : points[id] || null, backsight: null, shots: [] };
        if (cur.coords && id) points[id] = points[id] || __spreadValues({}, cur.coords);
        setups.push(cur);
        return;
      }
      if (tag === "BK") {
        if (!cur) {
          problems.push({ code: "col.order", line: i + 1 });
          return;
        }
        const a = num5(field(parts2, "BS"));
        cur.backsight = { id: field(parts2, "BP"), hz: Number.isFinite(a) ? toRad(a, units) : 0 };
        return;
      }
      if (tag === "LS") {
        const h1 = num5(field(parts2, "HI")), h2 = num5(field(parts2, "HR"));
        if (Number.isFinite(h1)) {
          hi = h1;
          if (cur) cur.hi = h1;
        }
        if (Number.isFinite(h2)) hr = h2;
        return;
      }
      if (tag === "SS") {
        if (!cur) {
          problems.push({ code: "col.order", line: i + 1 });
          return;
        }
        const hz = num5(field(parts2, "AR")), vz = num5(field(parts2, "ZE")), sd = num5(field(parts2, "SD"));
        if (![hz, vz, sd].every(Number.isFinite)) {
          problems.push({ code: "col.shot", line: i + 1 });
          return;
        }
        cur.shots.push({ id: field(parts2, "FP"), hz: toRad(hz, units), vz: toRad(vz, units), sd, hr, code: (parts2.find((x) => x.startsWith("--")) || "").slice(2) });
        return;
      }
      if (["JB", "GPS", "TR", "TP"].includes(tag)) return;
      problems.push({ code: "col.unknown", line: i + 1, tag });
    });
    return { setups, points, problems };
  }
  function parseGSI(text) {
    const setups = [], points = {}, problems = [];
    let cur = null;
    const unit3 = (info, raw) => {
      const sign = raw[0] === "-" ? -1 : 1, digits = raw.replace(/^[+-]/, ""), u4 = info.slice(-1), n = Number(digits);
      switch (u4) {
        case "0":
          return { v: sign * n / 1e3, k: "len" };
        case "1":
          return { v: sign * n / 1e3, k: "len" };
        case "2":
          return { v: sign * n / 1e5 * Math.PI / 200, k: "ang" };
        case "3":
          return { v: sign * n / 1e5 * D2R3, k: "ang" };
        case "4": {
          const s = String(Math.abs(n)).padStart(9, "0");
          const d = Number(s.slice(0, -5)), m = Number(s.slice(-5, -3)), sc = Number(s.slice(-3, -1)) + Number(s.slice(-1)) / 10;
          return { v: sign * (d + m / 60 + sc / 3600) * D2R3, k: "ang" };
        }
        case "6":
          return { v: sign * n / 1e4 * Math.PI / 200, k: "ang" };
        case "7":
          return { v: sign * n / 1e4, k: "len" };
        case "8":
          return { v: sign * n / 1e5, k: "len" };
        default:
          return { v: NaN, k: "?" };
      }
    };
    text.split(/\r?\n/).forEach((line3, i) => {
      const l = line3.trim().replace(/^\*/, "");
      if (!l) return;
      const W = {};
      for (const w of l.split(/\s+/)) {
        const m = /^(\d\d)(.{4})([+-][0-9A-Za-z]+)$/.exec(w);
        if (m) W[m[1]] = { info: m[2], raw: m[3] };
      }
      if (!Object.keys(W).length) {
        problems.push({ code: "col.unknown", line: i + 1 });
        return;
      }
      const id = W["11"] ? W["11"].raw.replace(/^[+-]0*/, "") : null;
      if (W["81"] && W["82"] && !W["21"]) {
        const e = unit3(W["81"].info, W["81"].raw).v, nn = unit3(W["82"].info, W["82"].raw).v, z = W["83"] ? unit3(W["83"].info, W["83"].raw).v : NaN;
        if (id) points[id] = { n: nn, e, z, code: "" };
        return;
      }
      if (W["88"] && !W["21"]) {
        cur = { station: id, hi: unit3(W["88"].info, W["88"].raw).v, coords: points[id] || null, backsight: null, shots: [] };
        setups.push(cur);
        return;
      }
      if (W["21"] && W["22"] && (W["31"] || W["32"])) {
        if (!cur) {
          problems.push({ code: "col.order", line: i + 1 });
          return;
        }
        const hz = unit3(W["21"].info, W["21"].raw).v, vz = unit3(W["22"].info, W["22"].raw).v, sd = unit3((W["31"] || W["32"]).info, (W["31"] || W["32"]).raw).v, hr = W["87"] ? unit3(W["87"].info, W["87"].raw).v : 0;
        const slope = !!W["31"];
        if (!cur.backsight && !slope) {
        }
        if (!cur.backsight) {
          cur.backsight = { id, hz };
          return;
        }
        cur.shots.push({ id, hz, vz, sd, hr, code: "", horizontal: !slope });
        return;
      }
      problems.push({ code: "col.unknown", line: i + 1 });
    });
    return { setups, points, problems };
  }
  function parseJobXML(text) {
    var _a, _b;
    const setups = [], points = /* @__PURE__ */ Object.create(null), problems = [], targets = /* @__PURE__ */ new Map();
    let root, noTargetHeight = 0;
    try {
      root = parseXml(text);
    } catch (e) {
      return { setups, points, problems: [{ code: "col.xml", message: String(e.message || e).slice(0, 120) }] };
    }
    const fb = kid(root, "FieldBook") || root;
    let cur = null;
    const value = (el) => {
      const v2 = textOf(el);
      return v2 === "" ? NaN : Number(v2);
    };
    const bad = (el) => textOf(el) !== "" && !Number.isFinite(value(el));
    for (const r of fb.children) if (r.name === "TargetRecord" && r.attrs.ID !== void 0) targets.set(r.attrs.ID, kid(r, "TargetHeight"));
    for (const r of fb.children) {
      if (textOf(kid(r, "Deleted")) === "true") continue;
      if (r.name === "StationRecord") {
        const id = textOf(kid(r, "StationName")), hi = kid(r, "TheodoliteHeight");
        if (bad(hi)) problems.push({ code: "col.hi", id });
        cur = { station: id, hi: bad(hi) ? NaN : value(hi) || 0, coords: points[id] || null, backsight: null, shots: [] };
        setups.push(cur);
      } else if (r.name === "BackBearingRecord" && cur) {
        const hz = [kid(r, "Circle"), kid(r, "HorizontalCircle"), kid(r, "Face1HorizontalCircle")].map(value).find(Number.isFinite);
        cur.backsight = { id: textOf(kid(r, "BackSight")) || textOf(kid(r, "BackSightName")) || null, hz: hz === void 0 ? null : hz * D2R3 };
      } else if (r.name === "PointRecord") {
        const id = textOf(kid(r, "Name")), c = kid(r, "Circle") || kid(r, "Observation"), grid = kid(r, "Grid") || kid(r, "ComputedGrid"), code = textOf(kid(r, "Code"));
        if (grid && !(c && (kid(c, "HorizontalCircle") || kid(c, "EDMDistance")))) {
          const n = value(kid(grid, "North")), e = value(kid(grid, "East")), z = kid(grid, "Elevation");
          if (!id || !Number.isFinite(n) || !Number.isFinite(e) || bad(z)) {
            problems.push({ code: "col.damaged", id });
            continue;
          }
          points[id] = { n, e, z: value(z), code };
        } else if (c) {
          if (!cur) {
            problems.push({ code: "col.order", id });
            continue;
          }
          const hz = value(kid(c, "HorizontalCircle")), vz = value(kid(c, "VerticalCircle")), sd = value(kid(c, "EDMDistance"));
          if (![hz, vz, sd].every(Number.isFinite) || sd <= 0) {
            problems.push({ code: "col.shot", id });
            continue;
          }
          const own = kid(r, "TargetHeight"), th = own || targets.get(textOf(kid(r, "TargetID")));
          if (bad(th)) {
            problems.push({ code: "col.shot", id });
            continue;
          }
          if (!Number.isFinite(value(th))) noTargetHeight++;
          cur.shots.push({ id, hz: hz * D2R3, vz: vz * D2R3, sd, hr: value(th) || 0, code });
        } else problems.push({ code: "col.nocoords", id });
      }
    }
    for (const s of setups) {
      if (!s.coords && points[s.station]) s.coords = points[s.station];
      if (s.backsight && s.backsight.id !== null && s.backsight.hz === null) s.backsight.hz = (_b = (_a = s.shots.find((k) => k.id === s.backsight.id)) == null ? void 0 : _a.hz) != null ? _b : null;
    }
    const shown = textOf(kid(kid(kid(root, "Environment"), "DisplaySettings"), "DistanceUnits"));
    return { setups, points, problems, noTargetHeight, shownUnits: shown.slice(0, 40) };
  }
  function parseCSV(text, o) {
    const setups = [], points = {}, problems = [];
    let cur = null;
    text.split(/\r?\n/).forEach((line3, i) => {
      const l = line3.trim();
      if (!l || l.startsWith("#")) return;
      const c = l.split(",").map((x) => x.trim());
      if (/^(station|stn)$/i.test(c[0])) return;
      if (c[0].toLowerCase() === "point") {
        const n = num5(c[2]), e = num5(c[3]);
        if (Number.isFinite(n) && Number.isFinite(e)) points[c[1]] = { n, e, z: num5(c[4]), code: c[5] || "" };
        return;
      }
      const [stn, bs, tg, hz, vz, sd, hr, code] = c, kind = o.angle || "deg";
      if (!cur || cur.station !== stn) {
        cur = { station: stn, hi: 0, coords: null, backsight: null, shots: [] };
        setups.push(cur);
      }
      const a = num5(hz), v2 = num5(vz), d = num5(sd);
      if (![a, v2, d].every(Number.isFinite)) {
        problems.push({ code: "col.shot", line: i + 1 });
        return;
      }
      if (tg === bs && !cur.backsight) {
        cur.backsight = { id: bs, hz: toRad(a, kind) };
        return;
      }
      cur.shots.push({ id: tg, hz: toRad(a, kind), vz: toRad(v2, kind), sd: d, hr: num5(hr) || 0, code: code || "" });
      if (!cur.backsight && bs) cur.backsight = { id: bs, hz: null };
    });
    for (const s of setups) s.coords = points[s.station] || null;
    return { setups, points, problems };
  }
  function sniff(text) {
    const t2 = text.slice(0, 2e3);
    if (/<\s*JOBFile|<\s*FieldBook|<\s*JOBFILE/i.test(t2)) return "jobxml";
    if (/^\s*\*?11\d{4}[+-]/m.test(t2)) return "gsi";
    if (/^\s*(JB|MO|OC|SP|BK|LS|SS),/m.test(t2)) return "rw5";
    return "csv";
  }
  function readCollector(text, o = {}) {
    const format = o.format || sniff(String(text).slice(0, 2e3)), src = String(text).slice(0, format === "jobxml" ? 2e8 : 2e7);
    const r = format === "rw5" ? parseRW5(src, o) : format === "gsi" ? parseGSI(src) : format === "jobxml" ? parseJobXML(src) : parseCSV(src, o);
    const shots = r.setups.reduce((s, x) => s + x.shots.length, 0);
    if (!shots) r.problems.push({ code: "col.empty" });
    return __spreadValues({ format }, r);
  }
  function reduce(job, { scale: scale2 = 1 } = {}) {
    const points = {}, shots = [], problems = [];
    for (const s of job.setups) {
      const st = s.coords || job.points[s.station];
      if (!st) {
        problems.push({ code: "col.nostation", station: s.station });
        continue;
      }
      const bs = s.backsight && job.points[s.backsight.id];
      let orient2 = 0;
      if (bs && s.backsight.hz !== null) orient2 = Math.atan2(bs.e - st.e, bs.n - st.n) - s.backsight.hz;
      else problems.push({ code: "col.nobacksight", station: s.station });
      for (const k of s.shots) {
        const hd = (k.horizontal ? k.sd : k.sd * Math.sin(k.vz)) * scale2, az = orient2 + k.hz, dz = k.horizontal ? 0 : k.sd * Math.cos(k.vz) + s.hi - k.hr;
        const p = { n: st.n + hd * Math.cos(az), e: st.e + hd * Math.sin(az), z: Number.isFinite(st.z) ? st.z + dz : NaN, code: k.code };
        shots.push(__spreadValues({ station: s.station, id: k.id, az, hd }, p));
        if (k.id && !points[k.id]) points[k.id] = p;
      }
    }
    return { points, shots, problems };
  }
  function jobPoints(job) {
    const points = [], problems = [...job.problems.filter((p) => p.code !== "col.empty")], known = /* @__PURE__ */ Object.create(null);
    let stored = 0, reduced = 0, checks = 0, repeats = 0, unnamed = 0;
    const add = (id, p) => {
      known[id] = p;
      points.push({ n: String(id).slice(0, 60), x: p.e, y: p.n, z: Number.isFinite(p.z) ? p.z : null, d: String(p.code || "").replace(/[\u0000-\u001f\u007f]/g, " ").trim().slice(0, 200) });
    };
    for (const [id, p] of Object.entries(job.points)) {
      add(id, p);
      stored++;
    }
    for (const s of job.setups) {
      if (!s.shots.length) continue;
      const st = known[s.station], bs = s.backsight && s.backsight.id !== null ? known[s.backsight.id] : null;
      if (!st) {
        problems.push({ code: "col.nostation", station: s.station, n: s.shots.length });
        continue;
      }
      if (!bs || !Number.isFinite(s.backsight.hz) || Math.hypot(bs.n - st.n, bs.e - st.e) < 1e-6) {
        problems.push({ code: "col.nobacksight", station: s.station, n: s.shots.length });
        continue;
      }
      for (const k of reduce({ setups: [__spreadProps(__spreadValues({}, s), { coords: st })], points: known }).shots) {
        if (!k.id) unnamed++;
        else if (Object.hasOwn(job.points, k.id)) checks++;
        else if (k.id in known) repeats++;
        else {
          add(k.id, k);
          reduced++;
        }
      }
    }
    return { points, stored, reduced, checks, repeats, unnamed, problems };
  }
  function toObservations(job, { sdDir = 5 / 3600 * D2R3, sdDist = 5e-3, sdCtrl = 0 } = {}) {
    const pts = {}, obs = [];
    const red = reduce(job);
    const known = (id) => job.points[id];
    for (const [id, p] of Object.entries(job.points)) pts[id] = __spreadValues({ x: p.e, y: p.n, fixed: true }, sdCtrl ? { sx: sdCtrl, sy: sdCtrl } : {});
    const free = /* @__PURE__ */ new Set();
    job.setups.forEach((s, k) => {
      var _a;
      if (!pts[s.station]) return;
      if (((_a = s.backsight) == null ? void 0 : _a.id) && pts[s.backsight.id] && s.backsight.hz !== null) obs.push({ type: "dir", at: s.station, to: s.backsight.id, value: s.backsight.hz, sd: sdDir, set: k });
      for (const sh of s.shots) {
        const r = red.shots.find((q) => q.station === s.station && q.id === sh.id);
        if (!sh.id || !r) continue;
        if (!pts[sh.id]) {
          pts[sh.id] = { x: r.e, y: r.n };
          free.add(sh.id);
        }
        obs.push({ type: "dir", at: s.station, to: sh.id, value: sh.hz, sd: sdDir, set: k });
        obs.push({ type: "dist", from: s.station, to: sh.id, value: r.hd, sd: sdDist });
      }
    });
    void known;
    return { points: pts, obs, free: [...free] };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/adjust.js
  var TAU6 = Math.PI * 2;
  var wrap2 = (a) => {
    a %= TAU6;
    if (a > Math.PI) a -= TAU6;
    if (a <= -Math.PI) a += TAU6;
    return a;
  };
  function invert(M) {
    const n = M.length, a = M.map((r, i) => [...r, ...Array.from({ length: n }, (_, j) => i === j ? 1 : 0)]);
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(a[r][c]) > Math.abs(a[p][c])) p = r;
      if (Math.abs(a[p][c]) < 1e-14) return null;
      [a[c], a[p]] = [a[p], a[c]];
      const d = a[c][c];
      for (let j = 0; j < 2 * n; j++) a[c][j] /= d;
      for (let r = 0; r < n; r++) if (r !== c) {
        const f = a[r][c];
        if (f) for (let j = 0; j < 2 * n; j++) a[r][j] -= f * a[c][j];
      }
    }
    return a.map((r) => r.slice(n));
  }
  var Z = { 0.975: 1.959964, 0.025: -1.959964 };
  function chi2Quantile(p, k) {
    var _a, _b;
    if (k === 1) return (_a = { 0.025: 982e-6, 0.975: 5.0239 }[p]) != null ? _a : NaN;
    if (k === 2) return -2 * Math.log(1 - p);
    const z = (_b = Z[p]) != null ? _b : 0, t2 = 1 - 2 / (9 * k) + z * Math.sqrt(2 / (9 * k));
    return k * t2 * t2 * t2;
  }
  function adjustNetwork(points0, obs0, { iterations = 20, tol = 1e-9, alpha = 1e-3, confidence = 0.95 } = {}) {
    var _a;
    const problems = [], pts = {};
    for (const [id, p] of Object.entries(points0)) pts[id] = __spreadValues({}, p);
    const free = Object.keys(pts).filter((id) => !pts[id].fixed);
    const obs = obs0.map((o) => __spreadValues({}, o));
    for (const id of Object.keys(pts)) {
      const p = pts[id];
      if (!(p.sx || p.sy)) continue;
      if (p.fixed) {
        p.fixed = false;
        free.push(id);
      }
      obs.push({ type: "ctrl", at: id, x0: p.x, y0: p.y, sx: p.sx || 1e-6, sy: p.sy || 1e-6 });
    }
    for (const o of obs) for (const k of ["from", "to", "at", "back", "fore"]) if (o[k] !== void 0 && !pts[o[k]]) problems.push({ code: "adj.nopoint", point: o[k] });
    if (problems.length) return { points: pts, obs, problems, converged: false, dof: 0 };
    const sets = [], setIdx = /* @__PURE__ */ new Map();
    for (const o of obs) if (o.type === "dir") {
      const key = o.at + "|" + ((_a = o.set) != null ? _a : 0);
      if (!setIdx.has(key)) {
        setIdx.set(key, sets.length);
        sets.push({ key, at: o.at, z: 0, n: 0, sum: 0 });
      }
      o._set = setIdx.get(key);
    }
    const col = /* @__PURE__ */ new Map();
    free.forEach((id, i) => col.set(id, 2 * i));
    const nP = 2 * free.length, nu = nP + sets.length;
    const dirTo = (a, b) => Math.atan2(pts[b].y - pts[a].y, pts[b].x - pts[a].x);
    const az = (a, b) => Math.atan2(pts[b].x - pts[a].x, pts[b].y - pts[a].y);
    const dist5 = (a, b) => Math.hypot(pts[b].x - pts[a].x, pts[b].y - pts[a].y);
    const part = (rows, id, dx, dy) => {
      const c = col.get(id);
      if (c !== void 0) {
        rows.push([c, dx]);
        rows.push([c + 1, dy]);
      }
    };
    for (const o of obs) if (o.type === "dir") {
      const s = sets[o._set];
      const d = wrap2(az(o.at, o.to) - o.value);
      s.sum += Math.cos(d);
      s.n++;
      s._s = (s._s || 0) + Math.sin(d);
    }
    for (const s of sets) s.z = Math.atan2(s._s || 0, s.sum || 1);
    const eq = (o) => {
      const rows = [];
      switch (o.type) {
        case "dist": {
          const d = dist5(o.from, o.to), ux = (pts[o.to].x - pts[o.from].x) / d, uy = (pts[o.to].y - pts[o.from].y) / d;
          part(rows, o.from, -ux, -uy);
          part(rows, o.to, ux, uy);
          return { l: o.value - d, rows, sd: o.sd };
        }
        case "az":
        case "dir":
        case "angle": {
          const aOf = (a, b) => {
            const d = dist5(a, b), dx = pts[b].x - pts[a].x, dy = pts[b].y - pts[a].y;
            return { ex: dy / (d * d), ey: -dx / (d * d) };
          };
          const addAz = (a, b, sgn) => {
            const { ex, ey } = aOf(a, b);
            part(rows, b, sgn * ex, sgn * ey);
            part(rows, a, -sgn * ex, -sgn * ey);
          };
          if (o.type === "az") {
            addAz(o.from, o.to, 1);
            return { l: wrap2(o.value - az(o.from, o.to)), rows, sd: o.sd };
          }
          if (o.type === "dir") {
            addAz(o.at, o.to, 1);
            rows.push([nP + o._set, -1]);
            return { l: wrap2(o.value - (az(o.at, o.to) - sets[o._set].z)), rows, sd: o.sd };
          }
          addAz(o.at, o.fore, 1);
          addAz(o.at, o.back, -1);
          return { l: wrap2(o.value - wrap2(az(o.at, o.fore) - az(o.at, o.back))), rows, sd: o.sd };
        }
        case "vec": {
          const rx = [], ry = [];
          part(rx, o.from, -1, 0);
          part(rx, o.to, 1, 0);
          part(ry, o.from, 0, -1);
          part(ry, o.to, 0, 1);
          return [{ l: o.dx - (pts[o.to].x - pts[o.from].x), rows: rx, sd: o.sdx }, { l: o.dy - (pts[o.to].y - pts[o.from].y), rows: ry, sd: o.sdy }];
        }
        case "ctrl": {
          const rx = [], ry = [];
          const c = col.get(o.at);
          rx.push([c, 1]);
          ry.push([c + 1, 1]);
          return [...Number.isFinite(o.sx) ? [{ l: o.x0 - pts[o.at].x, rows: rx, sd: o.sx }] : [], ...Number.isFinite(o.sy) ? [{ l: o.y0 - pts[o.at].y, rows: ry, sd: o.sy }] : []];
        }
        default:
          return null;
      }
    };
    const build2 = () => {
      const E2 = [];
      obs.forEach((o, k) => {
        const r = eq(o);
        if (!r) {
          problems.push({ code: "adj.type", type: o.type });
          return;
        }
        for (const q of Array.isArray(r) ? r : [r]) E2.push(__spreadProps(__spreadValues({}, q), { k, w: 1 / (q.sd * q.sd) }));
      });
      return E2;
    };
    let converged = false, it = 0, E = [], Ninv = null;
    for (; it < iterations; it++) {
      E = build2();
      if (E.length < nu) {
        problems.push({ code: "adj.underdetermined", observations: E.length, unknowns: nu });
        break;
      }
      const N = Array.from({ length: nu }, () => new Array(nu).fill(0)), u4 = new Array(nu).fill(0);
      for (const e of E) {
        for (const [i, a] of e.rows) {
          u4[i] += a * e.w * e.l;
          for (const [j, b] of e.rows) N[i][j] += a * e.w * b;
        }
      }
      Ninv = invert(N);
      if (!Ninv) {
        problems.push({ code: "adj.singular" });
        break;
      }
      const dx = Ninv.map((row) => row.reduce((s, v2, j) => s + v2 * u4[j], 0));
      free.forEach((id, i) => {
        pts[id].x += dx[2 * i];
        pts[id].y += dx[2 * i + 1];
      });
      sets.forEach((s, i) => {
        s.z = wrap2(s.z + dx[nP + i]);
      });
      if (Math.max(...dx.map(Math.abs)) < tol) {
        converged = true;
        it++;
        break;
      }
    }
    if (!Ninv) return { points: pts, obs, problems, converged: false, dof: 0 };
    E = build2();
    const dof = E.length - nu;
    const vtpv = E.reduce((s, e) => s + e.w * e.l * e.l, 0);
    const sigma0 = dof > 0 ? Math.sqrt(vtpv / dof) : NaN;
    const res = E.map((e) => {
      let q = 0;
      for (const [i, a] of e.rows) for (const [j, b] of e.rows) q += a * Ninv[i][j] * b;
      const r = 1 - e.w * q, v2 = -e.l;
      return { k: e.k, sd: e.sd, v: v2, r, w: r > 1e-6 ? v2 / (e.sd * Math.sqrt(r)) : 0 };
    });
    const crit = zCrit(alpha);
    const flagged = res.map((x) => Math.abs(x.w) > crit && x.r > 0.05 ? { k: x.k, w: x.w } : null).filter(Boolean);
    const outObs = obs.map((o, k) => {
      const rs = res.filter((x) => x.k === k);
      if (!rs.length) return o;
      const worst = rs.reduce((a, b) => Math.abs(b.w) > Math.abs(a.w) ? b : a);
      return __spreadProps(__spreadValues({}, o), { v: rs.length > 1 ? rs.map((x) => x.v) : rs[0].v, w: worst.w, r: rs.reduce((s, x) => s + x.r, 0) / rs.length, flag: Math.abs(worst.w) > crit && worst.r > 0.05 });
    });
    const k95 = Math.sqrt(-2 * Math.log(1 - confidence)), ell = {};
    free.forEach((id, i) => {
      const qxx = Ninv[2 * i][2 * i], qyy = Ninv[2 * i + 1][2 * i + 1], qxy = Ninv[2 * i][2 * i + 1], s0 = Number.isFinite(sigma0) && dof > 0 ? sigma0 : 1;
      const t2 = Math.sqrt(__pow(qxx - qyy, 2) + 4 * qxy * qxy), l1 = (qxx + qyy + t2) / 2, l2 = (qxx + qyy - t2) / 2, th = 0.5 * Math.atan2(2 * qxy, qxx - qyy);
      ell[id] = { semiMajor: k95 * s0 * Math.sqrt(Math.max(l1, 0)), semiMinor: k95 * s0 * Math.sqrt(Math.max(l2, 0)), azimuth: wrap2(Math.PI / 2 - th), sx: s0 * Math.sqrt(qxx), sy: s0 * Math.sqrt(qyy) };
    });
    const lo = dof > 0 ? chi2Quantile(0.025, dof) : NaN, hi = dof > 0 ? chi2Quantile(0.975, dof) : NaN;
    const chi2 = { value: vtpv, lo, hi, pass: dof > 0 ? vtpv >= lo && vtpv <= hi : null };
    if (!converged && !problems.length) problems.push({ code: "adj.noconverge" });
    if (chi2.pass === false) problems.push({ code: "adj.chi2", value: vtpv, lo, hi, dof });
    for (const f of flagged) problems.push({ code: "adj.blunder", obs: f.k, w: f.w });
    return { points: pts, obs: outObs, sigma0, dof, chi2, ellipses: ell, iterations: it, converged, flagged, problems, orientations: sets.map((s) => ({ at: s.at, z: s.z })) };
  }
  function zCrit(alpha) {
    const p = alpha / 2, t2 = Math.sqrt(-2 * Math.log(p));
    return t2 - (2.515517 + 0.802853 * t2 + 0.010328 * t2 * t2) / (1 + 1.432788 * t2 + 0.189269 * t2 * t2 + 1308e-6 * t2 * t2 * t2);
  }
  function adjustLevels(heights0, obs) {
    const ids = Object.keys(heights0), free = ids.filter((i) => !heights0[i].fixed), idx = new Map(free.map((id, i) => [id, i]));
    const n = free.length, N = Array.from({ length: n }, () => new Array(n).fill(0)), u4 = new Array(n).fill(0), rows = [];
    for (const o of obs) {
      const w = o.sd ? 1 / (o.sd * o.sd) : 1 / (o.length || 1), a = idx.get(o.from), b = idx.get(o.to);
      let l = o.dh;
      if (a === void 0) l += heights0[o.from].h;
      if (b === void 0) l -= heights0[o.to].h;
      const r = [];
      if (b !== void 0) r.push([b, 1]);
      if (a !== void 0) r.push([a, -1]);
      for (const [i, x] of r) {
        u4[i] += x * w * l;
        for (const [j, y] of r) N[i][j] += x * w * y;
      }
      rows.push({ o, w, l, r });
    }
    const Q = invert(N);
    if (!Q) return { ok: false, problems: [{ code: "adj.singular" }] };
    const h = Q.map((row) => row.reduce((s, v2, j) => s + v2 * u4[j], 0)), out = {};
    for (const id of ids) out[id] = idx.has(id) ? __spreadProps(__spreadValues({}, heights0[id]), { h: h[idx.get(id)] }) : __spreadValues({}, heights0[id]);
    const vv = rows.map((x) => {
      var _a, _b;
      const calc2 = (((_a = x.r.find((q) => q[1] === 1)) == null ? void 0 : _a[0]) !== void 0 ? h[x.r.find((q) => q[1] === 1)[0]] : 0) - (((_b = x.r.find((q) => q[1] === -1)) == null ? void 0 : _b[0]) !== void 0 ? h[x.r.find((q) => q[1] === -1)[0]] : 0);
      return calc2 - x.l;
    });
    const dof = obs.length - n, vtpv = rows.reduce((s, x, i) => s + x.w * vv[i] * vv[i], 0);
    return { ok: true, heights: out, residuals: vv, dof, sigma0: dof > 0 ? Math.sqrt(vtpv / dof) : NaN, sd: Object.fromEntries(free.map((id, i) => [id, Math.sqrt(Q[i][i]) * (dof > 0 ? Math.sqrt(vtpv / dof) : 1)])) };
  }
  function minimalConstraints(points0, obs) {
    const ids = Object.keys(points0), pts = {};
    for (const id of ids) pts[id] = __spreadValues({}, points0[id]);
    if (!ids.length) return pts;
    const a = ids[0], scale2 = obs.some((o) => o.type === "dist" || o.type === "vec");
    let b = null, best = -1;
    for (const id of ids.slice(1)) {
      const d = Math.hypot(pts[id].x - pts[a].x, pts[id].y - pts[a].y);
      if (d > best) {
        best = d;
        b = id;
      }
    }
    pts[a] = __spreadProps(__spreadValues({}, pts[a]), { fixed: true });
    if (b) {
      const acrossY = Math.abs(pts[b].x - pts[a].x) >= Math.abs(pts[b].y - pts[a].y);
      pts[b] = scale2 ? acrossY ? __spreadProps(__spreadValues({}, pts[b]), { sx: Infinity, sy: 1e-6 }) : __spreadProps(__spreadValues({}, pts[b]), { sx: 1e-6, sy: Infinity }) : __spreadProps(__spreadValues({}, pts[b]), { fixed: true });
    }
    return pts;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/asbuilt.js
  var EPS3 = 1e-9;
  var fin20 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var over = (d, tol) => Math.abs(d) > tol + EPS3;
  function judge(row, checks) {
    row.fails = checks.filter((c) => c.value !== null && over(c.value, c.tol)).map((c) => c.what);
    const missing2 = checks.find((c) => c.value === null);
    row.status = row.fails.length ? "fail" : missing2 ? "none" : "pass";
    row.why = missing2 ? missing2.why : null;
    return row;
  }
  var skipped = (p, why, extra = {}) => __spreadProps(__spreadValues({ n: p.n, x: p.x, y: p.y, z: fin20(p.z) ? p.z : null, design: null, dz: null, off: null }, extra), { status: "none", fails: [], why });
  var summary = (rows) => {
    const s = { total: rows.length, pass: 0, fail: 0, none: 0 };
    for (const r of rows) s[r.status]++;
    return s;
  };
  var level = (p, design) => ({ z: fin20(p.z) ? p.z : null, design: fin20(design) ? design : null, dz: fin20(p.z) && fin20(design) ? p.z - design : null });
  var whyLevel = (l, noDesign) => l.z === null ? "noz" : noDesign;
  function checkString(al, points, { level: at = () => null, tolH, tolV, reach = Infinity }) {
    const rows = [];
    for (const p of points) {
      const so = al.stationOffset(p.x, p.y);
      if (!so || so.outside) {
        rows.push(skipped(p, "beyond", { sta: null }));
        continue;
      }
      if (Math.abs(so.off) > reach + EPS3) {
        rows.push(skipped(p, "far", { sta: so.sta, off: so.off }));
        continue;
      }
      const l = level(p, at(so.sta));
      rows.push(judge(__spreadValues({ n: p.n, x: p.x, y: p.y, sta: so.sta, off: so.off }, l), [
        { what: "line", value: so.off, tol: tolH },
        { what: "level", value: l.dz, tol: tolV, why: whyLevel(l, "nodesign") }
      ]));
    }
    rows.sort((a, b) => {
      var _a, _b, _c, _d;
      return ((_a = a.sta) != null ? _a : Infinity) - ((_b = b.sta) != null ? _b : Infinity) || ((_c = a.off) != null ? _c : 0) - ((_d = b.off) != null ? _d : 0);
    });
    return { rows, sum: summary(rows) };
  }
  function checkSurface(points, { elevation, tolV }) {
    const rows = [];
    for (const p of points) {
      const d = elevation(p.x, p.y);
      if (!fin20(d)) {
        rows.push(skipped(p, "offsurface"));
        continue;
      }
      const l = level(p, d);
      rows.push(judge(__spreadValues({ n: p.n, x: p.x, y: p.y, off: null }, l), [{ what: "level", value: l.dz, tol: tolV, why: "noz" }]));
    }
    return { rows, sum: summary(rows) };
  }
  function placedPipes(net) {
    const at = new Map(((net == null ? void 0 : net.structures) || []).map((s) => [s.id, s]));
    const out = [];
    for (const p of (net == null ? void 0 : net.pipes) || []) {
      const a = at.get(p.from), b = at.get(p.to);
      if (!a || !b) continue;
      const dx = b.x - a.x, dy = b.y - a.y, len2 = Math.hypot(dx, dy);
      if (len2 > EPS3) out.push({ p, a, b, dx, dy, len: len2 });
    }
    return out;
  }
  function against(q, x, y) {
    const u4 = Math.max(0, Math.min(1, ((x - q.a.x) * q.dx + (y - q.a.y) * q.dy) / (q.len * q.len)));
    const dist5 = Math.hypot(x - (q.a.x + q.dx * u4), y - (q.a.y + q.dy * u4));
    const cross3 = (x - q.a.x) * q.dy - (y - q.a.y) * q.dx;
    return { u: u4, at: u4 * q.len, dist: dist5, off: cross3 < 0 ? -dist5 : dist5 };
  }
  var invertAt = (p, u4) => fin20(p.invUp) && fin20(p.invDn) ? p.invUp + (p.invDn - p.invUp) * u4 : null;
  function checkDrain(net, points, { reach, endReach, tolInv, tolH, tolFall }) {
    var _a, _b;
    const pipes = placedPipes(net), rows = [];
    const ends = new Map(pipes.map((q) => [q.p.id, { up: [], dn: [] }]));
    for (const p of points) {
      let best = [];
      for (const q of pipes) {
        const g = against(q, p.x, p.y);
        if (!best.length || g.dist < best[0].g.dist - 1e-6) best = [{ q, g }];
        else if (g.dist <= best[0].g.dist + 1e-6) best.push({ q, g });
      }
      if (!best.length || best[0].g.dist > reach + EPS3) {
        rows.push(skipped(p, "far"));
        continue;
      }
      const use = best.find((m) => m.g.u <= EPS3) || best[0];
      const d = invertAt(use.q.p, use.g.u);
      const l = level(p, d);
      const endOf = (m) => {
        const fromUp = m.g.u * m.q.len, fromDn = (1 - m.g.u) * m.q.len;
        if (Math.min(fromUp, fromDn) > endReach + EPS3) return null;
        return fromUp <= fromDn ? "up" : "dn";
      };
      const end = endOf(use);
      const row = judge(__spreadValues({ n: p.n, x: p.x, y: p.y, off: use.g.off, pipe: use.q.p.id, pipeName: use.q.p.name, at: use.g.at, end }, l), [
        { what: "line", value: use.g.off, tol: tolH },
        { what: "level", value: l.dz, tol: tolInv, why: whyLevel(l, "nodesign") }
      ]);
      rows.push(row);
      if (l.z === null) continue;
      for (const m of best) {
        const e = endOf(m);
        if (!e) continue;
        if (m !== use && !(fin20(d) && Math.abs(invertAt(m.q.p, m.g.u) - d) <= 5e-4)) continue;
        ends.get(m.q.p.id)[e].push({ n: p.n, z: l.z, u: m.g.u, dist: e === "up" ? m.g.u * m.q.len : (1 - m.g.u) * m.q.len, off: m.g.dist });
      }
    }
    const nearest = (list2) => list2.slice().sort((a, b) => a.dist - b.dist || a.off - b.off)[0] || null;
    const falls = [];
    for (const q of pipes) {
      const e = ends.get(q.p.id), up = nearest(e.up), dn = nearest(e.dn);
      if (!up && !dn && !rows.some((r) => r.pipe === q.p.id)) continue;
      const f = { pipe: q.p.id, name: q.p.name, len: q.len, up: (_a = up == null ? void 0 : up.n) != null ? _a : null, dn: (_b = dn == null ? void 0 : dn.n) != null ? _b : null, design: null, surveyed: null, diff: null, reverse: false, status: "none", why: null };
      if (!up) f.why = "noup";
      else if (!dn) f.why = "nodn";
      else {
        f.surveyed = up.z - dn.z;
        f.reverse = f.surveyed < -EPS3;
        const du = invertAt(q.p, up.u), dd = invertAt(q.p, dn.u);
        if (du === null || dd === null) f.why = "noinv";
        else {
          f.design = du - dd;
          f.diff = f.surveyed - f.design;
        }
        f.status = f.reverse || f.diff !== null && over(f.diff, tolFall) ? "fail" : f.diff === null ? "none" : "pass";
      }
      falls.push(f);
    }
    rows.sort((a, b) => {
      var _a2, _b2, _c, _d;
      return String((_a2 = a.pipeName) != null ? _a2 : "\uFFFF").localeCompare(String((_b2 = b.pipeName) != null ? _b2 : "\uFFFF"), void 0, { numeric: true }) || ((_c = a.at) != null ? _c : 0) - ((_d = b.at) != null ? _d : 0);
    });
    return { rows, falls, sum: summary(rows) };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/station-offset.js
  var fin21 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  function pointAt2(al, sta, off) {
    if (!al || typeof al.pointAt !== "function" || al.ok === false) return { ok: false, why: "line" };
    if (!fin21(sta) || !fin21(off)) return { ok: false, why: "number" };
    if (!(sta >= al.start - 1e-9 && sta <= al.end + 1e-9)) return { ok: false, why: "range" };
    const p = al.pointAt(sta);
    if (!p || !fin21(p.x) || !fin21(p.y) || !fin21(p.dir)) return { ok: false, why: "range" };
    return { ok: true, x: p.x + Math.cos(p.dir - Math.PI / 2) * off, y: p.y + Math.sin(p.dir - Math.PI / 2) * off, dir: p.dir };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/point-create.js
  var PARALLEL = 1e-9;
  var TANGENT = 1e-9;
  var MAX_ROWS2 = 5e3;
  var fin23 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var finPt = (p) => !!p && fin23(p.x) && fin23(p.y);
  var scaleOf = (...v2) => Math.max(1, ...v2.map(Math.abs));
  var polar = (from, theta, dist5) => ({ x: from.x + Math.cos(theta) * dist5, y: from.y + Math.sin(theta) * dist5 });
  function turned(backTheta, angleDeg, side = "right") {
    const a = angleDeg * Math.PI / 180;
    return backTheta + (side === "left" ? a : -a);
  }
  function bearingBearing(p1, t1, p2, t2) {
    if (!finPt(p1) || !finPt(p2) || !fin23(t1) || !fin23(t2)) return { ok: false, why: "input" };
    const d1 = { x: Math.cos(t1), y: Math.sin(t1) }, d2 = { x: Math.cos(t2), y: Math.sin(t2) };
    const cross3 = d1.x * d2.y - d1.y * d2.x;
    if (Math.abs(cross3) < PARALLEL) return { ok: false, why: "parallel" };
    const w = { x: p2.x - p1.x, y: p2.y - p1.y };
    const a = (w.x * d2.y - w.y * d2.x) / cross3, b = (w.x * d1.y - w.y * d1.x) / cross3;
    return { ok: true, points: [{ x: p1.x + d1.x * a, y: p1.y + d1.y * a, a, b }] };
  }
  function distanceDistance(p1, r1, p2, r2) {
    if (!finPt(p1) || !finPt(p2) || !fin23(r1) || !fin23(r2) || r1 < 0 || r2 < 0) return { ok: false, why: "input" };
    const dx = p2.x - p1.x, dy = p2.y - p1.y, d = Math.hypot(dx, dy), tol = TANGENT * scaleOf(r1, r2, d);
    if (d < tol) return { ok: false, why: "same" };
    if (d > r1 + r2 + tol) return { ok: false, why: "apart" };
    if (d < Math.abs(r1 - r2) - tol) return { ok: false, why: "inside" };
    const a = (r1 * r1 - r2 * r2 + d * d) / (2 * d);
    const h = Math.sqrt(Math.max(0, r1 * r1 - a * a));
    const mx = p1.x + dx * a / d, my = p1.y + dy * a / d;
    const L = { x: mx - dy * h / d, y: my + dx * h / d }, R2 = { x: mx + dy * h / d, y: my - dx * h / d };
    if (h < tol) return { ok: true, points: [L], tangent: true };
    return { ok: true, points: [L, R2] };
  }
  function bearingDistance(p1, t1, p2, r2) {
    if (!finPt(p1) || !finPt(p2) || !fin23(t1) || !fin23(r2) || r2 < 0) return { ok: false, why: "input" };
    const d = { x: Math.cos(t1), y: Math.sin(t1) }, u4 = { x: p1.x - p2.x, y: p1.y - p2.y };
    const b = u4.x * d.x + u4.y * d.y, c = u4.x * u4.x + u4.y * u4.y - r2 * r2;
    const disc = b * b - c, tol = TANGENT * scaleOf(r2, Math.sqrt(u4.x * u4.x + u4.y * u4.y)) * scaleOf(r2, Math.sqrt(u4.x * u4.x + u4.y * u4.y));
    if (disc < -tol) return { ok: false, why: "miss" };
    const s = Math.sqrt(Math.max(0, disc));
    const at = (a) => ({ x: p1.x + d.x * a, y: p1.y + d.y * a, a });
    if (s * s <= tol) return { ok: true, points: [at(-b)], tangent: true };
    return { ok: true, points: [at(-b - s), at(-b + s)] };
  }
  function stationOffsetPoint(al, sta, off) {
    return pointAt2(al, sta, off);
  }
  function atInterval(al, from, to, step, off = 0, zAt2 = null) {
    if (!al || al.ok === false || typeof al.pointAt !== "function") return { ok: false, why: "line" };
    if (![from, to, step, off].every(fin23)) return { ok: false, why: "number" };
    if (!(step > 0)) return { ok: false, why: "step" };
    if (!(to > from)) return { ok: false, why: "order" };
    if (from < al.start - 1e-9 || to > al.end + 1e-9) return { ok: false, why: "range" };
    const n = Math.floor((to - from) / step + 1e-9);
    if (n + 2 > MAX_ROWS2) return { ok: false, why: "many" };
    const stas = [];
    for (let k = 0; k <= n; k++) stas.push(from + k * step);
    if (to - stas[stas.length - 1] > 1e-9 * Math.max(1, to - from)) stas.push(to);
    else stas[stas.length - 1] = to;
    const rows = [];
    for (const sta of stas) {
      const r = pointAt2(al, sta, off);
      if (!r.ok) return { ok: false, why: r.why };
      const z = zAt2 ? zAt2(sta) : null;
      rows.push({ x: r.x, y: r.y, sta, z: fin23(z) ? z : null });
    }
    return { ok: true, rows };
  }
  function between2(a, b, { count: count2 = null, spacing = null } = {}) {
    if (!finPt(a) || !finPt(b)) return { ok: false, why: "input" };
    const len2 = Math.hypot(b.x - a.x, b.y - a.y);
    if (len2 < TANGENT) return { ok: false, why: "same" };
    let n;
    if (count2 !== null && count2 !== void 0) {
      if (!Number.isInteger(count2) || count2 < 1) return { ok: false, why: "count" };
      n = count2 + 1;
    } else {
      if (!fin23(spacing) || !(spacing > 0)) return { ok: false, why: "step" };
      n = Math.ceil(len2 / spacing - 1e-9);
      if (n < 2) return { ok: false, why: "short" };
    }
    if (n > MAX_ROWS2) return { ok: false, why: "many" };
    const zz = fin23(a.z) && fin23(b.z);
    const rows = [];
    for (let k = 1; k < n; k++) {
      const u4 = count2 !== null && count2 !== void 0 ? k / n : k * spacing / len2;
      rows.push({ x: a.x + (b.x - a.x) * u4, y: a.y + (b.y - a.y) * u4, z: zz ? a.z + (b.z - a.z) * u4 : null, t: u4 });
    }
    return { ok: true, rows };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/gridding.js
  var METHODS = [
    { key: "idw", exact: true, local: true },
    { key: "nearest", exact: true, local: true },
    { key: "movavg", exact: false, local: true },
    { key: "shepard", exact: true, local: true },
    { key: "natural", exact: true, local: true },
    { key: "polyreg", exact: false, local: false },
    { key: "localpoly", exact: false, local: true },
    { key: "rbf", exact: true, local: false },
    { key: "mincurv", exact: true, local: false },
    { key: "kriging", exact: true, local: true },
    { key: "krigerr", exact: false, local: true },
    { key: "cokriging", exact: true, local: true },
    { key: "abos", exact: false, local: false },
    // data metrics (what the points are like, not a height): each is a surface of its own
    ...["count", "mean", "min", "max", "range", "std"].map((m) => ({ key: "metric-" + m, exact: false, local: true, metric: m }))
  ];
  var finite2 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var MAX_NODES = 25e4;
  var NODE_CAP = { mincurv: 4e4, kriging: 4e4, cokriging: 4e4, rbf: 9e4, abos: 9e4 };
  function solve3(A, b) {
    const n = b.length;
    for (let i = 0; i < n; i++) {
      let p = i;
      for (let r = i + 1; r < n; r++) if (Math.abs(A[r][i]) > Math.abs(A[p][i])) p = r;
      if (Math.abs(A[p][i]) < 1e-300) return null;
      if (p !== i) {
        [A[i], A[p]] = [A[p], A[i]];
        [b[i], b[p]] = [b[p], b[i]];
      }
      for (let r = i + 1; r < n; r++) {
        const f = A[r][i] / A[i][i];
        if (f === 0) continue;
        for (let c = i; c < n; c++) A[r][c] -= f * A[i][c];
        b[r] -= f * b[i];
      }
    }
    const x = new Array(n);
    for (let i = n - 1; i >= 0; i--) {
      let s = b[i];
      for (let c = i + 1; c < n; c++) s -= A[i][c] * x[c];
      x[i] = s / A[i][i];
    }
    return x;
  }
  function makeIndex(P4, bounds) {
    const w = Math.max(bounds.maxX - bounds.minX, 1e-9), h = Math.max(bounds.maxY - bounds.minY, 1e-9);
    const cell = Math.max(Math.sqrt(w * h / Math.max(P4.length, 1)) * 1.5, Math.max(w, h) / 2e3, 1e-9);
    const cols = Math.floor(w / cell) + 1, rows = Math.floor(h / cell) + 1;
    const bins = /* @__PURE__ */ new Map();
    P4.forEach((p, i) => {
      const k = Math.floor((p.y - bounds.minY) / cell) * cols + Math.floor((p.x - bounds.minX) / cell);
      (bins.get(k) || bins.set(k, []).get(k)).push(i);
    });
    function nearest(x, y, k) {
      const cx = Math.floor((x - bounds.minX) / cell), cy = Math.floor((y - bounds.minY) / cell);
      const found = [];
      let ring = 0;
      for (; ; ring++) {
        for (let j = cy - ring; j <= cy + ring; j++) {
          if (j < 0 || j >= rows) continue;
          for (let i = cx - ring; i <= cx + ring; i++) {
            if (i < 0 || i >= cols) continue;
            if (ring && j !== cy - ring && j !== cy + ring && i !== cx - ring && i !== cx + ring) continue;
            const b = bins.get(j * cols + i);
            if (b) for (const q of b) found.push(q);
          }
        }
        if (found.length >= k) {
          const d = found.map((q) => Math.hypot(P4[q].x - x, P4[q].y - y)).sort((a, b) => a - b);
          if (d[k - 1] <= ring * cell || ring > Math.max(cols, rows)) break;
        } else if (ring > Math.max(cols, rows)) break;
      }
      const sorted2 = found.map((q) => ({ q, d: Math.hypot(P4[q].x - x, P4[q].y - y) })).sort((a, b) => a.d - b.d).slice(0, k);
      return sorted2;
    }
    return { nearest, cell };
  }
  function est_idw(P4, ix, o) {
    const k = Math.min(P4.length, o.neighbours || 16), pw = finite2(o.power) && o.power > 0 ? o.power : 2;
    return (x, y) => {
      let sw = 0, sz = 0;
      for (const { q, d } of ix.nearest(x, y, k)) {
        if (d < 1e-12) return P4[q].z;
        const w = 1 / __pow(d, pw);
        sw += w;
        sz += w * P4[q].z;
      }
      return sz / sw;
    };
  }
  function est_nearest(P4, ix) {
    return (x, y) => P4[ix.nearest(x, y, 1)[0].q].z;
  }
  function est_movavg(P4, ix, o, meanSpacing) {
    const R2 = o.radius > 0 ? o.radius : 2.5 * meanSpacing;
    return (x, y) => {
      const near = ix.nearest(x, y, Math.min(P4.length, 64));
      let n = 0, s = 0;
      for (const { q, d } of near) if (d <= R2) {
        n++;
        s += P4[q].z;
      }
      return n ? s / n : P4[near[0].q].z;
    };
  }
  function est_shepard(P4, ix, o) {
    const k = Math.min(P4.length, o.neighbours || 12);
    return (x, y) => {
      const near = ix.nearest(x, y, Math.min(P4.length, k + 1));
      const R2 = near[near.length - 1].d * 1.0000001;
      let sw = 0, sz = 0;
      for (const { q, d } of near) {
        if (d < 1e-12) return P4[q].z;
        if (d >= R2) continue;
        const w = __pow((R2 - d) / (R2 * d), 2);
        sw += w;
        sz += w * P4[q].z;
      }
      return sw ? sz / sw : P4[near[0].q].z;
    };
  }
  function est_polyreg(P4, ix, o) {
    const order2 = Math.min(3, Math.max(1, Math.round(o.order || 1)));
    const terms = [];
    for (let a = 0; a <= order2; a++) for (let b = 0; a + b <= order2; b++) terms.push([a, b]);
    const m = terms.length;
    if (P4.length < m) return null;
    const basis = (x, y) => terms.map(([a, b]) => __pow(x, a) * __pow(y, b));
    const A = Array.from({ length: m }, () => new Array(m).fill(0)), r = new Array(m).fill(0);
    for (const p of P4) {
      const f = basis(p.x, p.y);
      for (let i = 0; i < m; i++) {
        r[i] += f[i] * p.z;
        for (let j = 0; j < m; j++) A[i][j] += f[i] * f[j];
      }
    }
    const c = solve3(A, r);
    return c ? (x, y) => {
      const f = basis(x, y);
      let s = 0;
      for (let i = 0; i < m; i++) s += c[i] * f[i];
      return s;
    } : null;
  }
  function est_localpoly(P4, ix, o) {
    const k = Math.min(P4.length, o.neighbours || 16);
    return (x, y) => {
      const near = ix.nearest(x, y, k);
      if (near[0].d < 1e-12) return P4[near[0].q].z;
      const h = near[near.length - 1].d * 1.0000001, quad = near.length >= 8;
      const terms = quad ? [[0, 0], [1, 0], [0, 1], [2, 0], [1, 1], [0, 2]] : [[0, 0], [1, 0], [0, 1]], m = terms.length;
      if (near.length < m) return P4[near[0].q].z;
      const A = Array.from({ length: m }, () => new Array(m).fill(0)), r = new Array(m).fill(0);
      for (const { q, d } of near) {
        const w = __pow(1 - __pow(d / h, 2), 2) + 1e-6, dx = P4[q].x - x, dy = P4[q].y - y;
        const f = terms.map(([a, b]) => __pow(dx, a) * __pow(dy, b));
        for (let i = 0; i < m; i++) {
          r[i] += w * f[i] * P4[q].z;
          for (let j = 0; j < m; j++) A[i][j] += w * f[i] * f[j];
        }
      }
      for (let i = 0; i < m; i++) A[i][i] += 1e-9 * (A[i][i] || 1);
      const c = solve3(A, r);
      return c ? c[0] : P4[near[0].q].z;
    };
  }
  function est_rbf(P4, ix, o, spacing, notes) {
    let S = P4;
    if (P4.length > 1500) {
      const st = P4.length / 1500;
      S = Array.from({ length: 1500 }, (_, i) => P4[Math.floor(i * st)]);
      notes.push({ code: "rbf.thinned", used: S.length, of: P4.length });
    }
    const n = S.length, c2 = __pow(o.radius > 0 ? o.radius : spacing, 2);
    const phi = (d2) => Math.sqrt(d2 + c2);
    const A = Array.from({ length: n + 3 }, () => new Array(n + 3).fill(0)), b = new Array(n + 3).fill(0);
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) A[i][j] = phi(__pow(S[i].x - S[j].x, 2) + __pow(S[i].y - S[j].y, 2));
      A[i][n] = A[n][i] = 1;
      A[i][n + 1] = A[n + 1][i] = S[i].x;
      A[i][n + 2] = A[n + 2][i] = S[i].y;
      b[i] = S[i].z;
    }
    const w = solve3(A, b);
    if (!w) return null;
    return (x, y) => {
      let s = w[n] + w[n + 1] * x + w[n + 2] * y;
      for (let i = 0; i < n; i++) s += w[i] * phi(__pow(x - S[i].x, 2) + __pow(y - S[i].y, 2));
      return s;
    };
  }
  function fitVariogram(P4) {
    const S = P4.length > 400 ? Array.from({ length: 400 }, (_, i) => P4[Math.floor(i * P4.length / 400)]) : P4;
    const pairs = [];
    let maxD = 0;
    for (let i = 0; i < S.length; i++) for (let j = i + 1; j < S.length; j++) {
      const d = Math.hypot(S[i].x - S[j].x, S[i].y - S[j].y);
      maxD = Math.max(maxD, d);
      pairs.push([d, 0.5 * __pow(S[i].z - S[j].z, 2)]);
    }
    if (!pairs.length || maxD === 0) return { range: 1, sill: 1e-9, nugget: 0 };
    const nb = 15, sum2 = new Array(nb).fill(0), cnt = new Array(nb).fill(0), dm = new Array(nb).fill(0);
    const lim = maxD / 2;
    for (const [d, g] of pairs) {
      if (d > lim) continue;
      const b = Math.min(nb - 1, Math.floor(d / lim * nb));
      sum2[b] += g;
      cnt[b]++;
      dm[b] += d;
    }
    const bins = [];
    for (let b = 0; b < nb; b++) if (cnt[b]) bins.push({ h: dm[b] / cnt[b], g: sum2[b] / cnt[b], n: cnt[b] });
    if (!bins.length) return { range: maxD, sill: 1e-9, nugget: 0 };
    let best = null;
    for (let r = 1; r <= 24; r++) {
      const range = lim * r / 16;
      const sh = (h) => h >= range ? 1 : 1.5 * h / range - 0.5 * __pow(h / range, 3);
      let num6 = 0, den = 0;
      for (const b of bins) {
        num6 += b.n * b.g * sh(b.h);
        den += b.n * __pow(sh(b.h), 2);
      }
      const sill = Math.max(den ? num6 / den : 0, 1e-12);
      let sse = 0;
      for (const b of bins) sse += b.n * __pow(b.g - sill * sh(b.h), 2);
      if (!best || sse < best.sse) best = { range, sill, sse };
    }
    return { range: best.range, sill: best.sill, nugget: 0 };
  }
  function est_kriging(P4, ix, o, spacing, notes) {
    const v2 = fitVariogram(P4), k = Math.min(P4.length, o.neighbours || 16);
    notes.push({ code: "kriging.variogram", range: v2.range, sill: v2.sill });
    const gam = (h) => h <= 0 ? 0 : h >= v2.range ? v2.sill + v2.nugget : v2.nugget + v2.sill * (1.5 * h / v2.range - 0.5 * __pow(h / v2.range, 3));
    return (x, y) => {
      const near = ix.nearest(x, y, k);
      if (near[0].d < 1e-12) return { z: P4[near[0].q].z, sigma: 0 };
      const n = near.length, A = Array.from({ length: n + 1 }, () => new Array(n + 1).fill(1)), b = new Array(n + 1).fill(1);
      for (let i = 0; i < n; i++) {
        for (let j = 0; j < n; j++) A[i][j] = gam(Math.hypot(P4[near[i].q].x - P4[near[j].q].x, P4[near[i].q].y - P4[near[j].q].y));
        A[i][i] = 0;
        b[i] = gam(near[i].d);
      }
      A[n][n] = 0;
      const w = solve3(A, b);
      if (!w) return { z: P4[near[0].q].z, sigma: NaN };
      let z = 0, s2 = w[n];
      for (let i = 0; i < n; i++) {
        z += w[i] * P4[near[i].q].z;
        s2 += w[i] * b[i];
      }
      return { z, sigma: Math.sqrt(Math.max(s2, 0)) };
    };
  }
  function sillOf(pairs, range, lim) {
    const nb = 15, sum2 = new Array(nb).fill(0), cnt = new Array(nb).fill(0), dm = new Array(nb).fill(0);
    for (const [d, g] of pairs) {
      if (d > lim) continue;
      const b = Math.min(nb - 1, Math.floor(d / lim * nb));
      sum2[b] += g;
      cnt[b]++;
      dm[b] += d;
    }
    let num6 = 0, den = 0, n = 0;
    for (let b = 0; b < nb; b++) {
      if (!cnt[b]) continue;
      const h = dm[b] / cnt[b], sh = h >= range ? 1 : 1.5 * h / range - 0.5 * __pow(h / range, 3);
      num6 += cnt[b] * (sum2[b] / cnt[b]) * sh;
      den += cnt[b] * sh * sh;
      n += cnt[b];
    }
    return { sill: den ? num6 / den : 0, n };
  }
  var evenly = (A, m) => A.length > m ? Array.from({ length: m }, (_, i) => A[Math.floor(i * A.length / m)]) : A;
  function est_cokriging(P4, ix, o, spacing, notes, bounds) {
    const S2 = o.second || [], B2 = o.both || [];
    if (!o.model && (S2.length < 8 || B2.length < 8)) {
      notes.push({ code: "cokriging.none", n: S2.length, both: B2.length });
      return est_kriging(P4, ix, o, spacing, notes);
    }
    const fixed2 = o.model || null;
    const v1 = fixed2 ? { range: fixed2.range, sill: fixed2.b11 } : fitVariogram(P4), range = v1.range, b11 = v1.sill;
    let b22, rho, b12;
    if (fixed2) {
      b22 = fixed2.b22;
      rho = fixed2.rho;
      b12 = rho * Math.sqrt(b11 * b22);
    } else {
      const sample = evenly(S2, 400), cross3 = evenly(B2, 400);
      let maxD = 0;
      const pv = [], pc = [];
      for (let i = 0; i < sample.length; i++) for (let j = i + 1; j < sample.length; j++) {
        const d = Math.hypot(sample[i].x - sample[j].x, sample[i].y - sample[j].y);
        maxD = Math.max(maxD, d);
        pv.push([d, 0.5 * __pow(sample[i].v - sample[j].v, 2)]);
      }
      for (let i = 0; i < cross3.length; i++) for (let j = i + 1; j < cross3.length; j++) {
        const d = Math.hypot(cross3[i].x - cross3[j].x, cross3[i].y - cross3[j].y);
        maxD = Math.max(maxD, d);
        pc.push([d, 0.5 * (cross3[i].z - cross3[j].z) * (cross3[i].v - cross3[j].v)]);
      }
      const lim = Math.max(maxD / 2, range / 2);
      b22 = Math.max(sillOf(pv, range, lim).sill, 1e-12);
      const b12raw = sillOf(pc, range, lim).sill;
      rho = Math.max(-0.95, Math.min(0.95, b12raw / Math.sqrt(b11 * b22)));
      b12 = rho * Math.sqrt(b11 * b22);
    }
    notes.push({ code: "cokriging.model", range, rho, n2: S2.length, both: B2.length });
    const shape = (h) => h >= range ? 0 : 1 - (1.5 * h / range - 0.5 * __pow(h / range, 3));
    const k1 = Math.min(P4.length, o.neighbours || 16), k2 = Math.min(S2.length, o.neighbours || 16);
    let minX = bounds.minX, minY = bounds.minY, maxX = bounds.maxX, maxY = bounds.maxY;
    for (const q of S2) {
      minX = Math.min(minX, q.x);
      minY = Math.min(minY, q.y);
      maxX = Math.max(maxX, q.x);
      maxY = Math.max(maxY, q.y);
    }
    const ix2 = makeIndex(S2, { minX, minY, maxX, maxY });
    return (x, y) => {
      const n1 = ix.nearest(x, y, k1);
      if (n1[0].d < 1e-12) return { z: P4[n1[0].q].z, sigma: 0 };
      const n2 = ix2.nearest(x, y, k2), a = n1.length, b = n2.length, N = a + b + 2;
      const A = Array.from({ length: N }, () => new Array(N).fill(0)), r = new Array(N).fill(0);
      const px = (i) => P4[n1[i].q], sx = (j) => S2[n2[j].q];
      for (let i = 0; i < a; i++) {
        for (let j = 0; j < a; j++) A[i][j] = b11 * shape(Math.hypot(px(i).x - px(j).x, px(i).y - px(j).y));
        for (let j = 0; j < b; j++) {
          const c = b12 * shape(Math.hypot(px(i).x - sx(j).x, px(i).y - sx(j).y));
          A[i][a + j] = c;
          A[a + j][i] = c;
        }
        A[i][a + b] = 1;
        A[a + b][i] = 1;
        r[i] = b11 * shape(n1[i].d);
      }
      for (let i = 0; i < b; i++) {
        for (let j = 0; j < b; j++) A[a + i][a + j] = b22 * shape(Math.hypot(sx(i).x - sx(j).x, sx(i).y - sx(j).y));
        A[a + i][a + b + 1] = 1;
        A[a + b + 1][a + i] = 1;
        r[a + i] = b12 * shape(n2[i].d);
      }
      r[a + b] = 1;
      const rhs = r.slice(), w = solve3(A, r);
      if (!w) return { z: P4[n1[0].q].z, sigma: NaN };
      let z = 0, s2 = b11 - w[a + b];
      for (let i = 0; i < a; i++) {
        z += w[i] * px(i).z;
        s2 -= w[i] * rhs[i];
      }
      for (let j = 0; j < b; j++) {
        z += w[a + j] * sx(j).v;
        s2 -= w[a + j] * rhs[a + j];
      }
      return { z, sigma: Math.sqrt(Math.max(s2, 0)) };
    };
  }
  function est_metric(P4, ix, o, spacing) {
    const R2 = o.radius > 0 ? o.radius : 2.5 * spacing, metric = o.metric;
    return (x, y) => {
      const near = ix.nearest(x, y, Math.min(P4.length, 256)).filter((q) => q.d <= R2).map((q) => P4[q.q].z);
      const n = near.length;
      if (metric === "count") return n;
      if (!n) return NaN;
      if (metric === "mean") return near.reduce((a, b) => a + b, 0) / n;
      if (metric === "min") return Math.min(...near);
      if (metric === "max") return Math.max(...near);
      if (metric === "range") return Math.max(...near) - Math.min(...near);
      const m = near.reduce((a, b) => a + b, 0) / n;
      return Math.sqrt(near.reduce((a, b) => a + __pow(b - m, 2), 0) / n);
    };
  }
  function est_natural(P4, ix, o, spacing, notes) {
    const built = buildSurface({ points: P4 });
    const S = built.surface;
    if (!S) return null;
    const { X, Y, Z: Z2, tris, nT } = S;
    const ox = S.ox, oy = S.oy;
    const cc2 = new Float64Array(nT * 3);
    for (let t2 = 0; t2 < nT; t2++) {
      const a = tris[t2 * 3], b = tris[t2 * 3 + 1], c = tris[t2 * 3 + 2];
      const d = 2 * (X[a] * (Y[b] - Y[c]) + X[b] * (Y[c] - Y[a]) + X[c] * (Y[a] - Y[b]));
      const a2 = __pow(X[a], 2) + __pow(Y[a], 2), b2 = __pow(X[b], 2) + __pow(Y[b], 2), c2 = __pow(X[c], 2) + __pow(Y[c], 2);
      const ux = (a2 * (Y[b] - Y[c]) + b2 * (Y[c] - Y[a]) + c2 * (Y[a] - Y[b])) / d, uy = (a2 * (X[c] - X[b]) + b2 * (X[a] - X[c]) + c2 * (X[b] - X[a])) / d;
      cc2[t2 * 3] = ux;
      cc2[t2 * 3 + 1] = uy;
      cc2[t2 * 3 + 2] = __pow(X[a] - ux, 2) + __pow(Y[a] - uy, 2);
    }
    const cell = Math.max(ix.cell * 2, 1e-9), bins = /* @__PURE__ */ new Map(), big2 = [];
    for (let t2 = 0; t2 < nT; t2++) {
      const r = Math.sqrt(cc2[t2 * 3 + 2]);
      if (!(r < cell * 8)) {
        big2.push(t2);
        continue;
      }
      for (let j = Math.floor((cc2[t2 * 3 + 1] - r) / cell); j <= Math.floor((cc2[t2 * 3 + 1] + r) / cell); j++) for (let i = Math.floor((cc2[t2 * 3] - r) / cell); i <= Math.floor((cc2[t2 * 3] + r) / cell); i++) {
        const k = j * 100003 + i;
        (bins.get(k) || bins.set(k, []).get(k)).push(t2);
      }
    }
    const circum = (qx, qy, ax, ay, bx, by) => {
      const d = 2 * (qx * (ay - by) + ax * (by - qy) + bx * (qy - ay));
      const q2 = qx * qx + qy * qy, a2 = ax * ax + ay * ay, b2 = bx * bx + by * by;
      return [(q2 * (ay - by) + a2 * (by - qy) + b2 * (qy - ay)) / d, (q2 * (bx - ax) + a2 * (qx - bx) + b2 * (ax - qx)) / d];
    };
    return (px, py) => {
      const x = px - ox, y = py - oy;
      const cav = [];
      const test = (t2) => {
        const dx = x - cc2[t2 * 3], dy = y - cc2[t2 * 3 + 1];
        if (dx * dx + dy * dy < cc2[t2 * 3 + 2]) cav.push(t2);
      };
      for (const t2 of bins.get(Math.floor(y / cell) * 100003 + Math.floor(x / cell)) || []) test(t2);
      for (const t2 of big2) test(t2);
      const fallback2 = () => {
        const n2 = ix.nearest(px, py, 1)[0];
        return P4[n2.q].z;
      };
      if (!cav.length) return fallback2();
      const edges = /* @__PURE__ */ new Map();
      for (const t2 of cav) for (let e = 0; e < 3; e++) {
        const a = tris[t2 * 3 + e], b = tris[t2 * 3 + (e + 1) % 3];
        edges.set(a + "," + b, [a, b]);
      }
      const bnd = [];
      for (const [k, [a, b]] of edges) if (!edges.has(b + "," + a)) bnd.push([a, b]);
      const next2 = new Map(bnd.map(([a, b]) => [a, b]));
      if (next2.size !== bnd.length || !bnd.length) return fallback2();
      const cyc = [bnd[0][0]];
      for (let v2 = next2.get(cyc[0]); v2 !== void 0 && v2 !== cyc[0]; v2 = next2.get(v2)) {
        cyc.push(v2);
        if (cyc.length > bnd.length) return fallback2();
      }
      if (cyc.length !== bnd.length) return fallback2();
      const n = cyc.length, cen = cyc.map((a, i) => circum(x, y, X[a], Y[a], X[cyc[(i + 1) % n]], Y[cyc[(i + 1) % n]]));
      let sw = 0, sz = 0;
      for (let i = 0; i < n; i++) {
        const a = cyc[i], dist5 = Math.hypot(X[a] - x, Y[a] - y);
        if (dist5 < 1e-12) return Z2[a];
        const c0 = cen[(i - 1 + n) % n], c1 = cen[i];
        const w = Math.hypot(c1[0] - c0[0], c1[1] - c0[1]) / dist5;
        if (!Number.isFinite(w)) return fallback2();
        sw += w;
        sz += w * Z2[a];
      }
      return sw > 0 ? sz / sw : fallback2();
    };
  }
  function gridSurface(points, opts = {}) {
    const notes = [];
    const areas = (Array.isArray(opts.areas) ? opts.areas : []).filter((a) => a && Array.isArray(a.poly) && a.poly.length >= 3 && METHODS.some((m) => m.key === a.method && !m.metric && m.key !== "krigerr"));
    const tinBase = opts.method === "tin" && areas.length && opts.baseSurface;
    const method = tinBase ? "nearest" : opts.method;
    const useAreas = !!areas.length && (!!tinBase || !!opts.method && !/^(metric-|krigerr)/.test(opts.method));
    const def = METHODS.find((m) => m.key === method);
    if (!def) return { error: "method", notes };
    const P4 = (points || []).filter((p) => p && finite2(p.x) && finite2(p.y) && finite2(p.z));
    if (P4.length < 3) return { error: "few", notes };
    const byXY = /* @__PURE__ */ new Map();
    for (const p of P4) {
      const k = p.x + "," + p.y;
      const e = byXY.get(k);
      if (e) {
        e.s += p.z;
        e.n++;
      } else byXY.set(k, { x: p.x, y: p.y, s: p.z, n: 1 });
    }
    const dupes = P4.length - byXY.size;
    if (dupes) notes.push({ code: "dupes", n: dupes });
    let cx = 0, cy = 0;
    for (const e of byXY.values()) {
      cx += e.x;
      cy += e.y;
    }
    cx /= byXY.size;
    cy /= byXY.size;
    const C = [...byXY.values()].map((e) => ({ x: e.x - cx, y: e.y - cy, z: e.s / e.n }));
    let second = null, both = null;
    if (method === "cokriging") {
      const sv = /* @__PURE__ */ new Map();
      for (const p of points || []) if (p && finite2(p.x) && finite2(p.y) && finite2(p.v)) {
        const k = p.x + "," + p.y, e = sv.get(k);
        if (e) {
          e.s += p.v;
          e.n++;
        } else sv.set(k, { x: p.x, y: p.y, s: p.v, n: 1 });
      }
      second = [];
      both = [];
      for (const [k, e] of sv) {
        const q = { x: e.x - cx, y: e.y - cy, v: e.s / e.n };
        second.push(q);
        const z2 = byXY.get(k);
        if (z2) both.push(__spreadProps(__spreadValues({}, q), { z: z2.s / z2.n }));
      }
    }
    if (C.length < 3) return { error: "few", notes };
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const p of C) {
      minX = Math.min(minX, p.x);
      minY = Math.min(minY, p.y);
      maxX = Math.max(maxX, p.x);
      maxY = Math.max(maxY, p.y);
    }
    const bounds = { minX, minY, maxX, maxY }, w = maxX - minX, h = maxY - minY;
    if (!(w > 0 && h > 0)) return { error: "flat", notes };
    const hull = convexHull(C.map((p) => ({ x: p.x, y: p.y })));
    if (hull.length < 3 || polyArea22(hull) < 1e-9 * w * h) return { error: "flat", notes };
    const spacing = Math.sqrt(polyArea22(hull) / C.length) || Math.max(w, h) / 10;
    let lineAdded = 0;
    if (Array.isArray(opts.lines) && !def.metric && method !== "krigerr") {
      const gap = Math.max(opts.step > 0 ? opts.step : spacing / 2, 1e-9), seen = new Set(C.map((p) => p.x + "," + p.y));
      for (const ln of opts.lines) {
        const L = (ln || []).filter((q) => q && finite2(q.x) && finite2(q.y) && finite2(q.z));
        for (let i = 0; i < L.length; i++) {
          const a = L[i], b = L[i + 1], pieces = b ? Math.max(1, Math.min(2e3, Math.ceil(Math.hypot(b.x - a.x, b.y - a.y) / gap))) : 1;
          for (let k = 0; k < (b ? pieces : 1); k++) {
            const f = k / pieces, q = { x: a.x + (b ? (b.x - a.x) * f : 0) - cx, y: a.y + (b ? (b.y - a.y) * f : 0) - cy, z: a.z + (b ? (b.z - a.z) * f : 0) };
            const key = q.x + "," + q.y;
            if (!seen.has(key)) {
              seen.add(key);
              C.push(q);
              lineAdded++;
            }
          }
        }
      }
      if (lineAdded) {
        notes.push({ code: "lines", n: lineAdded });
        for (const p of C) {
          minX = Math.min(minX, p.x);
          minY = Math.min(minY, p.y);
          maxX = Math.max(maxX, p.x);
          maxY = Math.max(maxY, p.y);
        }
        bounds.minX = minX;
        bounds.minY = minY;
        bounds.maxX = maxX;
        bounds.maxY = maxY;
      }
    }
    const w2 = maxX - minX, h2 = maxY - minY;
    const hull2 = lineAdded ? convexHull(C.map((p) => ({ x: p.x, y: p.y }))) : hull;
    const cap2 = Math.min(opts.maxNodes || MAX_NODES, NODE_CAP[method] || MAX_NODES, ...useAreas ? areas.map((a) => NODE_CAP[a.method] || MAX_NODES) : []);
    let step = opts.step > 0 ? opts.step : spacing / (method === "abos" ? 8 : 2);
    const nodes = (s) => (Math.floor(w2 / s) + 2) * (Math.floor(h2 / s) + 2);
    if (nodes(step) > cap2) {
      const was = step;
      while (nodes(step) > cap2) step *= 1.05;
      notes.push({ code: "step.raised", from: was, to: step, nodes: nodes(step) });
    }
    let nx = Math.floor(w2 / step) + 2, ny = Math.floor(h2 / step) + 2;
    let x0 = minX - (nx * step - w2) / 2, y0 = minY - (ny * step - h2) / 2;
    if (opts.fixedGrid) {
      const g = opts.fixedGrid;
      ({ nx, ny } = g);
      step = g.step;
      x0 = g.x0 - cx;
      y0 = g.y0 - cy;
    }
    const ix = makeIndex(C, bounds);
    const make = def.metric ? est_metric : method === "krigerr" ? est_kriging : method === "cokriging" ? (...a) => est_cokriging(...a, bounds) : { idw: est_idw, nearest: est_nearest, movavg: est_movavg, shepard: est_shepard, natural: est_natural, polyreg: est_polyreg, localpoly: est_localpoly, rbf: est_rbf, mincurv: null, abos: null, kriging: est_kriging }[method];
    const z = new Float64Array(nx * ny).fill(NaN);
    const inside4 = new Uint8Array(nx * ny);
    const bnd = Array.isArray(opts.boundary) && opts.boundary.length >= 3 ? opts.boundary.filter((q) => q && finite2(q.x) && finite2(q.y)).map((q) => ({ x: q.x - cx, y: q.y - cy })) : null;
    if (bnd && bnd.length >= 3) notes.push({ code: "boundary", n: bnd.length });
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) inside4[j * nx + i] = pointInPoly(x0 + i * step, y0 + j * step, hull2) && (!bnd || pointInPoly(x0 + i * step, y0 + j * step, bnd)) && (!opts.mask || opts.mask(x0 + i * step + cx, y0 + j * step + cy)) ? 1 : 0;
    let sigma = null;
    if (method === "mincurv") minCurv(C, { nx, ny, x0, y0, step, inside: inside4, z }, notes);
    else if (method === "abos") abos(C, { nx, ny, x0, y0, step, inside: inside4, z }, opts, notes);
    else {
      const f0 = make(C, ix, def.metric ? __spreadProps(__spreadValues({}, opts), { metric: def.metric }) : method === "cokriging" ? __spreadProps(__spreadValues({}, opts), { second, both }) : opts, spacing, notes);
      if (!f0) return { error: "fit", notes };
      const f = method === "krigerr" ? (x, y) => {
        const r = f0(x, y);
        return r.sigma;
      } : f0;
      if (method === "kriging" || method === "cokriging") sigma = new Float64Array(nx * ny).fill(NaN);
      for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
        if (!inside4[j * nx + i]) continue;
        const r = f(x0 + i * step, y0 + j * step);
        if (r && typeof r === "object") {
          z[j * nx + i] = r.z;
          sigma[j * nx + i] = r.sigma;
        } else z[j * nx + i] = r;
      }
    }
    if (opts.rawOnly) return { grid: { nx, ny, x0: x0 + cx, y0: y0 + cy, step, z }, sigma, notes, method, step };
    if (tinBase) {
      for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) if (inside4[j * nx + i]) {
        const v2 = opts.baseSurface.elevationAt(x0 + i * step + cx, y0 + j * step + cy, 1e-6);
        z[j * nx + i] = Number.isFinite(v2) ? v2 : NaN;
      }
      notes.push({ code: "areas.tin" });
      sigma = null;
    }
    if (useAreas) {
      const BAND = 2;
      const band = BAND * step;
      for (const a of areas) {
        const poly = a.poly.filter((q) => q && finite2(q.x) && finite2(q.y)), rel = poly.map((q) => ({ x: q.x - cx, y: q.y - cy }));
        let mnx = Infinity, mny = Infinity, mxx = -Infinity, mxy = -Infinity;
        for (const q of rel) {
          mnx = Math.min(mnx, q.x);
          mny = Math.min(mny, q.y);
          mxx = Math.max(mxx, q.x);
          mxy = Math.max(mxy, q.y);
        }
        const mine = new Uint8Array(nx * ny);
        let count2 = 0;
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
          const k = j * nx + i, x = x0 + i * step, y = y0 + j * step;
          if (inside4[k] && x >= mnx && x <= mxx && y >= mny && y <= mxy && pointInPoly(x, y, rel)) {
            mine[k] = 1;
            count2++;
          }
        }
        if (!count2) {
          notes.push({ code: "area.empty", name: a.name || "", method: a.method });
          continue;
        }
        const adef = METHODS.find((m) => m.key === a.method);
        const sub = gridSurface(points, {
          method: a.method,
          power: a.power,
          order: a.power,
          abosQ: a.q,
          abosAccuracy: a.acc,
          lines: opts.lines,
          boundary: opts.boundary,
          fixedGrid: { nx, ny, x0: x0 + cx, y0: y0 + cy, step },
          rawOnly: true,
          mask: adef.local ? (x, y) => {
            const k = Math.round((x - cx - x0) / step) + nx * Math.round((y - cy - y0) / step);
            return !!mine[k];
          } : null
        });
        if (sub.error) {
          notes.push({ code: "area.failed", name: a.name || "", method: a.method, error: sub.error });
          continue;
        }
        let used = 0, blended = 0;
        const nE = rel.length;
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
          const k = j * nx + i;
          if (!mine[k]) continue;
          const za = sub.grid.z[k];
          if (!Number.isFinite(za)) continue;
          const x = x0 + i * step, y = y0 + j * step;
          let d = Infinity;
          for (let e = 0; e < nE; e++) {
            const p = rel[e], q = rel[(e + 1) % nE], dx = q.x - p.x, dy = q.y - p.y, L2 = dx * dx + dy * dy;
            const u4 = L2 > 0 ? Math.max(0, Math.min(1, ((x - p.x) * dx + (y - p.y) * dy) / L2)) : 0;
            const ex = x - (p.x + u4 * dx), ey = y - (p.y + u4 * dy), dd = ex * ex + ey * ey;
            if (dd < d) d = dd;
          }
          const f = Math.min(1, Math.sqrt(d) / band), t2 = f * f * (3 - 2 * f);
          const zb = z[k];
          z[k] = Number.isFinite(zb) ? zb * (1 - t2) + za * t2 : za;
          used++;
          if (t2 < 1) blended++;
        }
        notes.push({ code: "area", name: a.name || "", method: a.method, nodes: used, blended, band, sub: sub.notes });
      }
      sigma = null;
    }
    const idx = new Int32Array(nx * ny).fill(-1), pts = [];
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) if (inside4[j * nx + i] && Number.isFinite(z[j * nx + i])) {
      idx[j * nx + i] = pts.length;
      pts.push({ x: x0 + i * step + cx, y: y0 + j * step + cy, z: z[j * nx + i] });
    }
    const faces2 = [];
    for (let j = 0; j + 1 < ny; j++) for (let i = 0; i + 1 < nx; i++) {
      const a = idx[j * nx + i], b = idx[j * nx + i + 1], c = idx[(j + 1) * nx + i + 1], d = idx[(j + 1) * nx + i];
      if (a < 0 || b < 0 || c < 0 || d < 0) continue;
      if (Math.abs(pts[a].z - pts[c].z) <= Math.abs(pts[b].z - pts[d].z)) faces2.push([a, b, c], [a, c, d]);
      else faces2.push([a, b, d], [b, c, d]);
    }
    if (!faces2.length) return { error: "nofaces", notes };
    const at = (x, y) => {
      const fx = (x - x0) / step, fy = (y - y0) / step, i = Math.min(nx - 2, Math.max(0, Math.floor(fx))), j = Math.min(ny - 2, Math.max(0, Math.floor(fy)));
      const tx = fx - i, ty = fy - j, v2 = [z[j * nx + i], z[j * nx + i + 1], z[(j + 1) * nx + i], z[(j + 1) * nx + i + 1]];
      if (v2.some((q) => !Number.isFinite(q))) return NaN;
      return v2[0] * (1 - tx) * (1 - ty) + v2[1] * tx * (1 - ty) + v2[2] * (1 - tx) * ty + v2[3] * tx * ty;
    };
    let ss = 0, mx = 0, n = 0;
    for (const p of C) {
      const g = at(p.x, p.y);
      if (!Number.isFinite(g)) continue;
      const r = g - p.z;
      ss += r * r;
      mx = Math.max(mx, Math.abs(r));
      n++;
    }
    return { pts, faces: faces2, grid: { nx, ny, x0: x0 + cx, y0: y0 + cy, step, z }, sigma, residuals: { rms: n ? Math.sqrt(ss / n) : NaN, max: mx, n }, notes, method: opts.method, step };
  }
  function polyArea22(h) {
    let a = 0;
    for (let i = 0; i < h.length; i++) {
      const p = h[i], q = h[(i + 1) % h.length];
      a += p.x * q.y - q.x * p.y;
    }
    return Math.abs(a) / 2;
  }
  function minCurv(C, G8, notes) {
    const { nx, ny, x0, y0, step, inside: inside4, z } = G8;
    const pin = new Float64Array(nx * ny).fill(NaN), cnt = new Uint16Array(nx * ny);
    for (const p of C) {
      const i = Math.min(nx - 1, Math.max(0, Math.round((p.x - x0) / step))), j = Math.min(ny - 1, Math.max(0, Math.round((p.y - y0) / step))), k = j * nx + i;
      pin[k] = Number.isNaN(pin[k]) ? p.z : pin[k] + p.z;
      cnt[k]++;
    }
    for (let k = 0; k < pin.length; k++) if (cnt[k] > 1) pin[k] /= cnt[k];
    const ix = makeIndex(C, { minX: Math.min(...C.map((p) => p.x)), minY: Math.min(...C.map((p) => p.y)), maxX: Math.max(...C.map((p) => p.x)), maxY: Math.max(...C.map((p) => p.y)) });
    const f = est_idw(C, ix, { power: 2, neighbours: 8 });
    const v2 = new Float64Array(nx * ny);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) v2[j * nx + i] = Number.isNaN(pin[j * nx + i]) ? f(x0 + i * step, y0 + j * step) : pin[j * nx + i];
    const g = (i, j) => v2[Math.min(ny - 1, Math.max(0, j)) * nx + Math.min(nx - 1, Math.max(0, i))];
    let it = 0, delta = Infinity;
    const tol = 1e-5 * (Math.max(...C.map((p) => p.z)) - Math.min(...C.map((p) => p.z)) || 1);
    for (; it < 3e3 && delta > tol; it++) {
      delta = 0;
      for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
        const k = j * nx + i;
        if (!Number.isNaN(pin[k])) continue;
        const nz3 = (8 * (g(i - 1, j) + g(i + 1, j) + g(i, j - 1) + g(i, j + 1)) - 2 * (g(i - 1, j - 1) + g(i + 1, j - 1) + g(i - 1, j + 1) + g(i + 1, j + 1)) - (g(i - 2, j) + g(i + 2, j) + g(i, j - 2) + g(i, j + 2))) / 20;
        delta = Math.max(delta, Math.abs(nz3 - v2[k]));
        v2[k] = v2[k] + 0.9 * (nz3 - v2[k]);
      }
    }
    notes.push({ code: "mincurv.iter", n: it, converged: delta <= tol });
    for (let k = 0; k < v2.length; k++) if (inside4[k]) z[k] = v2[k];
  }
  function abos(C, G8, o, notes) {
    const { nx, ny, x0, y0, step, inside: inside4, z } = G8;
    const q = finite2(o.abosQ) && o.abosQ > 0 ? o.abosQ : 0.5;
    const acc = finite2(o.abosAccuracy) && o.abosAccuracy >= 0 ? o.abosAccuracy : 1;
    const les = !!o.abosLes;
    const F = C.map((p) => ({ x: p.x, y: p.y, z: p.z })).sort((a, b) => a.x - b.x);
    let merged = 0;
    for (let i = 0; i < F.length; i++) {
      if (!F[i]) continue;
      for (let j = i + 1; j < F.length && (!F[j] || Math.abs(F[j].x - F[i].x) < step); j++) {
        if (!F[j] || Math.abs(F[j].y - F[i].y) >= step) continue;
        F[i] = { x: (F[i].x + F[j].x) / 2, y: (F[i].y + F[j].y) / 2, z: (F[i].z + F[j].z) / 2 };
        F[j] = null;
        merged++;
      }
    }
    const D3 = F.filter(Boolean), n = D3.length, N = nx * ny;
    let z1 = Infinity, z2 = -Infinity, bx0 = Infinity, by0 = Infinity, bx1 = -Infinity, by1 = -Infinity;
    for (const p of D3) {
      z1 = Math.min(z1, p.z);
      z2 = Math.max(z2, p.z);
      bx0 = Math.min(bx0, p.x);
      by0 = Math.min(by0, p.y);
      bx1 = Math.max(bx1, p.x);
      by1 = Math.max(by1, p.y);
    }
    const ix = makeIndex(D3, { minX: bx0, minY: by0, maxX: bx1, maxY: by1 });
    const NB = new Int32Array(N), K3 = new Int32Array(N), U3 = new Int32Array(N), V = new Int32Array(N);
    let Kmax = 0;
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const m = j * nx + i, r = ix.nearest(x0 + i * step, y0 + j * step, 1)[0];
      NB[m] = r.q;
      K3[m] = Math.round(r.d / step);
      if (K3[m] > Kmax) Kmax = K3[m];
      U3[m] = Math.round((D3[r.q].x - x0) / step) - i;
      V[m] = Math.round((D3[r.q].y - y0) / step) - j;
    }
    const kl = Math.max(Kmax, 10), Lc = 1 / ((0.107 * kl - 0.714) * kl);
    const cl = (v2, hi) => v2 < 0 ? 0 : v2 > hi ? hi : v2;
    let P4 = new Float64Array(N), T = new Float64Array(N), W = new Float64Array(N);
    const g = (A, i, j) => A[cl(j, ny - 1) * nx + cl(i, nx - 1)];
    const bil = (A, x, y) => {
      const fx = (x - x0) / step, fy = (y - y0) / step, i = Math.min(nx - 2, Math.max(0, Math.floor(fx))), j = Math.min(ny - 2, Math.max(0, Math.floor(fy)));
      const tx = fx - i, ty = fy - j;
      return A[j * nx + i] * (1 - tx) * (1 - ty) + A[j * nx + i + 1] * tx * (1 - ty) + A[(j + 1) * nx + i] * (1 - tx) * ty + A[(j + 1) * nx + i + 1] * tx * ty;
    };
    const DZ = D3.map((p) => p.z);
    let DP = new Float64Array(N), prevMax = Infinity, cycles = 0, converged = false, maxDiff = Infinity, stalled = false;
    const tol = acc * (z2 - z1) / 100;
    const nTen = Math.max(4, Math.floor(Kmax / 2) + 2), nSm = Math.max(4, Math.floor(Kmax * Kmax / 16));
    for (; cycles < 200; ) {
      cycles++;
      for (let m = 0; m < N; m++) P4[m] = DZ[NB[m]];
      for (let Nn = nTen; Nn >= 1; Nn--) {
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
          const m = j * nx + i, k = Math.min(K3[m], Nn);
          T[m] = k ? (g(P4, i + k, j) + g(P4, i, j + k) + g(P4, i - k, j) + g(P4, i, j - k)) / 4 : P4[m];
        }
        [P4, T] = [T, P4];
      }
      for (let Nn = nTen; Nn >= 1; Nn--) {
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
          const m = j * nx + i;
          if (!K3[m]) {
            T[m] = P4[m];
            continue;
          }
          let u4 = U3[m], v2 = V[m];
          const len2 = Math.hypot(u4, v2);
          if (len2 > Nn) {
            u4 = Math.round(u4 * Nn / len2);
            v2 = Math.round(v2 * Nn / len2);
          }
          if (!u4 && !v2) {
            T[m] = P4[m];
            continue;
          }
          const Q = Lc * __pow(Kmax - K3[m], 2);
          T[m] = (Q * (g(P4, i + u4, j + v2) + g(P4, i - u4, j - v2)) + g(P4, i - v2, j + u4) + g(P4, i + v2, j - u4)) / (2 * Q + 2);
        }
        [P4, T] = [T, P4];
      }
      let first = true;
      for (let Nn = nSm; Nn >= 1; Nn--) {
        if (first) W.fill(0);
        else {
          let wmax = 0;
          for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
            const m = j * nx + i, c = P4[m];
            let s = 0;
            for (let b = -2; b <= 2; b++) for (let a = -2; a <= 2; a++) {
              const d = c - g(P4, i + a, j + b);
              s += d * d;
            }
            W[m] = s;
            if (s > wmax) wmax = s;
          }
          if (wmax > 0) for (let m = 0; m < N; m++) W[m] = W[m] * 100 / wmax;
        }
        first = false;
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
          const m = j * nx + i;
          if (les && Nn > K3[m] + 1) {
            T[m] = P4[m];
            continue;
          }
          let s = 0;
          for (let b = -1; b <= 1; b++) for (let a = -1; a <= 1; a++) if (a || b) s += g(P4, i + a, j + b);
          const qt = q * W[m];
          T[m] = (s + qt * P4[m]) / (qt + 8);
        }
        [P4, T] = [T, P4];
      }
      {
        let sf = 0, sd = 0, sff = 0, sfd = 0;
        for (let k = 0; k < n; k++) {
          const f = bil(P4, D3[k].x, D3[k].y);
          sf += f;
          sd += DZ[k];
          sff += f * f;
          sfd += f * DZ[k];
        }
        const den = n * sff - sf * sf;
        if (Math.abs(den) > 1e-12 * (Math.abs(n * sff) + 1e-300)) {
          const a = (n * sfd - sf * sd) / den, b = (sd - a * sf) / n;
          if (Number.isFinite(a) && Number.isFinite(b)) for (let m = 0; m < N; m++) P4[m] = a * P4[m] + b;
        }
      }
      for (let m = 0; m < N; m++) P4[m] += DP[m];
      maxDiff = 0;
      for (let k = 0; k < n; k++) {
        DZ[k] = D3[k].z - bil(P4, D3[k].x, D3[k].y);
        maxDiff = Math.max(maxDiff, Math.abs(DZ[k]));
      }
      if (maxDiff <= tol && (acc > 0 || maxDiff === 0)) {
        converged = true;
        break;
      }
      if (!(maxDiff < prevMax)) {
        stalled = true;
        if (maxDiff > prevMax) {
          P4.set(DP);
          maxDiff = prevMax;
        }
        break;
      }
      prevMax = maxDiff;
      DP.set(P4);
    }
    notes.push({ code: "abos.iter", n: cycles, converged, stalled, max: maxDiff, tol, merged, kmax: Kmax, q, accuracy: acc });
    for (let m = 0; m < N; m++) if (inside4[m]) z[m] = P4[m];
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/contour-smooth.js
  var LEVELS2 = {
    none: null,
    light: { handle: 1 / 6, band: 0.1 },
    strong: { handle: 1 / 3, band: 0.25 }
  };
  var SHRINK = [1, 0.5, 0.25, 0.125, 0.0625, 0];
  var INSIDE = 1e-9;
  var TURN = Math.PI / 22;
  var MAX_SEG = 8;
  function smoothContours(surface, interval, { level: level2 = "none", base = 0, maxLevels = 2e3 } = {}) {
    const L = typeof level2 === "string" && Object.hasOwn(LEVELS2, level2) ? LEVELS2[level2] : null;
    if (!L) return surface.contours(interval, { base, maxLevels });
    const lines = surface.contours(interval, { base, maxLevels, keys: true });
    if (!lines) return lines;
    const hard = /* @__PURE__ */ new Set();
    for (const [a, b] of surface.constrainedEdges || []) hard.add(a < b ? a + "_" + b : b + "_" + a);
    return lines.map((c) => smoothLine(surface, c, interval, L, hard));
  }
  function smoothLine(S, c, interval, L, hard) {
    const { X, Y, Z: Z2, ox, oy } = S;
    let V = c.pts.map((p) => ({ x: p.x - ox, y: p.y - oy, e: p.e }));
    const sameEdge = (p, q) => p.e[0] === q.e[0] && p.e[1] === q.e[1] || p.e[0] === q.e[1] && p.e[1] === q.e[0];
    const loop = c.closed && V.length > 3 && sameEdge(V[0], V[V.length - 1]);
    if (loop) V = V.slice(0, -1);
    const n = V.length;
    if (n < 3) return { z: c.z, pts: c.pts.map((p) => ({ x: p.x, y: p.y })), closed: c.closed };
    const at = (i) => loop ? V[(i % n + n) % n] : V[i];
    const isHard = (p) => hard.has(p.e[0] < p.e[1] ? p.e[0] + "_" + p.e[1] : p.e[1] + "_" + p.e[0]);
    const tan = new Array(n).fill(null);
    for (let i = 0; i < n; i++) {
      if (!loop && (i === 0 || i === n - 1)) continue;
      const p = at(i);
      if (isHard(p)) continue;
      const a = at(i - 1), b = at(i + 1);
      const ux = p.x - a.x, uy = p.y - a.y, vx = b.x - p.x, vy = b.y - p.y;
      const du = Math.hypot(ux, uy), dv = Math.hypot(vx, vy);
      if (!(du > 0) || !(dv > 0)) continue;
      const tx = ux / du * dv + vx / dv * du, ty = uy / du * dv + vy / dv * du, tl = Math.hypot(tx, ty);
      if (tl > 1e-12 * (du + dv)) tan[i] = [tx / tl, ty / tl];
    }
    const out = [{ x: V[0].x + ox, y: V[0].y + oy }];
    const pieces = loop ? n : n - 1;
    for (let i = 0; i < pieces; i++) {
      const p0 = at(i), p1 = at(i + 1);
      const tri = triangleOf(p0.e, p1.e);
      const len2 = Math.hypot(p1.x - p0.x, p1.y - p0.y);
      let c1 = null, c2 = null;
      if (tri && len2 > 0) {
        const t0 = tan[i], t1 = tan[(i + 1) % n];
        const ok = bary(X, Y, Z2, tri, c.z, L.band * interval);
        if (t0) c1 = handle(p0, t0[0], t0[1], L.handle * len2, ok);
        if (t1) c2 = handle(p1, -t1[0], -t1[1], L.handle * len2, ok);
      }
      if (!c1 && !c2) {
        out.push({ x: p1.x + ox, y: p1.y + oy });
        continue;
      }
      const a = c1 || p0, b = c2 || p1;
      const turn = angle(a.x - p0.x, a.y - p0.y, b.x - a.x, b.y - a.y, p1.x - p0.x, p1.y - p0.y) + angle(b.x - a.x, b.y - a.y, p1.x - b.x, p1.y - b.y, p1.x - p0.x, p1.y - p0.y);
      const seg = Math.max(1, Math.min(MAX_SEG, Math.ceil(turn / TURN)));
      for (let k = 1; k < seg; k++) {
        const t2 = k / seg, m = 1 - t2, w0 = m * m * m, w1 = 3 * m * m * t2, w2 = 3 * m * t2 * t2, w3 = t2 * t2 * t2;
        out.push({ x: w0 * p0.x + w1 * a.x + w2 * b.x + w3 * p1.x + ox, y: w0 * p0.y + w1 * a.y + w2 * b.y + w3 * p1.y + oy });
      }
      out.push({ x: p1.x + ox, y: p1.y + oy });
    }
    if (!loop && c.closed) {
    }
    return { z: c.z, pts: out, closed: c.closed };
  }
  function triangleOf(e0, e1) {
    const s = [e0[0], e0[1]];
    for (const v2 of e1) if (!s.includes(v2)) s.push(v2);
    return s.length === 3 ? s : null;
  }
  function bary(X, Y, Z2, [a, b, c], level2, dz) {
    const d = (Y[b] - Y[c]) * (X[a] - X[c]) + (X[c] - X[b]) * (Y[a] - Y[c]);
    if (d === 0) return () => false;
    return (x, y) => {
      const w1 = ((Y[b] - Y[c]) * (x - X[c]) + (X[c] - X[b]) * (y - Y[c])) / d;
      const w2 = ((Y[c] - Y[a]) * (x - X[c]) + (X[a] - X[c]) * (y - Y[c])) / d;
      const w3 = 1 - w1 - w2;
      if (!(w1 >= INSIDE && w2 >= INSIDE && w3 >= INSIDE)) return false;
      return Math.abs(w1 * Z2[a] + w2 * Z2[b] + w3 * Z2[c] - level2) <= dz;
    };
  }
  function handle(p, dx, dy, len2, ok) {
    for (const s of SHRINK) {
      if (s === 0) return null;
      const x = p.x + dx * len2 * s, y = p.y + dy * len2 * s;
      if (ok(x, y)) return { x, y };
    }
    return null;
  }
  function angle(ax, ay, bx, by, fx, fy) {
    if (ax === 0 && ay === 0) {
      ax = fx;
      ay = fy;
    }
    if (bx === 0 && by === 0) {
      bx = fx;
      by = fy;
    }
    const la = Math.hypot(ax, ay), lb = Math.hypot(bx, by);
    if (!(la > 0) || !(lb > 0)) return 0;
    return Math.abs(Math.atan2(ax * by - ay * bx, ax * bx + ay * by));
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/survey.js
  var fin24 = Number.isFinite;
  var METRES = { m: 1, ft: 1200 / 3937 };
  var PREFIX = "(?:ELEV(?:ATION)?|EL|RL|FFL|FGL|NGL|LEVEL|LVL|Z|H|GL|FL|TW|BW|TOP|INV|FG|EG|COTA|ALT)";
  function plainText(raw) {
    return String(raw != null ? raw : "").replace(/\\[Pp]/g, " ").replace(/\\~/g, " ").replace(/\\[fFcCHWQTAa][^;\\]{0,80};/g, "").replace(/\\[LlOoKk]/g, "").replace(/%%[dDpPcC]/g, "").replace(/%%u|%%o/gi, "").replace(/[{}]/g, "").replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim().slice(0, 200);
  }
  function levelFromText(raw, { minDecimals = 1 } = {}) {
    const s = plainText(raw);
    if (!s || s.length > 40) return null;
    const re = new RegExp("^(?:(" + PREFIX + ")\\s*[.:=]?\\s*)?([+\\-\u2212]?)\\s*(\\d{1,7})(?:[.,](\\d{1,6}))?\\s*(?:m|ft|'|\u2019)?$", "i");
    const m = re.exec(s);
    if (!m) return null;
    const dec = m[4] || "";
    if (!m[1] && dec.length < minDecimals) return null;
    const v2 = Number(m[3] + (dec ? "." + dec : "")) * (m[2] === "-" || m[2] === "\u2212" ? -1 : 1);
    return fin24(v2) ? v2 : null;
  }

  // vendor/civilcraft/host-survey.js
  var D2R4 = Math.PI / 180;
  var host_survey_default = {
    traverse({ text, mode, start, backsight = 0, close = null }) {
      const p = parseTraverse(text, mode);
      if (!p.legs.length) return { ok: false, problems: p.errors.map((e) => `${e.line}: ${e.msg}`) };
      const r = runTraverse({ start: xy2(start), mode, backsight, legs: p.legs, close: close ? xy2(close) : "loop", closingAngle: p.closingAngle });
      return { ok: true, stations: r.stations, angular: r.angular, linear: r.linear, length: r.length, precision: Number.isFinite(r.precision) ? r.precision : null, problems: [...p.errors.map((e) => `${e.line}: ${e.msg}`), ...r.problems] };
    },
    /** A field book: its points, and the adjustment of those seen more than once. */
    fieldbook({ text, angle: angle2 = "deg", adjust = true, sdDir = 5, sdDist = 5e-3 }) {
      const job = readCollector(text, { angle: angle2 }), got = jobPoints(job);
      let adj = null;
      if (adjust && job.setups.length) {
        const q = toObservations(job, { sdDir: sdDir / 3600 * D2R4, sdDist });
        if (q.obs.length > 2 * q.free.length) {
          const r = adjustNetwork(Object.values(q.points).some((p) => p.fixed) ? q.points : minimalConstraints(q.points, q.obs), q.obs);
          adj = { points: Object.fromEntries(Object.entries(r.points).map(([id, p]) => [id, { x: p.x, y: p.y, fixed: !!p.fixed }])), sigma0: r.sigma0, dof: r.dof, chi2: r.chi2, ellipses: r.ellipses || {}, converged: r.converged, obs: r.obs.map((o) => {
            var _a, _b;
            return { type: o.type, from: (_a = o.from) != null ? _a : o.at, to: (_b = o.to) != null ? _b : o.fore, value: o.value, v: o.v, w: o.w, flag: !!o.flag };
          }) };
        }
      }
      return { format: job.format, setups: job.setups.length, points: got.points, stored: got.stored, reduced: got.reduced, checks: got.checks, codes: got.problems.map((p) => {
        var _a, _b;
        return [p.code || "", (_b = (_a = p.station) != null ? _a : p.line) != null ? _b : ""];
      }), adjusted: adj };
    },
    levelling({ heights: heights2, obs }) {
      return adjustLevels(heights2, obs);
    },
    /** Points measured against a surface, a road or a network of pipes. */
    asbuilt({ key, points, tolV, tolH, road = null, net = null, reach = 1e9 }) {
      const P4 = points.map((p) => ({ n: p[0], x: p[1], y: p[2], z: p[3] }));
      if (net) return checkDrain(net, P4, { reach, endReach: reach, tolInv: tolV, tolH, tolFall: tolV });
      if (road) {
        const pr = buildProfile(road.pvis || []);
        return checkString(alignmentOf(road), P4, { level: (s2) => pr.elevationAt(s2), tolH, tolV, reach });
      }
      const s = grounds.get(key);
      return checkSurface(P4, { elevation: (x, y) => s.elevationAt(x, y, 1e-6), tolV });
    },
    /** Points by calculation; angles in degrees, azimuths clockwise from north. */
    cogo({ how, a, b = null, az = 0, az2 = 0, d = 0, d2 = 0, angle: angle2 = 0, side = "right", count: count2 = null, spacing = null, road = null, sta = 0, to = 0, step = 20, off = 0 }) {
      const th = (v2) => (90 - v2) * D2R4, A = a && __spreadValues({ x: a[0], y: a[1] }, a[2] !== null && a[2] !== void 0 ? { z: a[2] } : {}), B2 = b && __spreadValues({ x: b[0], y: b[1] }, b[2] !== null && b[2] !== void 0 ? { z: b[2] } : {});
      const many = (r) => r.ok ? { ok: true, points: (r.points || r.rows || [r]).map((p) => {
        var _a;
        return [p.x, p.y, (_a = p.z) != null ? _a : null];
      }) } : { ok: false, why: r.why || "" };
      if (how === "polar") return many(polar(A, th(az), d) && { ok: true, points: [polar(A, th(az), d)] });
      if (how === "turned") return many({ ok: true, points: [polar(A, turned(Math.atan2(B2.y - A.y, B2.x - A.x), angle2, side), d)] });
      if (how === "directions") return many(bearingBearing(A, th(az), B2, th(az2)));
      if (how === "distances") return many(distanceDistance(A, d, B2, d2));
      if (how === "direction-distance") return many(bearingDistance(A, th(az), B2, d2));
      if (how === "station") return many(stationOffsetPoint(alignmentOf(road), sta, off));
      if (how === "along") return many(atInterval(alignmentOf(road), sta, to, step, off));
      return many(between2(A, B2, { count: count2, spacing }));
    },
    bearing({ text }) {
      const th = parseBearing(text);
      return th === null || th === void 0 ? null : 90 - th / D2R4;
    },
    /** A surface through scattered points by a method, as a grid of triangles. */
    gridded({ points, opts }) {
      const r = gridSurface(points.map(P3), opts);
      return r.error ? { ok: false, error: r.error } : { ok: true, pts: r.pts.map((p) => Array.isArray(p) ? p : [p.x, p.y, p.z]), tris: r.faces, residuals: r.residuals, step: r.step, notes: r.notes };
    },
    /** Contour lines as curves that never cross, on the ground: { level (the number of the line), pts }. */
    contoursOf({ pts, tris, step, base, smooth }) {
      const s = faces(pts, tris);
      return smoothContours(s, step, { level: smooth, base }).map((c) => ({ level: Math.round((c.z - base) / step), pts: [...c.pts, ...c.closed ? [c.pts[0]] : []].map((p) => {
        var _a;
        return [p.x, p.y, (_a = s.elevationAt(p.x, p.y, 1e-4)) != null ? _a : c.z];
      }) }));
    },
    /** What a deed says of a parcel. */
    deed({ name, pts, pob = null }) {
      return legalDescription({ name, pts: pts.map((p) => __spreadValues({ x: p[0], y: p[1] }, p[2] ? { b: p[2] } : {})) }, { units: U, pob });
    },
    levelsOf({ texts }) {
      return texts.map((s) => levelFromText(s, {}));
    }
  };

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/parking-tables.js
  var parking_tables_default = {
    "format": "cadcraft-parking-tables",
    "version": 1,
    "note": "Reference values for the parking layout tool. The accessible-space numbers are the 2010 ADA Standards for Accessible Design as the session remembered them; the stall and aisle values are typical design values from parking design guides. NOTHING HERE WAS CHECKED AGAINST THE PRINTED SOURCE: every table carries verified:false until a person reads it against the standard and local code. Local code and the owner of the lot decide; the person can overwrite every number in the tool.",
    "units": "feet and inches as the sources print them; the tool converts for a metric project",
    "regions": {
      "us": {
        "name": "United States (ADA 2010 for accessible spaces; typical design values for stalls)",
        "accessible": {
          "source": "2010 ADA Standards for Accessible Design, section 208.2 Table 208.2 (number of accessible spaces), 208.2.4 (van spaces), 502.2 (space width), 502.3 (access aisle), 502.4 (floor slope), 208.3.1 (route to an entrance); U.S. Department of Justice, 28 CFR part 36, Appendix D",
          "verified": false,
          "total": [[25, 1], [50, 2], [75, 3], [100, 4], [150, 5], [200, 6], [300, 7], [400, 8], [500, 9]],
          "over500": { "to": 1e3, "percent": 2, "rule": "2 percent of the total, rounded up" },
          "over1000": { "base": 20, "per": 100, "rule": "20, plus 1 for each 100, or fraction thereof, over 1000" },
          "vanOneIn": 6,
          "carWidthIn": 96,
          "vanWidthIn": 132,
          "vanWidthNarrowIn": 96,
          "aisleWidthIn": 60,
          "aisleWidthVanNarrowIn": 96,
          "maxSlope": 0.0208333,
          "maxSlopeText": "1:48 in any direction (502.4)"
        },
        "stall": {
          "source": "Typical design values (for example the stall and aisle dimensions tabulated in ITE and Urban Land Institute parking design guides); local zoning sets the real minimums",
          "verified": false,
          "wFt": 9,
          "lFt": 18,
          "parallelWFt": 8,
          "parallelLFt": 22
        },
        "aisle": {
          "source": "Typical design values, same as the stall row above; one-way aisles for angled stalls",
          "verified": false,
          "ftByAngle": { "90": { "one": 22, "two": 24 }, "75": { "one": 20, "two": 24 }, "60": { "one": 18, "two": 22 }, "45": { "one": 13, "two": 22 }, "30": { "one": 12, "two": 20 }, "0": { "one": 12, "two": 20 } }
        }
      },
      "custom": {
        "name": "Custom (the person enters the accessible count rule and every dimension)",
        "accessible": { "source": "the person's own code", "verified": false, "percent": 5, "min": 1, "vanOneIn": 6, "carWidthIn": 96, "vanWidthIn": 132, "vanWidthNarrowIn": 96, "aisleWidthIn": 60, "aisleWidthVanNarrowIn": 96, "maxSlope": 0.0208333, "maxSlopeText": "set by the person" },
        "stall": { "source": "the person's own code", "verified": false, "wFt": 9, "lFt": 18, "parallelWFt": 8, "parallelLFt": 22 },
        "aisle": { "source": "the person's own code", "verified": false, "ftByAngle": { "90": { "one": 22, "two": 24 }, "75": { "one": 20, "two": 24 }, "60": { "one": 18, "two": 22 }, "45": { "one": 13, "two": 22 }, "30": { "one": 12, "two": 20 }, "0": { "one": 12, "two": 20 } } }
      }
    }
  };

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/parking-regions.js
  var READ = "2026-12-02";
  var SURREY = { source: "Surrey County Council, Healthy Streets for Surrey, section 10.4 Parking space dimensions", url: "https://www.surreycc.gov.uk/land-planning-and-development/healthy-streets/requirements-and-guidance/section?id=10.4" };
  var BUCKS = { source: "Buckinghamshire Council, Parking guidance for new developments, Blue Badge parking, Table 13 (district standards and DfT Traffic Advisory Leaflet 5/95)", url: "https://www.buckinghamshire.gov.uk/planning-and-building-control/planning-policy/local-planning-guidance/parking-guidance-for-new-developments/blue-badge-parking" };
  var CITE_SURREY = { source: SURREY.source, url: SURREY.url, read: READ };
  var CITE_BUCKS = { source: BUCKS.source, url: BUCKS.url, read: READ };
  var REGIONS = {
    uk: {
      name: "United Kingdom",
      source: "Manual for Streets 2 and BS 8300 (accessible bays), local parking standards: read the edition you design to",
      read: false,
      stall: { w: 2.4, l: 4.8, parallelW: 2, parallelL: 6 },
      aisle: { one: 3.6, two: 6 },
      accessibleStall: { w: 3.6, l: 5, aisleW: 0 },
      accessibleCount: null,
      // 0.13 FX.720: the accessible length 4.8 became 5.0 (Surrey's echelon figure; Buckinghamshire's off-street figure is 5.1); the width stays the generic 3.6
      cited: [__spreadProps(__spreadValues({ field: "accessibleStall.l", value: 5 }, CITE_SURREY), { note: "the echelon figure; the generic UK table is otherwise not read" })]
    },
    "uk-surrey": {
      name: "United Kingdom (Surrey County Council)",
      source: SURREY.source,
      read: false,
      // read: false stays at region level because the aisle widths are NOT cited (Surrey sets none); the cited fields are listed in `cited`
      stall: { w: 2.4, l: 4.8, parallelW: 2, parallelL: 6 },
      aisle: { one: 3.6, two: 6 },
      accessibleStall: { w: 2.8, l: 4.8, aisleW: 1.2 },
      accessibleCount: null,
      extra: { nextToObstruction: 0.5, echelon: { w: 2.4, l: 4.8, accessible: { w: 3.6, l: 5 } }, parallelAccessible: { w: 2.7, l: 6.6, preferredW: 3.6 }, curtilage: { w: 2.6, l: 4.8, accessible: { w: 3.6, l: 4.8 } } },
      cited: [
        __spreadValues({ field: "stall.w", value: 2.4 }, CITE_SURREY),
        __spreadValues({ field: "stall.l", value: 4.8 }, CITE_SURREY),
        __spreadValues({ field: "stall.parallelW", value: 2 }, CITE_SURREY),
        __spreadValues({ field: "stall.parallelL", value: 6 }, CITE_SURREY),
        __spreadValues({ field: "accessibleStall.w", value: 2.8 }, CITE_SURREY),
        __spreadValues({ field: "accessibleStall.l", value: 4.8 }, CITE_SURREY),
        __spreadProps(__spreadValues({ field: "accessibleStall.aisleW", value: 1.2 }, CITE_SURREY), { note: "between two disabled bays" }),
        __spreadProps(__spreadValues({ field: "extra.nextToObstruction", value: 0.5 }, CITE_SURREY), { note: "added to a bay next to a wall, fence, hedge or tree" }),
        __spreadValues({ field: "extra.echelon", value: "2.4 x 4.8; disabled 3.6 x 5.0" }, CITE_SURREY),
        __spreadValues({ field: "extra.parallelAccessible", value: "2.7 x 6.6 minimum, 3.6 x 6.6 preferred" }, CITE_SURREY),
        __spreadValues({ field: "extra.curtilage", value: "2.6 x 4.8; disabled 3.6 x 4.8" }, CITE_SURREY)
      ]
    },
    "uk-bucks": {
      name: "United Kingdom (Buckinghamshire Council, accessible bays)",
      source: BUCKS.source,
      read: false,
      // accessible bays only; the standard bay is taken from `uk` (not read): the page that holds Buckinghamshire's standard bays returned 404 on 2026-12-02
      stall: { w: 2.4, l: 4.8, parallelW: 2, parallelL: 6 },
      aisle: { one: 3.6, two: 6 },
      accessibleStall: { w: 3.8, l: 5.1, aisleW: 0 },
      accessibleCount: null,
      extra: { offStreetParallel: { w: 3.8, l: 6.6 }, onStreetAngled: { w: 3.3, l: 5.1 }, onStreetParallel: { w: 3, l: 6.6, ifFootwayNotReachable: 3.3 }, sharedZone: 1.2 },
      cited: [
        __spreadProps(__spreadValues({ field: "accessibleStall.w", value: 3.8 }, CITE_BUCKS), { note: "off-street, adjacent; 1.2 m may be shared between two" }),
        __spreadProps(__spreadValues({ field: "accessibleStall.l", value: 5.1 }, CITE_BUCKS), { note: "off-street, adjacent" }),
        __spreadValues({ field: "extra.offStreetParallel", value: "3.8 x 6.6" }, CITE_BUCKS),
        __spreadValues({ field: "extra.onStreetAngled", value: "3.3 x 5.1" }, CITE_BUCKS),
        __spreadValues({ field: "extra.onStreetParallel", value: "3.0 x 6.6 (3.3 if the footway cannot be reached)" }, CITE_BUCKS)
      ]
    },
    au: {
      name: "Australia and New Zealand",
      source: "AS/NZS 2890.1 (off-street parking) and AS/NZS 2890.6 (accessible parking): read the edition you design to",
      read: false,
      stall: { w: 2.4, l: 5.4, parallelW: 2.3, parallelL: 6.7 },
      aisle: { one: 5.8, two: 5.8 },
      accessibleStall: { w: 2.4, l: 5.4, aisleW: 2.4 },
      accessibleCount: null
    },
    eu: {
      name: "Continental Europe (generic)",
      source: "The national garage or parking regulation of the country (for example the German EAR / Garagenverordnung): read the one that applies",
      read: false,
      stall: { w: 2.5, l: 5, parallelW: 2, parallelL: 6 },
      aisle: { one: 4, two: 6 },
      accessibleStall: { w: 3.5, l: 5, aisleW: 0 },
      accessibleCount: null
    }
  };
  var IDS2 = Object.keys(REGIONS);

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/parking.js
  var ANGLES = [90, 75, 60, 45, 30, 0];
  var FT3 = 0.3048;
  var EPS4 = 1e-9;
  var fin25 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var r3 = (v2) => Math.round(v2 * 1e3) / 1e3;
  var rad = (d) => d * Math.PI / 180;
  var conv = (ft, units) => units === "m" ? Math.round(ft * FT3 * 20) / 20 : ft;
  var REGION_IDS = ["us", "custom", ...IDS2];
  var FT_PER_M = 1 / 0.3048;
  var ftOf = (m) => Math.round(m * FT_PER_M * 1e3) / 1e3;
  var otherCache = {};
  function otherRegion(id) {
    if (otherCache[id]) return otherCache[id];
    const R2 = REGIONS[id], st = R2.stall, row = { one: ftOf(R2.aisle.one), two: ftOf(R2.aisle.two) };
    const base = parking_tables_default.regions.custom;
    return otherCache[id] = {
      name: R2.name,
      unread: true,
      source: R2.source,
      accessible: __spreadProps(__spreadValues({}, base.accessible), { source: R2.source, verified: false, percent: 0, min: 0, carWidthIn: R2.accessibleStall ? Math.round(R2.accessibleStall.w * FT_PER_M * 12) : base.accessible.carWidthIn, vanWidthIn: R2.accessibleStall ? Math.round(R2.accessibleStall.w * FT_PER_M * 12) : base.accessible.vanWidthIn, vanWidthNarrowIn: R2.accessibleStall ? Math.round(R2.accessibleStall.w * FT_PER_M * 12) : base.accessible.vanWidthNarrowIn, aisleWidthIn: R2.accessibleStall ? Math.round(R2.accessibleStall.aisleW * FT_PER_M * 12) : 0, aisleWidthVanNarrowIn: R2.accessibleStall ? Math.round(R2.accessibleStall.aisleW * FT_PER_M * 12) : 0 }),
      stall: { source: R2.source, verified: false, wFt: ftOf(st.w), lFt: ftOf(st.l), parallelWFt: ftOf(st.parallelW), parallelLFt: ftOf(st.parallelL) },
      aisle: { source: R2.source, verified: false, ftByAngle: Object.fromEntries(ANGLES.map((a) => [String(a), row])) }
    };
  }
  function regionOf(region) {
    return REGIONS[region] ? otherRegion(region) : parking_tables_default.regions[region] || parking_tables_default.regions.us;
  }
  function defaults2(units = "ft", { region = "us", angle: angle2 = 90, traffic = null } = {}) {
    const R2 = regionOf(region), a = ANGLES.includes(angle2) ? angle2 : 90;
    const tr = traffic || (a === 90 ? "two" : "one"), row = R2.aisle.ftByAngle[String(a)];
    const wFt = a === 0 ? R2.stall.parallelWFt : R2.stall.wFt, lFt = a === 0 ? R2.stall.parallelLFt : R2.stall.lFt;
    return {
      angle: a,
      traffic: tr,
      stallW: conv(wFt, units),
      stallL: conv(lFt, units),
      aisleW: conv(tr === "two" ? row.two : row.one, units),
      islandW: conv(6, units),
      maxRun: 10,
      endIslands: true,
      fallPct: 1.5,
      drainSpacing: conv(100, units),
      setback: 0
    };
  }
  function accessibleCount(total, region = "us", custom = null) {
    if (!(total > 0)) return 0;
    const A = regionOf(region).accessible;
    if (region === "custom" || !A.total) {
      const c = __spreadValues(__spreadValues({}, A), custom || {});
      return Math.max(c.min || 0, Math.ceil(total * (c.percent || 0) / 100));
    }
    for (const [upTo, n] of A.total) if (total <= upTo) return n;
    if (total <= A.over500.to) return Math.ceil(total * A.over500.percent / 100);
    return A.over1000.base + Math.ceil((total - 1e3) / A.over1000.per);
  }
  var vanCount = (n, region = "us") => n > 0 ? Math.ceil(n / regionOf(region).accessible.vanOneIn) : 0;
  var area2 = (P4) => {
    let a = 0;
    for (let i = 0, j = P4.length - 1; i < P4.length; j = i++) a += (P4[j].x + P4[i].x) * (P4[j].y - P4[i].y);
    return -a / 2;
  };
  var polyArea5 = (P4) => Math.abs(area2(P4));
  var pointIn = (x, y, P4) => pointInPolygon(x, y, P4);
  function segCross5(a, b, c, d) {
    const d1x = b.x - a.x, d1y = b.y - a.y, d2x = d.x - c.x, d2y = d.y - c.y, den = d1x * d2y - d1y * d2x;
    if (Math.abs(den) < EPS4) return false;
    const t2 = ((c.x - a.x) * d2y - (c.y - a.y) * d2x) / den, u4 = ((c.x - a.x) * d1y - (c.y - a.y) * d1x) / den;
    return t2 > 1e-7 && t2 < 1 - 1e-7 && u4 > 1e-7 && u4 < 1 - 1e-7;
  }
  function distSeg(p, a, b) {
    const dx = b.x - a.x, dy = b.y - a.y, l2 = dx * dx + dy * dy;
    const t2 = l2 < EPS4 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l2));
    return Math.hypot(p.x - (a.x + t2 * dx), p.y - (a.y + t2 * dy));
  }
  var centroid = (P4) => ({ x: P4.reduce((s, p) => s + p.x, 0) / P4.length, y: P4.reduce((s, p) => s + p.y, 0) / P4.length });
  var shrink = (P4, f = 0.999) => {
    const c = centroid(P4);
    return P4.map((p) => ({ x: c.x + (p.x - c.x) * f, y: c.y + (p.y - c.y) * f }));
  };
  var toFrame = (p, ph) => ({ x: p.x * Math.cos(ph) + p.y * Math.sin(ph), y: -p.x * Math.sin(ph) + p.y * Math.cos(ph) });
  var fromFrame = (p, ph) => ({ x: p.x * Math.cos(ph) - p.y * Math.sin(ph), y: p.x * Math.sin(ph) + p.y * Math.cos(ph) });
  function fits(Q, B2, holes, setback) {
    const q = shrink(Q);
    for (const p of q) if (!pointIn(p.x, p.y, B2)) return false;
    for (let i = 0; i < B2.length; i++) {
      const a = B2[i], b = B2[(i + 1) % B2.length];
      for (let k = 0; k < 4; k++) if (segCross5(a, b, q[k], q[(k + 1) % 4])) return false;
      if (pointIn(a.x, a.y, q)) return false;
      if (setback > 0) {
        for (const p of Q) if (distSeg(p, a, b) < setback - 1e-9) return false;
        for (let k = 0; k < 4; k++) if (distSeg(a, Q[k], Q[(k + 1) % 4]) < setback - 1e-9) return false;
      }
    }
    for (const H of holes) {
      for (const p of H) if (pointIn(p.x, p.y, q)) return false;
      for (const p of q) if (pointIn(p.x, p.y, H)) return false;
      for (let i = 0; i < H.length; i++) for (let k = 0; k < 4; k++) if (segCross5(H[i], H[(i + 1) % H.length], q[k], q[(k + 1) % 4])) return false;
    }
    return true;
  }
  function geom(o) {
    const a = o.angle, s = Math.sin(rad(a)), c = Math.cos(rad(a));
    if (a === 0) return { pitch: o.stallL, D: o.stallW, shear: 0 };
    if (a === 90) return { pitch: o.stallW, D: o.stallL, shear: 0 };
    return { pitch: o.stallW / s, D: o.stallL * s + o.stallW * c, shear: (o.stallL * s + o.stallW * c) / Math.tan(rad(a)) };
  }
  var stallPoly = (u0, va, g, dir) => [{ x: u0, y: va }, { x: u0 + g.pitch, y: va }, { x: u0 + g.pitch + g.shear, y: va + dir * g.D }, { x: u0 + g.shear, y: va + dir * g.D }];
  function place2(B2, holes, g, o, vStart, uStart, bb2) {
    const A = o.aisleW, H = 2 * g.D + A, bands = [];
    const colsFor = (kind, v02) => {
      const cols = [];
      let n = 0;
      const lowerVa = kind === "double" ? v02 + g.D : kind === "singleTop" ? v02 + g.D : null;
      const upperVa = kind === "double" ? v02 + g.D + A : kind === "singleBottom" ? v02 + A : null;
      const aLo = kind === "double" ? v02 + g.D : kind === "singleTop" ? v02 + g.D : v02, aHi = aLo + A;
      for (let c = 0, u0 = uStart; u0 < bb2.maxU + g.pitch; c++, u0 += g.pitch) {
        const cell = [{ x: u0, y: aLo }, { x: u0 + g.pitch, y: aLo }, { x: u0 + g.pitch, y: aHi }, { x: u0, y: aHi }];
        if (u0 + g.pitch < bb2.minU - g.shear - g.pitch) continue;
        const lower = lowerVa !== null ? stallPoly(u0, lowerVa, g, -1) : null, upper = upperVa !== null ? stallPoly(u0, upperVa, g, 1) : null;
        const lo = lower && fits(lower, B2, holes, o.setback), up = upper && fits(upper, B2, holes, o.setback);
        if (!lo && !up) continue;
        if (!fits(cell, B2, holes, 0)) continue;
        cols.push({ c, u0, aisle: cell, lower: lo ? lower : null, upper: up ? upper : null });
        n += (lo ? 1 : 0) + (up ? 1 : 0);
      }
      return { kind, v0: v02, aLo, aHi, cols, n };
    };
    let v0 = vStart, top = null, bottom = null;
    while (v0 < bb2.maxV) {
      const b = colsFor("double", v0);
      if (b.n) {
        bands.push(b);
        top = v0 + H;
        bottom != null ? bottom : bottom = v0;
      }
      v0 += H;
    }
    if (bands.length) {
      const sb = colsFor("singleBottom", bottom - g.D - A);
      if (sb.n) bands.unshift(sb);
      const st = colsFor("singleTop", top);
      if (st.n) bands.push(st);
    }
    return { bands, count: bands.reduce((s, b) => s + b.n, 0) };
  }
  function candidateAngles(B2) {
    const e = [];
    for (let i = 0; i < B2.length; i++) {
      const a = B2[i], b = B2[(i + 1) % B2.length], l = Math.hypot(b.x - a.x, b.y - a.y);
      if (l > EPS4) e.push({ l, d: (Math.atan2(b.y - a.y, b.x - a.x) * 180 / Math.PI % 180 + 180) % 180 });
    }
    e.sort((x, y) => y.l - x.l);
    const out = [];
    for (const k of e) if (!out.some((d) => Math.abs(d - k.d) < 1 || Math.abs(Math.abs(d - k.d) - 180) < 1)) out.push(k.d);
    if (!out.length) out.push(0);
    return out.slice(0, 8);
  }
  function layout2(boundary, opts = {}) {
    var _a;
    const units = opts.units === "m" ? "m" : "ft", region = REGION_IDS.includes(opts.region) ? opts.region : "us";
    const d = defaults2(units, { region, angle: ANGLES.includes(opts.angle) ? opts.angle : 90, traffic: opts.traffic });
    const o = __spreadProps(__spreadValues(__spreadValues({}, d), Object.fromEntries(Object.entries(opts).filter(([, v2]) => v2 !== void 0 && v2 !== null))), { units, region });
    if (!ANGLES.includes(o.angle)) o.angle = 90;
    const out = {
      stalls: [],
      aisles: [],
      accessAisles: [],
      islands: [],
      counts: { total: 0, standard: 0, accessible: 0, van: 0, accessAisles: 0, islands: 0, required: 0 },
      area: { lot: 0, stalls: 0, aisles: 0, islands: 0, perStall: null },
      orientation: null,
      angle: o.angle,
      region,
      problems: [],
      notes: [],
      tables: { region, verified: false, unread: !!regionOf(region).unread }
    };
    const B2 = (boundary || []).filter((p) => p && fin25(p.x) && fin25(p.y)).map((p) => ({ x: p.x, y: p.y }));
    if (B2.length < 3 || polyArea5(B2) < EPS4) {
      out.problems.push({ code: "boundary" });
      return out;
    }
    out.area.lot = polyArea5(B2);
    const g = geom(o);
    if (!(g.pitch > 0 && g.D > 0 && o.aisleW > 0)) {
      out.problems.push({ code: "dims" });
      return out;
    }
    if (o.angle !== 90 && o.angle !== 0 && o.traffic === "two" && o.aisleW < defaults2(units, { region, angle: o.angle, traffic: "two" }).aisleW - 1e-9) out.notes.push({ code: "twoway.narrow" });
    const holesW = (o.holes || []).filter((h) => Array.isArray(h) && h.length >= 3);
    const cands = fin25(o.orientation) ? [(o.orientation % 180 + 180) % 180] : candidateAngles(B2);
    let best = null;
    for (const deg of cands) {
      const ph2 = rad(deg), Bf = B2.map((p) => toFrame(p, ph2)), Hf = holesW.map((h) => h.map((p) => toFrame(p, ph2)));
      const bb2 = { minU: Math.min(...Bf.map((p) => p.x)), maxU: Math.max(...Bf.map((p) => p.x)), minV: Math.min(...Bf.map((p) => p.y)), maxV: Math.max(...Bf.map((p) => p.y)) };
      const H = 2 * g.D + o.aisleW;
      for (let kv = 0; kv < 4; kv++) for (let ku = 0; ku < 3; ku++) {
        const r = place2(Bf, Hf, g, o, bb2.minV - H + kv * H / 4, bb2.minU - g.pitch + ku * g.pitch / 3, bb2);
        if (!best || r.count > best.count) best = __spreadProps(__spreadValues({}, r), { deg, ph: ph2, Bf, Hf });
      }
    }
    if (!best || !best.count) {
      out.problems.push({ code: "nofit" });
      out.orientation = (_a = best == null ? void 0 : best.deg) != null ? _a : 0;
      return out;
    }
    out.orientation = r3(best.deg);
    const { ph } = best, W = (poly) => poly.map((p) => {
      const q = fromFrame(p, ph);
      return { x: q.x, y: q.y };
    });
    const rows = /* @__PURE__ */ new Map();
    best.bands.forEach((b, bi) => {
      for (const c of b.cols) {
        if (c.lower) (rows.get(bi + ":l") || rows.set(bi + ":l", []).get(bi + ":l")).push({ c: c.c, poly: c.lower, band: bi, side: "l" });
        if (c.upper) (rows.get(bi + ":u") || rows.set(bi + ":u", []).get(bi + ":u")).push({ c: c.c, poly: c.upper, band: bi, side: "u" });
      }
    });
    const icols = Math.max(1, Math.ceil(o.islandW / g.pitch - 1e-9)), isl = [];
    const islandPoly = (run, side, b) => {
      const first = run[0], last = run[run.length - 1];
      const u0 = first.poly[0].x, u1 = last.poly[1].x, va = first.poly[0].y, vb = first.poly[3].y;
      return [{ x: u0, y: va }, { x: u1, y: va }, { x: u1 + g.shear, y: vb }, { x: u0 + g.shear, y: vb }];
    };
    for (const [key2, list2] of rows) {
      list2.sort((a, b) => a.c - b.c);
      const runs = [];
      for (const s of list2) {
        const r = runs.at(-1);
        if (r && s.c === r[r.length - 1].c + 1) r.push(s);
        else runs.push([s]);
      }
      for (const run of runs) {
        const mark = /* @__PURE__ */ new Set();
        if (o.endIslands && run.length >= icols * 2 + 2) {
          for (let k = 0; k < icols; k++) {
            mark.add(k);
            mark.add(run.length - 1 - k);
          }
        }
        if (o.maxRun > 0) {
          let n = 0;
          for (let k = 0; k < run.length; k++) {
            if (mark.has(k)) {
              n = 0;
              continue;
            }
            n++;
            if (n === o.maxRun && k + icols < run.length - (o.endIslands ? icols : 0) - 1) {
              for (let q = 1; q <= icols; q++) mark.add(k + q);
              k += icols;
              n = 0;
            }
          }
        }
        for (const k of [...mark]) run[k].island = true;
        let cur = [];
        const flush = () => {
          if (cur.length) {
            isl.push({ poly: islandPoly(cur, cur[0].side), cols: cur.length });
            cur = [];
          }
        };
        for (const s of run) {
          if (s.island) cur.push(s);
          else flush();
        }
        flush();
      }
    }
    let stalls = [];
    for (const list2 of rows.values()) for (const s of list2) if (!s.island) stalls.push(s);
    stalls.sort((a, b) => a.band - b.band || (a.side < b.side ? -1 : 1) || a.c - b.c);
    const ent = o.entrance && fin25(o.entrance.x) ? toFrame(o.entrance, ph) : toFrame(B2[0], ph);
    const key = (s) => s.band + s.side;
    const byRow = /* @__PURE__ */ new Map();
    for (const s of stalls) (byRow.get(key(s)) || byRow.set(key(s), /* @__PURE__ */ new Map()).get(key(s))).set(s.c, s);
    const dist5 = (s) => {
      const c = centroid(s.poly);
      return Math.hypot(c.x - ent.x, c.y - ent.y);
    };
    const order2 = [...stalls].sort((a, b) => dist5(a) - dist5(b));
    const N = stalls.length;
    const assign = (n) => {
      const used = /* @__PURE__ */ new Set(), groups = [], acc = [], aisles = [];
      let left = n;
      for (const s of stalls) {
        s.kind = "standard";
        delete s.aisle;
      }
      const free = (x) => x && !used.has(x) && !x.aisle;
      while (left > 0) {
        let done = false;
        for (const s of order2) {
          if (!free(s)) continue;
          const row = byRow.get(key(s)), n1 = row.get(s.c + 1), n2 = row.get(s.c + 2), p1 = row.get(s.c - 1);
          if (left >= 2 && free(n1) && free(n2)) {
            acc.push(s, n2);
            aisles.push(n1);
            used.add(s);
            used.add(n1);
            used.add(n2);
            left -= 2;
            done = true;
            break;
          }
          if (free(n1)) {
            acc.push(s);
            aisles.push(n1);
            used.add(s);
            used.add(n1);
            left -= 1;
            done = true;
            break;
          }
          if (free(p1)) {
            acc.push(s);
            aisles.push(p1);
            used.add(s);
            used.add(p1);
            left -= 1;
            done = true;
            break;
          }
        }
        if (!done) break;
      }
      for (const s of acc) s.kind = "accessible";
      for (const s of aisles) {
        s.aisle = true;
        s.kind = "aisle";
      }
      return { acc, aisles };
    };
    let need2 = fin25(o.accessible) && o.accessible >= 0 ? Math.floor(o.accessible) : accessibleCount(N, region, o.custom), picked = assign(need2);
    if (!(fin25(o.accessible) && o.accessible >= 0)) {
      for (let k = 0; k < 4; k++) {
        const total = N - picked.aisles.length, n2 = accessibleCount(total, region, o.custom);
        if (n2 === need2) break;
        need2 = n2;
        picked = assign(need2);
      }
    }
    const vans = vanCount(picked.acc.length, region);
    [...picked.acc].sort((a, b) => dist5(a) - dist5(b)).slice(0, vans).forEach((s) => {
      s.kind = "van";
    });
    out.counts.required = need2;
    let id = 1;
    for (const s of stalls) {
      if (s.aisle) {
        out.accessAisles.push({ poly: W(s.poly) });
        continue;
      }
      out.stalls.push({ id: "s" + id++, poly: W(s.poly), kind: s.kind, row: s.band + (s.side === "l" ? "a" : "b"), col: s.c });
    }
    for (const i of isl) out.islands.push({ poly: W(i.poly), area: polyArea5(i.poly), center: (() => {
      const c = centroid(i.poly), q = fromFrame(c, ph);
      return { x: q.x, y: q.y };
    })(), width: i.cols * g.pitch });
    best.bands.forEach((b, bi) => {
      let run = [];
      const flush = () => {
        if (run.length) {
          const u0 = run[0].aisle[0].x, u1 = run.at(-1).aisle[1].x;
          out.aisles.push({ band: bi, poly: W([{ x: u0, y: b.aLo }, { x: u1, y: b.aLo }, { x: u1, y: b.aHi }, { x: u0, y: b.aHi }]), from: fromFrame({ x: u0, y: (b.aLo + b.aHi) / 2 }, ph), to: fromFrame({ x: u1, y: (b.aLo + b.aHi) / 2 }, ph) });
          run = [];
        }
      };
      for (const c of b.cols) {
        if (run.length && c.c !== run.at(-1).c + 1) flush();
        run.push(c);
      }
      flush();
    });
    const cnt = out.counts;
    cnt.total = out.stalls.length;
    cnt.accessible = out.stalls.filter((s) => s.kind === "accessible" || s.kind === "van").length;
    cnt.van = out.stalls.filter((s) => s.kind === "van").length;
    cnt.standard = cnt.total - cnt.accessible;
    cnt.accessAisles = out.accessAisles.length;
    cnt.islands = out.islands.length;
    out.area.stalls = out.stalls.reduce((s, x) => s + polyArea5(x.poly), 0);
    out.area.aisles = out.aisles.reduce((s, x) => s + polyArea5(x.poly), 0);
    out.area.islands = out.islands.reduce((s, x) => s + x.area, 0);
    out.area.perStall = cnt.total ? out.area.lot / cnt.total : null;
    const A = regionOf(region).accessible, win = (ft) => ft * 12 / 12 * (units === "m" ? FT3 : 1), inch = (i) => i / 12 * (units === "m" ? FT3 : 1);
    if (cnt.accessible < cnt.required) out.problems.push({ code: "access.short", have: cnt.accessible, need: cnt.required });
    if (cnt.accessible) {
      if (o.stallW < inch(A.carWidthIn) - 1e-6) out.problems.push({ code: "access.width", have: o.stallW, need: inch(A.carWidthIn) });
      if (cnt.van && !(o.stallW >= inch(A.vanWidthIn) - 1e-6) && !(o.stallW >= inch(A.vanWidthNarrowIn) - 1e-6 && o.stallW >= inch(A.aisleWidthVanNarrowIn) - 1e-6)) out.problems.push({ code: "access.van", have: o.stallW });
      if (o.stallW < inch(A.aisleWidthIn) - 1e-6) out.problems.push({ code: "access.aisle", have: o.stallW, need: inch(A.aisleWidthIn) });
    }
    void win;
    return out;
  }
  function pickDrains(lay2, boundary, spacing) {
    const pts = [];
    for (const a of lay2.aisles) {
      const l = Math.hypot(a.to.x - a.from.x, a.to.y - a.from.y), n = Math.max(1, Math.ceil(l / (spacing / 2)));
      for (let k = 0; k <= n; k++) pts.push({ x: a.from.x + (a.to.x - a.from.x) * k / n, y: a.from.y + (a.to.y - a.from.y) * k / n });
    }
    if (!pts.length) {
      const c = centroid(boundary);
      return [{ x: c.x, y: c.y }];
    }
    const out = [];
    for (const p of pts) if (!out.some((q) => Math.hypot(q.x - p.x, q.y - p.y) < spacing)) out.push(p);
    return out;
  }
  function dishGrade(boundary, drains, { zAt: zAt2 = null, fallPct = 1.5, step = null, units = "ft", edgeTol = null, maxSpots = 2500, maxFallPct = null } = {}) {
    const res = { spots: [], z0: null, fallPct, cut: 0, fill: 0, edgeStep: 0, problems: [] };
    if (!drains.length || boundary.length < 3) {
      res.problems.push({ code: "nodrain" });
      return res;
    }
    const s = fallPct / 100, area5 = polyArea5(boundary), xs = boundary.map((p) => p.x), ys = boundary.map((p) => p.y);
    const st = Math.max(step || (units === "m" ? 3 : 10), Math.sqrt(area5 / maxSpots));
    const dmin = (x, y) => {
      let m = Infinity;
      for (const d of drains) m = Math.min(m, Math.hypot(x - d.x, y - d.y));
      return m;
    };
    const zg = (x, y) => {
      const z = zAt2 ? zAt2(x, y) : null;
      return fin25(z) ? z : null;
    };
    const pts = [];
    for (let x = Math.min(...xs) + st / 2; x <= Math.max(...xs); x += st) for (let y = Math.min(...ys) + st / 2; y <= Math.max(...ys); y += st) if (pointIn(x, y, boundary)) pts.push({ x, y });
    for (const d of drains) pts.push({ x: d.x, y: d.y });
    const cells = pts.map((p) => __spreadProps(__spreadValues({}, p), { g: zg(p.x, p.y), d: dmin(p.x, p.y) }));
    const known = cells.filter((c) => c.g !== null);
    if (!zAt2 || !known.length) res.problems.push({ code: "noground" });
    const meanD = cells.reduce((a, c) => a + c.d, 0) / cells.length, meanG = known.length ? known.reduce((a, c) => a + c.g, 0) / known.length : 0;
    const knownMeanD = known.length ? known.reduce((a, c) => a + c.d, 0) / known.length : meanD;
    res.z0 = meanG - s * knownMeanD;
    const cellA = st * st;
    for (const c of cells) {
      const z = res.z0 + s * c.d;
      c.z = z;
      if (c.g !== null && !drains.some((d) => d.x === c.x && d.y === c.y)) {
        if (c.g > z) res.cut += (c.g - z) * cellA;
        else res.fill += (z - c.g) * cellA;
      }
    }
    res.spots = cells.map((c) => ({ x: c.x, y: c.y, z: c.z }));
    let worst = 0;
    for (let i = 0; i < boundary.length; i++) {
      const a = boundary[i], b = boundary[(i + 1) % boundary.length], n = Math.max(1, Math.ceil(Math.hypot(b.x - a.x, b.y - a.y) / st));
      for (let k = 0; k < n; k++) {
        const x = a.x + (b.x - a.x) * k / n, y = a.y + (b.y - a.y) * k / n, g = zg(x, y);
        if (g !== null) worst = Math.max(worst, Math.abs(res.z0 + s * dmin(x, y) - g));
      }
    }
    res.edgeStep = worst;
    const tol = edgeTol != null ? edgeTol : units === "m" ? 0.3 : 1;
    if (zAt2 && worst > tol) res.problems.push({ code: "edgestep", step: worst, tol });
    if (maxFallPct !== null && fallPct > maxFallPct + 1e-9) res.problems.push({ code: "fall.steep", have: fallPct, limit: maxFallPct });
    if (fallPct < 0.5) res.problems.push({ code: "fall.flat", have: fallPct });
    return res;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/street.js
  var fin26 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  function segDist2(p, a, b) {
    const dx = b.x - a.x, dy = b.y - a.y, l2 = dx * dx + dy * dy;
    const u4 = l2 > 0 ? Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l2)) : 0;
    return Math.hypot(p.x - (a.x + u4 * dx), p.y - (a.y + u4 * dy));
  }
  var cross2 = (a, b, c, d) => {
    const o = (p, q, r) => (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
    return o(a, b, c) * o(a, b, d) < 0 && o(c, d, a) * o(c, d, b) < 0;
  };
  var inside = (p, P4) => {
    let c = false;
    for (let i = 0, j = P4.length - 1; i < P4.length; j = i++) {
      const a = P4[i], b = P4[j];
      if (a.y > p.y !== b.y > p.y && p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x) c = !c;
    }
    return c;
  };
  function dist3(A, closedA, B2, closedB) {
    const na = closedA ? A.length : A.length - 1, nb = closedB ? B2.length : B2.length - 1;
    let best = Infinity;
    for (let i = 0; i < na; i++) {
      const a = A[i], b = A[(i + 1) % A.length];
      for (let j = 0; j < nb; j++) {
        const c = B2[j], d = B2[(j + 1) % B2.length];
        if (cross2(a, b, c, d)) return 0;
        best = Math.min(best, segDist2(a, c, d), segDist2(b, c, d), segDist2(c, a, b), segDist2(d, a, b));
      }
    }
    if (closedA && A.length >= 3 && B2.length && inside(B2[0], A)) return 0;
    if (closedB && B2.length >= 3 && A.length && inside(A[0], B2)) return 0;
    return best;
  }
  var width = (P4) => {
    let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
    for (const p of P4) {
      a = Math.min(a, p.x);
      b = Math.min(b, p.y);
      c = Math.max(c, p.x);
      d = Math.max(d, p.y);
    }
    return Math.min(c - a, d - b);
  };
  function streetAccess(layout3, streets, { tol = null, reach = null } = {}) {
    const A = ((layout3 == null ? void 0 : layout3.aisles) || []).filter((x) => Array.isArray(x.poly) && x.poly.length >= 3), S = ((layout3 == null ? void 0 : layout3.stalls) || []).filter((x) => Array.isArray(x.poly) && x.poly.length >= 3);
    const L = (streets || []).map((s) => Array.isArray(s) ? s : s == null ? void 0 : s.pts).filter((p) => Array.isArray(p) && p.length >= 2 && p.every((q) => fin26(q.x) && fin26(q.y)));
    const out = { ok: true, aisles: [], groups: 0, unreachableAisles: [], unreachableStalls: 0, entrances: [] };
    if (!A.length) return out;
    const t2 = fin26(tol) && tol >= 0 ? tol : Math.max(1e-6, 0.05 * Math.min(...A.map((x) => width(x.poly))));
    const par = A.map((_, i) => i), find = (i) => par[i] === i ? i : par[i] = find(par[i]);
    for (let i = 0; i < A.length; i++) for (let j = i + 1; j < A.length; j++) if (dist3(A[i].poly, true, A[j].poly, true) <= t2) par[find(i)] = find(j);
    const reachesBy = /* @__PURE__ */ new Map();
    A.forEach((a, i) => {
      const r = fin26(reach) && reach >= 0 ? reach : width(a.poly);
      L.forEach((line3, si2) => {
        const d = dist3(a.poly, true, line3, false);
        if (d <= r + 1e-9) {
          const k = find(i);
          if (!reachesBy.has(k)) reachesBy.set(k, []);
          reachesBy.get(k).push({ street: si2, i, d });
        }
      });
    });
    const roots = /* @__PURE__ */ new Map();
    let g = 0;
    A.forEach((_, i) => {
      const k = find(i);
      if (!roots.has(k)) roots.set(k, ++g);
    });
    out.groups = g;
    A.forEach((a, i) => {
      const k = find(i), reaches = reachesBy.has(k);
      out.aisles.push({ index: i, reaches, group: roots.get(k) });
      if (!reaches) out.unreachableAisles.push(i);
    });
    for (const [k, list2] of reachesBy) {
      const best = list2.sort((x, y) => x.d - y.d)[0];
      const p = A[best.i].poly;
      out.entrances.push({ x: p.reduce((s, q) => s + q.x, 0) / p.length, y: p.reduce((s, q) => s + q.y, 0) / p.length, street: best.street, group: roots.get(k) });
    }
    const goodIdx = A.map((_, i) => i).filter((i) => reachesBy.has(find(i)));
    for (const s of S) if (!goodIdx.some((i) => dist3(s.poly, true, A[i].poly, true) <= t2)) out.unreachableStalls++;
    const used = (i) => S.some((s) => dist3(s.poly, true, A[i].poly, true) <= t2);
    out.ok = !out.unreachableAisles.some(used);
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/fence/index.js
  var STYLES = ["panel", "rails", "pickets"];
  var TERRAIN = ["raked", "stepped"];
  var KINDS3 = ["end", "line", "corner", "gate"];
  var MAX_POSTS = 5e3;
  var fin27 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var str4 = (v2, n = 120) => String(v2 != null ? v2 : "").replace(/[\u0000-\u001f\u007f]/g, " ").slice(0, n);
  var EPS5 = 1e-9;
  var r6 = (v2) => Math.round(v2 * 1e6) / 1e6;
  function defaults3(units) {
    const m = units === "m";
    return {
      height: m ? 1.8 : 6,
      postSize: m ? 0.1 : 0.33,
      postSpacing: m ? 2.4 : 8,
      embed: m ? 0.6 : 2,
      gap: m ? 0.05 : 0.15,
      maxGap: m ? 0.15 : 0.5,
      panelThk: m ? 0.03 : 0.1,
      rails: 2,
      railSize: m ? 0.05 : 0.17,
      picketW: m ? 0.09 : 0.3,
      picketGap: m ? 0.01 : 0.03,
      gateWidth: m ? 1 : 3.5,
      doubleFrom: m ? 1.8 : 6,
      cornerDeg: 20,
      chordTol: m ? 0.03 : 0.1,
      terrain: "raked",
      style: "panel"
    };
  }
  function clean(rec, units) {
    var _a;
    if (!rec || typeof rec !== "object" || !/^fc\d{1,9}$/.test(String(rec.id))) return null;
    const pts = (Array.isArray(rec.pts) ? rec.pts.slice(0, 5e3) : []).filter((q) => q && fin27(q.x) && fin27(q.y) && Math.abs(q.x) < 1e9 && Math.abs(q.y) < 1e9).map((q) => ({ x: q.x, y: q.y }));
    const closed = rec.closed === true;
    const nSeg = closed ? pts.length : pts.length - 1;
    const bulges = Array.isArray(rec.bulges) && rec.smooth !== true ? Array.from({ length: Math.max(0, nSeg) }, (_, i) => fin27(rec.bulges[i]) && Math.abs(rec.bulges[i]) <= 1 ? rec.bulges[i] : 0) : [];
    if (pts.length < (closed ? 3 : 2)) return null;
    const d = defaults3(units), pos3 = (v2, dv, max = 1e4) => fin27(v2) && v2 > 0 && v2 <= max ? v2 : dv, nn = (v2, dv, max = 1e4) => fin27(v2) && v2 >= 0 && v2 <= max ? v2 : dv;
    const gates = (Array.isArray(rec.gates) ? rec.gates.slice(0, 200) : []).filter((g) => g && fin27(g.s) && g.s >= 0 && fin27(g.width) && g.width > 0 && g.width < 1e3).map((g) => ({ s: g.s, width: g.width, name: str4(g.name, 60) })).sort((a, b) => a.s - b.s);
    return {
      id: String(rec.id),
      name: str4(rec.name) || String(rec.id),
      pts,
      closed,
      bulges: bulges.some((b) => b !== 0) ? bulges : [],
      smooth: rec.smooth === true && pts.length >= 3,
      style: STYLES.includes(rec.style) ? rec.style : d.style,
      terrain: TERRAIN.includes(rec.terrain) ? rec.terrain : d.terrain,
      height: pos3(rec.height, d.height, 100),
      postSize: pos3(rec.postSize, d.postSize, 10),
      postSpacing: pos3(rec.postSpacing, d.postSpacing, 1e3),
      embed: nn(rec.embed, d.embed, 100),
      gap: nn(rec.gap, d.gap, 100),
      maxGap: nn(rec.maxGap, d.maxGap, 100),
      panelThk: pos3(rec.panelThk, d.panelThk, 10),
      rails: Number.isInteger(rec.rails) && rec.rails >= 1 && rec.rails <= 8 ? rec.rails : d.rails,
      railSize: pos3(rec.railSize, d.railSize, 10),
      picketW: pos3(rec.picketW, d.picketW, 10),
      picketGap: nn(rec.picketGap, d.picketGap, 10),
      cornerDeg: nn(rec.cornerDeg, d.cornerDeg, 180),
      chordTol: pos3(rec.chordTol, d.chordTol, 100),
      doubleFrom: pos3(rec.doubleFrom, d.doubleFrom, 1e3),
      gates,
      type: str4(rec.type, 120),
      typeRef: /^[0-9a-f-]{8,40}$/i.test(String((_a = rec.typeRef) != null ? _a : "")) ? String(rec.typeRef) : ""
    };
  }
  var lerp = (a, b, f) => ({ x: a.x + (b.x - a.x) * f, y: a.y + (b.y - a.y) * f });
  function lineSeg(a, b) {
    const l = Math.hypot(b.x - a.x, b.y - a.y), h = Math.atan2(b.y - a.y, b.x - a.x);
    return { a, b, l, curved: false, pt: (f) => lerp(a, b, f), tan: () => h };
  }
  function arcSeg(a, b, bulge) {
    const c = Math.hypot(b.x - a.x, b.y - a.y), th = 4 * Math.atan(bulge);
    if (c < EPS5 || Math.abs(th) < 1e-9) return lineSeg(a, b);
    const R2 = c / (2 * Math.abs(Math.sin(th / 2))), ux = (b.x - a.x) / c, uy = (b.y - a.y) / c, d = c / 2 / Math.tan(th / 2);
    const cx = (a.x + b.x) / 2 - uy * d, cy = (a.y + b.y) / 2 + ux * d, a0 = Math.atan2(a.y - cy, a.x - cx), sg = th > 0 ? 1 : -1;
    return { a, b, l: R2 * Math.abs(th), curved: true, arc: { cx, cy, r: R2, a0, th }, pt: (f) => f <= 0 ? a : f >= 1 ? b : { x: cx + R2 * Math.cos(a0 + th * f), y: cy + R2 * Math.sin(a0 + th * f) }, tan: (f) => a0 + th * f + sg * Math.PI / 2 };
  }
  function splineSeg(p0, p1, p2, p3) {
    const N = 48, tab = [{ x: p1.x, y: p1.y, s: 0 }];
    const q = (t2) => {
      const t22 = t2 * t2, t3 = t22 * t2, w = (a, b, c, d) => 0.5 * (2 * b + (-a + c) * t2 + (2 * a - 5 * b + 4 * c - d) * t22 + (-a + 3 * b - 3 * c + d) * t3);
      return { x: w(p0.x, p1.x, p2.x, p3.x), y: w(p0.y, p1.y, p2.y, p3.y) };
    };
    for (let i = 1; i <= N; i++) {
      const p = q(i / N), o = tab[i - 1];
      tab.push({ x: p.x, y: p.y, s: o.s + Math.hypot(p.x - o.x, p.y - o.y) });
    }
    const l = tab[N].s, find = (f) => {
      const s = f * l;
      let i = 1;
      while (i < N && tab[i].s < s) i++;
      const A = tab[i - 1], B2 = tab[i], u4 = B2.s - A.s > 0 ? (s - A.s) / (B2.s - A.s) : 0;
      return { A, B: B2, u: u4 };
    };
    return { a: p1, b: p2, l, curved: true, pt: (f) => {
      if (f <= 0) return p1;
      if (f >= 1) return p2;
      const { A, B: B2, u: u4 } = find(f);
      return { x: A.x + (B2.x - A.x) * u4, y: A.y + (B2.y - A.y) * u4 };
    }, tan: (f) => {
      const { A, B: B2 } = find(Math.min(1, Math.max(0, f)));
      return Math.atan2(B2.y - A.y, B2.x - A.x);
    } };
  }
  function pathSegs(r) {
    const n = r.pts.length, out = [];
    const cnt = r.closed ? n : n - 1;
    for (let i = 0; i < cnt; i++) {
      const a = r.pts[i], b = r.pts[(i + 1) % n];
      if (Math.hypot(b.x - a.x, b.y - a.y) <= EPS5) continue;
      if (r.smooth) {
        const P4 = (k) => r.closed ? r.pts[(k + n) % n] : r.pts[Math.min(n - 1, Math.max(0, k))];
        out.push(splineSeg(P4(i - 1), a, b, P4(i + 2)));
      } else out.push(r.bulges.length && r.bulges[i] ? arcSeg(a, b, r.bulges[i]) : lineSeg(a, b));
    }
    return out;
  }
  function build(rec, { zAt: zAt2 = null, units = "ft" } = {}) {
    var _a;
    const r = clean(rec, units), out = { posts: [], panels: [], rails: [], gates: [], stats: null, problems: [] };
    if (!r) {
      out.problems.push({ code: "record" });
      out.stats = { length: 0, spans: 0, steps: 0, postsByKind: {}, panelArea: 0, railLength: 0, pickets: 0, maxGap: 0, minGap: 0 };
      return out;
    }
    const segs = pathSegs(r);
    let L = 0;
    for (const g of segs) {
      g.s0 = L;
      L += g.l;
    }
    if (!segs.length) {
      out.problems.push({ code: "short" });
      out.stats = { length: 0, spans: 0, steps: 0, postsByKind: {}, panelArea: 0, railLength: 0, pickets: 0, maxGap: 0, minGap: 0 };
      return out;
    }
    const at = (s) => {
      const g = segs.find((q) => s <= q.s0 + q.l + 1e-7) || segs[segs.length - 1];
      return g.pt(Math.min(1, Math.max(0, (s - g.s0) / g.l)));
    };
    const defl = (i) => {
      const a = segs[(i + segs.length - 1) % segs.length], b = segs[i % segs.length];
      const t1 = a.tan(1), t2 = b.tan(0);
      let d = Math.abs(t2 - t1) * 180 / Math.PI % 360;
      if (d > 180) d = 360 - d;
      return d;
    };
    const mand = /* @__PURE__ */ new Map();
    const mark = (s, f) => {
      const k = r6(s);
      const cur = mand.get(k) || {};
      mand.set(k, __spreadValues(__spreadValues({}, cur), f));
    };
    mark(0, { vertex: 0 });
    mark(L, { vertex: r.closed ? 0 : segs.length });
    segs.forEach((g, i) => {
      if (i > 0) mark(g.s0, { vertex: i });
    });
    const gates = [];
    for (const g of r.gates) {
      const seg = segs.find((q) => g.s >= q.s0 - 1e-7 && g.s + g.width <= q.s0 + q.l + 1e-7);
      if (!seg) {
        const cv = segs.find((q) => g.s < q.s0 + q.l - 1e-7 && g.s + g.width > q.s0 + 1e-7 && q.curved);
        out.problems.push({ code: cv ? "gate.curve" : "gate.span", s: g.s, name: g.name });
        continue;
      }
      if (seg.curved) {
        out.problems.push({ code: "gate.curve", s: g.s, name: g.name });
        continue;
      }
      if (gates.some((o) => g.s < o.s + o.width - 1e-7 && o.s < g.s + g.width - 1e-7)) {
        out.problems.push({ code: "gate.overlap", s: g.s, name: g.name });
        continue;
      }
      gates.push(g);
      mark(g.s, { gate: true });
      mark(g.s + g.width, { gate: true });
    }
    const st = [...mand.keys()].sort((a, b) => a - b);
    const gateAt = (a, b) => gates.find((g) => Math.abs(g.s - a) < 1e-6 && Math.abs(g.s + g.width - b) < 1e-6);
    const nodes = [];
    const kindOf = (s) => {
      const m = mand.get(r6(s));
      if (!m) return "line";
      if (m.gate) return "gate";
      if (m.vertex != null) {
        if (!r.closed && (m.vertex === 0 || m.vertex === segs.length)) return "end";
        const i = m.vertex === segs.length ? 0 : m.vertex;
        return defl(i) >= r.cornerDeg ? "corner" : "line";
      }
      return "line";
    };
    const spans = [];
    const devOf = (s0, s1) => {
      const A = at(s0), B2 = at(s1), c = Math.hypot(B2.x - A.x, B2.y - A.y) || 1;
      let m = 0;
      for (let k = 1; k < 4; k++) {
        const p = at(s0 + (s1 - s0) * k / 4);
        m = Math.max(m, Math.abs((p.x - A.x) * (B2.y - A.y) - (p.y - A.y) * (B2.x - A.x)) / c);
      }
      return m;
    };
    const dev = (a, b, n) => {
      let m = 0;
      for (let k = 0; k < n; k++) m = Math.max(m, devOf(a + (b - a) * k / n, a + (b - a) * (k + 1) / n));
      return m;
    };
    for (let i = 0; i + 1 < st.length; i++) {
      const a = st[i], b = st[i + 1];
      if (b - a < EPS5) continue;
      const gt = gateAt(a, b);
      if (gt) {
        nodes.push({ s: a });
        spans.push({ s0: a, s1: b, gate: gt });
        continue;
      }
      let n = Math.max(1, Math.ceil((b - a) / r.postSpacing - 1e-9));
      if (r.style === "panel" && segs.some((q) => q.curved && a >= q.s0 - 1e-7 && b <= q.s0 + q.l + 1e-7)) {
        const n0 = n;
        while (n < 400 && dev(a, b, n) > r.chordTol + 1e-9) n++;
        if (n > n0) out.problems.push({ code: "chord.tight", s: a, from: n0, to: n, tol: r.chordTol });
      }
      for (let k = 0; k < n; k++) {
        nodes.push({ s: a + (b - a) * k / n });
        spans.push({ s0: a + (b - a) * k / n, s1: a + (b - a) * (k + 1) / n, gate: null });
      }
    }
    nodes.push({ s: L });
    if (nodes.length > MAX_POSTS) {
      out.problems.push({ code: "toomany", posts: nodes.length });
      out.stats = { length: L, spans: 0, steps: 0, postsByKind: {}, panelArea: 0, railLength: 0, pickets: 0, maxGap: 0, minGap: 0 };
      return out;
    }
    let off = 0;
    const zOf = (x, y) => {
      const z = zAt2 ? zAt2(x, y) : 0;
      if (fin27(z)) return z;
      off++;
      return null;
    };
    const ground2 = nodes.map((n) => {
      const p = at(n.s);
      return zOf(p.x, p.y);
    });
    let last = (_a = ground2.find((z) => z !== null)) != null ? _a : 0;
    for (let i = 0; i < ground2.length; i++) {
      if (ground2[i] === null) ground2[i] = last;
      else last = ground2[i];
    }
    if (off) out.problems.push({ code: "ground.off", count: off });
    const closedLast = r.closed ? nodes.length - 1 : -1;
    const nz3 = (s) => ({ s });
    let maxGap = 0, minGap = Infinity, steps = 0, railLen = 0, pickets2 = 0, area5 = 0;
    const top = nodes.map(() => -Infinity);
    const samples = (a, b, f, s0, s1) => {
      const o = [];
      for (let k = 0; k <= 6; k++) {
        const p = s0 === void 0 ? lerp(a, b, k / 6) : at(s0 + (s1 - s0) * k / 6);
        o.push(f(p, k / 6));
      }
      return o;
    };
    spans.forEach((sp, i) => {
      const a = at(sp.s0), b = at(sp.s1), za = ground2[i], zb = ground2[i + 1], len2 = sp.s1 - sp.s0;
      const gr = samples(a, b, (p) => {
        const z = zOf(p.x, p.y);
        return z === null ? za + (zb - za) : z;
      }, sp.s0, sp.s1);
      if (sp.gate) {
        const bz = Math.max(za, zb) + r.gap, nx = -(b.y - a.y) / len2, ny = (b.x - a.x) / len2;
        out.gates.push({ id: r.id + "-g" + (out.gates.length + 1), name: sp.gate.name, a: { x: a.x, y: a.y, z: bz }, b: { x: b.x, y: b.y, z: bz }, width: len2, height: r.height, leaves: len2 >= r.doubleFrom ? 2 : 1, normal: { x: nx, y: ny } });
        top[i] = Math.max(top[i], bz + r.height);
        top[i + 1] = Math.max(top[i + 1], bz + r.height);
        return;
      }
      let ba, bb2;
      if (r.terrain === "stepped") {
        ba = bb2 = Math.max(...gr) + r.gap;
      } else {
        ba = za + r.gap;
        bb2 = zb + r.gap;
      }
      const gaps = gr.map((g, k) => ba + (bb2 - ba) * (k / 6) - g), gMax = Math.max(...gaps), gMin = Math.min(...gaps);
      maxGap = Math.max(maxGap, gMax);
      minGap = Math.min(minGap, gMin);
      const slope = Math.hypot(len2, bb2 - ba);
      out.panels.push({ id: r.id + "-n" + (out.panels.length + 1), a: { x: a.x, y: a.y, z: ba }, b: { x: b.x, y: b.y, z: bb2 }, height: r.height, len: slope, plan: len2, gapMax: gMax, gapMin: gMin });
      let bend = null;
      if (r.style !== "panel" && segs.some((q) => q.curved && sp.s0 >= q.s0 - 1e-7 && sp.s1 <= q.s0 + q.l + 1e-7)) {
        let k = 1;
        while (k < 64 && devOf(sp.s0, sp.s1) > 0 && dev(sp.s0, sp.s1, k) > r.chordTol / 4 + 1e-9) k++;
        bend = [];
        for (let j = 0; j <= k; j++) {
          const p = at(sp.s0 + len2 * j / k);
          bend.push({ x: p.x, y: p.y, f: j / k });
        }
        out.panels.at(-1).curve = bend;
      }
      area5 += slope * r.height;
      if (gMax > r.maxGap + 1e-9) out.problems.push({ code: "gap.wide", panel: out.panels.at(-1).id, gap: gMax, limit: r.maxGap });
      if (gMin < -1e-9) out.problems.push({ code: "gap.ground", panel: out.panels.at(-1).id, by: -gMin });
      top[i] = Math.max(top[i], ba + r.height);
      top[i + 1] = Math.max(top[i + 1], bb2 + r.height);
      if (r.style === "rails") {
        for (let k = 0; k < r.rails; k++) {
          const f = r.rails === 1 ? 0.5 : k / (r.rails - 1), h = r.railSize / 2 + f * (r.height - r.railSize);
          if (bend) for (let j = 0; j + 1 < bend.length; j++) {
            const p = bend[j], q = bend[j + 1], z0 = ba + h + (bb2 - ba) * p.f, z1 = ba + h + (bb2 - ba) * q.f;
            out.rails.push({ id: r.id + "-r" + (out.rails.length + 1), a: { x: p.x, y: p.y, z: z0 }, b: { x: q.x, y: q.y, z: z1 }, size: r.railSize });
            railLen += Math.hypot(q.x - p.x, q.y - p.y, z1 - z0);
          }
          else {
            out.rails.push({ id: r.id + "-r" + (out.rails.length + 1), a: { x: a.x, y: a.y, z: ba + h }, b: { x: b.x, y: b.y, z: bb2 + h }, size: r.railSize });
            railLen += slope;
          }
        }
      }
      if (r.style === "pickets") pickets2 += Math.max(0, Math.floor((len2 + r.picketGap) / (r.picketW + r.picketGap) + 1e-9));
    });
    if (r.terrain === "stepped") {
      for (let i = 1; i < out.panels.length; i++) if (Math.abs(out.panels[i].a.z - out.panels[i - 1].b.z) > 1e-6) steps++;
    }
    const kinds = {};
    nodes.forEach((n, i) => {
      if (i === closedLast) return;
      const p = at(n.s), kind = kindOf(n.s);
      const t2 = fin27(top[i]) ? top[i] : ground2[i] + r.height;
      out.posts.push({ id: r.id + "-p" + (out.posts.length + 1), kind, x: p.x, y: p.y, ground: ground2[i], base: ground2[i] - r.embed, top: t2, size: r.postSize });
      kinds[kind] = (kinds[kind] || 0) + 1;
    });
    if (r.closed && out.posts.length && fin27(top[closedLast])) out.posts[0].top = Math.max(out.posts[0].top, top[closedLast]);
    out.stats = { length: L, spans: spans.length, steps, postsByKind: kinds, panelArea: area5, railLength: railLen, pickets: pickets2, maxGap: out.panels.length ? maxGap : 0, minGap: out.panels.length ? minGap : 0 };
    void nz3;
    return out;
  }
  function schedule(layout3, units = "ft") {
    const m = units === "m", rows = [];
    for (const k of KINDS3) {
      const ps = layout3.posts.filter((p) => p.kind === k);
      if (ps.length) rows.push({ item: "post", kind: k, qty: ps.length, length: ps.reduce((s, p) => s + (p.top - p.base), 0), size: ps[0].size });
    }
    if (layout3.panels.length) rows.push({ item: "panel", kind: "", qty: layout3.panels.length, length: layout3.panels.reduce((s, p) => s + p.len, 0), size: layout3.panels[0].height, area: layout3.stats.panelArea });
    if (layout3.rails.length) rows.push({ item: "rail", kind: "", qty: layout3.rails.length, length: layout3.stats.railLength, size: layout3.rails[0].size });
    if (layout3.stats.pickets) rows.push({ item: "picket", kind: "", qty: layout3.stats.pickets, length: layout3.panels[0] ? layout3.panels[0].height * layout3.stats.pickets : 0, size: 0 });
    for (const g of layout3.gates) rows.push({ item: "gate", kind: g.leaves === 2 ? "double" : "single", qty: 1, length: g.width, size: g.height, name: g.name });
    return { rows, totals: { length: layout3.stats.length, posts: layout3.posts.length, panels: layout3.panels.length, gates: layout3.gates.length, unit: m ? "m" : "ft" } };
  }
  function pickets(layout3, rec) {
    const r = clean(rec, (rec == null ? void 0 : rec.units) || "ft");
    if (!r || r.style !== "pickets") return [];
    const out = [];
    for (const p of layout3.panels) {
      const cv = p.curve && p.curve.length > 2 ? p.curve : null;
      let L = Math.hypot(p.b.x - p.a.x, p.b.y - p.a.y), cum = null;
      if (cv) {
        cum = [0];
        for (let i = 1; i < cv.length; i++) cum.push(cum[i - 1] + Math.hypot(cv[i].x - cv[i - 1].x, cv[i].y - cv[i - 1].y));
        L = cum[cum.length - 1];
      }
      const n = Math.max(0, Math.floor((L + r.picketGap) / (r.picketW + r.picketGap) + 1e-9));
      if (!n || out.length + n > 2e4) continue;
      const used = n * r.picketW + (n - 1) * r.picketGap, lead = (L - used) / 2;
      for (let i = 0; i < n; i++) {
        const t2 = (lead + r.picketW / 2 + i * (r.picketW + r.picketGap)) / L;
        if (cv) {
          const d = t2 * L;
          let j = 1;
          while (j < cum.length - 1 && cum[j] < d) j++;
          const A = cv[j - 1], B2 = cv[j], u4 = cum[j] > cum[j - 1] ? (d - cum[j - 1]) / (cum[j] - cum[j - 1]) : 0, sl = Math.hypot(B2.x - A.x, B2.y - A.y) || 1, f = A.f + (B2.f - A.f) * u4;
          out.push({ id: p.id + "-k" + (i + 1), x: r6(A.x + (B2.x - A.x) * u4), y: r6(A.y + (B2.y - A.y) * u4), w: r.picketW, z: r6(p.a.z + (p.b.z - p.a.z) * f), height: p.height, panel: p.id, dx: (B2.x - A.x) / sl, dy: (B2.y - A.y) / sl });
          continue;
        }
        out.push({ id: p.id + "-k" + (i + 1), x: r6(p.a.x + (p.b.x - p.a.x) * t2), y: r6(p.a.y + (p.b.y - p.a.y) * t2), w: r.picketW, z: r6(p.a.z + (p.b.z - p.a.z) * t2), height: p.height, panel: p.id, dx: (p.b.x - p.a.x) / L, dy: (p.b.y - p.a.y) / L });
      }
    }
    return out;
  }
  function parts(layout3, rec) {
    const pk = pickets(layout3, rec), list2 = [];
    for (const p of layout3.posts) list2.push(__spreadProps(__spreadValues({}, p), { part: "post", ifc: "IfcMember", name: "Post " + p.id }));
    for (const p of layout3.panels) list2.push(__spreadProps(__spreadValues({}, p), { part: "panel", ifc: "IfcRailing", name: "Panel " + p.id, virtual: pk.some((k) => k.panel === p.id) }));
    for (const p of layout3.rails) list2.push(__spreadProps(__spreadValues({}, p), { part: "rail", ifc: "IfcMember", name: "Rail " + p.id }));
    for (const k of pk) list2.push(__spreadProps(__spreadValues({}, k), { part: "picket", ifc: "IfcMember", name: "Picket " + k.id }));
    for (const g of layout3.gates) list2.push(__spreadProps(__spreadValues({}, g), { part: "gate", ifc: "IfcDoor", name: g.name || "Gate " + g.id }));
    return list2;
  }
  var BARRIER_CATEGORY = "types/barriers";
  var LIBRARY_QUERY = "kind=type&category=" + encodeURIComponent(BARRIER_CATEGORY);

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/plants.js
  var LIMITS2 = { species: 2e4, text: 200, notes: 1e3, spec: 2e3, height: 150, spread: 60, spacing: 50, density: 400, girth: 500, volume: 1e4, cultivars: 50, supplies: 20, bytes: 16 * 1024 * 1024 };
  var fin28 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var r32 = (v2) => Math.round(v2 * 1e3) / 1e3;
  function defaultsFor(type, form, mature) {
    const M = mature && fin28(mature.h) && fin28(mature.s) ? mature : { h: 1, s: 1 };
    const cap2 = (h, s) => ({ h: r32(Math.min(h, M.h)), s: r32(Math.min(s, M.s)) });
    const step = (v2, q) => Math.max(q, Math.round(v2 / q) * q);
    let plant, container, spacing;
    switch (type) {
      case "tree":
        if (form === "palm") {
          plant = cap2(2, 1.5);
          container = "100 L";
        } else if (form === "conifer" || form === "columnar") {
          plant = cap2(1.75, 0.6);
          container = "45 L";
        } else {
          plant = cap2(2.75, 1);
          container = "45 L";
        }
        spacing = step(M.s, 0.5);
        break;
      case "hedge":
        plant = cap2(0.6, 0.3);
        container = "5 L";
        spacing = M.s >= 1.5 ? 0.6 : M.s >= 0.8 ? 0.4 : 0.3;
        break;
      case "shrub":
        plant = cap2(0.5, 0.4);
        container = "10 L";
        spacing = step(M.s * 0.75, 0.05);
        break;
      case "grass":
        if (form === "turf") {
          plant = cap2(0.05, 0.05);
          container = "seed or turf";
          spacing = 0;
        } else {
          plant = cap2(0.3, 0.3);
          container = "3 L";
          spacing = step(M.s * 0.7, 0.05);
        }
        break;
      case "perennial":
        plant = cap2(0.25, 0.25);
        container = "2 L";
        spacing = step(M.s * 0.6, 0.05);
        break;
      case "groundcover":
        plant = cap2(0.1, 0.15);
        container = "9 cm pot";
        spacing = step(M.s * 0.5, 0.05);
        break;
      case "climber":
        plant = cap2(1, 0.3);
        container = "5 L";
        spacing = step(Math.min(M.s, 3) * 0.6, 0.1);
        break;
      default:
        plant = cap2(0.3, 0.3);
        container = "";
        spacing = step(M.s * 0.7, 0.05);
    }
    return { plant, container, spacing: r32(spacing) };
  }
  function densityToSpacing(d, pattern = "triangular") {
    return fin28(d) && d > 0 ? r32(pattern === "square" ? 1 / Math.sqrt(d) : Math.sqrt(2 / (Math.sqrt(3) * d))) : null;
  }
  function spacingOf(sp, pattern = "triangular") {
    return sp.spacing != null ? sp.spacing : sp.density ? densityToSpacing(sp.density, pattern) : defaultsFor(sp.type, sp.form, sp.size.mature).spacing;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/plant-labels.js
  var DIRS = [[1, 1], [-1, 1], [1, -1], [-1, -1], [1, 0], [-1, 0], [0, 1], [0, -1]].map(([x, y]) => {
    const n = Math.hypot(x, y);
    return [x / n, y / n];
  });

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/irrigation.js
  var G7 = 9.80665;
  var GENERIC_HEADS = [
    { key: "spray-3", kind: "spray", name: "Generic fixed spray, 3 m", radius: 3, pr: 40, pressure: { min: 140, nominal: 205, max: 310 }, arcs: [90, 180, 270, 360] },
    { key: "spray-4.5", kind: "spray", name: "Generic fixed spray, 4.5 m", radius: 4.5, pr: 40, pressure: { min: 140, nominal: 205, max: 310 }, arcs: [90, 180, 270, 360] },
    { key: "rotary-5", kind: "rotary", name: "Generic rotary nozzle, 5 m", radius: 5, pr: 10, pressure: { min: 205, nominal: 275, max: 380 }, arcs: [90, 180, 270, 360], adjustable: true },
    { key: "rotor-9", kind: "rotor", name: "Generic gear rotor, 9 m", radius: 9, pr: 13, pressure: { min: 240, nominal: 310, max: 450 }, arcs: [90, 180, 270, 360], adjustable: true },
    { key: "rotor-14", kind: "rotor", name: "Generic gear rotor, 14 m", radius: 14, pr: 13, pressure: { min: 280, nominal: 380, max: 520 }, arcs: [90, 180, 270, 360], adjustable: true },
    { key: "bubbler", kind: "bubbler", name: "Generic bubbler", radius: 0.5, flow: 1.9, pressure: { min: 100, nominal: 205, max: 410 }, arcs: [360] },
    { key: "microspray", kind: "microspray", name: "Generic micro-spray", radius: 1.5, flow: 0.5, pressure: { min: 100, nominal: 140, max: 250 }, arcs: [90, 180, 360] },
    { key: "emitter-4", kind: "emitter", name: "Generic point emitter, 4 L/h", radius: 0.2, flow: 4 / 60, pressure: { min: 70, nominal: 140, max: 350 }, arcs: [360] }
  ].map((h) => __spreadProps(__spreadValues({}, h), { source: { kind: "generic", note: "CadCraft generic head (CC0)" } }));
  var IPS_OD = [["1/2", 0.84], ["3/4", 1.05], ["1", 1.315], ["1-1/4", 1.66], ["1-1/2", 1.9], ["2", 2.375], ["2-1/2", 2.875], ["3", 3.5], ["4", 4.5]];
  var METRIC_OD = [16, 20, 25, 32, 40, 50, 63, 75, 90, 110];
  var PIPE_SIZES2 = [
    ...IPS_OD.map(([n, od]) => {
      const sdr = n === "1/2" ? 13.5 : 21;
      return { key: "ips-" + n, label: n + '" PVC SDR ' + sdr, id: (od - 2 * od / sdr) * 0.0254, system: "ft" };
    }),
    ...METRIC_OD.map((od) => ({ key: "pe-" + od, label: od + " mm PE SDR 11", id: (od - 2 * od / 11) / 1e3, system: "m" }))
  ];
  var sizeOf = (key) => PIPE_SIZES2.find((s) => s.key === key) || null;
  var DEFAULT_SETTINGS = { C: 150, vMax: 1.5, valveLoss: 20, weekly: 25, joinTol: 0.05 };
  var fin29 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var str5 = (v2, n = 120) => String(v2 != null ? v2 : "").replace(/[\u0000-\u001f\u007f]/g, " ").slice(0, n);
  var XY = (q) => q && fin29(q.x) && fin29(q.y) && Math.abs(q.x) < 1e9 && Math.abs(q.y) < 1e9 ? { x: q.x, y: q.y } : null;
  var ID = (v2, p) => new RegExp("^" + p + "\\d{1,16}$").test(String(v2)) ? String(v2) : null;
  function hazenWilliams({ Q, d, L, C = 150 }) {
    const q = Q / 6e4;
    if (!(q > 0) || !(d > 0)) return { hf: 0, kPa: 0, v: 0 };
    const hf = 10.67 * L * __pow(q, 1.852) / (__pow(C, 1.852) * __pow(d, 4.8704));
    return { hf, kPa: hf * G7, v: q / (Math.PI * d * d / 4) };
  }
  var precipRate = (flowLmin, areaM2) => areaM2 > 0 ? 60 * flowLmin / areaM2 : 0;
  function readHeads(list2) {
    const out = [], notes = [];
    for (const h of Array.isArray(list2) ? list2.slice(0, 500) : []) {
      if (!h || typeof h !== "object" || !/^[a-z0-9-]{1,40}$/.test(h.key)) {
        notes.push("shape");
        continue;
      }
      const src = h.source && typeof h.source === "object" ? h.source : { kind: "own" };
      if (src.kind === "maker" && !(typeof src.grant === "string" && /^\d{4}-\d{2}-\d{2}$/.test(src.grant) && src.maker && src.licence)) {
        notes.push("no-grant");
        continue;
      }
      if (src.kind === "open" && !(typeof src.basis === "string" && src.basis && typeof src.licence === "string" && src.licence)) {
        notes.push("no-source");
        continue;
      }
      const p = h.pressure || {};
      const pressure = { min: fin29(p.min) && p.min > 0 ? p.min : 100, nominal: fin29(p.nominal) && p.nominal > 0 ? p.nominal : 200, max: fin29(p.max) && p.max > 0 ? p.max : 400 };
      if (!(pressure.min <= pressure.nominal && pressure.nominal <= pressure.max)) {
        notes.push("pressure");
        continue;
      }
      const radius = fin29(h.radius) && h.radius > 0 && h.radius < 100 ? h.radius : null;
      const flow = fin29(h.flow) && h.flow > 0 && h.flow < 1e3 ? h.flow : null, pr = fin29(h.pr) && h.pr > 0 && h.pr < 500 ? h.pr : null;
      if (!radius || !flow && !pr) {
        notes.push("size");
        continue;
      }
      out.push(__spreadProps(__spreadValues(__spreadProps(__spreadValues(__spreadValues({
        key: h.key,
        kind: ["spray", "rotary", "rotor", "bubbler", "microspray", "emitter"].includes(h.kind) ? h.kind : "spray",
        name: str5(h.name) || h.key,
        radius
      }, flow ? { flow } : {}), pr ? { pr } : {}), {
        pressure,
        arcs: Array.isArray(h.arcs) ? h.arcs.filter((a) => fin29(a) && a > 0 && a <= 360).slice(0, 12) : [360],
        adjustable: h.adjustable === true
      }), src.kind === "open" && fin29(h.nozzleMm) && h.nozzleMm > 0 && h.nozzleMm < 100 ? { nozzleMm: h.nozzleMm } : {}), {
        source: src.kind === "maker" ? { kind: "maker", maker: str5(src.maker), grant: src.grant, licence: str5(src.licence, 40), url: str5(src.url, 300), attribution: str5(src.attribution, 300) } : src.kind === "open" ? { kind: "open", basis: str5(src.basis, 600), licence: str5(src.licence, 40), holder: str5(src.holder, 80), label: "typical values", refs: (Array.isArray(src.refs) ? src.refs : []).slice(0, 6).map((x) => str5(x, 200)) } : { kind: "own", note: str5(src.note, 200) }
      }));
    }
    return { heads: out, notes };
  }
  var catalogOf = (irr) => new Map([...GENERIC_HEADS, ...(irr == null ? void 0 : irr.catalog) || []].map((h) => [h.key, h]));
  var headRadius = (h, type) => {
    var _a, _b;
    return (_b = (_a = h.radius) != null ? _a : type == null ? void 0 : type.radius) != null ? _b : 0;
  };
  function headFlow(h, type) {
    if (!type) return 0;
    if (type.flow && !type.pr) return type.flow * (type.kind === "microspray" ? h.arc / 360 : 1);
    const r = headRadius(h, type);
    return type.pr * r * r * (h.arc || 360) / 360 / 60;
  }
  var headCell = (h, type) => {
    const r = headRadius(h, type);
    return r * r * (h.arc || 360) / 360;
  };
  function cleanIrrigation(obj) {
    const s = { supply: null, heads: [], pipes: [], valves: [], drips: [], catalog: [], settings: __spreadValues({}, DEFAULT_SETTINGS) };
    if (!obj || typeof obj !== "object") return s;
    const sp = obj.supply;
    if (sp && XY(sp) && fin29(sp.pressure) && sp.pressure > 0 && sp.pressure < 5e3) s.supply = __spreadProps(__spreadValues({}, XY(sp)), { pressure: sp.pressure, flow: fin29(sp.flow) && sp.flow > 0 && sp.flow < 1e5 ? sp.flow : 0, loss: fin29(sp.loss) && sp.loss >= 0 && sp.loss < 1e3 ? sp.loss : 0 });
    s.catalog = readHeads(obj.catalog).heads;
    const keys = catalogOf(s);
    for (const h of Array.isArray(obj.heads) ? obj.heads.slice(0, 2e4) : []) {
      const q = XY(h), id = ID(h == null ? void 0 : h.id, "i");
      if (!q || !id || !keys.has(h.type)) continue;
      s.heads.push(__spreadProps(__spreadValues({ id }, q), { type: h.type, arc: fin29(h.arc) && h.arc > 0 && h.arc <= 360 ? h.arc : 360, rot: fin29(h.rot) ? (h.rot % 360 + 360) % 360 : 0, radius: fin29(h.radius) && h.radius > 0 && h.radius < 100 ? h.radius : null }));
    }
    for (const p of Array.isArray(obj.pipes) ? obj.pipes.slice(0, 2e4) : []) {
      const a = XY(p == null ? void 0 : p.a), b = XY(p == null ? void 0 : p.b), id = ID(p == null ? void 0 : p.id, "i");
      if (!a || !b || !id || !sizeOf(p.size)) continue;
      s.pipes.push({ id, kind: p.kind === "main" ? "main" : "lateral", a, b, size: p.size });
    }
    for (const v2 of Array.isArray(obj.valves) ? obj.valves.slice(0, 500) : []) {
      const q = XY(v2), id = ID(v2 == null ? void 0 : v2.id, "i");
      if (q && id) s.valves.push(__spreadProps(__spreadValues({ id }, q), { name: str5(v2.name) || id }));
    }
    for (const d of Array.isArray(obj.drips) ? obj.drips.slice(0, 2e3) : []) {
      const pts = (Array.isArray(d == null ? void 0 : d.pts) ? d.pts.slice(0, 5e3) : []).map(XY).filter(Boolean), id = ID(d == null ? void 0 : d.id, "i");
      if (pts.length < 2 || !id || !sizeOf(d.size)) continue;
      s.drips.push({ id, pts, q: fin29(d.q) && d.q > 0 && d.q < 100 ? d.q : 2, spacing: fin29(d.spacing) && d.spacing >= 0.05 && d.spacing <= 5 ? d.spacing : 0.3, size: d.size });
    }
    const st = obj.settings || {};
    s.settings = {
      C: fin29(st.C) && st.C >= 60 && st.C <= 160 ? st.C : 150,
      vMax: fin29(st.vMax) && st.vMax > 0 && st.vMax <= 5 ? st.vMax : 1.5,
      valveLoss: fin29(st.valveLoss) && st.valveLoss >= 0 && st.valveLoss < 500 ? st.valveLoss : 20,
      weekly: fin29(st.weekly) && st.weekly > 0 && st.weekly < 500 ? st.weekly : 25,
      joinTol: fin29(st.joinTol) && st.joinTol > 0 && st.joinTol < 5 ? st.joinTol : 0.05
    };
    return s;
  }
  function network(irr, units) {
    const k = unitM(units), tol = irr.settings.joinTol / k, nodes = [], at = (p) => {
      for (const n2 of nodes) if (Math.hypot(n2.x - p.x, n2.y - p.y) <= tol) return n2;
      const n = { i: nodes.length, x: p.x, y: p.y, edges: [], heads: [], drips: [] };
      nodes.push(n);
      return n;
    };
    for (const p of irr.pipes) {
      const a = at(p.a), b = at(p.b);
      a.edges.push({ p, to: b });
      b.edges.push({ p, to: a });
    }
    for (const h of irr.heads) {
      const n = nodes.find((m) => Math.hypot(m.x - h.x, m.y - h.y) <= tol);
      if (n) n.heads.push(h);
    }
    for (const d of irr.drips) {
      const n = nodes.find((m) => Math.hypot(m.x - d.pts[0].x, m.y - d.pts[0].y) <= tol);
      if (n) n.drips.push(d);
    }
    const nodeAt = (p) => nodes.find((m) => Math.hypot(m.x - p.x, m.y - p.y) <= tol) || null;
    return { nodes, nodeAt, k };
  }
  var dripLen = (d, k) => {
    let L = 0;
    for (let i = 0; i + 1 < d.pts.length; i++) L += Math.hypot(d.pts[i + 1].x - d.pts[i].x, d.pts[i + 1].y - d.pts[i].y);
    return L * k;
  };
  var dripFlow = (d, k) => (Math.floor(dripLen(d, k) / d.spacing) + 1) * (d.q / 60);
  function analyse(irr, units, zAt2 = null) {
    var _a, _b, _c;
    const { nodes, nodeAt, k } = network(irr, units), cat3 = catalogOf(irr), S = irr.settings, problems = [];
    const elev = (p) => {
      const z = zAt2 ? zAt2(p.x, p.y) : null;
      return fin29(z) ? z * k : 0;
    };
    const zones = [];
    const inZone = /* @__PURE__ */ new Set();
    for (const v2 of irr.valves) {
      const root = nodeAt(v2);
      const zone = { id: v2.id, name: v2.name, valve: v2, heads: [], drips: [], flow: 0, pipes: [], problems: [], pressureNeed: 0, worst: null, pr: 0, minutes: 0, length: 0 };
      zones.push(zone);
      if (!root) {
        zone.problems.push({ key: "novalve" });
        continue;
      }
      const parent = /* @__PURE__ */ new Map([[root.i, null]]), order2 = [root];
      for (let q = 0; q < order2.length; q++) {
        const n = order2[q];
        for (const e of n.edges) {
          if (e.p.kind !== "lateral") continue;
          if (parent.has(e.to.i)) {
            if (e.p !== ((_a = parent.get(n.i)) == null ? void 0 : _a.p) && e.p !== ((_b = parent.get(e.to.i)) == null ? void 0 : _b.p) && !zone.problems.some((x) => x.key === "loop")) zone.problems.push({ key: "loop" });
            continue;
          }
          parent.set(e.to.i, { from: n, p: e.p, to: e.to });
          order2.push(e.to);
        }
      }
      for (const n of order2) {
        for (const h of n.heads) {
          zone.heads.push(h);
          inZone.add(h.id);
        }
        zone.drips.push(...n.drips);
      }
      const own = new Map(order2.map((n) => [n.i, n.heads.reduce((a, h) => a + headFlow(h, cat3.get(h.type)), 0) + n.drips.reduce((a, d) => a + dripFlow(d, k), 0)]));
      const down = new Map(order2.map((n) => [n.i, own.get(n.i)]));
      for (let q = order2.length - 1; q > 0; q--) {
        const n = order2[q], par = parent.get(n.i);
        down.set(par.from.i, down.get(par.from.i) + down.get(n.i));
      }
      zone.flow = down.get(root.i);
      const lossTo = /* @__PURE__ */ new Map([[root.i, 0]]);
      for (const n of order2.slice(1)) {
        const par = parent.get(n.i), L = Math.hypot(n.x - par.from.x, n.y - par.from.y) * k, sz = sizeOf(par.p.size);
        const hw = hazenWilliams({ Q: down.get(n.i), d: sz.id, L, C: S.C });
        lossTo.set(n.i, lossTo.get(par.from.i) + hw.kPa + (elev(n) - elev(par.from)) * G7);
        zone.pipes.push({ id: par.p.id, size: par.p.size, L, Q: down.get(n.i), v: hw.v, kPa: hw.kPa });
        zone.length += L;
        if (hw.v > S.vMax + 1e-9) zone.problems.push({ key: "velocity", id: par.p.id, v: hw.v, max: S.vMax });
      }
      for (const n of order2) for (const h of n.heads) {
        const ty = cat3.get(h.type), need2 = ((_c = ty == null ? void 0 : ty.pressure.nominal) != null ? _c : 200) + lossTo.get(n.i);
        if (!zone.worst || need2 > zone.worst.need) zone.worst = { head: h.id, need: need2, loss: lossTo.get(n.i), x: h.x, y: h.y };
      }
      for (const n of order2) for (const d of n.drips) {
        const need2 = 140 + lossTo.get(n.i);
        if (!zone.worst || need2 > zone.worst.need) zone.worst = { drip: d.id, need: need2, loss: lossTo.get(n.i), x: d.pts[0].x, y: d.pts[0].y };
      }
      zone.pressureNeed = zone.worst ? zone.worst.need + S.valveLoss : 0;
      for (const n of order2) for (const h of n.heads) {
        const ty = cat3.get(h.type), p = zone.pressureNeed - S.valveLoss - lossTo.get(n.i);
        if (ty && p > ty.pressure.max + 1e-9) zone.problems.push({ key: "overpressure", id: h.id, p, max: ty.pressure.max });
      }
      const kinds = new Set(zone.heads.map((h) => {
        var _a2;
        return (_a2 = cat3.get(h.type)) == null ? void 0 : _a2.kind;
      }));
      if (kinds.size > 1 && [...kinds].some((x) => x === "spray") && [...kinds].some((x) => x === "rotor" || x === "rotary")) zone.problems.push({ key: "mixed" });
      const cells = zone.heads.reduce((a, h) => a + headCell(h, cat3.get(h.type)), 0);
      zone.pr = cells > 0 ? precipRate(zone.heads.reduce((a, h) => a + headFlow(h, cat3.get(h.type)), 0), cells) : 0;
      zone.minutes = zone.pr > 0 ? S.weekly / zone.pr * 60 : 0;
      if (!zone.heads.length && !zone.drips.length) zone.problems.push({ key: "empty" });
    }
    for (const h of irr.heads) if (!inZone.has(h.id)) problems.push({ key: "orphan", id: h.id });
    const main = { worstZone: null, need: 0, pipes: [] };
    const sn = irr.supply ? nodeAt(irr.supply) : null;
    if (irr.supply && !sn) problems.push({ key: "nosupply" });
    if (sn) {
      const parent = /* @__PURE__ */ new Map([[sn.i, null]]), order2 = [sn];
      for (let q = 0; q < order2.length; q++) for (const e of order2[q].edges) if (e.p.kind === "main" && !parent.has(e.to.i)) {
        parent.set(e.to.i, { from: order2[q], p: e.p });
        order2.push(e.to);
      }
      for (const z of zones) {
        const vn = nodeAt(z.valve);
        if (!vn || !parent.has(vn.i)) {
          if (vn) z.problems.push({ key: "nomain" });
          continue;
        }
        let loss2 = 0;
        for (let n = vn; parent.get(n.i); n = parent.get(n.i).from) {
          const par = parent.get(n.i), L = Math.hypot(n.x - par.from.x, n.y - par.from.y) * k, sz = sizeOf(par.p.size);
          const hw = hazenWilliams({ Q: z.flow, d: sz.id, L, C: S.C });
          loss2 += hw.kPa + (elev(n) - elev(par.from)) * G7;
          if (hw.v > S.vMax + 1e-9 && !z.problems.some((x) => x.key === "mainvel")) z.problems.push({ key: "mainvel", id: par.p.id, v: hw.v, max: S.vMax });
        }
        z.atSupply = z.pressureNeed + loss2 + (irr.supply.loss || 0);
        if (z.atSupply > main.need) {
          main.need = z.atSupply;
          main.worstZone = z.id;
        }
        if (z.atSupply > irr.supply.pressure + 1e-9) z.problems.push({ key: "pressure", need: z.atSupply, have: irr.supply.pressure });
        if (irr.supply.flow > 0 && z.flow > irr.supply.flow + 1e-9) z.problems.push({ key: "flow", need: z.flow, have: irr.supply.flow });
      }
    }
    return { zones, main, problems, bom: billOfMaterials(irr, units) };
  }
  function billOfMaterials(irr, units) {
    var _a, _b;
    const k = unitM(units), cat3 = catalogOf(irr), heads = /* @__PURE__ */ new Map(), pipes = /* @__PURE__ */ new Map();
    for (const h of irr.heads) {
      const key = h.type + "|" + h.arc;
      const r = heads.get(key) || { type: h.type, name: ((_a = cat3.get(h.type)) == null ? void 0 : _a.name) || h.type, arc: h.arc, n: 0 };
      r.n++;
      heads.set(key, r);
    }
    for (const p of irr.pipes) {
      const L = Math.hypot(p.b.x - p.a.x, p.b.y - p.a.y) * k, r = pipes.get(p.size) || { size: p.size, label: ((_b = sizeOf(p.size)) == null ? void 0 : _b.label) || p.size, m: 0 };
      r.m += L;
      pipes.set(p.size, r);
    }
    let drip = 0, emitters = 0;
    for (const d of irr.drips) {
      const L = dripLen(d, k);
      drip += L;
      emitters += Math.floor(L / d.spacing) + 1;
    }
    return { heads: [...heads.values()].sort((a, b) => a.name.localeCompare(b.name) || a.arc - b.arc), pipes: [...pipes.values()], drip, emitters, valves: irr.valves.length, stations: irr.valves.length };
  }
  function coverage(irr, units, area5 = null, { cell = null, max = 2e5 } = {}) {
    const k = unitM(units), cat3 = catalogOf(irr), heads = irr.heads.map((h) => __spreadProps(__spreadValues({}, h), { r: headRadius(h, cat3.get(h.type)) / k }));
    if (!heads.length) return { cells: 0, dry: 0, single: 0, double: 0, far: [] };
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    const pts = area5 || heads.flatMap((h) => [{ x: h.x - h.r, y: h.y - h.r }, { x: h.x + h.r, y: h.y + h.r }]);
    for (const p of pts) {
      x0 = Math.min(x0, p.x);
      y0 = Math.min(y0, p.y);
      x1 = Math.max(x1, p.x);
      y1 = Math.max(y1, p.y);
    }
    let c = cell || Math.max((x1 - x0) / 200, (y1 - y0) / 200);
    while ((x1 - x0) / c * ((y1 - y0) / c) > max) c *= 1.5;
    const inArc = (h, x, y) => {
      const dx = x - h.x, dy = y - h.y, d = Math.hypot(dx, dy);
      if (d > h.r) return false;
      if (h.arc >= 360 || d < 1e-9) return true;
      const a = ((Math.atan2(dy, dx) * 180 / Math.PI - h.rot) % 360 + 360) % 360;
      return a <= h.arc + 1e-9;
    };
    const inside4 = (x, y) => {
      if (!area5) return true;
      let w = false;
      for (let i = 0, j = area5.length - 1; i < area5.length; j = i++) {
        const a = area5[i], b = area5[j];
        if (a.y > y !== b.y > y && x < (b.x - a.x) * (y - a.y) / (b.y - a.y) + a.x) w = !w;
      }
      return w;
    };
    let cells = 0, dry = 0, single = 0, dbl = 0;
    for (let x = x0 + c / 2; x < x1; x += c) for (let y = y0 + c / 2; y < y1; y += c) {
      if (!inside4(x, y)) continue;
      cells++;
      let n = 0;
      for (const h of heads) if (inArc(h, x, y) && ++n >= 2) break;
      if (n === 0) dry++;
      else if (n === 1) single++;
      else dbl++;
    }
    const far = [];
    for (const h of heads) {
      let nd = Infinity;
      for (const o of heads) if (o !== h) nd = Math.min(nd, Math.hypot(o.x - h.x, o.y - h.y));
      if (heads.length > 1 && nd > h.r * 1.0001) far.push({ id: h.id, gap: nd * k, r: h.r * k });
    }
    return { cells, dry, single, double: dbl, cell: c, far };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/planted.js
  function areaGradeItems(ls) {
    const out = [];
    for (const a of (ls == null ? void 0 : ls.areas) || []) {
      if (a.level == null) continue;
      out.push({ id: a.id, kind: "ls-planted", name: a.name, patch: () => ({
        problems: [],
        region: a.pts.map((q) => ({ x: q.x, y: q.y })),
        points: [],
        breaklines: [{ name: a.name, pts: [...a.pts, a.pts[0]].map((q) => ({ x: q.x, y: q.y, z: a.level })) }],
        info: { kind: "planted", z0: a.level }
      }) });
    }
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/stack.js
  var ID2 = /^[a-z]{1,8}\d{1,16}$/;
  function cleanOrder(order2) {
    return Array.isArray(order2) ? [...new Set(order2.filter((x) => typeof x === "string" && ID2.test(x)))].slice(0, 5e3) : [];
  }
  function orderItems(items, order2) {
    const pos3 = new Map(cleanOrder(order2).map((id, i) => [id, i]));
    const known = items.filter((x) => pos3.has(String(x.id))).sort((a, b) => pos3.get(String(a.id)) - pos3.get(String(b.id)));
    return [...known, ...items.filter((x) => !pos3.has(String(x.id)))];
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/symbols.js
  var SYMBOL_LIMITS = { bytes: 512 * 1024, entities: 2e3, points: 2e4, tris: 5e4 };

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/layers.js
  var LS_LAYERS = [
    { name: "L-PLNT-TREE", token: "green", aci: 3, key: "tree" },
    { name: "L-PLNT-SHRB", token: "green", aci: 94, key: "shrb" },
    { name: "L-PLNT-HDGE", token: "green", aci: 92, key: "hdge" },
    { name: "L-PLNT-BEDS", token: "ochre", aci: 42, key: "beds" },
    { name: "L-PLNT-TEXT", token: "green", aci: 3, key: "ptext" },
    { name: "L-GRAD-SPOT", token: "magenta", aci: 6, key: "spot" },
    { name: "L-GRAD-SLOP", token: "red", aci: 1, key: "slop" },
    { name: "L-GRAD-EXST", token: "ink2", aci: 8, key: "exst" },
    // 0.8 LA.4: existing-ground level labels
    { name: "L-GRAD-FLOW", token: "cyan", aci: 4, key: "flow" },
    { name: "L-HARD-PAVE", token: "ink2", aci: 8, key: "pave" },
    { name: "L-HARD-WALL", token: "major", aci: 7, key: "wall" },
    { name: "L-HARD-STEP", token: "major", aci: 7, key: "step" },
    { name: "L-HARD-TEXT", token: "ink2", aci: 8, key: "htext" },
    { name: "L-IRRG-HEAD", token: "blue", aci: 5, key: "head" },
    { name: "L-IRRG-COVR", token: "cyan", aci: 4, key: "covr" },
    { name: "L-IRRG-PIPE", token: "blue", aci: 5, key: "pipe" },
    { name: "L-IRRG-VALV", token: "blue", aci: 5, key: "valv" },
    { name: "L-IRRG-TEXT", token: "blue", aci: 5, key: "itext" },
    { name: "L-SECT-MARK", token: "major", aci: 7, key: "smark" }
    // 0.8 LA.9: section lines on the plan (the section drawings use L-SECT-* in their own DWG)
  ];
  for (const l of LS_LAYERS) {
    if (LAYERS.some((x) => x.name === l.name)) continue;
    LAYERS.push({ name: l.name, token: l.token, aci: l.aci, get label() {
      return t("ls.layer." + l.key);
    } });
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/planting.js
  var MAX_FILL = 5e4;
  var FT_M = 1200 / 3937;
  var unitM = (units) => units === "m" ? 1 : FT_M;
  function area3(pts) {
    let a = 0;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) a += (pts[j].x + pts[i].x) * (pts[j].y - pts[i].y);
    return Math.abs(a) / 2;
  }
  function inside2(x, y, pts) {
    return pointInPolygon(x, y, pts);
  }
  function segDist3(x, y, a, b) {
    const dx = b.x - a.x, dy = b.y - a.y, L = dx * dx + dy * dy;
    const t0 = L ? Math.max(0, Math.min(1, ((x - a.x) * dx + (y - a.y) * dy) / L)) : 0;
    return Math.hypot(x - (a.x + t0 * dx), y - (a.y + t0 * dy));
  }
  function edgeDist(x, y, pts, closed = true) {
    let d = Infinity;
    const n = pts.length;
    for (let i = 0; i < (closed ? n : n - 1); i++) d = Math.min(d, segDist3(x, y, pts[i], pts[(i + 1) % n]));
    return d;
  }
  function rng(seed) {
    let a = seed >>> 0 || 1;
    return () => {
      a = a + 1831565813 >>> 0;
      let x = a;
      x = Math.imul(x ^ x >>> 15, x | 1);
      x ^= x + Math.imul(x ^ x >>> 7, x | 61);
      return ((x ^ x >>> 14) >>> 0) / 4294967296;
    };
  }
  function shares(mix, n) {
    const tot = mix.reduce((a, m) => a + m.pct, 0) || 1;
    const raw = mix.map((m) => m.pct / tot * n), out = raw.map(Math.floor);
    let left = n - out.reduce((a, b) => a + b, 0);
    const order2 = raw.map((r, i) => [r - Math.floor(r), i]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
    for (let k = 0; left > 0; k = (k + 1) % order2.length, left--) out[order2[k][1]]++;
    return out;
  }
  var PLANT_LIST = 2;
  var LIST_CHANGES = { 1: { "populus-nigra": 6 } };
  var spacingSig = (it) => it.mix ? it.mix.map((m) => m.key + ":" + m.pct).join(",") : it.key;
  var keptFor = (it) => it.spacingFor === spacingSig(it);
  function listSpacingM(it, index, edition = PLANT_LIST) {
    var _a;
    const old = edition < PLANT_LIST ? LIST_CHANGES[edition] || {} : {};
    const of = (key) => {
      if (old[key] != null) return old[key];
      const sp = index.get(key);
      return sp ? spacingOf(sp, it.pattern) : null;
    };
    if (!it.mix) return (_a = of(it.key)) != null ? _a : 0.4;
    let w = 0, s = 0;
    for (const m of it.mix) {
      const v2 = of(m.key);
      if (v2 != null) {
        w += m.pct;
        s += m.pct * v2;
      }
    }
    return w > 0 && s > 0 ? s / w : 0.5;
  }
  function usedSpacingM(it, index) {
    if (it.spacing) return it.spacing;
    if (!keptFor(it)) return listSpacingM(it, index);
    if (it.spacingUsed) return it.spacingUsed;
    return listSpacingM(it, index, it.oldList || PLANT_LIST);
  }
  function bedSpacingM(bed, index) {
    return usedSpacingM(bed, index);
  }
  function bedFill(bed, index, units, keep = null) {
    const um = unitM(units), sM = bedSpacingM(bed, index), s = sM / um;
    const pts = bed.pts, A = area3(pts);
    const out = [];
    let capped = false;
    if (s > 0 && pts.length >= 3) {
      const a = bed.angle * Math.PI / 180, ca3 = Math.cos(a), sa = Math.sin(a);
      const o = pts[0];
      const loc = pts.map((p) => ({ x: (p.x - o.x) * ca3 + (p.y - o.y) * sa, y: -(p.x - o.x) * sa + (p.y - o.y) * ca3 }));
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const p of loc) {
        x0 = Math.min(x0, p.x);
        y0 = Math.min(y0, p.y);
        x1 = Math.max(x1, p.x);
        y1 = Math.max(y1, p.y);
      }
      const tri = bed.pattern !== "square", dy = tri ? s * Math.sqrt(3) / 2 : s, edge = s / 2 - 1e-9;
      let row = 0;
      for (let y = y0 + s / 2; y <= y1 && !capped; y += dy, row++) {
        const shift = tri && row % 2 ? s / 2 : 0;
        for (let x = x0 + s / 2 + shift; x <= x1; x += s) {
          if (!inside2(x, y, loc) || edgeDist(x, y, loc) < edge) continue;
          const wx = o.x + x * ca3 - y * sa, wy = o.y + x * sa + y * ca3;
          if (keep && !keep(wx, wy, s)) continue;
          if (out.length >= MAX_FILL) {
            capped = true;
            break;
          }
          out.push({ x: wx, y: wy });
        }
      }
      if (!out.length) {
        const cx = pts.reduce((v2, p) => v2 + p.x, 0) / pts.length, cy = pts.reduce((v2, p) => v2 + p.y, 0) / pts.length;
        if (inside2(cx, cy, pts) && (!keep || keep(cx, cy, 0))) out.push({ x: cx, y: cy });
      }
    }
    const n = out.length, counts = {}, cnt = shares(bed.mix, n), order2 = out.map((_, i) => i), r = rng(bed.seed);
    for (let i = n - 1; i > 0; i--) {
      const j = Math.floor(r() * (i + 1));
      [order2[i], order2[j]] = [order2[j], order2[i]];
    }
    let k = 0;
    bed.mix.forEach((m, mi) => {
      for (let c = 0; c < cnt[mi]; c++) {
        const q = out[order2[k++]];
        q.key = m.key;
        q.mi = mi;
      }
      counts[m.key] = (counts[m.key] || 0) + cnt[mi];
    });
    return { pts: out, counts, mixCounts: cnt, spacing: s, area: A, capped };
  }
  function hedgeFill(hedge, index, units) {
    const sp = index.get(hedge.key), um = unitM(units);
    const s = usedSpacingM(hedge, index) / um, gap = hedge.rowGap / um;
    const P4 = hedge.pts, out = [];
    let length = 0, capped = false;
    for (let i = 0; i + 1 < P4.length; i++) length += Math.hypot(P4[i + 1].x - P4[i].x, P4[i + 1].y - P4[i].y);
    if (!(s > 0) || length <= 0) return { pts: out, length, spacing: s, capped };
    const along = (d) => {
      let acc = 0;
      for (let i = 0; i + 1 < P4.length; i++) {
        const L = Math.hypot(P4[i + 1].x - P4[i].x, P4[i + 1].y - P4[i].y);
        if (d <= acc + L || i === P4.length - 2) {
          const f = L ? (d - acc) / L : 0, ux = L ? (P4[i + 1].x - P4[i].x) / L : 1, uy = L ? (P4[i + 1].y - P4[i].y) / L : 0;
          return { x: P4[i].x + f * (P4[i + 1].x - P4[i].x), y: P4[i].y + f * (P4[i + 1].y - P4[i].y), ux, uy };
        }
        acc += L;
      }
      return null;
    };
    const n = Math.min(MAX_FILL, Math.max(1, Math.floor(length / s + 1e-9) + 1)), start = (length - (n - 1) * s) / 2;
    if (n === MAX_FILL) capped = true;
    const rows = hedge.rows === 2 ? [[-gap / 2, 0, n], [gap / 2, s / 2, Math.min(n - 1, MAX_FILL - n)]] : [[0, 0, n]];
    for (const [off, shift, count2] of rows) {
      for (let k = 0; k < count2; k++) {
        const q = along(start + shift + k * s);
        out.push({ x: q.x - q.uy * off, y: q.y + q.ux * off, key: hedge.key });
      }
    }
    return { pts: out, length, spacing: s, capped };
  }
  function offsetLine(pts, d) {
    const n = pts.length, out = [];
    const nrm = (a, b) => {
      const L = Math.hypot(b.x - a.x, b.y - a.y) || 1;
      return { x: -(b.y - a.y) / L, y: (b.x - a.x) / L };
    };
    for (let i = 0; i < n; i++) {
      const n0 = i > 0 ? nrm(pts[i - 1], pts[i]) : null, n1 = i < n - 1 ? nrm(pts[i], pts[i + 1]) : null;
      let m = n0 && n1 ? { x: n0.x + n1.x, y: n0.y + n1.y } : n0 || n1;
      const L = Math.hypot(m.x, m.y) || 1;
      m = { x: m.x / L, y: m.y / L };
      const cos = n0 && n1 ? Math.max(0.25, m.x * n1.x + m.y * n1.y) : 1;
      out.push({ x: pts[i].x + m.x * d / cos, y: pts[i].y + m.y * d / cos });
    }
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/freeform.js
  var planPoints = (mesh) => {
    const out = [];
    for (let i = 0; i < mesh.positions.length; i += 3) out.push({ x: mesh.positions[i], y: mesh.positions[i + 1] });
    return out;
  };
  function convexHull2(pts) {
    const p = [...pts].sort((a, b) => a.x - b.x || a.y - b.y), cross3 = (o, a, b) => (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
    if (p.length < 3) return p;
    const lo = [], hi = [];
    for (const q of p) {
      while (lo.length >= 2 && cross3(lo[lo.length - 2], lo[lo.length - 1], q) <= 0) lo.pop();
      lo.push(q);
    }
    for (let i = p.length - 1; i >= 0; i--) {
      const q = p[i];
      while (hi.length >= 2 && cross3(hi[hi.length - 2], hi[hi.length - 1], q) <= 0) hi.pop();
      hi.push(q);
    }
    return [...lo.slice(0, -1), ...hi.slice(0, -1)];
  }
  function toWorld(rec, units) {
    const k = 1 / (1e3 * unitM(units)), a = rec.at.rot * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
    return (x, y) => ({ x: rec.at.x + (x * c - y * s) * k, y: rec.at.y + (x * s + y * c) * k });
  }
  function footprint(rec, units) {
    const w = toWorld(rec, units);
    return convexHull2(planPoints(rec.mesh)).map((p) => w(p.x, p.y));
  }
  function placed2(rec, surface, units) {
    var _a;
    const fp = footprint(rec, units), um = unitM(units);
    const zs = [];
    if (surface) {
      for (let i = 0; i < fp.length; i++) {
        const p = fp[i], q = fp[(i + 1) % fp.length];
        for (const r of [p, { x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 }]) {
          const z = surface.elevationAt(r.x, r.y, 1e-6);
          if (z !== null) zs.push(z);
        }
      }
      const cz = surface.elevationAt(rec.at.x, rec.at.y, 1e-6);
      if (cz !== null) zs.push(cz);
    }
    const ground2 = zs.length ? { min: Math.min(...zs), mean: zs.reduce((a, b) => a + b, 0) / zs.length } : { min: 0, mean: 0 };
    const zmin = Math.min(...rec.mesh.positions.filter((_, i) => i % 3 === 2)) / 1e3 / um;
    const base = rec.base === "cut" ? (_a = rec.baseZ) != null ? _a : ground2.mean : ground2.min;
    const w = toWorld(rec, units), P4 = rec.mesh.positions, positions = [];
    for (let i = 0; i < P4.length; i += 3) {
      const q = w(P4[i], P4[i + 1]);
      positions.push(q.x, q.y, base + P4[i + 2] / 1e3 / um - zmin);
    }
    let below = 0;
    if (surface && rec.base === "follow") {
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const p of fp) {
        x0 = Math.min(x0, p.x);
        y0 = Math.min(y0, p.y);
        x1 = Math.max(x1, p.x);
        y1 = Math.max(y1, p.y);
      }
      const cell = Math.max((x1 - x0) / 40, (y1 - y0) / 40, 1e-6);
      for (let x = x0 + cell / 2; x < x1; x += cell) for (let y = y0 + cell / 2; y < y1; y += cell) {
        if (!inside2(x, y, fp)) continue;
        const g = surface.elevationAt(x, y, 1e-6);
        if (g !== null && g > base) below += (g - base) * cell * cell;
      }
      below *= __pow(um, 3);
    }
    return { base, positions, footprint: fp, belowGround: below };
  }
  function freeformGradeItems(ls, units) {
    return ((ls == null ? void 0 : ls.freeform) || []).filter((f) => f.base === "cut").map((f) => ({ id: f.id, kind: "ls-freeform", name: f.name, patch: (surf) => {
      const pl = placed2(f, surf, units), z = pl.base;
      const dl = daylightPad(surf, { pts: pl.footprint, z, cut: f.cut, fill: f.fill });
      if (dl.problems.length || !dl.rays.length) return { problems: dl.problems, region: null, points: [], breaklines: [], info: dl };
      const bl = [{ name: f.name, pts: [...dl.poly, dl.poly[0]].map((p) => ({ x: p.x, y: p.y, z })) }, { name: f.name + " daylight", pts: [...dl.daylight, dl.daylight[0]] }];
      for (const r of dl.rays) if (r.d > 1e-6) bl.push({ name: "slope", pts: [{ x: r.x0, y: r.y0, z }, { x: r.x, y: r.y, z: r.z }] });
      return { problems: [], region: dl.daylight, points: [], breaklines: bl, info: { kind: "freeform", z } };
    } }));
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/grade.js
  var fin30 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  function planeZ(pts, z0, fall) {
    const cx = pts.reduce((s, p) => s + p.x, 0) / pts.length, cy = pts.reduce((s, p) => s + p.y, 0) / pts.length;
    if (!fall) return pts.map((p) => ({ x: p.x, y: p.y, z: z0 }));
    const a = fall.dir * Math.PI / 180, g = fall.pct / 100;
    return pts.map((p) => ({ x: p.x, y: p.y, z: z0 - g * ((p.x - cx) * Math.cos(a) + (p.y - cy) * Math.sin(a)) }));
  }
  function meanGround(surface, pts) {
    if (!surface) return null;
    let s = 0, n = 0;
    for (let i = 0; i < pts.length; i++) {
      const a = pts[i], b = pts[(i + 1) % pts.length];
      for (const q of [a, { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }]) {
        const z = surface.elevationAt(q.x, q.y, 1e-6);
        if (z !== null) {
          s += z;
          n++;
        }
      }
    }
    return n ? s / n : null;
  }
  function swalePatch(surface, sw, units) {
    const P4 = sw.pts, problems = [];
    let L = 0;
    const segs = [];
    for (let i = 0; i + 1 < P4.length; i++) {
      const l = Math.hypot(P4[i + 1].x - P4[i].x, P4[i + 1].y - P4[i].y);
      if (l > 1e-9) segs.push({ a: P4[i], b: P4[i + 1], l, s0: L });
      L += l;
    }
    if (!segs.length) return { problems: [t("ls.g.err.short")], region: null, points: [], breaklines: [], info: null };
    const step = Math.max(units === "m" ? 0.5 : 1.5, Math.min(L / 200, Math.max(sw.bottom, units === "m" ? 1 : 3)));
    const stations2 = [];
    for (let s = 0; s < L; s += step) stations2.push(s);
    stations2.push(L);
    for (const g of segs) if (g.s0 > 0) stations2.push(g.s0);
    stations2.sort((a, b) => a - b);
    const at = (s) => {
      const g = segs.find((q) => s <= q.s0 + q.l + 1e-9) || segs[segs.length - 1];
      const f = (s - g.s0) / g.l;
      return { x: g.a.x + f * (g.b.x - g.a.x), y: g.a.y + f * (g.b.y - g.a.y), ux: (g.b.x - g.a.x) / g.l, uy: (g.b.y - g.a.y) / g.l };
    };
    const g0 = surface.elevationAt(P4[0].x, P4[0].y, 1e-6);
    if (g0 === null) return { problems: [t("ls.g.err.off")], region: null, points: [], breaklines: [], info: null };
    const left = [], right = [], bl = [], br = [], cl = [], rays = [];
    let last = Infinity;
    for (const s of stations2) {
      const q = at(s), gz = surface.elevationAt(q.x, q.y, 1e-6);
      if (gz === null) {
        problems.push(t("ls.g.err.offat", { s: s.toFixed(1) }));
        continue;
      }
      let zb = sw.fall ? g0 - sw.depth - sw.fall / 100 * s : gz - sw.depth;
      if (!sw.fall) zb = Math.min(zb, last);
      last = zb;
      const nx = -q.uy, ny = q.ux, h = sw.bottom / 2;
      const pl = { x: q.x + nx * h, y: q.y + ny * h, z: zb }, pr = { x: q.x - nx * h, y: q.y - ny * h, z: zb };
      const rl = castSlope(surface, pl, nx, ny, zb, sw.side, sw.side), rr = castSlope(surface, pr, -nx, -ny, zb, sw.side, sw.side);
      left.push({ x: rl.x, y: rl.y, z: rl.z });
      right.push({ x: rr.x, y: rr.y, z: rr.z });
      bl.push(pl);
      br.push(pr);
      cl.push({ x: q.x, y: q.y, z: zb });
      rays.push(rl, rr);
    }
    if (left.length < 2) return { problems: problems.length ? problems : [t("ls.g.err.off")], region: null, points: [], breaklines: [], info: null };
    const region = [...left, ...right.slice().reverse()];
    if (Math.abs(polyArea(region)) < 1e-9) return { problems: [t("ls.g.err.flat")], region: null, points: [], breaklines: [], info: null };
    const breaklines = [{ name: "swale-left", pts: left }, { name: "swale-right", pts: right }];
    if (sw.bottom > 1e-6) breaklines.push({ name: "swale-bottom-left", pts: bl }, { name: "swale-bottom-right", pts: br });
    else breaklines.push({ name: "swale-bottom", pts: cl });
    breaklines.push({ name: "swale-end", pts: [left[0], ...sw.bottom > 1e-6 ? [bl[0], br[0]] : [cl[0]], right[0]] });
    breaklines.push({ name: "swale-end", pts: [left.at(-1), ...sw.bottom > 1e-6 ? [bl.at(-1), br.at(-1)] : [cl.at(-1)], right.at(-1)] });
    return { problems: [], region, points: [], breaklines, info: { kind: "swale", bottom: cl, left, right, rays, length: L, fallAt: cl.length > 1 ? (cl[0].z - cl.at(-1).z) / L : 0, offNotes: problems } };
  }
  function areaPatch(surface, a) {
    const edge = [];
    for (let i = 0; i < a.pts.length; i++) {
      const p = a.pts[i], q = a.pts[(i + 1) % a.pts.length];
      const n = Math.max(1, Math.ceil(Math.hypot(q.x - p.x, q.y - p.y) / Math.max(1e-6, Math.sqrt(Math.abs(polyArea(a.pts))) / 20)));
      for (let k = 0; k < n; k++) {
        const x = p.x + (q.x - p.x) * k / n, y = p.y + (q.y - p.y) * k / n;
        const z = surface.elevationAt(x, y, 1e-6);
        if (z === null) return { problems: [t("ls.g.err.off")], region: null, points: [], breaklines: [], info: null };
        edge.push({ x, y, z });
      }
    }
    const inside4 = (p) => pointInPoly(p.x, p.y, a.pts);
    const spots = a.spots.filter(inside4).map((s) => ({ x: s.x, y: s.y, z: s.z }));
    const contours = a.contours.map((c) => ({ name: "contour " + c.z, pts: c.pts.filter(inside4).map((p) => ({ x: p.x, y: p.y, z: c.z })) })).filter((c) => c.pts.length >= 2);
    return { problems: [], region: a.pts.map((p) => ({ x: p.x, y: p.y })), points: spots, breaklines: [{ name: a.name, pts: [...edge, edge[0]] }, ...contours], info: { kind: "area", spots: spots.length, contours: contours.length } };
  }
  function gradeItems(ls, units, opts = {}) {
    const out = [];
    for (const g of (ls == null ? void 0 : ls.grading) || []) {
      if (g.kind === "swale") {
        out.push({ id: g.id, kind: "ls-swale", name: g.name, patch: (surf) => swalePatch(surf, g, units) });
        continue;
      }
      if (g.kind === "area") {
        out.push({ id: g.id, kind: "ls-area", name: g.name, patch: (surf) => areaPatch(surf, g) });
        continue;
      }
      out.push({ id: g.id, kind: "ls-" + g.kind, name: g.name, patch: (surf) => {
        var _a, _b;
        const mg = meanGround(surf, g.pts);
        if (mg === null) return { problems: [t("ls.g.err.off")], region: null, points: [], breaklines: [], info: null };
        const z0 = g.kind === "berm" ? mg + g.height : (_a = g.z) != null ? _a : mg;
        const pts = g.kind === "platform" ? planeZ(g.pts, z0, g.fall) : g.pts.map((p) => ({ x: p.x, y: p.y, z: z0 }));
        const dl = daylightPad(surf, { pts, z: z0, cut: g.cut, fill: g.fill, sides: g.sides || null, id: g.id, name: g.name, about: { kind: "ls-grade", id: g.id } });
        if (dl.problems.length || !dl.rays.length) return { problems: dl.problems.length ? dl.problems : [t("grade.none")], region: null, points: [], breaklines: [], info: dl };
        const zv = (p) => fin30(p.z) ? p.z : z0;
        const bl = [{ name: g.name, pts: [...dl.poly, dl.poly[0]].map((p) => ({ x: p.x, y: p.y, z: zv(p) })) }, { name: g.name + " daylight", pts: [...dl.daylight, dl.daylight[0]] }];
        for (const r of dl.rays) if (r.d > 1e-6) bl.push({ name: "slope", pts: [{ x: r.x0, y: r.y0, z: (_b = r.z0) != null ? _b : z0 }, { x: r.x, y: r.y, z: r.z }] });
        return { problems: [], region: dl.daylight, points: [], breaklines: bl, info: __spreadProps(__spreadValues({}, dl), { z: z0, kind: g.kind }) };
      } });
    }
    out.push(...hardGradeItems(ls, units, opts), ...areaGradeItems(ls), ...freeformGradeItems(ls, units));
    return orderItems(out, ls == null ? void 0 : ls.stack);
  }
  function slopeClasses(surface, limits = [0.05, 1 / 3]) {
    const { X, Y, tris, nT, ox, oy } = surface, counts = new Array(limits.length + 1).fill(0), out = [], area5 = new Array(limits.length + 1).fill(0);
    for (let k = 0; k < nT; k++) {
      const s = surface.slopeOf(k).slope;
      let c = 0;
      while (c < limits.length && s > limits[c] + 1e-12) c++;
      const a = tris[3 * k], b = tris[3 * k + 1], d = tris[3 * k + 2];
      const ar = Math.abs((X[b] - X[a]) * (Y[d] - Y[a]) - (Y[b] - Y[a]) * (X[d] - X[a])) / 2;
      counts[c]++;
      area5[c] += ar;
      out.push({ cls: c, slope: s, pts: [{ x: X[a] + ox, y: Y[a] + oy }, { x: X[b] + ox, y: Y[b] + oy }, { x: X[d] + ox, y: Y[d] + oy }] });
    }
    return { counts, area: area5, tris: out };
  }
  function flowArrows(surface, spacing, { max = 2e4, minSlope = 1e-4 } = {}) {
    const b = surface.stats().bounds, out = [];
    if (!(spacing > 0)) return out;
    const nx = Math.floor((b.maxX - b.minX) / spacing), ny = Math.floor((b.maxY - b.minY) / spacing);
    if (nx * ny > max) return flowArrows(surface, spacing * Math.sqrt(nx * ny / max), { max, minSlope });
    for (let i = 0; i <= nx; i++) for (let j = 0; j <= ny; j++) {
      const x = b.minX + (i + 0.5) * spacing, y = b.minY + (j + 0.5) * spacing;
      const hit = surface.locate(x - surface.ox, y - surface.oy);
      if (!hit) continue;
      const s = surface.slopeOf(hit.t);
      if (s.slope < minSlope) continue;
      out.push({ x, y, ux: -s.gx / s.slope, uy: -s.gy / s.slope, slope: s.slope });
    }
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/paving-patterns.js
  var NEW_KINDS = ["bond3", "basketweave", "ashlar", "flagstone", "setts", "hexagon"];
  function seeded(seed) {
    let s = seed >>> 0;
    return () => {
      s = s + 1831565813 >>> 0;
      let t2 = s;
      t2 = Math.imul(t2 ^ t2 >>> 15, t2 | 1);
      t2 ^= t2 + Math.imul(t2 ^ t2 >>> 7, t2 | 61);
      return ((t2 ^ t2 >>> 14) >>> 0) / 4294967296;
    };
  }
  var hash2 = (i, j) => {
    let h = Math.imul(i | 0, 374761393) + Math.imul(j | 0, 668265263) >>> 0;
    h = Math.imul(h ^ h >>> 13, 1274126177) >>> 0;
    return ((h ^ h >>> 16) >>> 0) / 4294967296;
  };
  var P = (x, y) => ({ x, y });
  var line2 = (add, x1, y1, x2, y2) => add(P(x1, y1), P(x2, y2));
  function pavingSegments(kind, { x0, y0, x1, y1, w, l, joint }, add) {
    const W = w + joint, Lg = l + joint;
    const eps = 1e-9 * Math.max(1, x1 - x0, y1 - y0);
    if (kind === "bond3") {
      for (let k = 1; y0 + k * W < y1 - eps; k++) if (!line2(add, x0, y0 + k * W, x1, y0 + k * W)) return false;
      for (let row = 0; y0 + row * W < y1 - eps; row++) {
        const y = y0 + row * W, shift = row % 3 * Lg / 3;
        for (let k = 0; x0 + shift + k * Lg < x1 - eps; k++) {
          const x = x0 + shift + k * Lg;
          if (x > x0 + eps && !line2(add, x, y, x, y + W)) return false;
        }
      }
      return true;
    }
    if (kind === "basketweave") {
      const S = Lg;
      for (let k = 1; y0 + k * S < y1 - eps; k++) if (!line2(add, x0, y0 + k * S, x1, y0 + k * S)) return false;
      for (let k = 1; x0 + k * S < x1 - eps; k++) if (!line2(add, x0 + k * S, y0, x0 + k * S, y1)) return false;
      for (let j = 0; y0 + j * S < y1 - eps; j++) for (let i = 0; x0 + i * S < x1 - eps; i++) {
        const bx = x0 + i * S, by = y0 + j * S;
        const ok = (i + j) % 2 === 0 ? line2(add, bx, by + S / 2, bx + S, by + S / 2) : line2(add, bx + S / 2, by, bx + S / 2, by + S);
        if (!ok) return false;
      }
      return true;
    }
    if (kind === "ashlar") {
      const heights2 = [W, W * 1.5, W * 2];
      let y = y0;
      for (let row = 0; y < y1 - eps; row++) {
        const h = heights2[row % 3];
        if (row > 0 && !line2(add, x0, y, x1, y)) return false;
        const rnd = seeded(row * 7919 + 11), lens = Array.from({ length: 7 }, () => Lg * (0.6 + rnd() * 0.9)), period = lens.reduce((a, b) => a + b, 0);
        let x = (Math.floor(x0 / period) - 1) * period, k = 0;
        for (; x < x1 + period; k++) {
          x += lens[k % 7];
          if (x > x0 + eps && x < x1 - eps && !line2(add, x, y, x, Math.min(y + h, y1))) return false;
        }
        y += h;
      }
      return true;
    }
    if (kind === "setts") {
      const s = Math.max(w, joint * 2), step = s + joint;
      for (let row = Math.floor(y0 / step) - 1; row * step < y1; row++) {
        const off = row % 2 ? step / 2 : 0;
        for (let col = Math.floor((x0 - off) / step) - 1; col * step + off < x1; col++) {
          const x = col * step + off, y = row * step;
          if (x + s < x0 || x > x1 || y + s < y0 || y > y1) continue;
          const c = [P(x, y), P(x + s, y), P(x + s, y + s), P(x, y + s)];
          for (let e = 0; e < 4; e++) if (!add(c[e], c[(e + 1) % 4])) return false;
        }
      }
      return true;
    }
    if (kind === "hexagon") {
      const r = Lg / 2, hh = Math.sqrt(3) / 2 * r;
      for (let i = Math.floor((x0 - r * 2) / (1.5 * r)); i * 1.5 * r < x1 + r; i++) {
        for (let j = Math.floor((y0 - 2 * hh) / (2 * hh)) - 1; j * 2 * hh < y1 + hh; j++) {
          const cx = i * 1.5 * r, cy = (j + (i % 2 + 2) % 2 * 0.5) * 2 * hh;
          const v2 = [P(cx + r, cy), P(cx + r / 2, cy + hh), P(cx - r / 2, cy + hh), P(cx - r, cy), P(cx - r / 2, cy - hh), P(cx + r / 2, cy - hh)];
          if (cx + r < x0 || cx - r > x1 || cy + hh < y0 || cy - hh > y1) continue;
          for (const e of [[1, 2], [2, 3], [3, 4]]) if (!add(v2[e[0]], v2[e[1]])) return false;
        }
      }
      return true;
    }
    if (kind === "flagstone") {
      const S = Lg * 1.2, J = 0.32 * S;
      const pt = (i, j) => P(i * S + (hash2(i, j) - 0.5) * 2 * J, j * S + (hash2(j + 977, i - 313) - 0.5) * 2 * J);
      for (let j = Math.floor(y0 / S) - 1; j * S < y1 + S; j++) for (let i = Math.floor(x0 / S) - 1; i * S < x1 + S; i++) {
        const a = pt(i, j);
        if (a.x < x0 - S || a.x > x1 + S || a.y < y0 - S || a.y > y1 + S) continue;
        if (!add(a, pt(i + 1, j))) return false;
        if (!add(a, pt(i, j + 1))) return false;
      }
      return true;
    }
    return true;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/landscape/hardscape.js
  var HARD_KINDS = ["paving", "path", "wall", "kerb", "ramp", "steps"];
  var PATTERNS = ["none", "grid", "stretcher", "herringbone", ...NEW_KINDS];
  var fin31 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var str6 = (v2, n = 120) => String(v2 != null ? v2 : "").replace(/[\u0000-\u001f\u007f]/g, " ").slice(0, n);
  var XY2 = (q) => q && fin31(q.x) && fin31(q.y) && Math.abs(q.x) < 1e9 && Math.abs(q.y) < 1e9 ? { x: q.x, y: q.y } : null;
  var pos2 = (v2, d, max = 1e4, min = 0) => fin31(v2) && v2 > min && v2 <= max ? v2 : d;
  var nz = (v2) => fin31(v2) && Math.abs(v2) < 1e6 ? v2 : null;
  function hardDefaults(units) {
    const m = units === "m", L = (mv, fv) => m ? mv : fv;
    return {
      paving: { edge: L(0.15, 0.5), pattern: { kind: "stretcher", w: L(0.1, 0.33), l: L(0.2, 0.66), joint: L(5e-3, 0.016), angle: 0 }, layers: [{ name: t("ls.h.l.pavers"), thickness: L(0.06, 0.2) }, { name: t("ls.h.l.bedding"), thickness: L(0.03, 0.1) }, { name: t("ls.h.l.base"), thickness: L(0.15, 0.5) }] },
      path: { width: L(1.2, 4), crossfall: 2, edge: L(0.05, 0.17), maxGrade: 5, layers: [{ name: t("ls.h.l.gravel"), thickness: L(0.05, 0.17) }, { name: t("ls.h.l.base"), thickness: L(0.1, 0.33) }] },
      wall: { thickness: L(0.3, 1), height: L(0.9, 3), batter: 0, footing: { width: L(0.6, 2), depth: L(0.45, 1.5), step: L(0.15, 0.5) }, coping: { overhang: L(0.03, 0.1), thickness: L(0.05, 0.17) }, drain: L(0.3, 1), engineerFrom: L(1.2, 4) },
      kerb: { width: L(0.125, 0.5), upstand: L(0.1, 0.33), depth: L(0.25, 0.83) },
      ramp: { width: L(1.2, 4), maxGrade: 8.33, landingEvery: L(0.75, 2.5), landing: L(1.5, 5), widthMin: L(0.9, 3) },
      steps: { width: L(1.2, 4), riserMax: L(0.17, 0.583), goingMin: L(0.3, 1), maxRisers: 12, landing: L(1.2, 4), comfort: L(0.63, 2.083) }
    };
  }
  function cleanLayers(a, d) {
    if (!Array.isArray(a)) return d;
    const out = a.slice(0, 8).filter((l) => l && fin31(l.thickness) && l.thickness > 0 && l.thickness < 100).map((l) => ({ name: str6(l.name, 60) || "\u2014", thickness: l.thickness }));
    return out.length ? out : d;
  }
  function cleanHardscape(list2, units) {
    const D3 = hardDefaults(units), out = [];
    if (!Array.isArray(list2)) return out;
    for (const h of list2.slice(0, 2e3)) {
      if (!h || typeof h !== "object" || !HARD_KINDS.includes(h.kind) || !/^l\d{1,16}$/.test(String(h.id))) continue;
      const pts = (Array.isArray(h.pts) ? h.pts.slice(0, 5e3) : []).map(XY2).filter(Boolean);
      const closed = h.kind === "paving";
      if (pts.length < (closed ? 3 : 2)) continue;
      const lk = cleanLink(h.link);
      const base = __spreadValues({ id: h.id, kind: h.kind, name: str6(h.name) || t("ls.h.k." + h.kind), pts }, lk ? { link: lk } : {});
      if (h.kind === "paving") {
        const f = h.falls && typeof h.falls === "object" ? h.falls : {};
        const mode = ["none", "cross", "drain"].includes(f.mode) ? f.mode : "none";
        const falls = { mode, pct: pos2(f.pct, 1.5, 50), dir: fin31(f.dir) ? (f.dir % 360 + 360) % 360 : 0, drain: XY2(f.drain) };
        if (mode === "drain" && !falls.drain) falls.mode = "none";
        const p = h.pattern && typeof h.pattern === "object" ? h.pattern : {};
        out.push(__spreadProps(__spreadValues({}, base), {
          level: nz(h.level),
          falls,
          edge: fin31(h.edge) && h.edge >= 0 && h.edge < 100 ? h.edge : D3.paving.edge,
          pattern: { kind: PATTERNS.includes(p.kind) ? p.kind : D3.paving.pattern.kind, w: pos2(p.w, D3.paving.pattern.w, 100), l: pos2(p.l, D3.paving.pattern.l, 100), joint: fin31(p.joint) && p.joint >= 0 && p.joint < 10 ? p.joint : D3.paving.pattern.joint, angle: fin31(p.angle) ? p.angle % 360 : 0 },
          layers: cleanLayers(h.layers, D3.paving.layers),
          grade: h.grade !== false
        }));
      } else if (h.kind === "path") {
        out.push(__spreadProps(__spreadValues({}, base), {
          width: pos2(h.width, D3.path.width, 1e3),
          crossfall: fin31(h.crossfall) && h.crossfall >= 0 && h.crossfall <= 50 ? h.crossfall : D3.path.crossfall,
          edge: fin31(h.edge) && h.edge >= 0 && h.edge < 100 ? h.edge : D3.path.edge,
          layers: cleanLayers(h.layers, D3.path.layers),
          maxGrade: pos2(h.maxGrade, D3.path.maxGrade, 100),
          grade: h.grade !== false
        }));
      } else if (h.kind === "wall") {
        const fo = h.footing || {}, co = h.coping || {};
        out.push(__spreadProps(__spreadValues(__spreadValues(__spreadProps(__spreadValues({}, base), {
          wall: h.wall === "freestanding" ? "freestanding" : "retaining",
          thickness: pos2(h.thickness, D3.wall.thickness, 100),
          top: nz(h.top),
          height: pos2(h.height, D3.wall.height, 1e3),
          batter: fin31(h.batter) && h.batter >= 0 && h.batter < 45 ? h.batter : 0,
          footing: { width: pos2(fo.width, D3.wall.footing.width, 100), depth: pos2(fo.depth, D3.wall.footing.depth, 100), step: pos2(fo.step, D3.wall.footing.step, 100) },
          coping: { overhang: fin31(co.overhang) && co.overhang >= 0 && co.overhang < 10 ? co.overhang : D3.wall.coping.overhang, thickness: fin31(co.thickness) && co.thickness >= 0 && co.thickness < 10 ? co.thickness : D3.wall.coping.thickness },
          drain: fin31(h.drain) && h.drain >= 0 && h.drain < 100 ? h.drain : D3.wall.drain,
          material: str6(h.material, 60) || t("ls.h.m.wall")
        }), h.retain === true ? { retain: true } : {}), h.wall !== "freestanding" && h.grade === true ? { grade: true } : {}), {
          foot: nz(h.foot)
        }));
      } else if (h.kind === "kerb") {
        out.push(__spreadProps(__spreadValues({}, base), { width: pos2(h.width, D3.kerb.width, 10), upstand: fin31(h.upstand) && h.upstand >= 0 && h.upstand < 10 ? h.upstand : D3.kerb.upstand, depth: pos2(h.depth, D3.kerb.depth, 10) }));
      } else if (h.kind === "ramp") {
        out.push(__spreadProps(__spreadValues(__spreadValues({}, base), h.grade === true ? { grade: true } : {}), { width: pos2(h.width, D3.ramp.width, 100), zStart: nz(h.zStart), zEnd: nz(h.zEnd), maxGrade: pos2(h.maxGrade, D3.ramp.maxGrade, 100), landingEvery: pos2(h.landingEvery, D3.ramp.landingEvery, 100), landing: pos2(h.landing, D3.ramp.landing, 100) }));
      } else {
        out.push(__spreadProps(__spreadValues(__spreadValues({}, base), h.grade === true ? { grade: true } : {}), {
          pts: pts.slice(0, 2),
          width: pos2(h.width, D3.steps.width, 100),
          zBottom: nz(h.zBottom),
          zTop: nz(h.zTop),
          riserMax: pos2(h.riserMax, D3.steps.riserMax, 10),
          goingMin: pos2(h.goingMin, D3.steps.goingMin, 10),
          maxRisers: Number.isInteger(h.maxRisers) && h.maxRisers >= 2 && h.maxRisers <= 50 ? h.maxRisers : D3.steps.maxRisers,
          landing: pos2(h.landing, D3.steps.landing, 100)
        }));
      }
    }
    return out;
  }
  function walk(P4) {
    const segs = [];
    let L = 0;
    for (let i = 0; i + 1 < P4.length; i++) {
      const l = Math.hypot(P4[i + 1].x - P4[i].x, P4[i + 1].y - P4[i].y);
      if (l > 1e-9) segs.push({ a: P4[i], b: P4[i + 1], l, s0: L });
      L += l;
    }
    const at = (s) => {
      const g = segs.find((q) => s <= q.s0 + q.l + 1e-9) || segs[segs.length - 1];
      const f = (s - g.s0) / g.l;
      return { x: g.a.x + f * (g.b.x - g.a.x), y: g.a.y + f * (g.b.y - g.a.y), ux: (g.b.x - g.a.x) / g.l, uy: (g.b.y - g.a.y) / g.l };
    };
    return { segs, L, at };
  }
  function stations(w, step) {
    const out = [];
    for (let s = 0; s < w.L; s += step) out.push(s);
    out.push(w.L);
    for (const g of w.segs) if (g.s0 > 0) out.push(g.s0);
    return [...new Set(out.map((v2) => Math.round(v2 * 1e6) / 1e6))].sort((a, b) => a - b);
  }
  var ground = (sf, x, y) => sf ? sf.elevationAt(x, y, 1e-6) : null;
  function pavingSurface(p, surface) {
    var _a, _b;
    const z0 = (_b = (_a = p.level) != null ? _a : meanGround(surface, p.pts)) != null ? _b : 0;
    const f = p.falls;
    if (f.mode === "cross") return { corners: planeZ(p.pts, z0, { pct: f.pct, dir: f.dir }), drain: null, z0 };
    if (f.mode === "drain" && f.drain) {
      const d = f.drain;
      return { corners: p.pts.map((q) => ({ x: q.x, y: q.y, z: z0 + f.pct / 100 * Math.hypot(q.x - d.x, q.y - d.y) })), drain: { x: d.x, y: d.y, z: z0 }, z0 };
    }
    return { corners: p.pts.map((q) => ({ x: q.x, y: q.y, z: z0 })), drain: null, z0 };
  }
  function clipSeg(a, b, poly) {
    const ts = [0, 1];
    const dx = b.x - a.x, dy = b.y - a.y;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const p = poly[j], q = poly[i], ex = q.x - p.x, ey = q.y - p.y, den = dx * ey - dy * ex;
      if (Math.abs(den) < 1e-15) continue;
      const t1 = ((p.x - a.x) * ey - (p.y - a.y) * ex) / den, u4 = ((p.x - a.x) * dy - (p.y - a.y) * dx) / den;
      if (t1 > 0 && t1 < 1 && u4 >= 0 && u4 <= 1) ts.push(t1);
    }
    ts.sort((x, y) => x - y);
    const out = [];
    for (let k = 0; k + 1 < ts.length; k++) {
      const m = (ts[k] + ts[k + 1]) / 2;
      if (ts[k + 1] - ts[k] > 1e-9 && inside2(a.x + dx * m, a.y + dy * m, poly)) out.push([{ x: a.x + dx * ts[k], y: a.y + dy * ts[k] }, { x: a.x + dx * ts[k + 1], y: a.y + dy * ts[k + 1] }]);
    }
    return out;
  }
  function patternLines(p, { max = 2e4 } = {}) {
    const pat = p.pattern;
    if (!pat || pat.kind === "none") return [];
    const a = pat.angle * Math.PI / 180, ca3 = Math.cos(a), sa = Math.sin(a), o = p.pts[0];
    const loc = p.pts.map((q) => ({ x: (q.x - o.x) * ca3 + (q.y - o.y) * sa, y: -(q.x - o.x) * sa + (q.y - o.y) * ca3 }));
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const q of loc) {
      x0 = Math.min(x0, q.x);
      y0 = Math.min(y0, q.y);
      x1 = Math.max(x1, q.x);
      y1 = Math.max(y1, q.y);
    }
    const W = pat.w + pat.joint, Lg = pat.l + pat.joint, out = [];
    const back = (q) => ({ x: o.x + q.x * ca3 - q.y * sa, y: o.y + q.x * sa + q.y * ca3 });
    const add = (u4, v2) => {
      if (out.length >= max) return false;
      for (const s of clipSeg(u4, v2, loc)) out.push([back(s[0]), back(s[1])]);
      return true;
    };
    if (pat.kind === "grid" || pat.kind === "stretcher") {
      if ((y1 - y0) / W + (x1 - x0) / Lg * ((y1 - y0) / W) > max * 2) return [];
      const eps = 1e-9 * Math.max(1, x1 - x0, y1 - y0);
      for (let k = 1; y0 + k * W < y1 - eps; k++) if (!add({ x: x0, y: y0 + k * W }, { x: x1, y: y0 + k * W })) break;
      for (let row = 0; y0 + row * W < y1 - eps; row++) {
        const y = y0 + row * W, shift = pat.kind === "stretcher" && row % 2 ? Lg / 2 : 0;
        for (let k = 0; x0 + shift + k * Lg < x1 - eps; k++) {
          const x = x0 + shift + k * Lg;
          if (x > x0 + eps && !add({ x, y }, { x, y: y + W })) return out;
        }
      }
      return out;
    }
    if (NEW_KINDS.includes(pat.kind)) {
      const area5 = (x1 - x0) * (y1 - y0), unit3 = Math.max(1e-9, pat.w * pat.l);
      if (area5 / unit3 > max / 2) return [];
      pavingSegments(pat.kind, { x0, y0, x1, y1, w: pat.w, l: pat.l, joint: pat.joint }, (u4, v2) => add(u4, v2));
      return out;
    }
    const units = (x1 - x0) * (y1 - y0) / (pat.w * pat.l);
    if (units > max / 2) return [];
    const step = Lg + W;
    for (let k = Math.floor((x0 - (y1 - y0)) / step) - 1; k * step < x1 + (y1 - y0); k++) {
      for (let j = Math.floor(y0 / W) - 1; j * W < y1 + Lg; j++) {
        const bx = k * step + j * W, by = j * W;
        const rects = [[bx, by, Lg, W], [bx + Lg, by - Lg + W, W, Lg]];
        for (const [rx, ry, rw, rh] of rects) {
          if (rx > x1 || rx + rw < x0 || ry > y1 || ry + rh < y0) continue;
          const c = [{ x: rx, y: ry }, { x: rx + rw, y: ry }, { x: rx + rw, y: ry + rh }, { x: rx, y: ry + rh }];
          for (let e = 0; e < 4; e++) if (!add(c[e], c[(e + 1) % 4])) return out;
        }
      }
    }
    return out;
  }
  function pathStrip(path, surface, { roads = null } = {}) {
    const bodies = (roads || []).filter((r) => {
      var _a;
      return ((_a = r == null ? void 0 : r.poly) == null ? void 0 : _a.length) >= 3;
    });
    let P4 = path.pts;
    if (bodies.length && P4.length >= 2) {
      const inRoad = (q) => bodies.some((r) => inPoly2(q.x, q.y, r.poly)), reach = 2 * path.width;
      const carry = (end, from) => {
        const L = Math.hypot(end.x - from.x, end.y - from.y);
        if (!(L > 1e-9) || inRoad(end)) return null;
        const far = { x: end.x + (end.x - from.x) / L * reach, y: end.y + (end.y - from.y) / L * reach };
        let best = null;
        for (const r of bodies) {
          const u4 = polyCuts(end, far, r.poly)[0];
          if (u4 !== void 0 && (best === null || u4 < best)) best = u4;
        }
        return best === null ? null : { x: end.x + (far.x - end.x) * best, y: end.y + (far.y - end.y) * best };
      };
      const head = carry(P4[0], P4[1]), tail = carry(P4[P4.length - 1], P4[P4.length - 2]);
      if (head || tail) P4 = [...head ? [head] : [], ...P4, ...tail ? [tail] : []];
    }
    const w = walk(P4), out = { center: [], left: [], right: [], length: w.L, steepest: 0, steep: [], runs: [] };
    if (!w.segs.length) return out;
    const step = Math.max(path.width / 2, w.L / 400);
    let sts = stations(w, step);
    const cuts = [];
    if (bodies.length) {
      for (const g of w.segs) for (const r of bodies) for (const u4 of polyCuts(g.a, g.b, r.poly)) cuts.push(Math.round((g.s0 + u4 * g.l) * 1e6) / 1e6);
      sts = [.../* @__PURE__ */ new Set([...sts, ...cuts])].sort((a, b) => a - b);
    }
    const isCut = (s) => cuts.some((c) => Math.abs(c - s) < 1e-6);
    const within = (s) => {
      const q = w.at(s);
      return bodies.some((r) => inPoly2(q.x, q.y, r.poly));
    };
    let prev2 = null, run = null, last = null;
    for (const s of sts) {
      if (bodies.length) {
        if (!isCut(s) && within(s)) {
          run = null;
          prev2 = null;
          last = s;
          continue;
        }
        if (run && last !== null && within((last + s) / 2)) {
          run = null;
          prev2 = null;
        }
      }
      last = s;
      const q = w.at(s), z = ground(surface, q.x, q.y);
      if (z === null) continue;
      const nx = -q.uy, ny = q.ux, h = path.width / 2, dz = path.crossfall / 100 * path.width;
      const c = { x: q.x, y: q.y, z, s }, l = { x: q.x + nx * h, y: q.y + ny * h, z: z + dz / 2 }, r = { x: q.x - nx * h, y: q.y - ny * h, z: z - dz / 2 };
      out.center.push(c);
      out.left.push(l);
      out.right.push(r);
      if (!run) {
        run = { center: [], left: [], right: [] };
        out.runs.push(run);
      }
      run.center.push(c);
      run.left.push(l);
      run.right.push(r);
      if (prev2) {
        const g = Math.abs(z - prev2.z) / Math.max(1e-9, s - prev2.s) * 100;
        if (g > out.steepest) out.steepest = g;
        if (g > path.maxGrade + 1e-9) out.steep.push({ s: prev2.s, s1: s, grade: g });
      }
      prev2 = { z, s };
    }
    out.runs = out.runs.filter((r) => r.left.length >= 2);
    return out;
  }
  function inPoly2(x, y, pts) {
    let inside4 = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const a = pts[i], b = pts[j];
      if (a.y > y !== b.y > y && x < (b.x - a.x) * (y - a.y) / (b.y - a.y) + a.x) inside4 = !inside4;
    }
    return inside4;
  }
  function polyCuts(a, b, poly) {
    const out = [], dx = b.x - a.x, dy = b.y - a.y;
    for (let i = 0; i < poly.length; i++) {
      const c = poly[i], d = poly[(i + 1) % poly.length], ex = d.x - c.x, ey = d.y - c.y, den = dx * ey - dy * ex;
      if (Math.abs(den) < 1e-15) continue;
      const u4 = ((c.x - a.x) * ey - (c.y - a.y) * ex) / den, v2 = ((c.x - a.x) * dy - (c.y - a.y) * dx) / den;
      if (u4 >= 0 && u4 <= 1 && v2 >= 0 && v2 <= 1) out.push(u4);
    }
    return out.sort((m, n) => m - n);
  }
  function wallLayout(wl, surface, units) {
    var _a, _b;
    const D3 = hardDefaults(units), w = walk(wl.pts), out = { stations: [], maxHeight: 0, minHeight: Infinity, length: w.L, faceArea: 0, volume: 0, steps: 0, engineer: false, off: 0 };
    if (!w.segs.length) return out;
    const step = Math.max(units === "m" ? 0.25 : 0.75, w.L / 400);
    let lastFoot = null;
    for (const s of stations(w, step)) {
      const q = w.at(s);
      let g = ground(surface, q.x, q.y);
      if (g === null) {
        out.off++;
        continue;
      }
      let top = (_a = wl.top) != null ? _a : g + wl.height;
      if (wl.grade) {
        const off = wl.thickness / 2 + (units === "m" ? 0.05 : 0.15), gl = ground(surface, q.x - q.uy * off, q.y + q.ux * off), gr = ground(surface, q.x + q.uy * off, q.y - q.ux * off);
        if (gl !== null && gr !== null) {
          top = (_b = wl.top) != null ? _b : Math.max(gl, gr) + wl.coping.thickness;
          g = Math.min(gl, gr);
        }
      } else if (wl.retain && wl.top == null) {
        const off = wl.thickness / 2 + (units === "m" ? 0.05 : 0.15), gl = ground(surface, q.x - q.uy * off, q.y + q.ux * off), gr = ground(surface, q.x + q.uy * off, q.y - q.ux * off);
        if (gl !== null && gr !== null) {
          top = Math.max(gl, gr) + wl.coping.thickness;
          g = Math.min(gl, gr);
        }
      }
      const height = top - g;
      const foot = Math.floor((g - wl.footing.depth) / wl.footing.step) * wl.footing.step;
      if (lastFoot !== null && Math.abs(foot - lastFoot) > 1e-9) out.steps++;
      lastFoot = foot;
      out.stations.push({ s, x: q.x, y: q.y, ux: q.ux, uy: q.uy, ground: g, top, height, footing: foot });
      out.maxHeight = Math.max(out.maxHeight, height);
      out.minHeight = Math.min(out.minHeight, height);
    }
    for (let i = 1; i < out.stations.length; i++) {
      const a = out.stations[i - 1], b = out.stations[i], ds = b.s - a.s;
      out.faceArea += ds * (Math.max(0, a.height) + Math.max(0, b.height)) / 2;
      out.volume += ds * wl.thickness * (a.top - a.footing + (b.top - b.footing)) / 2;
    }
    out.engineer = wl.wall === "retaining" && out.maxHeight > D3.wall.engineerFrom;
    if (!out.stations.length) out.minHeight = 0;
    return out;
  }
  function rampLayout(r, surface, units) {
    var _a, _b, _c, _d;
    const D3 = hardDefaults(units), w = walk(r.pts);
    const a = r.pts[0], b = r.pts[r.pts.length - 1];
    const zs = (_b = (_a = r.zStart) != null ? _a : ground(surface, a.x, a.y)) != null ? _b : 0, ze = (_d = (_c = r.zEnd) != null ? _c : ground(surface, b.x, b.y)) != null ? _d : 0;
    const rise = Math.abs(ze - zs), runs = Math.max(1, Math.ceil(rise / r.landingEvery - 1e-9)), landings = runs - 1;
    const sloped = w.L - landings * r.landing;
    const grade = sloped > 0 ? rise / sloped * 100 : Infinity;
    const need2 = rise / (r.maxGrade / 100) + landings * r.landing;
    const checks = [
      { key: "grade", ok: grade <= r.maxGrade + 1e-9, value: grade, limit: r.maxGrade },
      { key: "width", ok: r.width >= D3.ramp.widthMin - 1e-9, value: r.width, limit: D3.ramp.widthMin }
    ];
    return { zs, ze, rise, length: w.L, grade, runs, landings, need: need2, ok: checks.every((c) => c.ok), checks };
  }
  function stepsLayout(st, surface, units) {
    var _a, _b, _c, _d;
    const D3 = hardDefaults(units);
    const [a, b] = st.pts, L = Math.hypot(b.x - a.x, b.y - a.y);
    const zB = (_b = (_a = st.zBottom) != null ? _a : ground(surface, a.x, a.y)) != null ? _b : 0, zT = (_d = (_c = st.zTop) != null ? _c : ground(surface, b.x, b.y)) != null ? _d : 0;
    const H = zT - zB;
    if (!(H > 1e-6)) return { H, n: 0, riser: 0, going: 0, treads: 0, flights: 0, run: 0, length: L, fits: false, need: 0, checks: [{ key: "height", ok: false, value: H }], treadLines: [], zB, zT };
    const n = Math.ceil(H / st.riserMax - 1e-9), riser = H / n;
    const going = Math.max(st.goingMin, D3.steps.comfort - 2 * riser);
    const flights = Math.ceil(n / st.maxRisers), landings = flights - 1, treads = n - 1;
    const run = treads * going + landings * (st.landing - going);
    const ux = (b.x - a.x) / (L || 1), uy = (b.y - a.y) / (L || 1), nx = -uy, ny = ux, hw = st.width / 2;
    const lines = [];
    let s = 0;
    for (let k = 1; k <= treads; k++) {
      s += going;
      if (landings && k % st.maxRisers === 0 && k < treads) s += st.landing - going;
      lines.push([{ x: a.x + ux * s + nx * hw, y: a.y + uy * s + ny * hw }, { x: a.x + ux * s - nx * hw, y: a.y + uy * s - ny * hw }]);
    }
    const checks = [
      { key: "riser", ok: riser <= st.riserMax + 1e-9, value: riser, limit: st.riserMax },
      { key: "going", ok: going >= st.goingMin - 1e-9, value: going, limit: st.goingMin },
      { key: "fits", ok: run <= L + 1e-9, value: run, limit: L }
    ];
    return { H, n, riser, going, treads, flights, landings, run, length: L, fits: run <= L + 1e-9, need: Math.max(0, run - L), checks, treadLines: lines, zB, zT, ux, uy };
  }
  function wallPatch(h, surf, units) {
    const fail = (key) => ({ problems: [t(key)], region: null, points: [], breaklines: [], info: null });
    const w = walk(h.pts);
    if (!w.segs.length) return fail("ls.h.err.wallshort");
    const hw = h.thickness / 2, off = hw + (units === "m" ? 0.05 : 0.15), rows = [];
    let offCount = 0;
    for (const s of stations(w, Math.max(units === "m" ? 0.25 : 0.75, w.L / 400))) {
      const q = w.at(s), nx = -q.uy, ny = q.ux, gl = ground(surf, q.x + nx * off, q.y + ny * off), gr = ground(surf, q.x - nx * off, q.y - ny * off);
      if (gl === null || gr === null) {
        offCount++;
        continue;
      }
      rows.push({ q, nx, ny, gl, gr });
    }
    if (rows.length < 2) return fail("ls.g.err.off");
    const hiLeft = rows.reduce((v2, r) => v2 + (r.gl - r.gr), 0) >= 0;
    const left = [], right = [];
    for (const r of rows) {
      const hi = h.top != null ? h.top - h.coping.thickness : hiLeft ? r.gl : r.gr, lo = h.foot != null ? h.foot : hiLeft ? r.gr : r.gl;
      left.push({ x: r.q.x + r.nx * hw, y: r.q.y + r.ny * hw, z: hiLeft ? hi : lo });
      right.push({ x: r.q.x - r.nx * hw, y: r.q.y - r.ny * hw, z: hiLeft ? lo : hi });
    }
    const region = [...left, ...right.slice().reverse()].map((q) => ({ x: q.x, y: q.y }));
    let a = 0;
    for (let i = 0; i < region.length; i++) {
      const p = region[i], q = region[(i + 1) % region.length];
      a += p.x * q.y - q.x * p.y;
    }
    if (Math.abs(a) / 2 < 1e-9) return fail("ls.g.err.flat");
    const mean = (arr) => arr.reduce((v2, q) => v2 + q.z, 0) / arr.length;
    return {
      problems: [],
      region,
      points: [],
      breaklines: [{ name: h.name + " L", pts: left }, { name: h.name + " R", pts: right }, { name: h.name + " start", pts: [left[0], right[0]] }, { name: h.name + " end", pts: [left.at(-1), right.at(-1)] }],
      info: { kind: "wall", hiLeft, high: mean(hiLeft ? left : right), low: mean(hiLeft ? right : left), off: offCount }
    };
  }
  function hardGradeItems(ls, units, { roads = null } = {}) {
    const out = [], late = [];
    for (const h of (ls == null ? void 0 : ls.hardscape) || []) {
      if (h.kind === "paving" && h.grade) out.push({ id: h.id, kind: "ls-paving", name: h.name, patch: (surf) => {
        const ps = pavingSurface(h, surf);
        if (ps.corners.some((c) => !fin31(c.z))) return { problems: [t("ls.g.err.off")], region: null, points: [], breaklines: [], info: null };
        return { problems: [], region: h.pts.map((q) => ({ x: q.x, y: q.y })), points: ps.drain ? [ps.drain] : [], breaklines: [{ name: h.name, pts: [...ps.corners, ps.corners[0]] }], info: { kind: "paving", z0: ps.z0 } };
      } });
      if (h.kind === "steps" && h.grade && (h.zBottom != null || h.zTop != null)) late.push({
        // 0.8 LA.4: only when "Shapes the ground" is on (older files keep the ground as it was)
        id: h.id,
        kind: "ls-steps",
        name: h.name,
        patch: (surf) => {
          var _a, _b;
          const [a, b] = h.pts, zB = (_a = h.zBottom) != null ? _a : ground(surf, a.x, a.y), zT = (_b = h.zTop) != null ? _b : ground(surf, b.x, b.y);
          if (zB === null || zT === null) return { problems: [t("ls.g.err.off")], region: null, points: [], breaklines: [], info: null };
          const L = offsetLine([a, b], h.width / 2), R2 = offsetLine([a, b], -h.width / 2);
          return { problems: [], region: [L[0], L[1], R2[1], R2[0]], points: [], breaklines: [
            { name: h.name + " bottom", pts: [__spreadProps(__spreadValues({}, L[0]), { z: zB }), __spreadProps(__spreadValues({}, R2[0]), { z: zB })] },
            { name: h.name + " top", pts: [__spreadProps(__spreadValues({}, L[1]), { z: zT }), __spreadProps(__spreadValues({}, R2[1]), { z: zT })] },
            { name: h.name + " L", pts: [__spreadProps(__spreadValues({}, L[0]), { z: zB }), __spreadProps(__spreadValues({}, L[1]), { z: zT })] },
            { name: h.name + " R", pts: [__spreadProps(__spreadValues({}, R2[0]), { z: zB }), __spreadProps(__spreadValues({}, R2[1]), { z: zT })] }
          ], info: { kind: "steps", zB, zT } };
        }
      });
      if (h.kind === "ramp" && h.grade && (h.zStart != null || h.zEnd != null)) late.push({ id: h.id, kind: "ls-ramp", name: h.name, patch: (surf) => {
        var _a, _b;
        const w = walk(h.pts), a = h.pts[0], b = h.pts[h.pts.length - 1], zs = (_a = h.zStart) != null ? _a : ground(surf, a.x, a.y), ze = (_b = h.zEnd) != null ? _b : ground(surf, b.x, b.y);
        if (zs === null || ze === null || !w.segs.length) return { problems: [t("ls.g.err.off")], region: null, points: [], breaklines: [], info: null };
        const zAt2 = (i) => {
          let s0 = 0;
          for (let k = 0; k < i; k++) s0 += Math.hypot(h.pts[k + 1].x - h.pts[k].x, h.pts[k + 1].y - h.pts[k].y);
          return zs + (ze - zs) * s0 / w.L;
        };
        const L = offsetLine(h.pts, h.width / 2).map((p, i) => __spreadProps(__spreadValues({}, p), { z: zAt2(i) })), R2 = offsetLine(h.pts, -h.width / 2).map((p, i) => __spreadProps(__spreadValues({}, p), { z: zAt2(i) }));
        return { problems: [], region: [...L, ...R2.slice().reverse()].map((q) => ({ x: q.x, y: q.y })), points: [], breaklines: [{ name: h.name + " L", pts: L }, { name: h.name + " R", pts: R2 }, { name: h.name + " start", pts: [L[0], R2[0]] }, { name: h.name + " end", pts: [L.at(-1), R2.at(-1)] }], info: { kind: "ramp", zs, ze } };
      } });
      if (h.kind === "wall" && h.grade && h.wall === "retaining") late.push({ id: h.id, kind: "ls-wall", name: h.name, patch: (surf) => wallPatch(h, surf, units) });
      if (h.kind === "path" && h.grade) out.push({ id: h.id, kind: "ls-path", name: h.name, patch: (surf) => {
        const bodies = roads ? roads() : null, st = pathStrip(h, surf, { roads: bodies });
        if (st.left.length < 2) return { problems: (bodies == null ? void 0 : bodies.length) ? [] : [t("ls.g.err.off")], region: null, points: [], breaklines: [], info: null };
        const piece = (r) => ({ region: [...r.left, ...r.right.slice().reverse()].map((q) => ({ x: q.x, y: q.y })), points: [], breaklines: [{ name: h.name + " L", pts: r.left }, { name: h.name + " R", pts: r.right }] });
        const [first, ...rest] = st.runs.map(piece);
        if (!first) return { problems: [], region: null, points: [], breaklines: [], info: null };
        return __spreadProps(__spreadValues(__spreadValues({ problems: [] }, first), rest.length ? { more: rest } : {}), { info: { kind: "path", steepest: st.steepest, pieces: st.runs.length } });
      } });
    }
    return [...out, ...late];
  }
  function hardElements(ls, surface, units) {
    var _a;
    const out = [];
    const rel = (pts, o) => pts.map((q) => ({ x: q.x - o.x, y: q.y - o.y }));
    for (const h of (ls == null ? void 0 : ls.hardscape) || []) {
      const tag = h.id;
      if (h.kind === "paving") {
        const ps = pavingSurface(h, surface), o = h.pts[0], th = h.layers.reduce((a, l) => a + l.thickness, 0);
        out.push({
          cls: "IfcPavement",
          predefined: "FLEXIBLE",
          name: h.name,
          tag,
          at: { x: o.x, y: o.y, z: ps.z0 },
          body: { kind: "prism", pts: rel(h.pts, o), z0: -th, z1: 0 },
          material: h.layers.map((l) => ({ name: l.name, thickness: l.thickness })),
          psets: { CadCraft_Paving: { Area: Math.abs(area4(h.pts)), Level: ps.z0, Falls: h.falls.mode, FallPercent: h.falls.mode === "none" ? "" : h.falls.pct, Pattern: h.pattern.kind, UnitWidth: h.pattern.w, UnitLength: h.pattern.l, Joint: h.pattern.joint, Edging: h.edge } }
        });
      } else if (h.kind === "path") {
        const st = pathStrip(h, surface);
        if (st.left.length < 2) continue;
        const o = st.center[0], th = h.layers.reduce((a, l) => a + l.thickness, 0);
        out.push({
          cls: "IfcPavement",
          predefined: "FLEXIBLE",
          name: h.name,
          objectType: "Path",
          tag,
          at: { x: o.x, y: o.y, z: o.z },
          body: { kind: "prism", pts: rel([...st.left, ...st.right.slice().reverse()], o), z0: -th, z1: 0 },
          material: h.layers.map((l) => ({ name: l.name, thickness: l.thickness })),
          psets: { CadCraft_Path: { Length: st.length, Width: h.width, Crossfall: h.crossfall, SteepestGrade: st.steepest, MaxGrade: h.maxGrade } }
        });
      } else if (h.kind === "wall") {
        const lay2 = wallLayout(h, surface, units);
        if (lay2.stations.length < 2) continue;
        const o = lay2.stations[0], half = h.thickness / 2, list2 = [];
        for (let i = 1; i < lay2.stations.length; i++) {
          const a = lay2.stations[i - 1], b = lay2.stations[i];
          const quad = [{ x: a.x - a.uy * half, y: a.y + a.ux * half }, { x: b.x - a.uy * half, y: b.y + a.ux * half }, { x: b.x + a.uy * half, y: b.y - a.ux * half }, { x: a.x + a.uy * half, y: a.y - a.ux * half }];
          list2.push({ pts: rel(quad, o), z0: Math.min(a.footing, b.footing) - o.ground, z1: Math.max(a.top, b.top) - o.ground });
        }
        const layers = [{ name: h.material, thickness: h.thickness }];
        if (h.wall === "retaining" && h.drain > 0) layers.push({ name: t("ls.h.m.drain"), thickness: h.drain });
        out.push({
          cls: "IfcWall",
          predefined: h.wall === "retaining" ? "RETAININGWALL" : "STANDARD",
          name: h.name,
          tag,
          at: { x: o.x, y: o.y, z: o.ground },
          body: { kind: "prisms", list: list2 },
          material: layers,
          psets: { Pset_WallCommon: { IsExternal: true, LoadBearing: h.wall === "retaining" }, CadCraft_Wall: { Length: lay2.length, MaxHeight: lay2.maxHeight, MinHeight: lay2.minHeight, FaceArea: lay2.faceArea, Volume: lay2.volume, FootingSteps: lay2.steps, FootingWidth: h.footing.width, Batter: h.batter, CopingOverhang: h.coping.overhang, CopingThickness: h.coping.thickness } }
        });
      } else if (h.kind === "kerb") {
        const o = h.pts[0], z = (_a = ground(surface, o.x, o.y)) != null ? _a : 0, hw = h.width / 2;
        out.push({
          cls: "IfcKerb",
          predefined: "NOTDEFINED",
          name: h.name,
          tag,
          at: { x: o.x, y: o.y, z },
          body: { kind: "prism", pts: rel([...offsetLine(h.pts, hw), ...offsetLine(h.pts, -hw).reverse()], o), z0: h.upstand - h.depth, z1: h.upstand },
          psets: { CadCraft_Kerb: { Length: walk(h.pts).L, Upstand: h.upstand, Width: h.width } }
        });
      } else if (h.kind === "ramp") {
        const r = rampLayout(h, surface, units), o = h.pts[0], hw = h.width / 2;
        out.push({
          cls: "IfcRamp",
          predefined: "STRAIGHT_RUN_RAMP",
          name: h.name,
          tag,
          at: { x: o.x, y: o.y, z: Math.min(r.zs, r.ze) },
          body: { kind: "prism", pts: rel([...offsetLine(h.pts, hw), ...offsetLine(h.pts, -hw).reverse()], o), z0: 0, z1: Math.max(0.01, r.rise) },
          psets: { Pset_RampCommon: { IsExternal: true }, CadCraft_Ramp: { Rise: r.rise, Length: r.length, Grade: r.grade, MaxGrade: h.maxGrade, Landings: r.landings, MeetsGrade: r.checks[0].ok } }
        });
      } else if (h.kind === "steps") {
        const s = stepsLayout(h, surface, units);
        if (!s.n) continue;
        const [a] = h.pts, hw = h.width / 2, list2 = [];
        const q = (d, side) => ({ x: s.ux * d - s.uy * side, y: s.uy * d + s.ux * side });
        for (let k = 1; k <= s.treads; k++) list2.push({ pts: [q((k - 1) * s.going, hw), q(k * s.going, hw), q(k * s.going, -hw), q((k - 1) * s.going, -hw)], z0: 0, z1: s.riser * k });
        out.push({
          cls: "IfcStair",
          predefined: "STRAIGHT_RUN_STAIR",
          name: h.name,
          tag,
          at: { x: a.x, y: a.y, z: s.zB },
          body: { kind: "prisms", list: list2 },
          psets: { Pset_StairCommon: { NumberOfRiser: s.n, NumberOfTreads: s.treads, RiserHeight: s.riser, TreadLength: s.going, IsExternal: true }, CadCraft_Steps: { Height: s.H, Run: s.run, Flights: s.flights, Fits: s.fits } }
        });
      }
    }
    return out;
  }
  function area4(pts) {
    let a = 0;
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i], q = pts[(i + 1) % pts.length];
      a += p.x * q.y - q.x * p.y;
    }
    return a / 2;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/erosion.js
  var PHASES = Object.freeze(["before", "during", "after"]);
  var TYPES2 = Object.freeze(["line", "point", "area"]);
  var PATTERNS2 = Object.freeze({ line: ["solid", "dash", "ticks", "circles", "thick", "longdash"], point: ["circle", "box"], area: ["dots", "dashes", "lines", "cross"] });
  var K2 = (id, type, color, aci, pattern, extra = {}) => Object.freeze(__spreadValues({ id, type, color, aci, pattern }, extra));
  var KINDS4 = Object.freeze([
    K2("silt-fence", "line", "#d9540a", 30, "ticks", { letters: true }),
    K2("fibre-roll", "line", "#8a6d1d", 34, "circles"),
    K2("berm", "line", "#9a3fb0", 6, "thick"),
    K2("limit", "line", "#c4213a", 1, "longdash", { letters: true }),
    K2("inlet", "point", "#1668c7", 5, "box"),
    K2("entrance", "point", "#6b6f76", 8, "box", { long: true }),
    K2("check-dam", "point", "#0b7f88", 4, "circle"),
    K2("trap", "point", "#1668c7", 5, "circle"),
    K2("washout", "point", "#6b6f76", 8, "box"),
    K2("matting", "area", "#8a6d1d", 34, "cross"),
    K2("seeding", "area", "#2e8b3e", 3, "dots"),
    K2("mulch", "area", "#a5622a", 34, "dashes"),
    K2("stockpile", "area", "#6b6f76", 8, "lines")
  ]);
  var fin32 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var dist4 = (a, b) => Math.hypot(b.x - a.x, b.y - a.y);
  function planLength(pts, closed) {
    let L = 0;
    for (let i = 1; i < pts.length; i++) L += dist4(pts[i - 1], pts[i]);
    if (closed && pts.length > 2) L += dist4(pts[pts.length - 1], pts[0]);
    return L;
  }
  function planArea(pts) {
    if (pts.length < 3) return 0;
    const o = pts[0];
    let a = 0;
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i], q = pts[(i + 1) % pts.length];
      a += (p.x - o.x) * (q.y - o.y) - (q.x - o.x) * (p.y - o.y);
    }
    return Math.abs(a) / 2;
  }
  var MAX_SAMPLES = 2e5;
  function drapedLength(pts, closed, zAt2, step) {
    if (!zAt2 || pts.length < 2) return null;
    const P4 = closed ? [...pts, pts[0]] : pts;
    const s = Math.max(step, planLength(pts, closed) / MAX_SAMPLES);
    let total = 0, z0 = zAt2(P4[0].x, P4[0].y);
    if (!fin32(z0)) return null;
    for (let i = 1; i < P4.length; i++) {
      const a = P4[i - 1], b = P4[i], L = dist4(a, b), n = Math.max(1, Math.ceil(L / s));
      for (let k = 1; k <= n; k++) {
        const z = zAt2(a.x + (b.x - a.x) * k / n, a.y + (b.y - a.y) * k / n);
        if (!fin32(z)) return null;
        total += Math.hypot(L / n, z - z0);
        z0 = z;
      }
    }
    return total;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/sitelines/sitelines.js
  function mitreInset(ring, per) {
    const n = ring.length, E = [];
    for (let i = 0; i < n; i++) {
      const a = ring[i], b = ring[(i + 1) % n], L = Math.hypot(b.x - a.x, b.y - a.y);
      if (L < 1e-12) return { poly: null, problem: "repeat" };
      const ux = (b.x - a.x) / L, uy = (b.y - a.y) / L, nx = -uy, ny = ux;
      E.push({ px: a.x + nx * per[i], py: a.y + ny * per[i], ux, uy, nx, ny });
    }
    const out = [];
    for (let i = 0; i < n; i++) {
      const p = E[(i + n - 1) % n], q = E[i], cr = p.ux * q.uy - p.uy * q.ux;
      if (Math.abs(cr) < 1e-9) {
        if (Math.abs((q.px - p.px) * p.nx + (q.py - p.py) * p.ny) > 1e-9) return { poly: null, problem: "step" };
        out.push({ x: q.px, y: q.py });
        continue;
      }
      const dx = q.px - p.px, dy = q.py - p.py, s = (dx * q.uy - dy * q.ux) / cr;
      if (Math.abs(s) > 1e7) return { poly: null, problem: "sharp" };
      out.push({ x: p.px + s * p.ux, y: p.py + s * p.uy });
    }
    for (let i = 0; i < n; i++) {
      const a = out[i], b = out[(i + 1) % n];
      if ((b.x - a.x) * E[i].ux + (b.y - a.y) * E[i].uy <= 1e-12) return { poly: null, problem: "fold" };
    }
    return { poly: out, problem: null };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/massing.js
  var fin33 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var BASES = ["stepped", "podium", "cut"];
  var GROUNDS = ["eg", "fg"];
  var MAX_FLOORS = 200;
  var FLOOR_HEIGHT = { ft: 12, m: 3.6 };
  var clean2 = (s, n) => String(s != null ? s : "").replace(/[\u0000-\u001f\u007f]/g, " ").trim().slice(0, n);
  function cleanMass(o, units = "ft") {
    if (!o || typeof o !== "object" || !Array.isArray(o.pts)) return null;
    const pts = o.pts.filter((p) => p && fin33(p.x) && fin33(p.y) && Math.abs(p.x) < 1e9 && Math.abs(p.y) < 1e9).slice(0, 1e3).map((p) => ({ x: p.x, y: p.y }));
    if (pts.length < 3 || Math.abs(signedArea(pts)) < 1e-9) return null;
    const fh = fin33(o.floorHeight) && o.floorHeight > 0 && o.floorHeight < 1e3 ? o.floorHeight : FLOOR_HEIGHT[units] || 12;
    const floors = fin33(o.floors) ? Math.max(1, Math.min(MAX_FLOORS, Math.round(o.floors))) : 3;
    return {
      id: /^m\d{1,16}$/.test(String(o.id)) ? String(o.id) : null,
      name: clean2(o.name, 120) || "Mass",
      pts,
      floors,
      floorHeight: fh,
      base: BASES.includes(o.base) ? o.base : "stepped",
      ground: GROUNDS.includes(o.ground) ? o.ground : "eg",
      use: clean2(o.use, 60),
      parcel: /^r\d{1,16}$/.test(String(o.parcel)) ? String(o.parcel) : null
    };
  }
  var massArea = (m) => Math.abs(signedArea(m.pts));
  var massGfa = (m) => massArea(m) * m.floors;
  var massHeight = (m) => m.floors * m.floorHeight;
  function groundUnder(m, elevAt, { cells = 40 } = {}) {
    const P4 = m.pts;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const p of P4) {
      x0 = Math.min(x0, p.x);
      y0 = Math.min(y0, p.y);
      x1 = Math.max(x1, p.x);
      y1 = Math.max(y1, p.y);
    }
    const nx = cells, ny = cells, dx = (x1 - x0) / nx, dy = (y1 - y0) / ny;
    const samples = [];
    let missing2 = 0;
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const x = x0 + (i + 0.5) * dx, y = y0 + (j + 0.5) * dy;
      if (!pointInPoly(x, y, P4)) continue;
      const z = elevAt(x, y);
      if (fin33(z)) samples.push({ x, y, z });
      else missing2++;
    }
    const A = massArea(m), n = samples.length + missing2;
    const cellArea = n ? A / n : 0;
    for (const s of samples) s.dA = cellArea;
    let min = Infinity, max = -Infinity, sum2 = 0, w = 0;
    const corners = P4.map((p) => ({ x: p.x, y: p.y, z: elevAt(p.x, p.y) })).filter((c) => fin33(c.z));
    for (const s of samples) {
      min = Math.min(min, s.z);
      max = Math.max(max, s.z);
      sum2 += s.z;
      w++;
    }
    for (const c of corners) {
      min = Math.min(min, c.z);
      max = Math.max(max, c.z);
    }
    if (!w) return corners.length ? { min, max, mean: corners.reduce((s, c) => s + c.z, 0) / corners.length, n: corners.length, missing: P4.length - corners.length, cellArea, samples: [] } : null;
    return { min, max, mean: sum2 / w, n: w, missing: missing2, cellArea, samples };
  }
  function baseLevel(m, ground2) {
    if (!ground2) return 0;
    return m.base === "podium" ? ground2.max : m.base === "cut" ? ground2.min : ground2.mean;
  }
  function baseVolumes(m, ground2, z0) {
    let fill2 = 0, cut = 0;
    for (const s of (ground2 == null ? void 0 : ground2.samples) || []) {
      if (s.z < z0) fill2 += (z0 - s.z) * s.dA;
      else cut += (s.z - z0) * s.dA;
    }
    return { fill: fill2, cut };
  }
  function measureMass(m, elevAt) {
    const g = elevAt ? groundUnder(m, elevAt) : null;
    const z0 = g ? baseLevel(m, g) : 0;
    const vol = g ? baseVolumes(m, g, z0) : { fill: 0, cut: 0 };
    return __spreadProps(__spreadValues({ ground: g, z0, zBottom: g ? Math.min(g.min, z0) : z0 }, vol), { levels: levels(m, z0) });
  }
  function levels(m, z0) {
    return Array.from({ length: m.floors }, (_, i) => ({ n: i + 1, name: t("ms.level", { n: i + 1 }), z: z0 + i * m.floorHeight, top: z0 + (i + 1) * m.floorHeight, h: m.floorHeight }));
  }
  function triangulate2(pts) {
    const n = pts.length;
    const idx = pts.map((_, i) => i);
    if (signedArea(pts) < 0) idx.reverse();
    const out = [];
    const cross3 = (a, b, c) => (pts[b].x - pts[a].x) * (pts[c].y - pts[a].y) - (pts[b].y - pts[a].y) * (pts[c].x - pts[a].x);
    const inTri = (p, a, b, c) => cross3(a, b, p) >= -1e-12 && cross3(b, c, p) >= -1e-12 && cross3(c, a, p) >= -1e-12;
    let guard = 0;
    while (idx.length > 3 && guard++ < n * n) {
      let clipped = false;
      for (let k = 0; k < idx.length; k++) {
        const a = idx[(k + idx.length - 1) % idx.length], b = idx[k], c = idx[(k + 1) % idx.length];
        if (cross3(a, b, c) <= 1e-12) continue;
        let ear = true;
        for (const p of idx) {
          if (p === a || p === b || p === c) continue;
          if (inTri(p, a, b, c)) {
            ear = false;
            break;
          }
        }
        if (!ear) continue;
        out.push(a, b, c);
        idx.splice(k, 1);
        clipped = true;
        break;
      }
      if (!clipped) {
        let best = 0, bv = Infinity;
        for (let k = 0; k < idx.length; k++) {
          const v2 = Math.abs(cross3(idx[(k + idx.length - 1) % idx.length], idx[k], idx[(k + 1) % idx.length]));
          if (v2 < bv) {
            bv = v2;
            best = k;
          }
        }
        idx.splice(best, 1);
      }
    }
    if (idx.length === 3 && cross3(idx[0], idx[1], idx[2]) > 1e-12) out.push(idx[0], idx[1], idx[2]);
    return out;
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/zoning.js
  var fin34 = (v2) => typeof v2 === "number" && Number.isFinite(v2);
  var nz2 = (v2, max) => fin34(v2) && v2 > 0 && v2 < max ? v2 : 0;
  function cleanZone(o, units = "ft") {
    var _a;
    if (!o || typeof o !== "object" || !/^r\d{1,16}$/.test(String(o.parcel))) return null;
    const big2 = units === "m" ? 1e3 : 3e3, idx = (v2) => Number.isInteger(v2) && v2 >= 0 && v2 < 5e3 ? v2 : null;
    const setbacks = {};
    if (o.setbacks && typeof o.setbacks === "object") {
      for (const [k, v2] of Object.entries(o.setbacks).slice(0, 5e3)) if (/^\d{1,4}$/.test(k) && fin34(v2) && v2 >= 0 && v2 < big2) setbacks[k] = v2;
    }
    const sky = o.sky && typeof o.sky === "object" && nz2(o.sky.rise, 100) ? { h0: nz2(o.sky.h0, big2), rise: nz2(o.sky.rise, 100), from: o.sky.from === "all" ? "all" : "front" } : null;
    return {
      parcel: String(o.parcel),
      front: nz2(o.front, big2),
      side: nz2(o.side, big2),
      rear: nz2(o.rear, big2),
      frontCourse: (_a = idx(o.frontCourse)) != null ? _a : 0,
      rearCourse: idx(o.rearCourse),
      setbacks,
      show: o.show === true,
      heightCap: nz2(o.heightCap, 1e4),
      sky,
      far: nz2(o.far, 1e3),
      coverage: fin34(o.coverage) && o.coverage > 0 && o.coverage <= 1 ? o.coverage : 0
    };
  }
  function lotRing(parcel) {
    const cs = courses(parcel.pts), ring = [];
    cs.forEach((c, i) => {
      ring.push({ x: c.from.x, y: c.from.y, course: i });
      if (c.kind === "curve") {
        const a0 = Math.atan2(c.from.y - c.c.y, c.from.x - c.c.x), step = 2 * Math.acos(Math.max(0, Math.min(1, 1 - 0.01 / Math.max(c.R, 0.02)))) || Math.PI / 8;
        const n = Math.max(2, Math.min(400, Math.ceil(c.delta / step)));
        for (let k = 1; k < n; k++) {
          const a = a0 + c.turn * c.delta * (k / n);
          ring.push({ x: c.c.x + c.R * Math.cos(a), y: c.c.y + c.R * Math.sin(a), course: i });
        }
      }
    });
    if (signedArea(ring) < 0) {
      const r = ring.slice().reverse();
      return r.map((p, k) => ({ x: p.x, y: p.y, course: r[(k + 1) % r.length].course }));
    }
    return ring;
  }
  function ringEdges(ring) {
    return ring.map((p, i) => ({ a: p, b: ring[(i + 1) % ring.length], course: p.course }));
  }
  function courseSetbacks(parcel, zone) {
    var _a, _b;
    const cs = courses(parcel.pts), n = cs.length;
    const mid = (c) => c.kind === "line" ? { x: (c.from.x + c.to.x) / 2, y: (c.from.y + c.to.y) / 2 } : { x: (c.from.x + c.to.x) / 2, y: (c.from.y + c.to.y) / 2 };
    const f = Math.min(Math.max(0, zone.frontCourse | 0), n - 1);
    let rear = zone.rearCourse;
    if (!(Number.isInteger(rear) && rear >= 0 && rear < n && rear !== f)) {
      const fm = mid(cs[f]), fd = (_b = (_a = cs[f].dir) != null ? _a : cs[f].chordDir) != null ? _b : 0;
      let best = -Infinity;
      rear = null;
      cs.forEach((c, i) => {
        var _a2, _b2;
        if (i === f) return;
        const d = (_b2 = (_a2 = c.dir) != null ? _a2 : c.chordDir) != null ? _b2 : 0, anti = -Math.cos(d - fd), m = mid(c), far = Math.hypot(m.x - fm.x, m.y - fm.y);
        const score = anti > 0.5 ? far : -Infinity;
        if (score > best) {
          best = score;
          rear = i;
        }
      });
    }
    return cs.map((_, i) => {
      var _a2;
      const typed = (_a2 = zone.setbacks) == null ? void 0 : _a2[String(i)];
      if (fin34(typed)) return typed;
      return i === f ? zone.front : i === rear ? zone.rear : zone.side;
    });
  }
  function envelope2(parcel, zone) {
    const ring = lotRing(parcel), lotArea = Math.abs(signedArea(ring));
    const dist5 = courseSetbacks(parcel, zone);
    const per = ring.map((p) => dist5[p.course] || 0);
    const base = { ring, courses: dist5.length, distances: dist5, lotArea };
    if (per.every((d) => d === 0)) return __spreadProps(__spreadValues({}, base), { poly: ring.map((p) => ({ x: p.x, y: p.y })), area: lotArea, problem: null, uniform: true });
    const uniform = per.every((d) => Math.abs(d - per[0]) < 1e-12);
    let poly = null, problem = null;
    if (uniform) {
      const r = offsetFeature({ pts: ring.map((p) => ({ x: p.x, y: p.y, z: 0 })), closed: true }, -per[0]);
      if (r.f) poly = r.f.pts.map((p) => ({ x: p.x, y: p.y }));
      else problem = r.problem || "fold";
    } else {
      const r = mitreInset(ring, per);
      if (r.poly) poly = r.poly;
      else problem = r.problem;
    }
    if (poly && !(simple(poly) && Math.abs(signedArea(poly)) > 1e-9 && signedArea(poly) > 0 && poly.every((p) => inside3(p, ring) || onEdge(p, ring)))) {
      poly = null;
      problem = "fold";
    }
    return __spreadProps(__spreadValues({}, base), { poly, area: poly ? Math.abs(signedArea(poly)) : 0, problem, uniform });
  }
  function inside3(p, poly) {
    let c = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const a = poly[i], b = poly[j];
      if (a.y > p.y !== b.y > p.y && p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x) c = !c;
    }
    return c;
  }
  function onEdge(p, poly, tol = 1e-7) {
    for (let i = 0; i < poly.length; i++) {
      const a = poly[i], b = poly[(i + 1) % poly.length], L = Math.hypot(b.x - a.x, b.y - a.y);
      if (L < 1e-12) continue;
      const u4 = Math.max(0, Math.min(1, ((p.x - a.x) * (b.x - a.x) + (p.y - a.y) * (b.y - a.y)) / (L * L)));
      if (Math.hypot(p.x - a.x - u4 * (b.x - a.x), p.y - a.y - u4 * (b.y - a.y)) < tol) return true;
    }
    return false;
  }
  function simple(poly) {
    const n = poly.length;
    const cross3 = (o, a, b) => (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      if (j === i + 1 || i === 0 && j === n - 1) continue;
      const a = poly[i], b = poly[(i + 1) % n], c = poly[j], d = poly[(j + 1) % n];
      const d1 = cross3(a, b, c), d2 = cross3(a, b, d), d3 = cross3(c, d, a), d4 = cross3(c, d, b);
      if ((d1 > 1e-12 && d2 < -1e-12 || d1 < -1e-12 && d2 > 1e-12) && (d3 > 1e-12 && d4 < -1e-12 || d3 < -1e-12 && d4 > 1e-12)) return false;
    }
    return true;
  }
  function allowedHeight(parcel, zone, pts) {
    let height = zone.heightCap > 0 ? zone.heightCap : Infinity, by = zone.heightCap > 0 ? "cap" : null, at = null;
    if (zone.sky) {
      const ring = lotRing(parcel), cs = courses(parcel.pts);
      const f = Math.min(Math.max(0, zone.frontCourse | 0), cs.length - 1);
      const lines = ringEdges(ring).filter((e) => zone.sky.from === "all" || e.course === f);
      for (const p of pts) for (const e of lines) {
        const L = Math.hypot(e.b.x - e.a.x, e.b.y - e.a.y);
        if (L < 1e-12) continue;
        const s = ((p.x - e.a.x) * -(e.b.y - e.a.y) + (p.y - e.a.y) * (e.b.x - e.a.x)) / L;
        const h = zone.sky.h0 + zone.sky.rise * Math.max(0, s);
        if (h < height) {
          height = h;
          by = "sky";
          at = { x: p.x, y: p.y, course: e.course };
        }
      }
    }
    return { height, by, at };
  }
  function insideArea(poly, pts) {
    if (!poly || poly.length < 3) return 0;
    const tri = triangulate2(poly);
    let sum2 = 0;
    for (let i = 0; i < tri.length; i += 3) {
      const T = [poly[tri[i]], poly[tri[i + 1]], poly[tri[i + 2]]];
      sum2 += Math.abs(signedArea(clipConvex2(pts, T)));
    }
    return sum2;
  }
  function clipConvex2(subject, clip) {
    let out = subject.map((p) => ({ x: p.x, y: p.y }));
    for (let i = 0; i < clip.length && out.length; i++) {
      const a = clip[i], b = clip[(i + 1) % clip.length], inn = [];
      const side = (p) => (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x);
      for (let k = 0; k < out.length; k++) {
        const p = out[k], q = out[(k + 1) % out.length], sp = side(p), sq = side(q);
        if (sp >= 0) inn.push(p);
        if (sp >= 0 !== sq >= 0) {
          const u4 = sp / (sp - sq);
          inn.push({ x: p.x + (q.x - p.x) * u4, y: p.y + (q.y - p.y) * u4 });
        }
      }
      out = inn;
    }
    return out;
  }
  function checkMasses(parcel, zone, masses) {
    const env = envelope2(parcel, zone), lotArea = env.lotArea, items = [];
    const footprint2 = masses.reduce((s, m) => s + massArea(m), 0), gfa = masses.reduce((s, m) => s + massGfa(m), 0);
    const coverage2 = lotArea ? footprint2 / lotArea : 0, far = lotArea ? gfa / lotArea : 0;
    const any = zone.front || zone.side || zone.rear || Object.keys(zone.setbacks || {}).length;
    if (any) {
      for (const m of masses) {
        if (!env.poly) {
          items.push({ key: "setback", ok: false, limit: 0, value: massArea(m), mass: m.id, problem: env.problem });
          continue;
        }
        const out = massArea(m) - insideArea(env.poly, m.pts);
        items.push({ key: "setback", ok: out <= 1e-6 * Math.max(1, massArea(m)), limit: 0, value: Math.max(0, out), mass: m.id });
      }
    }
    if (zone.heightCap > 0 || zone.sky) {
      for (const m of masses) {
        const a = allowedHeight(parcel, zone, m.pts), h = massHeight(m);
        items.push({ key: "height", ok: h <= a.height + 1e-9, limit: a.height, value: h, mass: m.id, by: a.by });
      }
    }
    if (zone.far > 0) items.push({ key: "far", ok: far <= zone.far + 1e-9, limit: zone.far, value: far });
    if (zone.coverage > 0) items.push({ key: "coverage", ok: coverage2 <= zone.coverage + 1e-9, limit: zone.coverage, value: coverage2 });
    return { envelope: env, lotArea, coverage: coverage2, far, items, ok: items.every((i) => i.ok) };
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/drive.js
  var DRIVE_SPEEDS = {
    ft: [10, 25, 45, 65].map((mph) => ({ label: mph + " mph", perSec: mph * 5280 / 3600 })),
    m: [15, 40, 70, 100].map((kmh) => ({ label: kmh + " km/h", perSec: kmh * 1e3 / 3600 }))
  };
  var R = Math.PI / 180;
  function sunPosition(date, lat, lon) {
    const ms = date instanceof Date ? date.getTime() : Number(date);
    const jd = ms / 864e5 + 24405875e-1, T = (jd - 2451545) / 36525;
    const L0 = ((280.46646 + T * (36000.76983 + T * 3032e-7)) % 360 + 360) % 360;
    const M = 357.52911 + T * (35999.05029 - 1537e-7 * T);
    const e = 0.016708634 - T * (42037e-9 + 1267e-10 * T);
    const C = Math.sin(M * R) * (1.914602 - T * (4817e-6 + 14e-6 * T)) + Math.sin(2 * M * R) * (0.019993 - 101e-6 * T) + Math.sin(3 * M * R) * 289e-6;
    const omega = 125.04 - 1934.136 * T, lambda = L0 + C - 569e-5 - 478e-5 * Math.sin(omega * R);
    const eps0 = 23 + (26 + (21.448 - T * (46.815 + T * (59e-5 - T * 1813e-6))) / 60) / 60, eps = eps0 + 256e-5 * Math.cos(omega * R);
    const decl = Math.asin(Math.sin(eps * R) * Math.sin(lambda * R)) / R;
    const y = __pow(Math.tan(eps / 2 * R), 2);
    const eot = 4 / R * (y * Math.sin(2 * L0 * R) - 2 * e * Math.sin(M * R) + 4 * e * y * Math.sin(M * R) * Math.cos(2 * L0 * R) - 0.5 * y * y * Math.sin(4 * L0 * R) - 1.25 * e * e * Math.sin(2 * M * R));
    const d = new Date(ms), minutes = d.getUTCHours() * 60 + d.getUTCMinutes() + d.getUTCSeconds() / 60 + d.getUTCMilliseconds() / 6e4;
    let tst = (minutes + eot + 4 * lon) % 1440;
    if (tst < 0) tst += 1440;
    const ha = tst / 4 < 0 ? tst / 4 + 180 : tst / 4 - 180;
    const cosZ = Math.sin(lat * R) * Math.sin(decl * R) + Math.cos(lat * R) * Math.cos(decl * R) * Math.cos(ha * R);
    const zen = Math.acos(Math.max(-1, Math.min(1, cosZ))) / R, elev = 90 - zen;
    const sz = Math.sin(zen * R);
    let az;
    if (Math.abs(sz) < 1e-9) az = lat > decl ? 180 : 0;
    else {
      const c = (Math.sin(lat * R) * Math.cos(zen * R) - Math.sin(decl * R)) / (Math.cos(lat * R) * sz);
      const a = Math.acos(Math.max(-1, Math.min(1, c))) / R;
      az = ha > 0 ? (a + 180) % 360 : (540 - a) % 360;
    }
    return { azimuth: az, altitude: elev + refraction(elev), declination: decl, eot };
  }
  function refraction(h) {
    if (h > 85) return 0;
    const te = Math.tan(h * R);
    let r;
    if (h > 5) r = 58.1 / te - 0.07 / __pow(te, 3) + 86e-6 / __pow(te, 5);
    else if (h > -0.575) r = 1735 + h * (-518.2 + h * (103.4 + h * (-12.79 + h * 0.711)));
    else r = -20.774 / te;
    return r / 3600;
  }
  function sunVector({ azimuth, altitude }) {
    const a = azimuth * R, h = altitude * R;
    return [Math.cos(h) * Math.sin(a), Math.cos(h) * Math.cos(a), Math.sin(h)];
  }

  // ../Users/Peterson/Cerebro/temp/civilcraft/fonte/app/sunhours.js
  var fin35 = Number.isFinite;
  function utcOffsetFor(date, zone) {
    var _a;
    if (typeof zone === "number") return fin35(zone) && Math.abs(zone) <= 14 ? zone : null;
    const s = String(zone != null ? zone : "").trim();
    if (/^[+-]?\d+(\.\d+)?$/.test(s)) {
      const n = Number(s);
      return Math.abs(n) <= 14 ? n : null;
    }
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(date));
    if (!m || !s) return null;
    try {
      const noon = Date.UTC(+m[1], +m[2] - 1, +m[3], 12, 0, 0);
      const parts2 = new Intl.DateTimeFormat("en-US", { timeZone: s, timeZoneName: "longOffset" }).formatToParts(new Date(noon));
      const tz = ((_a = parts2.find((p) => p.type === "timeZoneName")) == null ? void 0 : _a.value) || "";
      if (tz === "GMT") return 0;
      const g = /^GMT([+-])(\d{1,2})(?::(\d{2}))?$/.exec(tz);
      return g ? (g[1] === "-" ? -1 : 1) * (Number(g[2]) + Number(g[3] || 0) / 60) : null;
    } catch (e) {
      return null;
    }
  }
  function sunSamples({ date, utcOffset, lat, lon, stepMin = 15 }) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(date));
    if (!m) throw new Error("bad_date");
    const day0 = Date.UTC(+m[1], +m[2] - 1, +m[3]);
    const n = Math.round(1440 / stepMin), dirs = [], alt = [], az = [];
    for (let k = 0; k < n; k++) {
      const minute = (k + 0.5) * stepMin;
      const p = sunPosition(new Date(day0 + (minute - utcOffset * 60) * 6e4), lat, lon);
      if (p.altitude > 0) {
        const v2 = sunVector(p);
        dirs.push(v2[0], v2[1], v2[2]);
        alt.push(p.altitude);
        az.push(p.azimuth);
      }
    }
    return { dirs: Float64Array.from(dirs), alt, az, hours: stepMin / 60, day: dirs.length / 3 * (stepMin / 60) };
  }
  function sampleRaster(r, x, y) {
    const fx = (x - r.x0) / r.cell, fy = (y - r.y0) / r.cell;
    if (fx < 0 || fy < 0 || fx > r.nx - 1 || fy > r.ny - 1) return NaN;
    const i = Math.min(r.nx - 2, Math.floor(fx)), j = Math.min(r.ny - 2, Math.floor(fy)), u4 = fx - i, v2 = fy - j;
    const a = r.z[j * r.nx + i], b = r.z[j * r.nx + i + 1], c = r.z[(j + 1) * r.nx + i], d = r.z[(j + 1) * r.nx + i + 1];
    return (a * (1 - u4) + b * u4) * (1 - v2) + (c * (1 - u4) + d * u4) * v2;
  }
  function prismOf2(m, ox, oy) {
    const P4 = m.pts, n = P4.length;
    let area5 = 0;
    for (let i = 0; i < n; i++) {
      const p = P4[i], q = P4[(i + 1) % n];
      area5 += p.x * q.y - q.x * p.y;
    }
    const pts = area5 < 0 ? P4.slice().reverse() : P4;
    const xs = Float64Array.from(pts, (p) => p.x - ox), ys = Float64Array.from(pts, (p) => p.y - oy);
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (let i = 0; i < n; i++) {
      x0 = Math.min(x0, xs[i]);
      y0 = Math.min(y0, ys[i]);
      x1 = Math.max(x1, xs[i]);
      y1 = Math.max(y1, ys[i]);
    }
    return { id: m.id, name: m.name, n, xs, ys, x0, y0, x1, y1, zlo: m.zBottom, zhi: m.z0 + m.floors * m.floorHeight, z0: m.z0, floors: m.floors, floorHeight: m.floorHeight };
  }
  function makeWorld(masses, terrain, origin) {
    const prisms = masses.map((m) => prismOf2(m, origin.x, origin.y));
    let zmax = -Infinity;
    if (terrain) {
      for (let i = 0; i < terrain.z.length; i++) if (terrain.z[i] > zmax) zmax = terrain.z[i];
    }
    return { prisms, terrain: terrain ? __spreadProps(__spreadValues({}, terrain), { x0: terrain.x0 - origin.x, y0: terrain.y0 - origin.y }) : null, zmax, origin };
  }
  function hitsPrism(px, py, pz, sx, sy, sz, P4) {
    if (sz <= 1e-9) return false;
    let lo = Math.max((P4.zlo - pz) / sz, 1e-9), hi = (P4.zhi - pz) / sz;
    if (hi <= lo) return false;
    const h2 = sx * sx + sy * sy;
    if (h2 < 1e-18) {
      if (px < P4.x0 || px > P4.x1 || py < P4.y0 || py > P4.y1) return false;
      return inPoly3(px, py, P4);
    }
    for (const [p, s, a, b] of [[px, sx, P4.x0, P4.x1], [py, sy, P4.y0, P4.y1]]) {
      if (Math.abs(s) < 1e-12) {
        if (p < a || p > b) return false;
        continue;
      }
      let t1 = (a - p) / s, t2 = (b - p) / s;
      if (t1 > t2) {
        const q = t1;
        t1 = t2;
        t2 = q;
      }
      if (t1 > lo) lo = t1;
      if (t2 < hi) hi = t2;
      if (hi <= lo) return false;
    }
    const L = Math.sqrt(h2), ux = sx / L, uy = sy / L, n = P4.n;
    const ts = [];
    for (let i = 0; i < n; i++) {
      const j = i + 1 === n ? 0 : i + 1;
      const da2 = ux * (P4.ys[i] - py) - uy * (P4.xs[i] - px), db = ux * (P4.ys[j] - py) - uy * (P4.xs[j] - px);
      if (da2 > 0 === db > 0) continue;
      const f = da2 / (da2 - db), qx = P4.xs[i] + (P4.xs[j] - P4.xs[i]) * f - px, qy = P4.ys[i] + (P4.ys[j] - P4.ys[i]) * f - py;
      ts.push((qx * ux + qy * uy) / L);
    }
    if (ts.length < 2) return false;
    ts.sort((a, b) => a - b);
    for (let k = 0; k + 1 < ts.length; k += 2) if (ts[k] < hi && ts[k + 1] > lo && Math.min(ts[k + 1], hi) - Math.max(ts[k], lo) > 1e-9) return true;
    return false;
  }
  function inPoly3(x, y, P4) {
    let c = false;
    for (let i = 0, j = P4.n - 1; i < P4.n; j = i++) if (P4.ys[i] > y !== P4.ys[j] > y && x < (P4.xs[j] - P4.xs[i]) * (y - P4.ys[i]) / (P4.ys[j] - P4.ys[i]) + P4.xs[i]) c = !c;
    return c;
  }
  function litLocal(world, px, py, pz, sx, sy, sz) {
    if (sz <= 1e-9) return false;
    for (const P4 of world.prisms) if (hitsPrism(px, py, pz, sx, sy, sz, P4)) return false;
    const T = world.terrain;
    if (T && pz < world.zmax) {
      const h = Math.hypot(sx, sy);
      if (h > 1e-9) {
        const ds = T.cell, rise = sz / h * ds, dx = sx / h * ds, dy = sy / h * ds, kmax = Math.min(600, Math.ceil((world.zmax - pz) / rise));
        let x = px, y = py, zz = pz;
        for (let k = 1; k <= kmax; k++) {
          x += dx;
          y += dy;
          zz += rise;
          const g = sampleRaster(T, x, y);
          if (g > zz + 1e-3) return false;
        }
      }
    }
    return true;
  }
  function sunHours(input) {
    var _a, _b, _c;
    const { masses, terrain = null, lat, lon, days, stepMin = 15 } = input;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, hmax = 0;
    for (const m of masses) {
      for (const p of m.pts) {
        x0 = Math.min(x0, p.x);
        y0 = Math.min(y0, p.y);
        x1 = Math.max(x1, p.x);
        y1 = Math.max(y1, p.y);
      }
      hmax = Math.max(hmax, m.z0 + m.floors * m.floorHeight - m.zBottom);
    }
    if (!masses.length) throw new Error("no_masses");
    const origin = { x: (x0 + x1) / 2, y: (y0 + y1) / 2 };
    const world = makeWorld(masses, terrain, origin);
    const margin = (_a = input.margin) != null ? _a : Math.max(hmax * 1.5, 10);
    const cell = (_b = input.cell) != null ? _b : Math.max((x1 - x0 + y1 - y0 + 4 * margin) / 120, 1);
    const gx0 = x0 - margin, gy0 = y0 - margin, nx = Math.ceil((x1 - x0 + 2 * margin) / cell), ny = Math.ceil((y1 - y0 + 2 * margin) / cell);
    const hours = new Float32Array(nx * ny), masked = new Uint8Array(nx * ny), gz = new Float32Array(nx * ny);
    const T = world.terrain;
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const x = gx0 + (i + 0.5) * cell, y = gy0 + (j + 0.5) * cell, k = j * nx + i;
      const lx = x - origin.x, ly = y - origin.y;
      let under = false;
      for (const P4 of world.prisms) if (lx >= P4.x0 && lx <= P4.x1 && ly >= P4.y0 && ly <= P4.y1 && inPoly3(lx, ly, P4)) {
        under = true;
        break;
      }
      const g = T ? sampleRaster(T, lx, ly) : 0;
      if (under || !fin35(g)) {
        masked[k] = 1;
        continue;
      }
      gz[k] = g + 0.01;
    }
    const wallStep = (_c = input.wallStep) != null ? _c : Math.max(cell, 3);
    const facades = [];
    for (const P4 of world.prisms) {
      const m = masses.find((q) => q.id === P4.id);
      for (let e = 0; e < P4.n; e++) {
        const a = e, b = (e + 1) % P4.n, dx = P4.xs[b] - P4.xs[a], dy = P4.ys[b] - P4.ys[a], len2 = Math.hypot(dx, dy);
        if (len2 < 1e-9) continue;
        const nxv = dy / len2, nyv = -dx / len2, cnt = Math.max(1, Math.ceil(len2 / wallStep)), pts = [];
        for (let f = 0; f < P4.floors; f++) for (let c = 0; c < cnt; c++) {
          const u4 = (c + 0.5) / cnt;
          pts.push({ x: P4.xs[a] + dx * u4, y: P4.ys[a] + dy * u4, z: P4.z0 + (f + 0.5) * P4.floorHeight, floor: f, hours: 0 });
        }
        facades.push({ mass: P4.id, name: m.name, edge: e, normal: Math.atan2(nyv, nxv), nx: nxv, ny: nyv, length: len2, pts });
      }
    }
    let daylight = 0;
    for (const day of days) {
      const sun = sunSamples({ date: day.date, utcOffset: day.utcOffset, lat, lon, stepMin });
      daylight += sun.day;
      const D3 = sun.dirs, ns = D3.length / 3;
      for (let s = 0; s < ns; s++) {
        const sx = D3[3 * s], sy = D3[3 * s + 1], sz = D3[3 * s + 2];
        for (let k = 0; k < hours.length; k++) {
          if (masked[k]) continue;
          const i = k % nx, j = (k - i) / nx;
          if (litLocal(world, gx0 + (i + 0.5) * cell - origin.x, gy0 + (j + 0.5) * cell - origin.y, gz[k], sx, sy, sz)) hours[k] += sun.hours;
        }
        for (const F of facades) {
          if (F.nx * sx + F.ny * sy <= 1e-9) continue;
          const eps = 0.02 * Math.max(1, F.length / 50);
          for (const p of F.pts) if (litLocal(world, p.x + F.nx * eps, p.y + F.ny * eps, p.z, sx, sy, sz)) p.hours += sun.hours;
        }
      }
    }
    const nd = days.length;
    let max = 0;
    for (let k = 0; k < hours.length; k++) {
      if (masked[k]) hours[k] = -1;
      else {
        hours[k] /= nd;
        if (hours[k] > max) max = hours[k];
      }
    }
    const facadeOut = facades.map((F) => {
      const floors = Array.from({ length: world.prisms.find((P4) => P4.id === F.mass).floors }, () => ({ s: 0, n: 0 }));
      for (const p of F.pts) {
        p.hours /= nd;
        floors[p.floor].s += p.hours;
        floors[p.floor].n++;
      }
      const fl = floors.map((q) => q.n ? q.s / q.n : 0);
      return {
        mass: F.mass,
        name: F.name,
        edge: F.edge,
        normal: F.normal,
        length: F.length,
        floors: fl,
        mean: fl.reduce((s, v2) => s + v2, 0) / fl.length,
        points: F.pts.map((p) => ({ x: p.x + origin.x, y: p.y + origin.y, z: p.z, floor: p.floor, hours: p.hours }))
      };
    });
    return { origin, days: nd, daylight: daylight / nd, stepMin, ground: { x0: gx0, y0: gy0, cell, nx, ny, hours, masked, max }, facades: facadeOut };
  }
  function facadeSummary(r) {
    const by = /* @__PURE__ */ new Map();
    for (const f of r.facades) {
      const s = by.get(f.mass) || { mass: f.mass, name: f.name, min: Infinity, max: -Infinity, sum: 0, n: 0 };
      s.min = Math.min(s.min, f.mean);
      s.max = Math.max(s.max, f.mean);
      s.sum += f.mean;
      s.n++;
      by.set(f.mass, s);
    }
    return [...by.values()].map((s) => ({ mass: s.mass, name: s.name, min: s.min, mean: s.sum / s.n, max: s.max }));
  }

  // vendor/civilcraft/host-urban.js
  var P2 = (p) => [p.x, p.y];
  var solidsOf = (els) => els.flatMap((e) => (e.body.kind === "prisms" ? e.body.list : [e.body]).map((b) => ({ pts: b.pts.map((q) => [q.x + e.at.x, q.y + e.at.y]), z0: b.z0 + e.at.z, z1: b.z1 + e.at.z })));
  var patch = (r) => ({ problems: r.problems || [], region: r.region ? r.region.map((p) => [p.x, p.y]) : null, points: (r.points || []).map(xyz), breaklines: (r.breaklines || []).map((b) => b.pts.map(xyz)) });
  var host_urban_default = {
    /** The stalls and the aisles that fit an outline. */
    parking({ key, pts, opts, streets = [], holes = [], drains = 0, fall = 1.5 }) {
      var _a;
      const B2 = pts.map(xy2), r = layout2(B2, __spreadProps(__spreadValues(__spreadValues({}, defaults2(U, { angle: opts.angle, traffic: opts.traffic })), opts), { region: "custom", holes: holes.map((h) => h.map(xy2)), units: U })), at = r.stalls.length && streets.length ? streetAccess(r, streets.map((s) => s.map(xy2))) : null;
      let dish = null, spots = [];
      if (drains > 0) {
        const s = grounds.get(key);
        spots = pickDrains(r, B2, drains);
        dish = dishGrade(B2, spots, { zAt: (x, y) => s.elevationAt(x, y, 1e-6), fallPct: fall, units: U });
      }
      return {
        stalls: r.stalls.map((s) => ({ kind: s.kind, poly: s.poly.map(P2) })),
        aisles: r.aisles.map((a) => a.poly.map(P2)),
        access: r.accessAisles.map((a) => a.poly.map(P2)),
        islands: r.islands.map((a) => a.poly.map(P2)),
        counts: r.counts,
        area: r.area,
        unreached: at ? (_a = at.unreachableStalls.length) != null ? _a : at.unreachableStalls : null,
        drains: spots.map(P2),
        dish: dish && { spots: dish.spots.map(xyz), cut: dish.cut, fill: dish.fill }
      };
    },
    parkingDefaults({ angle: angle2, traffic }) {
      return defaults2(U, { angle: angle2, traffic });
    },
    /** A fence along a line, piece by piece. */
    fence({ key, rec }) {
      const s = grounds.get(key), d = clean(__spreadProps(__spreadValues(__spreadValues({}, defaults3(U)), rec), { id: "fc1", name: "", pts: rec.pts.map(xy2) }), U);
      if (!d) return { ok: false };
      const L = build(d, { zAt: (x, y) => s.elevationAt(x, y, 1e-6), units: U });
      return { ok: true, parts: parts(L, __spreadProps(__spreadValues({}, d), { units: U })), stats: L.stats, problems: L.problems.map((p) => p.code), schedule: schedule(L, U).rows, panelThk: d.panelThk };
    },
    /** Paving, a path, a wall, a curb, a ramp or steps on the ground. */
    hard({ key, item }) {
      const s = grounds.get(key), base = hardDefaults(U)[item.kind], h = cleanHardscape([__spreadProps(__spreadValues(__spreadValues({ id: "l1", name: "" }, base), item), { pts: item.pts.map(xy2) })], U)[0];
      if (!h) return { ok: false };
      const out = { ok: true, solids: solidsOf(hardElements({ hardscape: [h] }, s, U)) };
      if (h.kind === "paving") Object.assign(out, { joints: patternLines(h, { max: 6e3 }).map((l) => l.map(P2)), z0: pavingSurface(h, s).z0 });
      if (h.kind === "path") {
        const p = pathStrip(h, s);
        Object.assign(out, { left: p.left.map(xyz), right: p.right.map(xyz), length: p.length, steepest: p.steepest, steep: p.steep.length });
      }
      if (h.kind === "wall") {
        const w = wallLayout(h, s, U);
        Object.assign(out, { length: w.length, maxHeight: w.maxHeight, faceArea: w.faceArea, volume: w.volume, engineer: !!w.engineer, steps: w.steps, stations: w.stations.map((q) => [q.s, q.ground, q.top, q.footing]) });
      }
      if (h.kind === "ramp") {
        const r = rampLayout(h, s, U);
        Object.assign(out, { rise: r.rise, length: r.length, grade: r.grade, landings: r.landings, need: r.need, good: r.ok, zs: r.zs, ze: r.ze });
      }
      if (h.kind === "steps") {
        const q = stepsLayout(h, s, U);
        Object.assign(out, { risers: q.n, riser: q.riser, going: q.going, rise: q.H, run: q.run, fits: q.fits, flights: q.flights });
      }
      return out;
    },
    /** A mound, a ditch or the strip a retaining wall holds, as what is laid in the ground. */
    shaped({ key, item }) {
      const s = grounds.get(key), g = __spreadProps(__spreadValues({ id: "l1", name: "" }, item), { pts: item.pts.map(xy2) });
      if (g.kind === "swale") return patch(swalePatch(s, __spreadValues({ fall: null }, g), U));
      if (g.kind === "wall") return patch(wallPatch(cleanHardscape([__spreadValues(__spreadValues({}, hardDefaults(U).wall), g)], U)[0], s, U));
      return patch(gradeItems({ grading: [g] }, U)[0].patch(s));
    },
    slopes({ key, limits, spacing }) {
      const s = grounds.get(key), c = slopeClasses(s, limits);
      return { counts: c.counts, tris: c.tris.map((q) => ({ cls: q.cls, pts: q.pts.map((p) => {
        var _a;
        return [p.x, p.y, (_a = p.z) != null ? _a : null];
      }) })), arrows: flowArrows(s, spacing).map((a) => [a.x, a.y, a.ux, a.uy, a.slope]) };
    },
    /** Plants over an area or along a line. */
    plants({ pts, line: line3 = false, mix, spacing = null, pattern = "triangular", angle: angle2 = 0, rows = 1, gap = 0.5, species }) {
      const index = new Map(species.map((s) => [s.key, s])), P4 = pts.map(xy2);
      const r = line3 ? hedgeFill({ id: "h", name: "", pts: P4, key: mix[0].key, spacing, rows, rowGap: gap }, index, U) : bedFill({ id: "b", name: "", pts: P4, mix, spacing, pattern, angle: angle2, seed: 1 }, index, U);
      return { pts: r.pts.map((p) => [p.x, p.y, p.key]), spacing: r.spacing, capped: !!r.capped };
    },
    heads() {
      return { heads: GENERIC_HEADS, sizes: PIPE_SIZES2.filter((s) => s.system === "m") };
    },
    /** The watering of a garden: pressure, flow and minutes of each zone, and what gets wet. */
    watering({ key, irr, area: area5 }) {
      const s = grounds.get(key), I = cleanIrrigation(irr), a = analyse(I, U, (x, y) => s.elevationAt(x, y, 1e-6)), c = coverage(I, U, area5.map(xy2), {});
      return { zones: a.zones.map((z) => {
        var _a;
        return { id: z.id, name: z.name, heads: z.heads.length, flow: z.flow, need: (_a = z.atSupply) != null ? _a : z.pressureNeed, pr: z.pr, minutes: z.minutes, problems: z.problems.map((p) => p.key) };
      }), problems: a.problems.map((p) => p.key), bom: a.bom, covered: c.covered, double: c.double, dry: c.dry };
    },
    measured({ key, pts, closed }) {
      var _a;
      const s = grounds.get(key), P4 = pts.map(P2S), z = (x, y) => s.elevationAt(x, y, 1e-6);
      return { length: (_a = drapedLength(P4, closed, z, 0.25)) != null ? _a : planLength(P4, closed), area: closed ? planArea(P4) : 0 };
    },
    /** What a lot allows, and the buildings on it against that. */
    zoning({ lot, zone, masses = [] }) {
      const parcel = { id: "r1", name: "", pts: lot.map(xy2) }, z = cleanZone(__spreadValues({ parcel: "r1" }, zone), U), e = envelope2(parcel, z), M = masses.map((m) => cleanMass(__spreadProps(__spreadValues({}, m), { pts: m.pts.map(xy2) }), U)).filter(Boolean);
      const got = checkMasses(parcel, z, M);
      return {
        poly: e.poly ? e.poly.map(P2) : null,
        problem: e.problem,
        lotArea: e.lotArea,
        area: e.area,
        distances: e.distances,
        heights: e.poly ? e.poly.map((p) => {
          const h = allowedHeight(parcel, z, [p]);
          return Number.isFinite(h.height) ? h.height : null;
        }) : [],
        coverage: got.coverage,
        far: got.far,
        items: got.items.map((i) => ({ key: i.key, ok: i.ok, limit: i.limit, value: i.value, mass: i.mass || null }))
      };
    },
    mass({ key, mass }) {
      const s = grounds.get(key), m = cleanMass(__spreadProps(__spreadValues({ id: "m1", name: "" }, mass), { pts: mass.pts.map(xy2) }), U);
      if (!m) return { ok: false };
      const r = measureMass(m, (x, y) => s.elevationAt(x, y, 1e-6));
      return r.ground ? { ok: true, z0: r.z0, zBottom: r.zBottom, fill: r.fill, cut: r.cut, levels: levels(m, r.z0) } : { ok: false };
    },
    /** Hours of sun on the ground round some buildings, and on their walls. */
    sun({ key, masses, lat, lon, days, zone, step = 30, cell = null, margin = null }) {
      const s = grounds.get(key), r = sunHours(__spreadValues(__spreadValues({ masses: masses.map((m) => __spreadProps(__spreadValues({}, m), { pts: m.pts.map(xy2) })), terrain: null, lat, lon, days: days.map((date) => {
        var _a;
        return { date, utcOffset: typeof zone === "number" ? zone : (_a = utcOffsetFor(date, zone)) != null ? _a : 0 };
      }), stepMin: step }, cell ? { cell } : {}), margin ? { margin } : {})), g = r.ground;
      void s;
      return { daylight: r.daylight, x0: g.x0, y0: g.y0, cell: g.cell, nx: g.nx, ny: g.ny, hours: Array.from(g.hours, (v2) => Number(v2.toFixed(2))), walls: facadeSummary(r), facades: r.facades.map((f) => ({ mass: f.mass, name: f.name, normal: f.normal, length: f.length, mean: f.mean, floors: f.floors })) };
    },
    inside({ pts, at }) {
      const P4 = pts.map(xy2);
      return at.map((p) => pointInPoly(p[0], p[1], P4));
    }
  };
  var P2S = (p) => ({ x: p[0], y: p[1] });

  // vendor/civilcraft/host.js
  var EPS6 = 3e-3;
  var count = 0;
  var Laid = class {
    constructor(base) {
      this.base = base;
      this.over = [];
    }
    get bounds() {
      return this.base.bounds;
    }
    elevationAt(x, y, tol) {
      for (let i = this.over.length - 1; i >= 0; i--) {
        const o = this.over[i];
        if (x < o.x0 || x > o.x1 || y < o.y0 || y > o.y1) continue;
        const z = o.surface.elevationAt(x, y, tol);
        if (z !== null && pointInPoly(x, y, o.region)) return z;
      }
      return this.base.elevationAt(x, y, tol);
    }
    lay(...given) {
      const o = this.made(...given);
      if (o) this.over.push(o);
    }
    made(region, points, breaklines, name = "") {
      const r = buildSurface({ points, breaklines });
      if (!r.surface || !region || region.length < 3) return null;
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const p of region) {
        x0 = Math.min(x0, p.x);
        y0 = Math.min(y0, p.y);
        x1 = Math.max(x1, p.x);
        y1 = Math.max(y1, p.y);
      }
      return { name, region, surface: r.surface, x0, y0, x1, y1 };
    }
  };
  function bandsOf(info) {
    const kind = (code) => {
      const c = code.replace(/\d+$/, "");
      return { LANE: "lane", EOP: "lane", SH: "shoulder", FL: "gutter", TOC: "curb", BOC: "curb", BC: "curb", STRIP: "strip", WALK: "walk" }[c] || null;
    };
    const out = [];
    for (const side of ["L", "R"]) {
      const n = Math.min(...info.sections.map((s) => s.det[side].length)) - 1;
      for (let k = 1; k < n; k++) {
        const rows = info.sections.map((s) => [s.det[side][k - 1], s.det[side][k]]);
        const part = kind(rows[0][1].code || "");
        if (part) out.push({ side, part, code: rows[0][1].code, inner: rows.map((r) => xyz(r[0])), outer: rows.map((r) => xyz(r[1])), open: rows.map((r) => !!r[1].open) });
      }
    }
    return out;
  }
  function patchOf(surf, al, pr, r, opts) {
    const base = __spreadValues(__spreadValues(__spreadValues({}, defaultAssembly(U)), r.corridor), opts.extra), spans = r.spans || [];
    if (!spans.length) return corridorPatch(surf, al, pr, base, opts);
    const first = Math.max(al.start, pr.start), end = Math.min(al.end, pr.end), cuts = spans.filter((s) => s.from > first + 1 && s.from < end - 1).sort((a, b) => a.from - b.from);
    const whole = [];
    for (let i = 0; i <= cuts.length; i++) {
      const asm = __spreadProps(__spreadValues(__spreadValues({}, base), i ? { parts: cuts[i - 1].parts } : {}), { from: i ? cuts[i - 1].from : first, to: i < cuts.length ? cuts[i].from - 0.02 : end });
      whole.push(corridorPatch(surf, al, pr, asm, __spreadProps(__spreadValues({}, opts), { ties: opts.ties.filter((q) => q.end === "start" ? !i : q.end === "end" ? i === cuts.length : true) })));
    }
    const good = whole.filter((t2) => t2.info.sections.length && t2.region);
    if (good.length < whole.length) return whole.find((t2) => !t2.region) || whole[0];
    const half = (t2, k) => {
      const n = t2.region.length / 2;
      return k ? t2.region.slice(n) : t2.region.slice(0, n);
    };
    return {
      problems: [...new Set(whole.flatMap((t2) => t2.problems))],
      region: [...whole.flatMap((t2) => half(t2, 0)), ...whole.slice().reverse().flatMap((t2) => half(t2, 1))],
      points: whole.flatMap((t2) => t2.points),
      breaklines: whole.flatMap((t2) => t2.breaklines),
      info: __spreadProps(__spreadValues({}, whole[0].info), { sections: whole.flatMap((t2) => t2.info.sections), ties: whole.flatMap((t2) => t2.info.ties || []), courses: whole.flatMap((t2) => t2.info.courses || []), pieces: whole.map((t2) => t2.info) })
    };
  }
  function network2(roads) {
    const recs = [], byKey = /* @__PURE__ */ new Map();
    for (const r of roads) {
      const al = alignmentOf(r);
      byKey.set(r.id, { r, al, pr: buildProfile(r.pvis || []) });
      if (al.ok && r.corridor.join !== false) recs.push({ key: r.id, alId: r.id, al, from: al.start, to: al.end, w: nominalWidths(__spreadValues(__spreadValues({}, defaultAssembly(U)), r.corridor), U) });
    }
    const jn = findJunctions(recs, { units: U }), order2 = [], mark = /* @__PURE__ */ new Map();
    const visit = (id) => {
      if (mark.has(id)) return;
      mark.set(id, 1);
      for (const j of jn) if (j.minor === id && mark.get(j.major) !== 1) visit(j.major);
      mark.set(id, 2);
      order2.push(id);
    };
    for (const r of roads) visit(r.id);
    return { recs, byKey, jn, order: order2 };
  }
  function levelOf2(info, al) {
    const exact = roadZAt(info, al), secs = info.sections;
    const across = (s, off) => {
      const a = s.det[off >= 0 ? "R" : "L"].slice(0, -1), o = Math.abs(off), far = a.map((q) => Math.hypot(q.x - a[0].x, q.y - a[0].y));
      for (let k = 1; k < a.length; k++) if (o <= far[k]) return a[k - 1].z + (a[k].z - a[k - 1].z) * (o - far[k - 1]) / Math.max(far[k] - far[k - 1], 1e-9);
      return a[a.length - 1].z;
    };
    return (x, y) => {
      const z = exact(x, y), q = z === null ? al.stationOffset(x, y) : null;
      if (!q || q.outside) return z;
      const hi = Math.max(1, secs.findIndex((s) => s.sta >= q.sta)), a = secs[hi - 1], b = secs[hi];
      return across(a, q.off) + (across(b, q.off) - across(a, q.off)) * Math.min(1, Math.max(0, (q.sta - a.sta) / Math.max(b.sta - a.sta, 1e-9)));
    };
  }
  var roadsDone = /* @__PURE__ */ new Map();
  function remembered(k, make) {
    if (roadsDone.has(k)) {
      const v3 = roadsDone.get(k);
      roadsDone.delete(k);
      roadsDone.set(k, v3);
      return v3;
    }
    const v2 = make();
    roadsDone.set(k, v2);
    if (roadsDone.size > 160) roadsDone.delete(roadsDone.keys().next().value);
    return v2;
  }
  var API = {
    words({ locale: locale2, strings }) {
      init({ locale: locale2, strings });
      return true;
    },
    ground({ key, pts, tris }) {
      if (grounds.size > 6) grounds.delete(grounds.keys().next().value);
      const s = pts.length ? faces(pts, tris) : null;
      if (s) grounds.set(key, s);
      return !!s;
    },
    knows({ key }) {
      return grounds.has(key);
    },
    heights({ key, at }) {
      const s = grounds.get(key);
      return at.map((p) => s.elevationAt(p[0], p[1], 1e-6));
    },
    /** An alignment as a line with stations, its curves, its ticks. */
    alignment({ road, step = 20, seg = 2 }) {
      const al = alignmentOf(road);
      if (!al.ok) return { ok: false, problems: al.errors };
      const poly = al.polyline(seg);
      return {
        ok: true,
        length: al.length,
        start: al.start,
        end: al.end,
        line: poly.map((p) => [p.x, p.y, p.sta]),
        ticks: al.ticks(step).map((q) => ({ sta: q.sta, x: q.x, y: q.y, dir: q.dir })),
        curves: (al.curves || []).filter(Boolean).map((c) => {
          var _a, _b;
          return { pi: c.pi, r: c.r, T: c.T, L: c.L, pc: (_a = c.pc) != null ? _a : c.ts, pt: (_b = c.pt) != null ? _b : c.st, delta: c.delta };
        }),
        keys: al.keyStations().map((k) => ({ sta: k.sta, kind: k.kind || k.type || k.label || "" }))
      };
    },
    stationOf({ road, at }) {
      const al = alignmentOf(road);
      return al.ok ? at.map((p) => {
        const q = al.stationOffset(p[0], p[1]);
        return q ? { sta: q.sta, off: q.off, outside: !!q.outside } : null;
      }) : null;
    },
    pointAt({ road, stas }) {
      const al = alignmentOf(road);
      return al.ok ? stas.map((s) => {
        const p = al.pointAt(s);
        return [p.x, p.y, p.dir];
      }) : null;
    },
    fromLine({ pts }) {
      const r = alignmentFromPath(segmentsFromPoints(pts.map((p) => ({ x: p[0], y: p[1] }))));
      return r.pis ? { ok: true, pis: r.pis.map((p) => ({ x: p.x, y: p.y, r: Number(p.r) || 0 })) } : { ok: false, problems: r.problems || r.errors || [] };
    },
    /** The ground under an alignment and its design profile. */
    profile({ key, road, step }) {
      const al = alignmentOf(road), s = grounds.get(key);
      if (!al.ok) return { ok: false, problems: al.errors };
      const pr = buildProfile(road.pvis || []);
      return {
        ok: true,
        start: al.start,
        end: al.end,
        ground: s ? sampleSurface(s, al, { step }).map((q) => [q.sta, q.z]) : [],
        design: pr.pvis.length >= 2 ? pr.sample(al.length / 200).map((q) => [q.sta, q.z]) : [],
        grades: pr.grades,
        curves: pr.curves.map((c) => ({ i: c.i, bvc: c.bvc, evc: c.evc, L: c.L, K: c.K, kind: c.kind, high: c.high || null, low: c.low || null })),
        problems: pr.errors,
        keys: al.keyStations().map((k) => k.sta)
      };
    },
    /** The ground along any line. */
    along({ key, line: line3 }) {
      const s = grounds.get(key), out = [];
      let d = 0;
      for (let i = 1; i < line3.length; i++) {
        const a = { x: line3[i - 1][0], y: line3[i - 1][1] }, b = { x: line3[i][0], y: line3[i][1] }, L = Math.hypot(b.x - a.x, b.y - a.y);
        for (const run of surfaceSection(s, a, b, d, d + L)) out.push(run.map((q) => [q.o, q.z]));
        d += L;
      }
      return { length: d, runs: out };
    },
    /** The levels of each road where it meets one laid before it: there it is at the other's. { road: [[station, level, curve, the other or null]] } */
    levels({ roads }) {
      const { byKey, jn, order: order2 } = network2(roads), done = /* @__PURE__ */ new Map(), out = {};
      for (const id of order2) {
        const { r, al } = byKey.get(id), P4 = (r.pvis || []).map((p) => [p.sta, p.z, p.L || 0, null]), last = P4.length - 1;
        if (al.ok && P4.length > 1) {
          for (const j of jn) {
            const other = j.minor === id && done.get(j.major), z = other ? other.elevationAt(j.staMajor) : null;
            if (z === null) continue;
            const sta = Math.min(Math.max(j.staMinor, P4[0][0]), P4[last][0] > P4[0][0] ? P4[P4.length - 1][0] : j.staMinor);
            const near = P4.findIndex((p) => Math.abs(p[0] - sta) < 4);
            if (near === 0 || near === P4.length - 1) {
              P4[near][1] = z;
              P4[near][3] = j.major;
            } else if (near > 0) P4[near] = [sta, z, 0, j.major];
            else {
              P4.push([sta, z, 0, j.major]);
              P4.sort((a, b) => a[0] - b[0]);
            }
          }
        }
        out[id] = P4;
        done.set(id, buildProfile(P4.map((p) => ({ sta: p[0], z: p[1], L: p[2] }))));
      }
      return out;
    },
    /** Every road and pad worked out on the ground, in the order they are laid: what each covers, its points and its lines. */
    site({ key, stamp = "", roads = [], pads = [] }) {
      var _a, _b, _c, _d;
      const surf = new Laid(grounds.get(key)), out = [];
      const { recs, byKey, jn, order: order2 } = network2(roads), done = /* @__PURE__ */ new Map();
      const padHits = recs.flatMap((q) => padEnds(q, pads.filter((p) => p.pts.length >= 3), { units: U }).map((h) => __spreadValues({ road: q.key }, h)));
      for (const p of pads) {
        const t2 = padPatch(surf, __spreadProps(__spreadValues({}, p), { pts: p.pts.map((q) => __spreadValues({}, q)) }));
        out.push({
          id: p.id,
          kind: "pad",
          problems: t2.problems,
          region: t2.region && t2.region.map(xyz),
          points: [],
          breaklines: t2.breaklines.map((b) => b.pts.map(xyz)),
          walls: ((_b = (_a = t2.info) == null ? void 0 : _a.walls) == null ? void 0 : _b.length) ? { runs: t2.info.walls.map((w) => ({ closed: !!w.closed, pts: w.pts.map((q) => [q.x, q.y, q.ox, q.oy, q.zPad, q.zGround]) })), q: wallQuantities(t2.info.walls) } : null
        });
        if (t2.region && !t2.problems.length) surf.lay(t2.region, t2.points, t2.breaklines, JSON.stringify(p));
      }
      for (const id of order2) {
        const { r, al, pr } = byKey.get(id), c = r.corridor;
        const widenOf = (k) => {
          const q = recs.find((x2) => x2.key === k), x = byKey.get(k);
          return q && x ? turnWidenings(x.r.corridor, jn, k, { units: U, from: q.from, to: q.to }) : [];
        };
        const mine = widenOf(id), ties = [];
        for (const j of jn) {
          if (j.minor !== id) continue;
          const info = done.get(j.major), body2 = info && bodyOf(info);
          if (body2) ties.push({ kind: "road", id: j.major, name: "", end: j.end, inside: (x, y) => pointInPoly(x, y, body2.poly), zAt: levelOf2(info, byKey.get(j.major).al), lines: body2.lines });
        }
        for (const h of padHits) {
          if (h.road !== id) continue;
          const pad = pads.find((p) => p.id === h.pad);
          ties.push({ kind: "pad", id: pad.id, name: "", end: h.end, inside: (x, y) => pointInPoly(x, y, pad.pts), zAt: padZAt(pad), lines: [[...pad.pts, pad.pts[0]]] });
        }
        const extraStations = (al.curves || []).flatMap((q) => {
          const n = Math.ceil((q.st - q.ts) / Math.max(1, q.r * 0.1));
          return Array.from({ length: Math.max(n - 1, 0) }, (_, i) => q.ts + (q.st - q.ts) * (i + 1) / n);
        });
        const openings = jn.filter((j) => j.major === id).flatMap((j) => j.openings), xs = r.pis.map((p) => p.x), ys = r.pis.map((p) => p.y);
        const under = surf.over.filter((o) => o.x1 > Math.min(...xs) - 60 && o.x0 < Math.max(...xs) + 60 && o.y1 > Math.min(...ys) - 60 && o.y0 < Math.max(...ys) + 60).map((o) => o.name);
        const name = remembered("name" + JSON.stringify([stamp, r, openings, ties.map((q) => [q.kind, q.id, q.end]), under]), () => "r" + (count += 1));
        const wide = (r.widths || []).map((w) => ({ side: w.side, knots: [[w.from - Math.max(w.taper, 1e-3), 0], [w.from, w.extra], [w.to, w.extra], [w.to + Math.max(w.taper, 1e-3), 0]] }));
        const t2 = remembered(name, () => patchOf(surf, al, pr, r, {
          units: U,
          ties,
          openings,
          extra: { extraStations },
          widen: [...mine.map((w) => ({ side: w.side, knots: w.knots, jid: w.jid, approach: w.approach, turn: w.turn })), ...wide]
        }));
        const soft = new Set((t2.info.pieces || [t2.info]).flatMap((q) => {
          var _a2;
          return ((_a2 = q.super) == null ? void 0 : _a2.problems) || [];
        }));
        const wrong = t2.problems.filter((q) => !soft.has(q)), item = { id, kind: "road", problems: wrong, notes: ((_c = (t2.info.pieces || [t2.info])[0].super) == null ? void 0 : _c.problems) || [], region: null };
        out.push(item);
        if (!t2.info.sections.length) continue;
        done.set(id, t2.info);
        const S = t2.info.sections, last = S.length - 1, more = [], junctions = [];
        for (const j of jn) {
          if (j.minor !== id || !done.has(j.major) || wrong.length) continue;
          const set = ((_d = c.returns) == null ? void 0 : _d[j.id]) || {}, radius = Number.isFinite(set.r) ? set.r : Number.isFinite(c.radius) ? c.radius : 9;
          const cr = junctionCorners(j, recs.find((q) => q.key === j.major), recs.find((q) => q.key === id), {
            radius,
            radii: set.c || null,
            extra: (k, side, leg) => {
              var _a2;
              return ((_a2 = widenOf(k).find((w) => w.jid === j.id && w.approach === (leg === "b" ? "before" : "after") && w.side === side)) == null ? void 0 : _a2.w) || 0;
            }
          });
          const zMinor = laneZ(t2.info, al), zMajor = laneZ(done.get(j.major), byKey.get(j.major).al);
          for (const k of cr.corners) {
            const piece = k.radius > 0 ? cornerPiece(k, zMinor, zMajor, { inset: 0.03 }) : null;
            if (piece) more.push({
              region: piece.region.map(xyz),
              points: piece.points.map(xyz),
              breaklines: piece.breaklines.map((b) => b.pts.map(xyz)),
              arc: piece.breaklines[0].pts.map(xyz),
              centre: [k.centre.x, k.centre.y],
              radius: k.radius,
              major: j.major,
              stations: [j.staMinor, j.staMajor],
              sides: [k.sideMinor, k.sideMajor],
              corner: [k.C.x, k.C.y]
            });
          }
          junctions.push({ id: j.id, major: j.major, at: [j.at.x, j.at.y], angle: j.angle, radius, problems: cr.problems.map((q) => q.code || String(q)) });
        }
        const body = bodyOf(t2.info), dir = (i) => {
          const p = al.pointAt(S[i].sta), k = i ? 1 : -1;
          return [Math.cos(p.dir) * EPS6 * k, Math.sin(p.dir) * EPS6 * k];
        };
        Object.assign(item, {
          region: t2.region && t2.region.map(xyz),
          ends: [dir(0), dir(last)],
          points: t2.points.map(xyz),
          breaklines: t2.breaklines.filter((b) => !/^DL_/.test(b.name)).map((b) => b.pts.map(xyz)),
          body: body.poly.map((p) => [p.x, p.y]),
          bands: (t2.info.pieces || [t2.info]).flatMap(bandsOf),
          more,
          junctions,
          stations: S.map((s) => s.sta),
          majors: jn.filter((j) => j.minor === id && done.has(j.major)).map((j) => j.major),
          pads: padHits.filter((h) => h.road === id).map((h) => h.pad),
          ties: (t2.info.ties || []).map((q) => ({ kind: q.kind, id: q.id, from: q.from, to: q.to, dz: q.dz, len: q.len })),
          courses: courseQuantities(t2.info).map((q) => ({ side: q.side, part: q.part, name: q.name, t: q.t, area: q.area, volume: q.volume }))
        });
        if (!wrong.length && order2.indexOf(id) < order2.length - 1) {
          const o = remembered("laid" + name, () => surf.made(t2.region, t2.points, t2.breaklines, name));
          if (o) surf.over.push(o);
        }
      }
      return { items: out, meets: jn.map((j) => ({ id: j.id, minor: j.minor, major: j.major, staMinor: j.staMinor, staMajor: j.staMajor, end: j.end })) };
    },
    /** The triangles over points and lines that may not be crossed. */
    mesh({ points = [], lines = [] }) {
      const r = buildSurface({ points: points.map(P3), breaklines: lines.map((pts) => ({ pts: pts.map(P3) })) });
      if (!r.surface) return { pts: [], tris: [], problems: r.report.errors };
      const f = r.surface.toFaces();
      return { pts: f.pts.map(xyz), tris: f.faces, problems: [] };
    },
    /** Cut and fill between the ground and what is built over it, exact, triangle by triangle. */
    volume({ key, pts, tris }) {
      const top = pts.length ? faces(pts, tris) : null, s = grounds.get(key);
      const r = top && s ? compareSurfaces(s, top, { keep: false }) : { ok: false };
      return r.ok ? { cut: r.cut, fill: r.fill, area: r.area, maxCut: r.maxCut, maxFill: r.maxFill } : { cut: 0, fill: 0, area: 0, maxCut: 0, maxFill: 0 };
    },
    /** The level of a pad, tilted (gx, gy round cx, cy) or not, at which the cut, less what it loses, makes the fill: its own and that of its slopes. */
    balance({ key, pad, gx = 0, gy = 0, cx = 0, cy = 0, factor = 1 }) {
      const s = grounds.get(key), P4 = pad.pts, plan = planeOf2({ cx, cy, gx, gy }), whole = Math.abs(polyArea(P4));
      const cells = cellsInside(s, P4, { cell: Math.sqrt(whole / 1200) });
      if (!cells.length) return { ok: false };
      const first = balanceLevel([...cells], plan, { area: whole / cells.length, factor });
      const net = (z) => {
        const q = __spreadProps(__spreadValues({}, pad), { z, pts: P4.map((p) => __spreadProps(__spreadValues({}, p), { z: plan(p.x, p.y, z) })) }), t2 = padPatch(s, q);
        if (t2.problems.length) return null;
        const m = buildSurface({ points: [], breaklines: t2.breaklines });
        if (!m.surface) return null;
        const r = compareSurfaces(s, m.surface, { keep: false, region: [t2.region.map((o) => ({ x: o.x, y: o.y }))] });
        return r.ok ? { z, d: r.cut * factor - r.fill, cut: r.cut, fill: r.fill } : null;
      };
      let a = net(first.z0);
      if (!a) return { ok: true, z: first.z0 };
      let best = a, b = null;
      for (let step = 0.25; step < 40 && !b; step *= 2) {
        const q = net(a.z + (a.d > 0 ? step : -step));
        if (!q) break;
        if (Math.abs(q.d) < Math.abs(best.d)) best = q;
        if (q.d > 0 !== a.d > 0) b = q;
        else a = q;
      }
      for (let i = 0; b && i < 9 && Math.abs(best.d) > Math.max(0.05, 2e-3 * best.cut); i++) {
        const u4 = Math.min(0.9, Math.max(0.1, a.d / (a.d - b.d))), q = net(a.z + (b.z - a.z) * u4);
        if (!q) break;
        if (Math.abs(q.d) < Math.abs(best.d)) best = q;
        if (q.d > 0 === a.d > 0) a = q;
        else b = q;
      }
      return __spreadValues({ ok: true }, best);
    },
    /** Cross sections of the ground and of what is built, square to the alignment. */
    sections({ key, built, road, step = 20, left = 10, right = 10, factor = 1, extra = [] }) {
      const al = alignmentOf(road), eg = grounds.get(key), fg = grounds.get(built);
      if (!al.ok || !eg) return { ok: false };
      const set = buildSections({ alignment: al, ground: eg, design: fg || eg, sampling: { step, left, right, extra } });
      const rows = set.sections.map((s, i) => ({
        sta: s.sta,
        a: [s.a.x, s.a.y],
        b: [s.b.x, s.b.y],
        ground: s.ground.map((r) => r.map((q) => [q.o, q.z])),
        design: s.design.map((r) => r.map((q) => [q.o, q.z])),
        cut: s.cut,
        fill: s.fill,
        cutVol: set.rows[i].cutVol,
        fillVol: set.rows[i].fillVol
      }));
      let haul = null;
      try {
        haul = massHaul(set.rows, { factor });
      } catch (e) {
        haul = null;
      }
      return { ok: true, rows, haul: haul && { points: haul.points.map((q) => [q.sta, q.m]), balance: haul.balance, totals: haul.totals, spans: haul.spans } };
    },
    /** The sheets of a road: its plan over its profile, and its cross sections, as strokes, fills and texts in millimetres of paper. */
    sheets({ key, built, road, items, paper, scale: scale2, vex = 10, title, name, step = 20, half = 10, sections = true }) {
      const al = alignmentOf(road), pr = buildProfile(road.pvis || []), eg = grounds.get(key), sc = { mmPerUnit: 1e3 / scale2, label: "1:" + scale2 };
      if (!al.ok) return { sheets: [], notes: al.errors };
      const a = planProfileSheets({ layers: [], items }, { alignment: al, eg: sampleSurface(eg, al, {}), profile: pr, paper, scale: sc, vex, units: U, title, name });
      const set = sections ? buildSections({ alignment: al, ground: eg, design: grounds.get(built), sampling: { step, left: half, right: half, extra: [] } }) : null;
      const b = set ? sectionSheets(set, { paper, scale: { mmPerUnit: 1e3 / Math.min(scale2, 200), label: "1:" + Math.min(scale2, 200) }, vex: 2, units: U, title, name }) : { sheets: [], notes: [] };
      return { sheets: [...a.sheets, ...b.sheets].map((s) => ({ w: s.w, h: s.h, views: s.views, chrome: s.chrome, chromeTexts: s.chromeTexts })), notes: [...a.notes, ...b.notes] };
    },
    /** One free section through the ground and what is built. */
    cross({ key, built, a, b }) {
      const A = { x: a[0], y: a[1] }, B2 = { x: b[0], y: b[1] }, L = Math.hypot(B2.x - A.x, B2.y - A.y);
      const g = surfaceSection(grounds.get(key), A, B2, 0, L), d = surfaceSection(grounds.get(built), A, B2, 0, L), c = cutFill(g, d);
      return { length: L, ground: g.map((r) => r.map((q) => [q.o, q.z])), design: d.map((r) => r.map((q) => [q.o, q.z])), cut: c.cut, fill: c.fill };
    },
    parcel({ pts }) {
      const P4 = pts.map((p) => __spreadValues({ x: p[0], y: p[1] }, p[2] ? { b: p[2] } : {}));
      return { area: parcelArea(P4), perimeter: perimeter(P4), courses: courses(P4).map((c) => {
        var _a, _b;
        return { kind: c.kind, length: c.kind === "line" ? c.dist : c.L, dir: (_b = (_a = c.dir) != null ? _a : c.chordDir) != null ? _b : 0, R: c.R || 0 };
      }) };
    },
    wayOf({ road, left, right }) {
      const r = rightOfWay(alignmentOf(road), { left, right });
      return r.ok ? { ok: true, pts: r.pts.map((p) => [p.x, p.y, p.b || 0]), area: r.area } : { ok: false, code: r.code };
    },
    /** A LandXML file, in metres. */
    readXml({ text }) {
      const d = readLandXml(text), per = { foot: 0.3048, ussurveyfoot: 1200 / 3937, inch: 0.0254, millimeter: 1e-3, centimeter: 0.01, kilometer: 1e3, mile: 1609.344 };
      return scaleImport(d, per[String(d.linearUnit || "meter").toLowerCase()] || 1);
    },
    writeXml({ name, surfaces, roads, date }) {
      return writeLandXml({
        name,
        units: U,
        surfaces: surfaces.map((s) => ({ name: s.name, surface: surfaceFromFaces(s).surface })),
        date: new Date(date),
        alignments: roads.map((r) => ({ name: r.id, alignment: alignmentOf(r), profile: { name: r.id, profile: buildProfile(r.pvis) } })).filter((a) => a.alignment.ok)
      });
    },
    contours({ lines, opts }) {
      const r = groundFromContours(lines.map((l) => ({ pts: l.map(P3) })), opts || {});
      const f = r.surface && r.surface.toFaces();
      return { pts: f ? f.pts.map(xyz) : [], tris: f ? f.faces : [], issues: r.issues };
    }
  };
  Object.assign(API, host_road_default, host_water_default, host_survey_default, host_urban_default);
  function call(name, args) {
    return JSON.stringify(API[name](JSON.parse(args)));
  }
  return __toCommonJS(host_exports);
})();
