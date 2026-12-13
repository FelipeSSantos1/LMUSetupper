import { test } from "node:test";
import assert from "node:assert/strict";
import { sideCounts, cornerTooltip, mapViewBox, rulerScale, rulerPct, saveFooterState, suggestButtonsView, deltaClass, bestVersionId, lastValidSession, mapEmptyKind, rulerAriaLabel, markerPlan, savingShown, cardHasFeelingButtons } from "../../lmu_setup_coach/web/js/helpers.js";

const t = { corner: (n) => `Curva ${n}`, phase: { entrada: "Entrada", meio: "Meio", saida: "Saída" },
  sideWord: { understeer: "understeer", oversteer: "oversteer", neutro: "neutro" }, noZone: "sem zona" };

test("sideCounts conta pelo pior lado", () => {
  const ws = (c) => c.w;
  assert.deepEqual(sideCounts([{ w: "understeer" }, { w: "neutro" }, { w: "understeer" }, { w: "none" }], ws),
    { understeer: 2, neutro: 1, oversteer: 0, none: 1 });
});

test("cornerTooltip descreve as tres fases", () => {
  const phases = { entrada: { side: "neutro" }, meio: { side: "neutro" }, saida: { side: "oversteer" } };
  assert.equal(cornerTooltip(5, phases, t), "Curva 5 · entrada neutro · meio neutro · saída oversteer");
  const none = { entrada: { side: null }, meio: { side: null }, saida: { side: null } };
  assert.equal(cornerTooltip(5, none, t), "Curva 5 · sem zona");
});

test("mapViewBox inclui os marcadores fora da caixa do traçado", () => {
  const vb = mapViewBox([[0, 0], [100, 100]], [{ x: 500, y: -200 }], { radius: 42, ring: 76, pad: 60 });
  assert.ok(vb.x <= -60 && vb.y <= -200 - 76 - 60 + 0.01);
  assert.ok(vb.x + vb.w >= 500 + 76 + 60 - 0.01);
  assert.ok(vb.y + vb.h >= 100 + 60);
});

test("mapViewBox sem marcadores usa so o traçado", () => {
  const vb = mapViewBox([[0, 0], [100, 50]], [], { radius: 42, ring: 76, pad: 60 });
  assert.deepEqual(vb, { x: -60, y: -60, w: 220, h: 170 });
});

test("rulerScale cobre zero, zona e valores com folga", () => {
  const s = rulerScale([0.5, 1.6, -0.2], { low: 0.02, high: 0.84 });
  assert.ok(s.min < -0.2 && s.max > 1.6 && s.min < 0);
  assert.ok(rulerPct(0.02, s) < rulerPct(0.84, s));
});

test("rulerScale sem zona e sem valores ainda da uma faixa", () => {
  const s = rulerScale([null, null, null], null);
  assert.ok(s.max - s.min >= 2);
  assert.equal(rulerPct(99, s), 100); assert.equal(rulerPct(-99, s), 0);
});

test("rulerScale com zona e um valor so, zero sempre dentro", () => {
  const s = rulerScale([2], { low: 1, high: 3 });
  assert.ok(s.min < 0 && s.max > 3);
  const p0 = rulerPct(0, s);
  assert.ok(p0 > 0 && p0 < 100);
});

test("rodapé de salvar", () => {
  assert.equal(saveFooterState({ hasProposals: false, accepted: 0, saved: null, saving: false }).show, false);
  const off = saveFooterState({ hasProposals: true, accepted: 0, saved: null, saving: false });
  assert.equal(off.show, true); assert.equal(off.disabled, true);
  const on = saveFooterState({ hasProposals: true, accepted: 3, saved: null, saving: false });
  assert.equal(on.disabled, false); assert.equal(on.text, 3); assert.equal(on.savedName, null);
  const busy = saveFooterState({ hasProposals: true, accepted: 3, saved: null, saving: true });
  assert.equal(busy.disabled, true);
  const done = saveFooterState({ hasProposals: true, accepted: 3, saved: { name: "GO_V4" }, saving: false });
  assert.equal(done.savedName, "GO_V4");
});

test("rodapé: nova sugestão depois de salva volta ao botão (saved nulo)", () => {
  const again = saveFooterState({ hasProposals: true, accepted: 2, saved: null, saving: false });
  assert.equal(again.savedName, null); assert.equal(again.text, 2); assert.equal(again.disabled, false);
});

test("suggestButtonsView: o pedido só ocupa os botões da sessão que pediu", () => {
  const tips = { name: "", needLap: "precisa de volta" };
  const inFlight = new Map([["A", "ia"]]);
  const onA = suggestButtonsView({ inFlight, sid: "A", noLap: false }, tips);
  assert.equal(onA.ia.working, true); assert.equal(onA.regras.working, false);
  assert.equal(onA.ia.disabled, true); assert.equal(onA.regras.disabled, true);  // trava de pedido único
  // trocou para B: livre, sem rótulo ocupado
  const onB = suggestButtonsView({ inFlight, sid: "B", noLap: false }, tips);
  assert.equal(onB.ia.disabled, false); assert.equal(onB.regras.disabled, false);
  assert.equal(onB.ia.working, false);
  // voltou para A com o pedido ainda rodando: ocupado de novo
  assert.equal(suggestButtonsView({ inFlight, sid: "A", noLap: false }, tips).ia.working, true);
  // o pedido terminou: livre
  inFlight.delete("A");
  const done = suggestButtonsView({ inFlight, sid: "A", noLap: false }, tips);
  assert.equal(done.ia.disabled, false); assert.equal(done.ia.working, false);
  // sem volta válida: desligado com a dica, e sem sessão não quebra
  assert.equal(suggestButtonsView({ inFlight, sid: "A", noLap: true }, tips).regras.tip, "precisa de volta");
  assert.equal(suggestButtonsView({ inFlight, sid: null, noLap: true }, tips).regras.disabled, true);
});

test("deltaClass: menor é melhor", () => {
  assert.equal(deltaClass(2.0, 1.2), "better");
  assert.equal(deltaClass(1.2, 2.0), "worse");
  assert.equal(deltaClass(1.2, 1.22), null);
  assert.equal(deltaClass(null, 1), null);
});

test("bestVersionId", () => {
  assert.equal(bestVersionId([{ setup_id: "a", best_lap: 106.9 }, { setup_id: "b", best_lap: 106.2 }, { setup_id: "c", best_lap: null }]), "b");
  assert.equal(bestVersionId([{ setup_id: "c", best_lap: null }]), null);
  assert.equal(bestVersionId([]), null);
  assert.equal(bestVersionId(null), null);
  assert.equal(bestVersionId([{ setup_id: "x", best_lap: 100.1 }, { setup_id: "y", best_lap: 100.1 }]), "x");
});

test("lastValidSession pega a mais recente com validas, pula a atual e devolve null sem nenhuma", () => {
  const list = [{ id: "a", laps_valid: 0 }, { id: "b", laps_valid: 3 }, { id: "c", laps_valid: 2 }];
  assert.equal(lastValidSession(list, "a"), "b");
  assert.equal(lastValidSession(list, "b"), "c");
  assert.equal(lastValidSession([{ id: "a", laps_valid: 0 }, { id: "b", laps_valid: 0 }], "a"), null);
  assert.equal(lastValidSession([{ id: "a", laps_valid: 4 }], "a"), null);
  assert.equal(lastValidSession([], "a"), null);
});

test("mapEmptyKind escolhe o estado vazio", () => {
  const laps = (...v) => ({ laps: v.map((valid) => ({ valid })) });
  assert.equal(mapEmptyKind({ sessionsEmpty: true, overview: null }), "noSessions");
  assert.equal(mapEmptyKind({ sessionsEmpty: false, overview: laps(false, false) }), "noValid");
  assert.equal(mapEmptyKind({ sessionsEmpty: false, overview: laps(false, true) }), null);
  assert.equal(mapEmptyKind({ sessionsEmpty: false, overview: null }), null);
});

test("loadingView: esqueleto só sem nada a mostrar; barra enquanto carrega", async () => {
  const { loadingView } = await import("../../lmu_setup_coach/web/js/helpers.js");
  const ov = { laps: [] };
  assert.deepEqual(loadingView({ loading: null, overview: null }), { bar: null, skeletonLaps: false, skeletonMap: false });
  assert.deepEqual(loadingView({ loading: { seq: 1, scope: "session" }, overview: null }), { bar: "session", skeletonLaps: true, skeletonMap: true });
  assert.deepEqual(loadingView({ loading: { seq: 2, scope: "session" }, overview: ov }), { bar: "session", skeletonLaps: false, skeletonMap: false });
  assert.deepEqual(loadingView({ loading: { seq: 3, scope: "lap" }, overview: ov }), { bar: "lap", skeletonLaps: false, skeletonMap: false });
});

const rt = { none: "--", side: { understeer: "understeer", oversteer: "oversteer", neutro: "neutro" }, zoneGap: (dir, deg) => `${deg} ${dir === "below" ? "abaixo" : "acima"} da zona` };

test("rulerAriaLabel junta fase, valor, lado e relação com a zona", () => {
  assert.equal(rulerAriaLabel("Meio", -0.03, "oversteer", { dir: "below", text: "0.06°" }, rt), "Meio −0.03°, oversteer, 0.06° abaixo da zona");
  assert.equal(rulerAriaLabel("Entrada", 0.4, "neutro", null, rt), "Entrada 0.40°, neutro");
  assert.equal(rulerAriaLabel("Saída", 1.2, null, null, rt), "Saída 1.20°");
  assert.equal(rulerAriaLabel("Saída", null, null, null, rt), "Saída --");
});

test("markerPlan mantém os focáveis na ordem das curvas e dá ao selecionado um item de sobreposição", () => {
  const ms = [{ n: 1 }, { n: 2 }, { n: 3 }];
  const p = markerPlan(ms, 1);
  assert.deepEqual(p.focusable.map((m) => m.n), [1, 2, 3]);
  assert.equal(p.overlay.n, 1);
  assert.equal(markerPlan(ms, null).overlay, null);
  assert.equal(markerPlan(ms, 9).overlay, null);
  assert.deepEqual(ms.map((m) => m.n), [1, 2, 3]);
});

test("savingShown: 'Salvando' só na sugestão que está sendo salva", () => {
  const a = { id: "a" }, b = { id: "b" };
  assert.equal(savingShown(a, a), true);
  assert.equal(savingShown(a, b), false);  // sugestão nova na tela: rodapé normal
  assert.equal(savingShown(null, a), false);
  assert.equal(savingShown(null, null), false);
});

test("cardHasFeelingButtons: volta virtual é só leitura", () => {
  assert.equal(cardHasFeelingButtons({ virtual: false, lap: 3 }), true);
  assert.equal(cardHasFeelingButtons({ lap: 3 }), true);
  assert.equal(cardHasFeelingButtons({ virtual: true }), false);
  assert.equal(cardHasFeelingButtons(null), false);
});
