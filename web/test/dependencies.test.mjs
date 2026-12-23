import { test } from "node:test";
import assert from "node:assert/strict";
import { dependencyReasons } from "../dependencies.js";

test("explain shared dependencies as sensors are added and removed", () => {
  const keys = ["USE_BH1750", "USE_BME68X"];
  assert.deepEqual([...dependencyReasons(keys)], [
    ["USE_I2C", ["USE_BH1750", "USE_BME68X"]],
    ["USE_BMP", ["USE_BME68X"]],
  ]);
  keys.pop();
  assert.deepEqual([...dependencyReasons(keys)], [["USE_I2C", ["USE_BH1750"]]]);
  keys.pop();
  assert.equal(dependencyReasons(keys).size, 0);
});

test("omit explicitly selected flags and restore reasons when deselected", () => {
  const keys = ["USE_BME68X", "USE_I2C", "USE_BMP"];
  assert.equal(dependencyReasons(keys).size, 0);
  keys.pop();
  assert.deepEqual([...dependencyReasons(keys)], [["USE_BMP", ["USE_BME68X"]]]);
});
