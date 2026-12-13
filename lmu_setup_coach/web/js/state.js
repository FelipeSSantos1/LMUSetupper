export const PHASES = ["entrada", "meio", "saida"];

export const TOKEN = document.querySelector('meta[name="coach-token"]')?.content ?? "";

export const state = {
  status: null,
  sessions: [],
  sessionId: null,
  overview: null,
  lap: null,
  virtual: false,       // a volta virtual está selecionada
  virtualShown: false,  // a entrada da volta virtual está na lista
  detail: null,
  corner: null,
  seq: 0,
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
  onlyValid: false,
  chat: null,
  tab: "curva",         // aba da coluna direita: curva, sugestoes, chat ou versoes
  suggesting: null,    // sugestão em andamento: { sid } da sessão que pediu, ou null
};
