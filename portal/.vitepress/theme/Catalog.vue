<!-- SPDX-License-Identifier: MIT -->
<script setup lang="ts">
import { computed, ref } from 'vue'
import { useData } from 'vitepress'
import VPFeature from 'vitepress/dist/client/theme-default/components/VPFeature.vue'
import registry from '../../../manifests/projects.json'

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
    <section v-for="group in filtered" :key="group.id" class="catalog-group">
      <h3>{{ group[language] }}</h3>
      <div class="catalog-grid">
        <VPFeature
          v-for="p in group.projects"
          :key="p.slug"
          class="catalog-project"
          :title="escape(p.name[language])"
          :details="escape(p.summary[language])"
          :link="'/' + p.slug + '/' + (english ? 'en/' : '')"
          :link-text="english ? 'Read docs' : '阅读文档'"
          target="_self"
        />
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
.catalog-group { margin: 24px 0 30px; }
.catalog-group h3 { font-size: 16px; font-weight: 600; margin-bottom: 12px; color: var(--vp-c-text-2); }
.catalog-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.catalog-project { min-width: 0; }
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
