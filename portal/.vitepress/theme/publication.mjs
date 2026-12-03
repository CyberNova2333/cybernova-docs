// SPDX-License-Identifier: MIT
// Only published, same-origin records are compared; no upstream or age heuristic.
const SHA = /^[a-f0-9]{40}$/;
const DIGEST = /^[a-f0-9]{64}$/;
const MAX_BYTES = 64 * 1024;
const IDENTITY_FIELDS = ['slug', 'sourceCommit', 'snapshotSha256', 'adapterSha256', 'archiveBytes', 'storage', 'sequence'];

function require(ok, message) {
  if (!ok) throw new Error(message);
}

function exactKeys(value, keys) {
  return value && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).sort().join('|') === [...keys].sort().join('|');
}

function validateIdentity(value, known) {
  const fields = IDENTITY_FIELDS.filter(field => field !== 'sequence');
  require(exactKeys(value, value?.storage === 'pages' ? [...fields, 'sequence'] : fields), 'Invalid snapshot identity');
  require(known.has(value.slug), 'Unknown project');
  require(typeof value.sourceCommit === 'string' && SHA.test(value.sourceCommit) &&
    typeof value.snapshotSha256 === 'string' && DIGEST.test(value.snapshotSha256) &&
    typeof value.adapterSha256 === 'string' && DIGEST.test(value.adapterSha256), 'Invalid source identity');
  require(Number.isSafeInteger(value.archiveBytes) && value.archiveBytes > 0 && value.archiveBytes <= 100 * 1024 * 1024, 'Invalid archive size');
  require(['central', 'source', 'pages'].includes(value.storage), 'Unknown storage');
  if (value.storage === 'pages') {
    require(value.slug === 'weftale' && Number.isSafeInteger(value.sequence) && value.sequence > 0, 'Invalid publication sequence');
  } else {
    require(value.slug !== 'weftale' || value.storage === 'central', 'Invalid private source storage');
  }
  return value;
}

export function sameIdentity(a, b) {
  return IDENTITY_FIELDS.every(field => a[field] === b[field]);
}

function indexIdentities(values, known) {
  require(Array.isArray(values) && values.length <= known.size, 'Invalid project list');
  const result = new Map();
  for (const value of values) {
    validateIdentity(value, known);
    require(!result.has(value.slug), 'Duplicate project');
    result.set(value.slug, value);
  }
  return result;
}

export function validatePublishedReceipt(receipt, manifest, page, now = Date.now()) {
  const known = new Set(page.projects.map(project => project.slug));
  require(exactKeys(receipt, ['schema', 'centralRevision', 'projects', 'verifiedAt', 'snapshotManifestSha256']) &&
    receipt.schema === 1 && typeof receipt.centralRevision === 'string' && SHA.test(receipt.centralRevision) &&
    typeof receipt.snapshotManifestSha256 === 'string' && DIGEST.test(receipt.snapshotManifestSha256), 'Unsupported validation receipt');
  require(typeof receipt.verifiedAt === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(receipt.verifiedAt), 'Missing UTC validation time');
  const instant = Date.parse(receipt.verifiedAt);
  require(Number.isFinite(instant) && new Date(instant).toISOString() === receipt.verifiedAt.replace('Z', '.000Z') && instant <= now, 'Invalid or future validation time');
  const records = indexIdentities(receipt.projects, known);
  require(exactKeys(manifest, ['schema', 'snapshots']) && manifest.schema === 1 && Array.isArray(manifest.snapshots) &&
    manifest.snapshots.length <= known.size, 'Unsupported publication manifest');
  const published = [];
  for (const snapshot of manifest.snapshots) {
    const fields = ['slug', 'repository', 'commit', 'sha256', 'asset', 'bytes', 'adapter_sha256'];
    const storage = Object.hasOwn(snapshot, 'storage') ? snapshot.storage : 'central';
    const optional = Object.hasOwn(snapshot, 'storage') ? ['storage'] : [];
    if (storage === 'pages') optional.push('sequence');
    require(exactKeys(snapshot, [...fields, ...optional]) && snapshot.repository === 'CyberNova2333/' + snapshot.slug &&
      snapshot.asset === snapshot.slug + '-' + snapshot.commit + '-' + snapshot.sha256 + '.zip', 'Invalid published snapshot');
    const identity = {
      slug: snapshot.slug, sourceCommit: snapshot.commit, snapshotSha256: snapshot.sha256,
      adapterSha256: snapshot.adapter_sha256, archiveBytes: snapshot.bytes, storage,
    };
    if (storage === 'pages') identity.sequence = snapshot.sequence;
    published.push(identity);
  }
  const manifestRecords = indexIdentities(published, known);
  for (const [slug, record] of records) {
    if (manifestRecords.has(slug)) require(sameIdentity(record, manifestRecords.get(slug)), 'Receipt and published snapshot differ');
  }
  // A missing record in either public file stays missing, never current.
  return { ...receipt, projects: [...records.values()].filter(record => manifestRecords.has(record.slug)) };
}

async function boundedBody(response) {
  require(response.ok && !response.redirected && response.body, 'Publication record unavailable');
  const reader = response.body.getReader();
  const chunks = [];
  let length = 0;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      length += value.byteLength;
      if (length > MAX_BYTES) {
        await reader.cancel();
        throw new Error('Publication record too large');
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const bytes = new Uint8Array(length);
  let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
  return bytes;
}

export async function readPublishedReceipt(page, { fetcher = fetch, timeoutMs = 8000 } = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const read = async url => boundedBody(await fetcher(url, {
      signal: controller.signal, cache: 'no-store', credentials: 'omit', redirect: 'error', mode: 'same-origin',
      headers: { Accept: 'application/json' },
    }));
    const [receiptBytes, manifestBytes] = await Promise.all([
      read('/validation-receipt.json'), read('/snapshots-v2.json'),
    ]);
    const decode = bytes => JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
    const receipt = decode(receiptBytes);
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', manifestBytes));
    const actual = Array.from(digest, byte => byte.toString(16).padStart(2, '0')).join('');
    require(receipt.snapshotManifestSha256 === actual, 'Published manifest digest mismatch');
    return validatePublishedReceipt(receipt, decode(manifestBytes), page);
  } finally {
    clearTimeout(timeout);
    controller.abort();
  }
}

export function publicationState(project, receipt) {
  if (!receipt) return 'unknown';
  const published = receipt.projects.find(record => record.slug === project.slug);
  if (!published) return 'missing';
  return sameIdentity(project, published) ? 'current' : 'changed';
}
