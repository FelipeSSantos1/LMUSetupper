export const PHASES = ["entrada", "meio", "saida"];

export const TOKEN = document.querySelector('meta[name="coach-token"]')?.content ?? "";

export const state = {
  status: null,
  sessions: [],
  sessionsEmpty: false, // a lista veio vazia (estado vazio da área do mapa)
  sessionId: null,
  overview: null,
  lap: null,
  virtual: false,       // a volta virtual está selecionada
  detail: null,
  corner: null,
  seq: 0,
  loading: null,        // carga em andamento: { seq, scope: "session" | "lap" }, ou null
  statusVersion: null,
  suggestion: null,
  baseChoice: null,
  accept: new Set(),
  saved: null,
  saveError: null,
  suggestMode: "regras",
  ai: null,
  versions: null,
  compare: null,
  compareError: null,
  compareIds: null,
  chat: null,
  tab: "curva",         // aba da coluna direita: curva, sugestoes, chat ou versoes
  suggesting: null,    // sugestão em andamento: { sid } da sessão que pediu, ou null
};
