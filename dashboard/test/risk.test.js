import test from 'node:test';
import assert from 'node:assert/strict';
import {acres, summarize, anomalies} from '../src/layers/risk.js';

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

test('projected acreage excludes nodata and reconciles with zone acreages without truth labels', () => {
  const unlabeled = cells.map(cell => ({...cell, label: null}));
  const s = summarize(unlabeled, 0.5);
  const zones = anomalies(unlabeled, width, 0.5, 900);
  assert.deepEqual([s.labeled, s.hits, s.falseAlarms, s.misses], [0, 0, 0, 0]);
  assert.equal(acres(s.valid, 900).toFixed(2), '1.56');
  assert.equal(acres(cells.length, 900).toFixed(2), '1.78');
  assert.equal(acres(s.flagged.length, 900).toFixed(2), '0.67');
  assert.equal(zones.reduce((total, zone) => total + zone.acres, 0), acres(s.flagged.length, 900));
});
