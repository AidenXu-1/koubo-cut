// render_helper.py 用 NODE_OPTIONS=--require 预加载：
// Remotion 的 Studio 和渲染用的本地服务默认监听全部网卡（:: 或 0.0.0.0），这里改成只监听回环地址。
const net = require("net");

const original = net.Server.prototype.listen;
const loopback = (host) => {
  if (host === "::" || host === "::0") return "::1";
  if (host === undefined || host === null || host === "" || host === "0.0.0.0") return "127.0.0.1";
  return host;
};

net.Server.prototype.listen = function listen(...args) {
  const first = args[0];
  if (first && typeof first === "object") {
    const plainPort = first.port !== undefined && first.path === undefined && first.fd === undefined && first.handle === undefined && first._handle === undefined;
    if (plainPort) args[0] = { ...first, host: loopback(first.host) };
  } else if (typeof first === "number" || (typeof first === "string" && /^\d+$/.test(first))) {
    if (typeof args[1] === "string") args[1] = loopback(args[1]);
    else args.splice(1, 0, "127.0.0.1");
  }
  return original.apply(this, args);
};
