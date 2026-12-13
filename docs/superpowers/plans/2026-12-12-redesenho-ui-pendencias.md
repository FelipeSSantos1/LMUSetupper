# Redesenho da UI — pendências pequenas

Itens menores achados nas revisões das etapas 1–4. A etapa 5 (acabamento, tarefas 1–7) resolveu quase tudo; abaixo só o que ficou.

## Resolvido na etapa 5
Configurações em seções; chat (balões, Markdown, foco e rolagem ao mudar de coluna); aviso com Desfazer e ação com try/finally; estados vazios, esqueleto e barra de carregamento; atalhos (↑↓, dígitos, Ctrl+K sem diálogo e devolvendo o foco); lista de voltas como listbox (espaçamentos, vazamento do tempo, dica); menu de sessão (Tab, reconstrução, Enter após erro); popover da zona (foco e fechar duplicado); marcador do mapa (foco após selecionar, selecionado por cima, selinho U/O como sinal não colorido, vão da chegada, desempate/rotação/tangente degenerada em `placeMarkers`); legenda da zona sem quebra a 1280; `aria-label` da régua; linha do tempo centrada; `bestVersionId` testado; imports de `mapgeo.test.mjs`; `saving` preso à sugestão salva; botões de sugestão por sessão (voltar à sessão com pedido rodando mostra ocupado; outra sessão fica livre; erro de sessão antiga não vira aviso); cartão virtual com decisão pura (`cardHasFeelingButtons`); teclado de `bindTabs` testado; `renderTabs` uma vez por mudança; ordem de import em `session_view.py`; recuo de `loadLap`; ↑/↓ e dígitos não agem dentro de popover/menu/diálogo abertos (menu do chat virou disclosure simples); erros de IA das configurações limpos ao reabrir; foco 2px nos campos com unidade; sem sessões invalida carga em andamento; foco após Desfazer e ao fechar aviso; teto de avisos ignora os que estão saindo.

## Deixado depois da etapa 5
- `#laps` (listbox) contém filhos que não são `option` (detalhes das voltas ocultas, linhas de esqueleto, texto de vazio).
- ↑/↓ ainda agem sobre painéis roláveis como Sugestões.
- `state.suggesting` tem um só espaço (só a linha de progresso).
- Botão × de excluir volta fica dentro de `role="option"` (deliberado: é a ação da linha).
- Linhas de volta todas com `tabindex=0` (sem roving tabindex).
- Esc por componente: diálogo e popover abertos juntos fecham cada um no seu Esc.
- Legenda do mapa numa linha a 1280 depende de textos curtos.
- Dica do cartão virtual desabilitado não foi exercitada na prévia.
- `renderTabs` ainda monta o objeto de rótulos à mão; testes que só procuram texto no código (Ctrl+K, ação do aviso, mapa centrado, `':hover' in css`, asserts de foco) seguem como estão.
