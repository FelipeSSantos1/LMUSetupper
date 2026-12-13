# Redesenho da UI — pendências pequenas adiadas

Itens menores achados nas revisões das etapas 1–3, deixados para as etapas 4 e 5. Ler ao escrever esses planos.

## Para a etapa 5 (acessibilidade, atalhos, acabamento)
- Aba Chat focada some ao alargar a janela para ≥1700 px: o foco se perde (mover para a aba resolvida).
- Tab sai do menu de sessão e ele fica aberto (fechar no Tab/focusout).
- Menu de sessão aberto é reconstruído quando chega status novo: perde o foco do cartão.
- Ctrl+K abre o menu de sessão por trás de um diálogo modal; Ctrl+K fechando não devolve o foco ao botão.
- Linhas de volta usam `aria-selected` sem `role="listbox"`/`option` (corrigir junto com os atalhos ↑↓).
- Espaçamentos em px fora de `--sp-*` em `.lap-row`, `.virtual-card`, `.lap-off`.
- Coluna do tempo da volta (`minmax(0,1fr)` + nowrap) pode vazar sobre o delta numa coluna muito estreita.
- Foco e rolagem do chat se perdem quando ele muda de coluna (aba ↔ coluna fixa).
- Aviso com ação sem try/finally; Enter no menu de sessão foca o botão mesmo após erro.
- Dica do cartão da volta virtual desabilitado pode ser cortada pelo overflow de `#left`.
- `finally` de `runSuggest` reescreve rótulos dos botões mesmo com pedido mais novo.

## Higiene de código e testes
- `renderTabs` chamado em dobro; monta `t` à mão; `scrollTop=0` em painel escondido.
- Testes que só procuram texto no código (Ctrl+K, ação do aviso, mapa centrado, `':hover' in css`, asserts de foco); teste de botões isenta `role=tab`; `bindTabs` sem teste de teclado; import no meio de `tabs.test.mjs`; assert duplicado no teste do ×.
- Recuo extra em `sessions.js` `loadLap`.
