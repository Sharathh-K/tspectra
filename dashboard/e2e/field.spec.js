import { test, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { geometry } from '../src/layers/geometry.js';
import { acres, anomalies, summarize } from '../src/layers/risk.js';

const fixture = JSON.parse(readFileSync(new URL('../public/mock/risk.json', import.meta.url)));
const { cells } = geometry(fixture);
const flagged = cells.filter(cell => cell.probability !== null && cell.probability >= fixture.threshold);
const summary = flagged.length + ' predicted flagged pixels · ' +
  (flagged.length * fixture.pixel_area_m2 / 4046.8564224).toFixed(2) + ' acres';
const coordinate = cell => cell.center[1].toFixed(6) + '° N, ' + cell.center[0].toFixed(6) + '° E';
const frame = page => page.evaluate(() => new Promise(resolve =>
  requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
const sceneRoute = /\/(api\/risk(?:\/inference)?|mock\/risk\.json)$/;

test('renders the field, picks real cells, and updates map controls', async ({page}, info) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
  await page.goto('/');
  await expect(page).toHaveTitle('TerraSpectra · Field monitor');
  await expect(page.getByText(summary)).toBeVisible();
  await expect(page.getByText('67 × 67')).toBeVisible();
  const map = page.getByRole('region', {name:'Interactive farm map'});
  const canvas = map.locator('canvas').first();
  await expect(canvas).toBeVisible();
  await frame(page);
  await expect.poll(async () => {
    await canvas.click();
    return page.locator('aside [aria-live]').textContent({timeout: 1500}).catch(() => '');
  }).toContain('Healthy');
  const pick = await page.locator('aside [aria-live]').innerText();
  const [,row,col] = pick.match(/Row (\d+) · Column (\d+)/);
  expect(pick).toContain(coordinate(cells[Number(row) * fixture.width + Number(col)]));

  await page.getByRole('button', {name:'Next flagged pixel'}).click();
  const next = flagged.find(cell => cell.id > Number(row) * fixture.width + Number(col)) ?? flagged[0];
  await expect(page.locator('aside [aria-live]')).toContainText(coordinate(next));
  await page.getByRole('button', {name:/^Zone 1 /}).click();
  await expect(page.locator('aside [aria-live]')).toContainText('Predicted Stressed');
  await expect(page.locator('aside [aria-live]')).toContainText('Stress probability');
  await expect(page.locator('aside [aria-live]')).toContainText('Synthetic truth');
  const readMap = async () => { await frame(page); return canvas.screenshot(); };
  for (const label of ['Stress grid','Spectral composite','Farm boundary']) {
    const box = page.getByRole('checkbox', {name:label});
    const before = await readMap();
    await box.uncheck();
    await expect.poll(async () => !(await readMap()).equals(before)).toBe(true);
    await box.check();
  }
  for (const name of ['Zoom in','Zoom out','2D','3D','Fit']) {
    const before = await readMap();
    await map.getByRole('button', {name, exact:true}).click();
    await expect.poll(async () => !(await readMap()).equals(before)).toBe(true);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(errors).toEqual([]);
  await page.screenshot({path:info.outputPath('field.png'), fullPage:true});
});

test('recovers from an unavailable scene when Retry succeeds', async ({page}) => {
  let first = true;
  await page.route(sceneRoute, route => {
    if (!first) return route.continue();
    first = false;
    return route.fulfill({status:503, body:'Unavailable'});
  });
  await page.goto('/');
  await expect(page.getByRole('alert')).toContainText('503');
  await page.getByRole('button', {name:'Retry'}).click();
  await expect(page.getByText(summary)).toBeVisible();
});

test('switches the rendered heatmap, acreage and stress zones across three dates', async ({page}) => {
  const initial = page.waitForResponse(response => sceneRoute.test(new URL(response.url()).pathname)
    && response.ok());
  await page.goto('/');
  const response = await initial;
  if (process.env.DASHBOARD_TEST_SOURCE === 'inference') {
    expect(new URL(response.url()).pathname).toBe('/api/risk/inference');
  }
  await expect(page.getByText('Synthetic demo data')).toBeVisible();
  const timeline = page.getByRole('region', {name:'Field timeline'});
  const slider = timeline.getByRole('slider', {name:'Acquisition date'});
  await expect(slider).toHaveAttribute('aria-valuetext', '13 Nov 2026');
  await expect(page.getByText(summary)).toBeVisible();
  const canvas = page.getByRole('region', {name:'Interactive farm map'}).locator('canvas').first();
  await frame(page);
  let previousMap = await canvas.screenshot();

  for (const [key, date, label] of [['Home', '2026-11-06', '6 Nov 2026'],
    ['ArrowRight', '2026-11-10', '10 Nov 2026']]) {
    const changed = page.waitForResponse(res => res.ok() &&
      (res.url().endsWith('?date=' + date) || res.url().endsWith('risk-' + date + '.json')));
    await slider.press(key);
    const scene = await (await changed).json();
    expect(scene.date).toBe(date);
    expect(scene.field).toBe(fixture.field);
    expect(scene.corners).toEqual(fixture.corners);
    const {cells: datedCells} = geometry(scene);
    const {flagged: datedFlags} = summarize(datedCells, scene.threshold);
    const zones = anomalies(datedCells, scene.width, scene.threshold, scene.pixel_area_m2);
    await expect(timeline.locator('time')).toHaveText(label);
    await expect(page.getByText(`${datedFlags.length} predicted flagged pixels · ${acres(datedFlags.length,
      scene.pixel_area_m2).toFixed(2)} acres`)).toBeVisible();
    const zoneButtons = page.getByRole('group', {name:'Flagged zones'}).getByRole('button');
    await expect(zoneButtons).toHaveCount(zones.length);
    await expect(zoneButtons.first()).toContainText(`${zones[0].count} pixels · ${zones[0].acres.toFixed(2)} acres`);
    await expect(page.getByText(summary)).toHaveCount(0);
    await expect.poll(async () => { await frame(page); return (await canvas.screenshot()).equals(previousMap); }).toBe(false);
    previousMap = await canvas.screenshot();
  }
});

test('compares models on the same date and keeps the inspected pixel', async ({page}) => {
  const hybrid = JSON.parse(readFileSync(new URL('../public/mock/risk-hybridsn-2026-11-13.json', import.meta.url)));
  await page.goto('/');
  const timeline = page.getByRole('region', {name:'Field timeline'});
  const model = page.getByRole('combobox', {name:'Model', exact:true});
  const zones = page.getByRole('group', {name:'Flagged zones'});
  const inspector = page.locator('aside [aria-live]');
  const canvas = page.getByRole('region', {name:'Interactive farm map'}).locator('canvas').first();
  await expect(model).toHaveValue('spectral-transformer');
  await expect(page.getByText('21 predicted flagged pixels · 4.67 acres')).toBeVisible();
  await zones.getByRole('button').first().click();
  const location = await inspector.getByText(/Row \d+ · Column \d+/).innerText();
  await frame(page);
  const spectralMap = await canvas.screenshot();

  await model.selectOption('hybridsn');
  await expect(page.getByText('87 predicted flagged pixels · 19.35 acres')).toBeVisible();
  await expect(page.getByText('21 true positives · 66 false alarms · 0 misses', {exact:false})).toBeVisible();
  await expect(timeline.locator('time')).toHaveAttribute('datetime', '2026-11-13');
  await expect(zones.getByRole('button').first()).toContainText('75 pixels · 16.68 acres');
  const [pixel, row, col] = location.match(/Row (\d+) · Column (\d+)/);
  await expect(inspector).toContainText(pixel);
  await expect(inspector).toContainText((100 * hybrid.probabilities[Number(row) * hybrid.width + Number(col)])
    .toFixed(2) + '%');
  await expect.poll(async () => { await frame(page); return (await canvas.screenshot()).equals(spectralMap); }).toBe(false);

  await timeline.getByRole('slider').press('Home');
  await expect(timeline.locator('time')).toHaveAttribute('datetime', '2026-11-06');
  await expect(model).toHaveValue('hybridsn');
  await expect(page.getByText('51 predicted flagged pixels · 11.34 acres')).toBeVisible();
  await model.selectOption('spectral-transformer');
  await expect(page.getByText('5 predicted flagged pixels · 1.11 acres')).toBeVisible();
  await expect(timeline.locator('time')).toHaveAttribute('datetime', '2026-11-06');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('uses clean text, navigates field sections and remembers the selected theme', async ({page}, info) => {
  await page.goto('/');
  await expect(page.getByText('67 \u00d7 67')).toBeVisible();
  const html = page.locator('html');
  const nav = page.getByRole('navigation', {name:'Field navigation'});
  const menu = page.getByRole('button', {name:'Menu', exact:true});
  const openMenu = async () => {
    if (await menu.isVisible() && !(await nav.isVisible())) await menu.click();
  };
  await expect(html).toHaveAttribute('data-theme','dark');
  await openMenu();
  const theme = page.getByRole('switch', {name:'Dark mode'});
  await expect(theme).toBeChecked();
  const darkBackground = await html.evaluate(el => getComputedStyle(el).backgroundColor);
  await theme.uncheck();
  await expect(html).toHaveAttribute('data-theme','light');
  expect(await html.evaluate(el => getComputedStyle(el).backgroundColor)).not.toBe(darkBackground);
  await page.reload();
  await expect(html).toHaveAttribute('data-theme','light');
  await page.getByText('67 \u00d7 67').waitFor();
  await openMenu();
  await expect(theme).not.toBeChecked();
  await theme.check();
  for (const [label,id] of [['Field map','field-map'],['Field summary','field-summary'],
    ['Map layers','map-layers'],['Pixel inspector','pixel-inspector']]) {
    await openMenu();
    await nav.getByRole('link', {name:label, exact:true}).click();
    await expect(page).toHaveURL(new RegExp('#'+id+'$'));
    await expect(page.getByRole('heading', {level:1, name:label, exact:true})).toBeVisible();
    await expect(page.locator('aside section:visible')).toHaveCount(id === 'field-map' ? 3 : 1);
    await expect(page.getByRole('region', {name:'Interactive farm map'})).toHaveCount(id === 'field-summary' ? 0 : 1);
    if (id === 'field-summary')
      await expect(page.getByRole('list', {name:'Probability histogram'}).getByRole('listitem')).toHaveCount(10);
    if (await menu.isVisible()) await expect(menu).toHaveAttribute('aria-expanded','false');
    await openMenu();
    await expect(nav.getByRole('link', {name:label, exact:true})).toHaveAttribute('aria-current','page');
  }
  if (await menu.isVisible()) {
    await page.keyboard.press('Escape');
    await expect(menu).toBeFocused();
    await expect(nav).toBeHidden();
  }
  await page.getByRole('button', {name:'Inspect flagged pixel'}).click();
  await expect(page.locator('aside [aria-live]')).toContainText(coordinate(flagged[0]));
  expect(await page.locator('body').innerText()).not.toMatch(/[\u00c2\u00c3\u00e2\ufffd\u0080-\u009f]/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
