import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { pathSlice, placeMarkers, startMark, phaseSlices } from "../../lmu_setup_coach/web/js/mapgeo.js";

const line = [[0, 0], [100, 0], [200, 0], [300, 0]];
const dist = [0, 10, 20, 30];

test("pathSlice interpola as pontas", () => {
  assert.deepEqual(pathSlice(line, dist, 5, 25), [[50, 0], [100, 0], [200, 0], [250, 0]]);
});

test("pathSlice prende limites fora da volta e devolve vazio sem trecho", () => {
  assert.deepEqual(pathSlice(line, dist, -10, 5), [[0, 0], [50, 0]]);
  assert.deepEqual(pathSlice(line, dist, 25, 99), [[250, 0], [300, 0]]);
  assert.deepEqual(pathSlice(line, dist, 20, 20), []);
  assert.deepEqual(pathSlice(line, dist, 25, 5), []);
});

test("placeMarkers tira o marcador de cima do traçado", () => {
  const sq = [];
  for (let i = 0; i <= 40; i++) sq.push([i * 25, 0]);
  for (let i = 1; i <= 40; i++) sq.push([1000, i * 25]);
  for (let i = 1; i <= 40; i++) sq.push([1000 - i * 25, 1000]);
  for (let i = 1; i < 40; i++) sq.push([0, 1000 - i * 25]);
  const [m] = placeMarkers(sq, [{ n: 1, x: 500, y: 0 }]);
  assert.equal(m.ax, 500); assert.equal(m.ay, 0);
  const minD = Math.min(...sq.map(([x, y]) => Math.hypot(x - m.x, y - m.y)));
  assert.ok(minD >= 42 + 20, `marcador a ${minD} do traçado`);
});

test("placeMarkers separa curvas vizinhas", () => {
  const sq = [];
  for (let i = 0; i <= 100; i++) sq.push([i * 10, 0]);
  const ms = placeMarkers(sq, [{ n: 5, x: 500, y: 0 }, { n: 6, x: 540, y: 0 }]);
  assert.ok(Math.hypot(ms[0].x - ms[1].x, ms[0].y - ms[1].y) >= 2 * 42 + 8);
});

test("startMark aponta no sentido da volta", () => {
  assert.deepEqual(startMark(line), { x: 0, y: 0, angle: 0 });
  assert.equal(startMark([[0, 0], [0, 50]]).angle, 90);
});

test("placeMarkers sem pontos devolve vazio mesmo com curvas", () => {
  assert.deepEqual(placeMarkers([], [{ n: 1, x: 5, y: 5 }]), []);
  assert.deepEqual(placeMarkers(undefined, [{ n: 1, x: 5, y: 5 }]), []);
});

test("phaseSlices: faixa normal vira um trecho", () => {
  assert.deepEqual(phaseSlices(line, dist, [5, 25]), [[[50, 0], [100, 0], [200, 0], [250, 0]]]);
});

test("phaseSlices: a > b (atravessa a chegada) vira dois trechos, um no fim e outro no começo", () => {
  const [tail, head] = phaseSlices(line, dist, [25, 5]);
  assert.deepEqual(tail, [[250, 0], [300, 0]]);
  assert.deepEqual(head, [[0, 0], [50, 0]]);
});

test("phaseSlices: limites fora da faixa ficam dentro do traçado", () => {
  for (const r of [[-50, 5], [25, 99], [99, -5], [-20, 99]]) {
    for (const sl of phaseSlices(line, dist, r)) {
      for (const [x] of sl) assert.ok(x >= 0 && x <= 300, `x=${x} fora do traçado`);
    }
  }
  assert.deepEqual(phaseSlices(line, dist, [40, 50]), []);
});

test("summaryCounts mostra understeer, neutro, oversteer (votes mantém a ordem antiga)", () => {
  const ctx = {};
  vm.runInNewContext(readFileSync("lmu_setup_coach/web/strings.js", "utf8") + "\nthis.T = T;", ctx);
  assert.equal(ctx.T.summaryCounts(8, 1, 4), "8 understeer · 4 neutro · 1 oversteer");
  assert.equal(ctx.T.votes(8, 1, 4), "8 understeer · 1 oversteer · 4 neutro");
});

const square = () => {
  const sq = [];
  for (let i = 0; i <= 40; i++) sq.push([i * 25, 0]);
  for (let i = 1; i <= 40; i++) sq.push([1000, i * 25]);
  for (let i = 1; i <= 40; i++) sq.push([1000 - i * 25, 1000]);
  for (let i = 1; i < 40; i++) sq.push([0, 1000 - i * 25]);
  return sq;
};
const minDist = (pts, m) => Math.min(...pts.map(([x, y]) => Math.hypot(x - m.x, y - m.y)));

test("placeMarkers: empate de folga entre os dois lados vai para o lado mais longe do centro", () => {
  const sq = square();
  const [top] = placeMarkers(sq, [{ n: 1, x: 500, y: 0 }]);
  assert.ok(top.y < 0, `topo: y=${top.y}`);
  const [bottom] = placeMarkers(sq, [{ n: 2, x: 500, y: 1000 }]);
  assert.ok(bottom.y > 1000, `base: y=${bottom.y}`);
  const [left] = placeMarkers(sq, [{ n: 3, x: 0, y: 500 }]);
  assert.ok(left.x < 0, `esquerda: x=${left.x}`);
});

test("placeMarkers: arco com curvas coladas exercita a rotacao e mantem folga", () => {
  const arc = [];
  for (let i = 0; i <= 60; i++) {
    const a = Math.PI * (i / 60);
    arc.push([Math.round(400 * Math.cos(a)), Math.round(-400 * Math.sin(a))]);
  }
  const ms = placeMarkers(arc, [{ n: 1, x: 0, y: -400 }, { n: 2, x: 30, y: -399 }, { n: 3, x: -30, y: -399 }]);
  assert.equal(ms.length, 3);
  for (const m of ms) assert.ok(minDist(arc, m) >= 42 + 20, `C${m.n} a ${minDist(arc, m)} do traçado`);
  for (let i = 0; i < 3; i++) for (let j = i + 1; j < 3; j++) {
    assert.ok(Math.hypot(ms[i].x - ms[j].x, ms[i].y - ms[j].y) >= 2 * 42 + 8, `C${ms[i].n} e C${ms[j].n} se tocam`);
  }
});

test("placeMarkers: curva colada na vizinha so cabe girando a direcao (ramo de +-30 graus)", () => {
  const straight = [];
  for (let i = 0; i <= 100; i++) straight.push([i * 10, 0]);
  const [a, b] = placeMarkers(straight, [{ n: 1, x: 500, y: 0 }, { n: 2, x: 540, y: 0 }]);
  assert.equal(a.x, a.ax);  // o primeiro sai reto pela normal
  assert.ok(Math.abs(b.x - b.ax) > 10, `segundo reto demais: dx=${b.x - b.ax}`);  // o segundo girou
  const ang = Math.abs((Math.atan2(b.x - b.ax, Math.abs(b.y - b.ay)) * 180) / Math.PI);
  assert.ok(Math.abs(ang - 30) < 0.1, `angulo ${ang}`);
});

test("placeMarkers: tangente degenerada (vizinhos iguais) nao poe o marcador no apice", () => {
  const spike = [[0, 0], [100, 0], [200, 0], [100, 0], [0, 0]];
  const [m] = placeMarkers(spike, [{ n: 1, x: 200, y: 0 }]);
  assert.ok(Math.hypot(m.x - m.ax, m.y - m.ay) >= 100, `marcador a ${Math.hypot(m.x - m.ax, m.y - m.ay)} do apice`);
  assert.ok(minDist(spike, m) >= 42 + 20);
});

test("phaseSlices fechando a volta: trecho que termina no fim da volta liga ao primeiro ponto", () => {
  assert.deepEqual(phaseSlices(line, dist, [25, 30], { closed: true }), [[[250, 0], [300, 0], [0, 0]]]);
  const [tail, head] = phaseSlices(line, dist, [25, 5], { closed: true });
  assert.deepEqual(tail, [[250, 0], [300, 0], [0, 0]]);
  assert.deepEqual(head, [[0, 0], [50, 0]]);
  // trecho que não chega ao fim da volta não ganha ponto extra
  assert.deepEqual(phaseSlices(line, dist, [5, 25], { closed: true }), [[[50, 0], [100, 0], [200, 0], [250, 0]]]);
});
