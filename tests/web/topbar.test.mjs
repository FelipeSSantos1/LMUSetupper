import { test } from "node:test";
import assert from "node:assert/strict";
import { connectionView } from "../../lmu_setup_coach/web/js/helpers.js";

const t = { connNoGame: "sem", connWaiting: "esperando", connStopped: "parado",
  connRecording: (n, s) => `gravando ${n}${s ? " " + s : ""}` };
test("estados da pílula", () => {
  assert.deepEqual(connectionView({ state: "sem_jogo" }, t), { tone: "off", text: "sem", help: true });
  assert.deepEqual(connectionView({ state: "aguardando_carro" }, t), { tone: "wait", text: "esperando", help: false });
  assert.deepEqual(connectionView({ state: "gravando", current_lap: 7, setup_label: "V3" }, t),
    { tone: "rec", text: "gravando 7 V3", help: false });
  assert.deepEqual(connectionView({ state: "outro" }, t), { tone: "idle", text: "parado", help: false });
  assert.deepEqual(connectionView(null, t), { tone: "idle", text: "parado", help: false });
});
