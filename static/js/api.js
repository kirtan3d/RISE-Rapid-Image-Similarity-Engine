async function jsonFetch(url, options) {
  const resp = await fetch(url, options);
  const data = await resp.json();
  if (!resp.ok || data.error) {
    throw new Error(data.error || resp.statusText || 'Request failed');
  }
  return data;
}

export function fetchConfig() {
  return jsonFetch('/api/config');
}

export function clearCacheApi() {
  return jsonFetch('/api/cache/clear', { method: 'POST' });
}

export function browseFolderApi(initialDir) {
  return fetch('/api/browse_folder', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ initial_dir: initialDir }),
  }).then(r => r.json());
}

export function validateDirApi(directory) {
  return fetch('/api/validate_dir', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ directory }),
  }).then(r => r.json());
}

export function startSearchApi(formData) {
  return jsonFetch('/api/search/start', { method: 'POST', body: formData });
}

export function refineSearchApi(formData) {
  return jsonFetch('/api/search/refine', { method: 'POST', body: formData });
}

export function cancelSearchApi(searchId) {
  return fetch('/api/search/cancel', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ search_id: searchId }),
  });
}

export function fetchSearchStatusApi(searchId) {
  return fetch(`/api/search/status?search_id=${encodeURIComponent(searchId)}`).then(r => r.json());
}

export function openFolderApi(folder) {
  return fetch('/api/open_folder', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ folder }),
  });
}

export function openFileApi(path) {
  return fetch('/api/open_file', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path }),
  });
}
