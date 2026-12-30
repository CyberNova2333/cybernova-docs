// SPDX-License-Identifier: MIT
import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { publicationState, readPublishedReceipt, validatePublishedReceipt } from '../portal/.vitepress/theme/publication.mjs';

const clone = value => structuredClone(value);
function fixture() {
  const identity = (slug, storage = 'source') => ({
    slug, sourceCommit: 'a'.repeat(40), snapshotSha256: 'b'.repeat(64),
    adapterSha256: 'c'.repeat(64), archiveBytes: 1234, storage,
    ...(storage === 'pages' ? { sequence: 102 } : {}),
  });
  const projects = [identity('cloudforge'), identity('weftale', 'pages')];
  const page = { schema: 1, centralRevision: 'd'.repeat(40), projects: clone(projects) };
  const manifest = { schema: 1, snapshots: projects.map(p => ({
    slug: p.slug, repository: 'CyberNova2333/' + p.slug, commit: p.sourceCommit,
    sha256: p.snapshotSha256, adapter_sha256: p.adapterSha256, bytes: p.archiveBytes,
    asset: p.slug + '-' + p.sourceCommit + '-' + p.snapshotSha256 + '.zip',
    storage: p.storage, ...(p.storage === 'pages' ? { sequence: p.sequence } : {}),
  })) };
  const receipt = {
    schema: 1, centralRevision: 'e'.repeat(40), projects: clone(projects),
    verifiedAt: '2020-01-01T00:00:00Z',
    snapshotManifestSha256: createHash('sha256').update(JSON.stringify(manifest)).digest('hex'),
  };
  return { page, manifest, receipt };
}

test('unchanged published identity has no age or central-revision heuristic', () => {
  const { page, manifest, receipt } = fixture();
  const result = validatePublishedReceipt(receipt, manifest, page);
  assert.equal(result.verifiedAt, '2020-01-01T00:00:00Z');
  for (const p of page.projects) assert.equal(publicationState(p, result), 'current');
  assert.equal(publicationState(page.projects[0], null), 'unknown');
});

test('weftale supports public source storage as well as legacy pages storage, while other slugs reject pages', () => {
  const { page, manifest, receipt } = fixture();
  // Switch weftale to standard public source storage (matching efea8bf)
  for (const list of [page.projects, receipt.projects]) {
    delete list[1].sequence;
    list[1].storage = 'source';
  }
  delete manifest.snapshots[1].sequence;
  manifest.snapshots[1].storage = 'source';
  receipt.snapshotManifestSha256 = createHash('sha256').update(JSON.stringify(manifest)).digest('hex');

  const result = validatePublishedReceipt(receipt, manifest, page);
  assert.equal(publicationState(page.projects[1], result), 'current');

  // Stray sequence on source storage must fail closed
  const straySeq = clone(receipt);
  straySeq.projects[1].sequence = 102;
  assert.throws(() => validatePublishedReceipt(straySeq, manifest, page));

  // Non-weftale slug using pages storage must still fail closed
  const badPages = fixture();
  badPages.receipt.projects[0].storage = 'pages';
  badPages.receipt.projects[0].sequence = 1;
  badPages.manifest.snapshots[0].storage = 'pages';
  badPages.manifest.snapshots[0].sequence = 1;
  badPages.receipt.snapshotManifestSha256 = createHash('sha256').update(JSON.stringify(badPages.manifest)).digest('hex');
  assert.throws(() => validatePublishedReceipt(badPages.receipt, badPages.manifest, badPages.page));
});

test('every source identity field and Pages sequence participates in comparison', () => {
  const { page, receipt } = fixture();
  for (const [field, value] of Object.entries({
    sourceCommit: 'f'.repeat(40), snapshotSha256: 'f'.repeat(64),
    adapterSha256: 'f'.repeat(64), archiveBytes: 1235, storage: 'central',
  })) {
    const oldPage = { ...page.projects[0], [field]: value };
    assert.equal(publicationState(oldPage, receipt), 'changed', field);
  }
  assert.equal(publicationState({ ...page.projects[1], sequence: 101 }, receipt), 'changed');
});

test('a record missing from either public file never appears current', () => {
  for (const missing of ['receipt', 'manifest', 'both']) {
    const { page, manifest, receipt } = fixture();
    if (missing !== 'manifest') receipt.projects.shift();
    if (missing !== 'receipt') manifest.snapshots.shift();
    const result = validatePublishedReceipt(receipt, manifest, page);
    assert.equal(publicationState(page.projects[0], result), 'missing', missing);
    assert.equal(publicationState(page.projects[1], result), 'current', missing);
  }
});

test('unknown schema, absent/future dates, unknown slugs and coerced identities fail closed', () => {
  const mutations = [
    r => { r.schema = 2; },
    r => { delete r.verifiedAt; },
    r => { r.verifiedAt = '2026-02-31T00:00:00Z'; },
    r => { r.verifiedAt = '2999-01-01T00:00:00Z'; },
    r => { r.verifiedAt = '2020-01-01T00:00:00+00:00'; },
    r => { r.projects[0].slug = 'unknown-project'; },
    r => { r.projects[1] = clone(r.projects[0]); },
    r => { r.projects[0].sourceCommit = [r.projects[0].sourceCommit]; },
    r => { r.projects[0].snapshotSha256 = [r.projects[0].snapshotSha256]; },
    r => { r.projects[0].adapterSha256 = [r.projects[0].adapterSha256]; },
    r => { r.centralRevision = [r.centralRevision]; },
    r => { r.snapshotManifestSha256 = [r.snapshotManifestSha256]; },
    r => { r.projects[1].sequence = 0; },
    r => { r.extra = 'future-field'; },
  ];
  for (const mutate of mutations) {
    const { page, manifest, receipt } = fixture();
    mutate(receipt);
    assert.throws(() => validatePublishedReceipt(receipt, manifest, page));
  }
});

test('manifest and receipt are bound field by field and explicit null storage is rejected', () => {
  for (const mutate of [
    m => { m.snapshots[0].bytes++; },
    m => { m.snapshots[1].sequence++; },
    m => { m.snapshots[0].storage = null; },
    m => { m.snapshots[0].commit = [m.snapshots[0].commit]; },
  ]) {
    const { page, manifest, receipt } = fixture();
    mutate(manifest);
    assert.throws(() => validatePublishedReceipt(receipt, manifest, page));
  }
});

test('bounded reader requests only fixed same-origin records and validates raw manifest bytes', async () => {
  const { page, manifest, receipt } = fixture();
  const calls = [];
  const fetcher = async (url, options) => {
    calls.push({ url, options });
    return new Response(JSON.stringify(url === '/validation-receipt.json' ? receipt : manifest));
  };
  const result = await readPublishedReceipt(page, { fetcher });
  assert.equal(publicationState(page.projects[0], result), 'current');
  assert.deepEqual(calls.map(c => c.url).sort(), ['/snapshots-v2.json', '/validation-receipt.json']);
  for (const { options } of calls) {
    assert.equal(options.credentials, 'omit');
    assert.equal(options.mode, 'same-origin');
    assert.equal(options.redirect, 'error');
    assert.equal(options.cache, 'no-store');
  }
  await assert.rejects(readPublishedReceipt(page, {
    fetcher: async url => new Response(JSON.stringify(url === '/validation-receipt.json' ? receipt : manifest) + (url === '/snapshots-v2.json' ? '\n' : '')),
  }), /Published manifest digest mismatch/);
});

test('HTTP failure, redirected responses, oversized bodies and invalid JSON fail closed', async () => {
  const { page } = fixture();
  for (const response of [
    () => new Response('not found', { status: 404 }),
    () => { const r = new Response('{}'); Object.defineProperty(r, 'redirected', { value: true }); return r; },
    () => new Response('x'.repeat(65537)),
    () => new Response('<html>not a record</html>'),
  ]) await assert.rejects(readPublishedReceipt(page, { fetcher: async () => response() }));
});

test('one bounded timeout aborts both pending same-origin requests', async () => {
  const { page } = fixture();
  const aborted = [];
  const fetcher = (url, { signal }) => new Promise((resolve, reject) => {
    signal.addEventListener('abort', () => {
      aborted.push(url);
      reject(new DOMException('aborted', 'AbortError'));
    }, { once: true });
  });
  await assert.rejects(readPublishedReceipt(page, { fetcher, timeoutMs: 10 }), { name: 'AbortError' });
  assert.deepEqual(aborted.sort(), ['/snapshots-v2.json', '/validation-receipt.json']);
});
