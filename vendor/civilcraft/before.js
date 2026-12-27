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
