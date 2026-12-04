import test from 'node:test';
import assert from 'node:assert/strict';
import {summarize, anomalies} from '../src/layers/risk.js';

const width = 4;
const cells = [0.5, 0.1, null, 1, 0, 0.8, 0.1, 0].map((probability, id) => ({
  probability, id, label: [1, 2, 5].includes(id) ? 1 : 0, row: Math.floor(id/width),
  col: id%width, center: [id%width, Math.floor(id/width)]
}));

test('threshold includes equality, excludes nodata and uses predictions', () => {
  const s = summarize(cells, 0.5);
  assert.deepEqual(s.flagged.map(c => c.id), [0, 3, 5]);
  assert.deepEqual([s.valid, s.hits, s.falseAlarms, s.misses], [7, 1, 2, 1]);
  assert.deepEqual(s.bins, [2, 2, 0, 0, 0, 1, 0, 0, 1, 1]);
  assert.equal(summarize(cells, 0).flagged.length, 7);
});

test('diagonal zones stay connected, sorted by size, without row wrap', () => {
  const zones = anomalies(cells, width, 0.5, 4046.8564224);
  assert.deepEqual(zones.map(z => z.count), [2, 1]);
  assert.deepEqual(zones[0].center, [0.5, 0.5]);
  assert.equal(zones[0].peak.id, 5);
  assert.equal(zones[0].probability, 0.65);
  assert.equal(zones[0].acres, 2);
  const border = cells.map(c => ({...c, probability: [3, 4].includes(c.id) ? 1 : 0}));
  assert.deepEqual(anomalies(border, width, 0.5, 900).map(z => z.count), [1, 1]);
});
