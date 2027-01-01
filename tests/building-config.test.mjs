import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile, readdir, access } from 'node:fs/promises';
import { parseBuilding, setBuilding, building } from '../viewer/js/building-config.js';
import { defaultPlanLevel, readViewURL } from '../viewer/js/view-url.js';
import { visibleInMode, collisionCandidate, LEVELS, WALK_STARTS } from '../viewer/js/policy-default.js';

const root = new URL('../', import.meta.url);
const mesh = (userData, name = 'part') => ({ name, userData });

test('every reconstruction with a shared-viewer page has a valid building.json and catalog folder', async () => {
  const gallery = JSON.stringify(JSON.parse(await readFile(new URL('gallery/data/reconstructions.json', root), 'utf8')));
  for (const entry of await readdir(new URL('reconstructions/', root), { withFileTypes: true })) {
    if (!entry.isDirectory() || entry.name.startsWith('_')) continue; // _template is the placeholder, not a building
    const page = new URL(`reconstructions/${entry.name}/index.html`, root);
    const html = await readFile(page, 'utf8').catch(() => '');
    if (!html.includes('viewer/js/boot.js')) continue;
    const configUrl = new URL(`reconstructions/${entry.name}/public/building.json`, root);
    const config = parseBuilding(JSON.parse(await readFile(configUrl, 'utf8')), configUrl);
    assert.equal(config.id, entry.name, 'building id matches its folder');
    const started = !gallery.includes(`"id":"${entry.name}"`) && !await access(new URL(config.models, configUrl)).then(() => true, () => false); // just set up: no model and not in the gallery yet
    if (!started) await access(new URL(config.models + 'catalog.json', configUrl));
    if (config.about) await access(new URL(config.about, configUrl));
    assert.match(html, /"building-policy":"[^"]+"/, 'page maps building-policy in its import map');
  }
});

test('the template configuration is valid', async () => {
  const url = new URL('reconstructions/_template/public/building.json', root);
  const config = parseBuilding(JSON.parse(await readFile(url, 'utf8')), url);
  assert.equal(config.models, 'models/');
  assert.ok(config.pipeline.levels.every(level => level.min < level.max));
});

test('building configuration rejects unsafe or incomplete values', () => {
  const base = { schemaVersion: 1, id: 'landgut-lohn', name: 'Landgut Lohn', place: 'Kehrsatz' };
  assert.equal(parseBuilding(base, 'https://example.test/b.json').models, 'models/');
  for (const bad of [{ id: 'Bad Id' }, { name: '' }, { models: '../x/' }, { about: 'https://x.test/a.html' },
    { links: [{ label: 'x', href: 'javascript:alert(1)' }] }, { walkStarts: { hall: { label: 'Hall', position: [0, 1], target: [0, 0, 0] } } }]) {
    assert.throws(() => parseBuilding({ ...base, ...bad }, 'https://example.test/b.json'), /Invalid building configuration/);
  }
  // Paths are resolved, so no spelling leaves the building folder; an array is not an https link.
  const url = 'https://example.test/reconstructions/x/public/building.json';
  for (const about of ['..\\..\\evil.html', '\\\\evil.example\\a.html', '\\/evil.example/a.html', '%2e%2e/%2e%2e/x.html',
    '//evil.example/a.html', 'models/../../x.html', '/abs.html', 'data:text/html,x', '']) {
    assert.throws(() => parseBuilding({ ...base, about }, url), /Invalid building configuration/, JSON.stringify(about));
  }
  for (const about of ['about.html', 'docs/about.html', './about.html']) assert.equal(parseBuilding({ ...base, about }, url).about, about);
  assert.throws(() => parseBuilding({ ...base, links: [{ label: 'x', href: ['https://x.test'] }] }, url), /Invalid building configuration/);
  setBuilding(parseBuilding(base, 'https://example.test/b.json'));
  assert.equal(building().name, 'Landgut Lohn');
});

test('a building names the level Floor plan opens on; other models keep the previous default', () => {
  const base = { schemaVersion: 1, id: 'bundeshaus', name: 'Bundeshaus', place: 'Bern' }, url = 'https://example.test/b.json';
  assert.equal(parseBuilding({ ...base, planLevel: 'og1' }, url).planLevel, 'og1');
  assert.equal(parseBuilding(base, url).planLevel, undefined);
  for (const planLevel of ['', 'all', 'OG 1', 1, null, ['og1']]) assert.throws(() => parseBuilding({ ...base, planLevel }, url), /planLevel must be a level ID/, JSON.stringify(planLevel));
  const levels = ['all', 'tief', 'eg', 'og1'];
  assert.equal(defaultPlanLevel(levels, 'og1'), 'og1');
  assert.equal(defaultPlanLevel(levels), 'tief', 'the first level, as before');
  assert.equal(defaultPlanLevel(levels, 'missing'), 'tief', 'a version without the level falls back');
  assert.equal(defaultPlanLevel(['all', 'lower', 'principal'], 'og1'), 'principal');
  const page = 'https://example.test/?view=floorplan';
  assert.equal(readViewURL(page, levels, 'og1').level, 'og1');
  assert.equal(readViewURL(page + '&floor=eg', levels, 'og1').level, 'eg', 'a link that names its floor wins');
});

test('default policy follows authored cutaway, floor and role properties only', () => {
  const levels = { ground: { min: -0.5, max: 3.4 }, first: { min: 3.4, max: 7.2 } };
  const wall = mesh({ viewer_role: 'exterior-wall', viewer_cutaway_role: 'enclosure', viewer_floor_ids: ['ground'] });
  const floor = mesh({ viewer_role: 'floor', viewer_cutaway_role: 'interior', viewer_floor_ids: ['first'], bounds: { min: { y: 3.6 }, max: { y: 3.8 } } });
  const roof = mesh({ viewer_role: 'roof' });
  assert.deepEqual(LEVELS, {});
  assert.deepEqual(WALK_STARTS, {});
  assert.equal(visibleInMode(wall, 'orbit'), true);
  assert.equal(visibleInMode(wall, 'dollhouse'), false);
  assert.equal(visibleInMode(roof, 'dollhouse'), false);
  assert.equal(visibleInMode(floor, 'dollhouse', 'first', levels), true);
  const ceiling = covered => mesh({ viewer_role: 'ceiling', viewer_cutaway_role: 'overhead', viewer_floor_ids: ['ground'], ...(covered && { viewer_covered: true }) });
  assert.equal(visibleInMode(ceiling(true), 'dollhouse'), true, 'a ceiling with a floor above it stays');
  assert.equal(visibleInMode(ceiling(true), 'dollhouse', 'ground', levels), false, 'the lid of the level that is looked into comes off');
  assert.equal(visibleInMode(ceiling(false), 'dollhouse'), false, 'so does the uppermost lid');
  const statue = mesh({ viewer_role: 'decoration', viewer_category: 'sculpture', viewer_cutaway_role: 'interior', viewer_floor_ids: ['ground'], bounds: { min: { y: 3.6 }, max: { y: 6 } } });
  assert.equal(visibleInMode(statue, 'dollhouse', 'ground', levels), true, 'a sculpture shows with its pedestal');
  assert.equal(visibleInMode(statue, 'dollhouse', 'first', levels), false);
  assert.equal(visibleInMode(floor, 'plan', 'ground', levels), false);
  assert.equal(visibleInMode(mesh({ viewer_role: 'collision' }), 'walk'), false);
  assert.equal(collisionCandidate(floor), true);
  assert.equal(collisionCandidate(mesh({ viewer_role: 'decoration' })), false);
  assert.equal(collisionCandidate(mesh({ viewer_role: 'stair' }, 'Stair handrail')), false);
});

test('a building may name the day and time whose real sun lights the default view', () => {
  const base = { schemaVersion: 1, id: 'bundeshaus', name: 'Bundeshaus', place: 'Bern' }, url = 'https://example.test/b.json';
  assert.deepEqual(parseBuilding({ ...base, studioSun: { date: '2026-04-20', time: '10:30' } }, url).studioSun, { date: '2026-04-20', time: '10:30' });
  assert.equal(parseBuilding(base, url).studioSun, undefined);
  for (const studioSun of [null, 'noon', {}, { date: '2026-04-20' }, { date: '2026-02-30', time: '10:30' }, { date: '2026-04-20', time: '24:00' }, { date: '2026-04-20', time: '9:30' }]) {
    assert.throws(() => parseBuilding({ ...base, studioSun }, url), /studioSun needs a date/, JSON.stringify(studioSun));
  }
});
