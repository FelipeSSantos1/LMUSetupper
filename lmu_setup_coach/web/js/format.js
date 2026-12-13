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

// Diferença para a melhor volta: "--" sem tempo, "0.000" na melhor, "+0.270" nas outras.
export function fmtDelta(delta) {
  if (delta == null) return "--";
  if (delta === 0) return "0.000";
  return `+${delta.toFixed(3)}`;
}
