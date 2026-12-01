import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { LOCATIONS } from '../data/locations.js';
import {
  buildSolarDataUrl,
  formatLoadError,
  loadSolarDataset,
} from './useSolarData.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const miamiPath = path.resolve(__dirname, '../../public/data/miami_fl.json');
const denverPath = path.resolve(__dirname, '../../public/data/denver_co.json');

const miamiData = JSON.parse(fs.readFileSync(miamiPath, 'utf-8'));
const denverData = JSON.parse(fs.readFileSync(denverPath, 'utf-8'));

test('Location registry coordinates match actual NSRDB dataset grid coordinates', () => {
  const miamiLoc = LOCATIONS.find((loc) => loc.id === 'miami_fl');
  const denverLoc = LOCATIONS.find((loc) => loc.id === 'denver_co');

  assert.ok(miamiLoc, 'miami_fl location entry must exist');
  assert.ok(denverLoc, 'denver_co location entry must exist');

  assert.deepEqual(miamiLoc.coordinates, [25.76, -80.19]);
  assert.deepEqual(denverLoc.coordinates, [39.62, -104.61]);

  const miamiSource = Object.values(miamiData.metadata.weather_sources)[0];
  const denverSource = Object.values(denverData.metadata.weather_sources)[0];

  assert.equal(miamiLoc.coordinates[0], miamiSource.latitude);
  assert.equal(miamiLoc.coordinates[1], miamiSource.longitude);
  assert.equal(denverLoc.coordinates[0], denverSource.latitude);
  assert.equal(denverLoc.coordinates[1], denverSource.longitude);
});

test('buildSolarDataUrl normalizes base URL slashes', () => {
  assert.equal(buildSolarDataUrl('miami_fl.json', '/'), '/data/miami_fl.json');
  assert.equal(buildSolarDataUrl('denver_co.json', '/solar'), '/solar/data/denver_co.json');
  assert.equal(buildSolarDataUrl('denver_co.json', '/solar/'), '/solar/data/denver_co.json');
});

test('loadSolarDataset retries fetch after a loading failure and succeeds on recovery', async () => {
  const cache = new Map();
  let callCount = 0;

  const mockFetch = async () => {
    callCount += 1;
    if (callCount === 1) {
      return {
        ok: false,
        status: 503,
        statusText: 'Service Unavailable',
      };
    }
    return {
      ok: true,
      status: 200,
      statusText: 'OK',
      json: async () => miamiData,
    };
  };

  await assert.rejects(
    () => loadSolarDataset('miami_fl.json', { fetchFn: mockFetch, cache, baseUrl: '/' }),
    /Failed to load dataset "miami_fl\.json" \(503 Service Unavailable\)/
  );
  assert.equal(callCount, 1);
  assert.equal(cache.has('miami_fl.json'), false);

  // Subsequent retry fetches from network again and caches on success
  const result = await loadSolarDataset('miami_fl.json', {
    fetchFn: mockFetch,
    cache,
    baseUrl: '/',
    bypassCache: true,
  });
  assert.equal(callCount, 2);
  assert.equal(result.schema_version, '1.0');
  assert.equal(cache.has('miami_fl.json'), true);

  // Normal subsequent load uses cache without extra fetch
  const cachedResult = await loadSolarDataset('miami_fl.json', {
    fetchFn: mockFetch,
    cache,
    baseUrl: '/',
  });
  assert.equal(callCount, 2);
  assert.equal(cachedResult, result);
});

test('loadSolarDataset rejects invalid bundles and leaves cache clean', async () => {
  const cache = new Map();
  const badPayload = { schema_version: '2.0', configurations: [] };

  await assert.rejects(
    () =>
      loadSolarDataset('bad.json', {
        cache,
        baseUrl: '/',
        fetchFn: async () => ({
          ok: true,
          status: 200,
          json: async () => badPayload,
        }),
      }),
    /Unsupported schema version/
  );
  assert.equal(cache.has('bad.json'), false);
});

test('formatLoadError returns helpful message on network failures', () => {
  const msg = formatLoadError(new TypeError('Failed to fetch'), 'denver_co.json');
  assert.match(msg, /Unable to reach dataset "denver_co\.json"/);
  assert.match(msg, /Retry Loading/);

  const explicit = formatLoadError(new Error('HTTP 404 Not Found'), 'denver_co.json');
  assert.equal(explicit, 'HTTP 404 Not Found');
});
