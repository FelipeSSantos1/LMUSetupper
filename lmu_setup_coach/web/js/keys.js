// Decisões puras dos atalhos de teclado (sem DOM, sem estado).

const TEXT_FREE_INPUTS = new Set(["checkbox", "radio", "button"]);

// Atalhos só agem fora de campos de texto/seleção e sem diálogo modal aberto.
export function shouldHandleKey(target, modalOpen) {
  if (modalOpen) return false;
  if (!target) return true;
  if (target.isContentEditable) return false;
  const tag = String(target.tagName ?? "").toUpperCase();
  if (tag === "TEXTAREA" || tag === "SELECT") return false;
  if (tag === "INPUT") return TEXT_FREE_INPUTS.has(String(target.type ?? "").toLowerCase());
  return true;
}

// Quem já usa ↑/↓ e dígitos por conta própria: tablist, menu de sessão, controles deslizantes, qualquer popover/menu/diálogo
// aberto e o botão que o abriu (aria-expanded="true"). Os atalhos globais ficam de fora.
export const OWN_KEYS_SELECTOR = '[role="tablist"], #session-menu, [role="slider"], .popover, [role="menu"], [role="dialog"], [aria-expanded="true"]';
export function ownsKeys(target) {
  return !!target?.closest?.(OWN_KEYS_SELECTOR);
}

// Próxima/anterior na ordem da lista; para nas pontas. Sem atual (ou atual fora da lista) começa por uma ponta.
export function adjacentLap(order, current, dir) {
  if (!order.length) return null;
  const i = current == null ? -1 : order.indexOf(current);
  if (i < 0) return dir > 0 ? order[0] : order[order.length - 1];
  return order[Math.min(order.length - 1, Math.max(0, i + dir))];
}

// Junta dígitos digitados em sequência rápida (no máx. 2); fora da janela recomeça.
export function digitBuffer(prev, digit, now, windowMs = 600) {
  if (prev && now - prev.at <= windowMs && prev.digits.length < 2) return { digits: prev.digits + digit, at: now };
  return { digits: digit, at: now };
}

// Decide o que um dígito faz: seleciona uma curva já, espera um segundo dígito (1 pode virar 10–13) ou nada.
// `corners`: números das curvas da pista. Número que não existe nunca é selecionado.
export function digitPlan(prev, digit, now, corners, windowMs = 600) {
  const buf = digitBuffer(prev, digit, now, windowMs);
  const n = Number(buf.digits);
  const exists = corners.includes(n);
  const more = buf.digits.length < 2 && corners.some((c) => c > 9 && String(c).startsWith(buf.digits));
  if (more) return { buffer: buf, select: null, wait: true };
  return { buffer: null, select: exists ? n : null, wait: false };
}
