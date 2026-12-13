// Geometria pura do mapa (sem DOM, sem textos): recorte do traçado, marcadores fora do traçado, marca de largada.

const r1 = (v) => Math.round(v * 10) / 10;

function lerp(p, q, t) {
  return [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t];
}

// Ponto do traçado na distância d (já presa em [dist[0], dist.at(-1)]).
function pointAt(points, dist, d) {
  let i = 1;
  while (i < dist.length - 1 && dist[i] < d) i++;
  const span = dist[i] - dist[i - 1];
  return lerp(points[i - 1], points[i], span > 0 ? (d - dist[i - 1]) / span : 0);
}

/** Pontos do traçado entre as distâncias a e b (m), com as pontas interpoladas. */
export function pathSlice(points, dist, a, b) {
  if (!points || points.length < 2 || !dist || dist.length !== points.length) return [];
  const lo = dist[0], hi = dist[dist.length - 1];
  const from = Math.min(Math.max(a, lo), hi);
  const to = Math.min(Math.max(b, lo), hi);
  if (!(to > from)) return [];
  const out = [pointAt(points, dist, from)];
  for (let i = 0; i < dist.length; i++) {
    if (dist[i] > from && dist[i] < to) out.push(points[i]);
  }
  out.push(pointAt(points, dist, to));
  return out.map(([x, y]) => [r1(x), r1(y)]);
}

function segDist(px, py, p, q) {
  const dx = q[0] - p[0], dy = q[1] - p[1];
  const len2 = dx * dx + dy * dy;
  const t = len2 > 0 ? Math.max(0, Math.min(1, ((px - p[0]) * dx + (py - p[1]) * dy) / len2)) : 0;
  return Math.hypot(px - (p[0] + t * dx), py - (p[1] + t * dy));
}

function pathDist(points, px, py) {
  if (points.length === 1) return Math.hypot(px - points[0][0], py - points[0][1]);
  let best = Infinity;
  for (let i = 1; i < points.length; i++) best = Math.min(best, segDist(px, py, points[i - 1], points[i]));
  return best;
}

/** Posiciona o marcador de cada curva fora do traçado, com linha guia (ax, ay = apex). */
export function placeMarkers(points, corners, opts = {}) {
  if (!points?.length) return [];
  const offset = opts.offset ?? 110, radius = opts.radius ?? 42;
  const placed = [];
  const cx = points.reduce((a, p) => a + p[0], 0) / points.length;
  const cy = points.reduce((a, p) => a + p[1], 0) / points.length;
  for (const c of corners || []) {
    let ni = 0, nd = Infinity;
    points.forEach(([x, y], i) => {
      const d = Math.hypot(x - c.x, y - c.y);
      if (d < nd) { nd = d; ni = i; }
    });
    // Tangente pelos vizinhos; se coincidem (ponta em ápice), alarga a janela e, por fim, usa o perpendicular ao sentido "para fora do centro".
    let tx = 0, ty = 0, tl = 0;
    for (let k = 1; k <= 4 && tl < 1e-6; k++) {
      const a = points[Math.max(0, ni - k)], b = points[Math.min(points.length - 1, ni + k)];
      tx = b[0] - a[0]; ty = b[1] - a[1];
      tl = Math.hypot(tx, ty);
    }
    if (tl < 1e-6) {
      const ox = c.x - cx, oy = c.y - cy, ol = Math.hypot(ox, oy);
      [tx, ty, tl] = ol > 1e-6 ? [-oy, ox, ol] : [1, 0, 1];
    }
    tx /= tl; ty /= tl;
    const at = (dx, dy, d) => [c.x + dx * d, c.y + dy * d];
    // Lado da normal com a maior distância mínima ao traçado (empate: o que continua livre mais longe; empate total: o mais longe do centro).
    const sides = [[-ty, tx], [ty, -tx]].map(([dx, dy]) => {
      const [x1, y1] = at(dx, dy, offset), [x2, y2] = at(dx, dy, offset * 2);
      return { dx, dy, s1: pathDist(points, x1, y1), s2: pathDist(points, x2, y2), out: Math.hypot(x1 - cx, y1 - cy) };
    });
    const EPS = 1e-6;
    sides.sort((p, q) => (Math.abs(q.s1 - p.s1) > EPS ? q.s1 - p.s1 : 0) || (Math.abs(q.s2 - p.s2) > EPS ? q.s2 - p.s2 : 0) || (q.out - p.out));
    const { dx, dy } = sides[0];
    const free = (x, y) => pathDist(points, x, y) >= radius + 20
      && placed.every((m) => Math.hypot(m.x - x, m.y - y) >= 2 * radius + 8);
    let pos = null;
    // Afasta em passos de 20 (até 3x offset); em cada passo tenta também girar a direção em +-30 graus.
    search:
    for (let d = offset; d <= offset * 3; d += 20) {
      for (const deg of [0, 30, -30]) {
        const rad = (deg * Math.PI) / 180, cs = Math.cos(rad), sn = Math.sin(rad);
        const [x, y] = at(dx * cs - dy * sn, dx * sn + dy * cs, d);
        if (free(x, y)) { pos = [x, y]; break search; }
      }
    }
    if (!pos) pos = at(dx, dy, offset);
    placed.push({ n: c.n, x: r1(pos[0]), y: r1(pos[1]), ax: c.x, ay: c.y });
  }
  return placed;
}

/** Ponto de largada e ângulo (graus) do sentido da volta. */
export function startMark(points) {
  if (!points || !points.length) return { x: 0, y: 0, angle: 0 };
  const [x0, y0] = points[0];
  const next = points.find(([x, y]) => Math.hypot(x - x0, y - y0) >= 30) ?? points[points.length - 1];
  const angle = Math.round(((Math.atan2(next[1] - y0, next[0] - x0) * 180) / Math.PI) * 10) / 10;
  return { x: x0, y: y0, angle: angle || 0 };
}

/** Trechos de uma fase [a, b]; limites que atravessam a linha de chegada (a > b) viram dois trechos.
 *  Com `closed`, o trecho que termina no fim da volta liga ao primeiro ponto (fecha o vão na linha de chegada). */
export function phaseSlices(points, dist, [a, b], { closed = false } = {}) {
  if (!dist || !dist.length) return [];
  const last = dist[dist.length - 1];
  const parts = a > b ? [[a, last], [dist[0], b]] : [[a, b]];
  return parts
    .map(([x, y]) => {
      const sl = pathSlice(points, dist, x, y);
      if (closed && sl.length >= 2 && y >= last) sl.push([r1(points[0][0]), r1(points[0][1])]);
      return sl;
    })
    .filter((p) => p.length >= 2);
}
