// Faixa larga (>= 1700 px): o Chat ocupa uma coluna fixa em vez de uma aba. Sem imports: tabs.js e layout.js dependem dele.
export function isWide() {
  return typeof matchMedia === "function" && matchMedia("(min-width: 1700px)").matches;
}
