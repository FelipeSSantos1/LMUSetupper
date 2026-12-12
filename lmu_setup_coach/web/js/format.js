export function fmtTime(sec) {
  if (sec == null) return T.none;
  const m = Math.floor(sec / 60);
  const rest = (sec - m * 60).toFixed(3).padStart(6, "0");
  return `${m}:${rest}`;
}

export function fmtNum(v, digits, suffix = "") {
  return v == null ? T.none : `${v.toFixed(digits)}${suffix}`;
}

export function fmtWhen(iso) {
  if (!iso) return T.none;
  const d = new Date(iso);
  return d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}
