import { useState, useEffect, useCallback } from 'react';

// In-memory cache across hook lifecycles
const dataCache = new Map();

/**
 * Build the public dataset URL respecting Vite's BASE_URL.
 *
 * @param {string} fileName
 * @param {string} [baseUrl]
 * @returns {string}
 */
export function buildSolarDataUrl(fileName, baseUrl = import.meta.env?.BASE_URL || '/') {
  const normalizedBase = baseUrl.endsWith('/') ? baseUrl : `${baseUrl}/`;
  return `${normalizedBase}data/${fileName}`;
}

/**
 * Normalize fetch/JSON/validation errors into a clear, user-friendly message.
 *
 * @param {unknown} err
 * @param {string} fileName
 * @returns {string}
 */
export function formatLoadError(err, fileName) {
  const rawMessage = err instanceof Error ? err.message : String(err || '');
  if (!rawMessage || /failed to fetch|networkerror|load failed/i.test(rawMessage)) {
    return `Unable to reach dataset "${fileName}". Please verify the app server or network connection and click Retry Loading.`;
  }
  return rawMessage;
}

/**
 * Fetch and validate a precomputed solar optimization JSON bundle.
 *
 * @param {string} fileName
 * @param {Object} [options]
 * @param {AbortSignal} [options.signal]
 * @param {typeof fetch} [options.fetchFn]
 * @param {Map<string, Object>} [options.cache]
 * @param {string} [options.baseUrl]
 * @param {boolean} [options.bypassCache]
 * @returns {Promise<Object>}
 */
export async function loadSolarDataset(
  fileName,
  {
    signal,
    fetchFn = fetch,
    cache = dataCache,
    baseUrl = import.meta.env?.BASE_URL || '/',
    bypassCache = false,
  } = {}
) {
  if (!fileName) {
    throw new Error('No dataset file was specified for this location.');
  }

  if (!bypassCache && cache.has(fileName)) {
    return cache.get(fileName);
  }

  if (bypassCache) {
    cache.delete(fileName);
  }

  const url = buildSolarDataUrl(fileName, baseUrl);
  const response = await fetchFn(url, { signal });
  if (!response.ok) {
    throw new Error(
      `Failed to load dataset "${fileName}" (${response.status} ${response.statusText || 'Error'}).`
    );
  }

  const json = await response.json();

  // Validate data contract schema
  if (json.schema_version !== '1.0') {
    throw new Error(`Unsupported schema version "${json.schema_version}". Expected "1.0".`);
  }
  if (!Array.isArray(json.configurations) || json.configurations.length === 0) {
    throw new Error('Invalid bundle: missing or empty configurations array.');
  }
  if (!json.recommendation || !json.metadata) {
    throw new Error('Invalid bundle: missing metadata or recommendation object.');
  }

  cache.set(fileName, json);
  return json;
}

/**
 * Custom hook to load precomputed solar optimization data for a selected location.
 * Uses Vite's public asset path respecting import.meta.env.BASE_URL.
 * Employs standard AbortController for clean lifecycle cancellation and exposes `retry`
 * to re-fetch after a loading failure.
 *
 * @param {string} fileName - e.g. "miami_fl.json"
 * @returns {{ data: Object|null, loading: boolean, error: string|null, retry: () => void }}
 */
export function useSolarData(fileName) {
  const [retryCount, setRetryCount] = useState(0);
  const requestKey = `${fileName || ''}:${retryCount}`;

  const [state, setState] = useState(() => ({
    data: fileName && dataCache.has(fileName) ? dataCache.get(fileName) : null,
    loading: Boolean(fileName && !dataCache.has(fileName)),
    error: null,
    requestKey,
  }));

  // Update synchronously during render if fileName or retryCount changes
  if (state.requestKey !== requestKey) {
    if (fileName && dataCache.has(fileName)) {
      setState({
        data: dataCache.get(fileName),
        loading: false,
        error: null,
        requestKey,
      });
    } else {
      setState({
        data: null,
        loading: Boolean(fileName),
        error: null,
        requestKey,
      });
    }
  }

  const retry = useCallback(() => {
    if (!fileName) return;
    dataCache.delete(fileName);
    setRetryCount((prev) => prev + 1);
  }, [fileName]);

  useEffect(() => {
    if (!fileName) return undefined;

    if (dataCache.has(fileName)) {
      return undefined;
    }

    const abortController = new AbortController();

    async function fetchData() {
      try {
        const json = await loadSolarDataset(fileName, {
          signal: abortController.signal,
        });
        setState({
          data: json,
          loading: false,
          error: null,
          requestKey,
        });
      } catch (err) {
        if (err?.name === 'AbortError') return;
        setState({
          data: null,
          loading: false,
          error: formatLoadError(err, fileName),
          requestKey,
        });
      }
    }

    fetchData();

    return () => {
      abortController.abort();
    };
  }, [fileName, retryCount, requestKey]);

  return { data: state.data, loading: state.loading, error: state.error, retry };
}
