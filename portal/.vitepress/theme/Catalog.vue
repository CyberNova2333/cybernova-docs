<!-- SPDX-License-Identifier: MIT -->
<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useData } from 'vitepress'
import VPFeature from 'vitepress/dist/client/theme-default/components/VPFeature.vue'
import registry from '../../../manifests/projects.json'
import { publicationState, readPublishedReceipt } from './publication.mjs'

type SnapshotIdentity = { slug: string; sourceCommit: string; snapshotSha256: string; adapterSha256: string; archiveBytes: number; storage: string; sequence?: number }
declare const __DOCS_PUBLICATION__: { schema: number; centralRevision: string; projects: SnapshotIdentity[] }
const publication = __DOCS_PUBLICATION__
const receipt = ref<any>(null)
const identities = new Map(publication.projects.map(project => [project.slug, project]))
const identity = (slug: string) => identities.get(slug)!
const versionState = (slug: string) => publicationState(identity(slug), receipt.value)
const states: Record<string, { zh: string; en: string }> = {
  current: { zh: '与已公布快照一致', en: 'Matches the published snapshot' },
  changed: { zh: '已公布快照有变化，请重新载入', en: 'Published snapshot changed; reload this page' },
  missing: { zh: '缺少已公布版本记录', en: 'Published version record missing' },
  unknown: { zh: '暂时无法核对版本', en: 'Version cannot currently be verified' },
}
onMounted(async () => {
  try { receipt.value = await readPublishedReceipt(publication) }
  catch { receipt.value = null }
})

const { lang } = useData()
const english = computed(() => lang.value.startsWith('en'))
const language = computed(() => english.value ? 'en' : 'zh')
const query = ref('')
const groups = [
  { id: 'development', zh: '开发工具与 Agent', en: 'Development & agents' },
  { id: 'media', zh: '媒体、阅读与运行时', en: 'Media & runtimes' },
  { id: 'infrastructure', zh: '云与网络基础设施', en: 'Cloud & network' },
  { id: 'systems', zh: '系统与工具', en: 'Systems & tools' },
]
const filtered = computed(() => {
  const terms = query.value.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean)
  return groups.map(group => ({
    ...group,
    projects: registry.projects.filter(p => p.category === group.id &&
      terms.every(term => [p.slug, p.name.zh, p.name.en, p.summary.zh, p.summary.en].join(' ').toLocaleLowerCase().includes(term))),
  })).filter(g => g.projects.length)
})
// The built-in card renders title/details as HTML; treat registry values as text.
const escape = (value: string) => value.replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)

const demoLabels: Record<string, { zh: string; en: string }> = {
  native: { zh: '在线体验', en: 'Try online' },
  playground: { zh: '功能体验', en: 'Open playground' },
  sandbox: { zh: '沙盒演示', en: 'Open sandbox' },
}
const demoLabel = (project: { demoMode?: string; demoLabel?: { zh: string; en: string } }) =>
  (project.demoLabel ?? demoLabels[project.demoMode ?? ''])?.[language.value] ?? ''
</script>

<template>
  <section class="VPFeatures project-catalog" id="projects" aria-labelledby="catalog-title">
    <div class="catalog-heading">
      <h2 id="catalog-title">{{ english ? 'Project documentation' : '项目文档' }}</h2>
      <label class="catalog-search">
        <span>{{ english ? 'Find a project' : '查找项目' }}</span>
        <input id="project-query" v-model="query" type="search" :placeholder="english ? 'Name or keyword' : '项目名称或关键词'" autocomplete="off" />
      </label>
    </div>
    <p class="catalog-validation" aria-live="polite">
      <template v-if="receipt">
        {{ english ? 'Last aggregate validation (UTC): ' : '上次聚合校验（UTC）：' }}
        <time :datetime="receipt.verifiedAt">{{ receipt.verifiedAt.replace('T', ' ').replace('Z', '') }}</time>
      </template>
      <template v-else>{{ english ? 'Published version records cannot currently be verified.' : '已公布版本记录暂时无法核对。' }}</template>
      <a href="/validation-receipt.json">{{ english ? 'Validation receipt' : '查看校验回执' }}</a>
    </p>
    <noscript><p class="catalog-validation">{{ english ? 'Enable JavaScript to compare published snapshots. The document links remain available.' : '启用 JavaScript 可联网比较已公布快照；文档链接仍可直接阅读。' }}</p></noscript>
    <section v-for="group in filtered" :key="group.id" class="catalog-group">
      <h3>{{ group[language] }}</h3>
      <div class="catalog-grid">
        <article v-for="p in group.projects" :key="p.slug" class="catalog-project">
          <VPFeature
            class="catalog-docs"
            :title="escape(p.name[language])"
            :details="escape(p.summary[language])"
            :link="'/' + p.slug + '/' + (english ? 'en/' : '')"
            :link-text="english ? 'Read docs' : '阅读文档'"
            target="_self"
          />
          <div class="catalog-version" :data-publication-state="versionState(p.slug)">
            <p>{{ english ? 'Page snapshot: ' : '本页文档快照：' }}<code :title="identity(p.slug).sourceCommit">{{ identity(p.slug).sourceCommit.slice(0, 12) }}</code><span v-if="identity(p.slug).sequence"> · #{{ identity(p.slug).sequence }}</span></p>
            <p>{{ states[versionState(p.slug)][language] }}</p>
          </div>
          <div v-if="p.demoUrl" class="catalog-experience">
            <a
              :href="p.demoUrl"
              :aria-label="p.name[language] + ' · ' + demoLabel(p)"
              target="_blank"
              rel="noopener noreferrer"
            >{{ demoLabel(p) }} <span aria-hidden="true">↗</span></a>
          </div>
        </article>
      </div>
    </section>
    <p v-if="!filtered.length" role="status">{{ english ? 'No matching projects.' : '没有匹配的项目。' }}</p>
  </section>
</template>

<style scoped>
.project-catalog { max-width: 1152px; padding: 24px 0 64px; margin: 0 auto; }
.catalog-heading { display: flex; align-items: flex-end; justify-content: space-between; gap: 20px; margin-bottom: 24px; }
.catalog-heading h2 { font-size: 26px; font-weight: 650; letter-spacing: -.02em; margin: 0; }
.catalog-search { display: flex; align-items: center; gap: 12px; font-size: 14px; }
.catalog-search input { background: var(--vp-c-bg-alt); color: var(--vp-c-text-1); border: 1px solid var(--vp-c-divider); border-radius: 8px; padding: 9px 12px; width: min(260px, 45vw); }
.catalog-search input:focus-visible, :deep(.VPFeature:focus-visible) { outline: 2px solid var(--vp-c-brand-1); outline-offset: 3px; }
.catalog-validation { margin: 0 0 18px; color: var(--vp-c-text-2); font-size: 13px; line-height: 1.7; }
.catalog-validation a { margin-left: 10px; color: var(--vp-c-brand-1); text-decoration: underline; }
.catalog-version { padding: 0 24px 16px; color: var(--vp-c-text-2); font-size: 12px; line-height: 1.6; }
.catalog-version p { margin: 0; overflow-wrap: anywhere; }
.catalog-version code { font-size: inherit; }
.catalog-version[data-publication-state="changed"], .catalog-version[data-publication-state="missing"] { color: var(--vp-c-warning-1); }
.catalog-group { margin: 24px 0 30px; }
.catalog-group h3 { font-size: 16px; font-weight: 600; margin-bottom: 12px; color: var(--vp-c-text-2); }
.catalog-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.catalog-project { min-width: 0; display: flex; flex-direction: column; overflow: hidden; border: 1px solid var(--vp-c-bg-soft); border-radius: 12px; background: var(--vp-c-bg-soft); }
:deep(.catalog-docs) { flex: 1; border: 0; border-radius: 0; background: transparent; }
.catalog-experience { padding: 0 24px 20px; }
.catalog-experience a { display: inline-flex; align-items: center; gap: 6px; padding: 6px 0; color: var(--vp-c-brand-1); font-size: 14px; font-weight: 600; text-decoration: underline; text-underline-offset: 4px; }
.catalog-experience a:hover { color: var(--vp-c-brand-2); }
.catalog-experience a:focus-visible { outline: 2px solid var(--vp-c-brand-1); outline-offset: 4px; border-radius: 2px; }
:deep(.VPFeature .title) { margin: 0; padding: 0; border: 0; font-size: 1rem; line-height: 1.5; letter-spacing: normal; }
:deep(.VPFeature .title::after), :deep(.VPFeature .title::before) { display: none; }
:deep(.VPFeature .details) { margin: 0; padding-top: .5rem; font-size: .875rem; line-height: 1.7142857; }
:deep(.VPFeature .link-text-value) { margin: 0; font-size: .875rem; }
@media (max-width: 959px) { .catalog-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 639px) {
  .project-catalog { padding: 10px 0 40px; }
  .catalog-heading { align-items: flex-start; flex-direction: column; }
  .catalog-search { width: 100%; align-items: flex-start; flex-direction: column; }
  .catalog-search input { width: 100%; }
  .catalog-grid { grid-template-columns: minmax(0, 1fr); }
}
@media (min-width: 640px) and (max-width: 1279px) { .project-catalog { padding-left: 24px; padding-right: 24px; } }
</style>
