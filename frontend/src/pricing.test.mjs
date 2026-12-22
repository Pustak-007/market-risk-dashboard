import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import {customStress, parBondReturn} from "./pricing.js";

const snapshot = JSON.parse(readFileSync(new URL("../../results/snapshot.json", import.meta.url)));

test("bond repricing by hand: 1-year 4% par bond at 6%", () => {
  assert.ok(Math.abs(parBondReturn(0.04, 0.06, 1) - (2 / 1.03 + 102 / 1.03 ** 2 - 100) / 100) < 1e-12);
  assert.ok(Math.abs(parBondReturn(0.02, 0, 10) - 0.2) < 1e-12);
});

for (const [name, scenario] of Object.entries(snapshot.stress.custom)) {
  test(`JavaScript equals Python: ${name}`, () => {
    const out = customStress(snapshot.portfolio.positions, snapshot.data.yields, scenario.shocks);
    assert.ok(Math.abs(out.pnl - scenario.pnl) < 0.01);
  });
}
