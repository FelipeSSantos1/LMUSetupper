import { TOKEN } from "./state.js";
import { toast } from "./ui/toast.js";

export async function api(method, path, body) {
  const opts = { method, headers: {} };
  if (method !== "GET") {
    opts.headers["Content-Type"] = "application/json";
    opts.headers["X-Coach-Token"] = TOKEN;
    opts.body = JSON.stringify(body ?? {});
  }
  const r = await fetch(path, opts);
  let data = null;
  try { data = await r.json(); } catch { /* corpo vazio */ }
  if (!r.ok) {
    const err = new Error(data?.error ?? `${T.errGeneric} (${r.status})`);
    err.status = r.status;
    throw err;
  }
  return data;
}

// Tenta de novo uma vez quando a sessão está sendo reescrita pelo gravador (503).
export async function apiRetry(method, path, body) {
  try {
    return await api(method, path, body);
  } catch (e) {
    if (e.status !== 503) throw e;
    toast(T.busy, { kind: "info" });
    await new Promise((resolve) => setTimeout(resolve, 1500));
    return api(method, path, body);
  }
}

export async function guarded(fn) {
  try { await fn(); } catch (e) { toast(e.message); }
}
