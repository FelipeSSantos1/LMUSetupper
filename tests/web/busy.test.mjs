import { test } from "node:test";
import assert from "node:assert/strict";
import { withBusy } from "../../lmu_setup_coach/web/js/ui/busy.js";

const fakeButton = () => {
  const attrs = {}, classes = new Set();
  return { disabled: false, attrs, classes,
    setAttribute: (k, v) => { attrs[k] = v; }, removeAttribute: (k) => { delete attrs[k]; },
    getAttribute: (k) => attrs[k] ?? null,
    classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c) } };
};
test("segundo clique durante a ação não roda de novo", async () => {
  const b = fakeButton();
  let runs = 0, release;
  const first = withBusy(b, () => { runs++; return new Promise((r) => { release = r; }); });
  assert.equal(b.disabled, true);
  await withBusy(b, async () => { runs++; });
  release("ok");
  assert.equal(await first, "ok");
  assert.equal(runs, 1);
  assert.equal(b.disabled, false);
  assert.equal(b.getAttribute("aria-busy"), null);
});
test("erro na ação também libera o botão", async () => {
  const b = fakeButton();
  await assert.rejects(withBusy(b, async () => { throw new Error("x"); }));
  assert.equal(b.disabled, false);
});
