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
    <section v-for="group in filtered" :key="group.id" class="catalog-group">
      <h3>{{ group[language] }}</h3>
      <div class="catalog-grid">
        <article
          v-for="p in group.projects"
          :key="p.slug"
          class="catalog-project"
          :class="{ 'has-experience': Boolean(p.demoUrl) }"
        >
          <VPFeature
            class="catalog-docs"
            :title="escape(p.name[language])"
            :details="escape(p.summary[language])"
            :link="'/' + p.slug + '/' + (english ? 'en/' : '')"
            :link-text="english ? 'Read docs' : '阅读文档'"
            target="_self"
          />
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
.VPFeatures.project-catalog .catalog-heading h2#catalog-title {
  font-size: 26px;
  font-weight: 650;
  letter-spacing: -.02em;
  line-height: 1.3;
  margin: 0 !important;
  padding: 0 !important;
  border: 0 !important;
}
.catalog-search { display: flex; align-items: center; gap: 12px; font-size: 14px; }
.catalog-search input { background: var(--adv-docs-surface, var(--vp-c-bg-alt)); color: var(--vp-c-text-1); border: 1px solid #71717a; border-radius: 8px; padding: 9px 12px; width: min(260px, 45vw); }
.catalog-search input::placeholder { color: var(--vp-c-text-2); opacity: 1; }
.catalog-search input:focus-visible { outline: 2px solid var(--vp-c-brand-1); outline-offset: 3px; }
.catalog-group { margin: 28px 0 34px; }
.VPFeatures.project-catalog .catalog-group h3 { font-size: 16px; font-weight: 600; margin: 0 0 14px; padding: 0; border: 0; color: var(--vp-c-text-2); }
.catalog-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; align-items: stretch; }
.catalog-project {
  min-width: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--adv-docs-surface, var(--vp-c-bg-soft));
  border: 1px solid var(--adv-docs-line, var(--vp-c-divider));
  border-radius: var(--adv-docs-r-md, 12px);
  box-shadow: var(--adv-docs-shadow-sm, 0 1px 2px rgba(0, 0, 0, 0.04)), var(--adv-docs-inner-light, inset 0 1px 0 rgba(255, 255, 255, 0.6));
  transition: transform 0.24s var(--adv-docs-ease, ease), box-shadow 0.24s var(--adv-docs-ease, ease), border-color 0.24s var(--adv-docs-ease, ease);
}
.catalog-project:hover {
  transform: translateY(-3px);
  border-color: var(--adv-docs-primary-bright, var(--vp-c-brand-1));
  box-shadow: var(--adv-docs-shadow-lg, 0 8px 24px rgba(0, 0, 0, 0.08)), var(--adv-docs-inner-light, inset 0 1px 0 rgba(255, 255, 255, 0.6));
}
:global(html.serious-mode .VPFeatures.project-catalog .catalog-project) {
  box-shadow: none;
  transition: border-color 0.18s ease;
}
:global(html.serious-mode .VPFeatures.project-catalog .catalog-project:hover) {
  transform: none;
  box-shadow: none;
}
.VPFeatures.project-catalog :deep(.VPFeature.catalog-docs) {
  flex: 1;
  height: auto;
  border: 0;
  border-bottom: 0;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
  transform: none;
  animation: none;
  transition: none;
}
.VPFeatures.project-catalog :deep(.VPFeature.catalog-docs:hover) {
  transform: none;
  box-shadow: none;
  border-color: transparent;
  border-bottom-color: transparent;
}
.VPFeatures.project-catalog :deep(.VPFeature.catalog-docs:focus-visible) {
  outline: 2px solid var(--vp-c-brand-1);
  outline-offset: -3px;
  border-radius: var(--adv-docs-r-md, 12px);
}
.VPFeatures.project-catalog .catalog-project.has-experience :deep(.VPFeature.catalog-docs:focus-visible) {
  border-radius: var(--adv-docs-r-md, 12px) var(--adv-docs-r-md, 12px) 0 0;
}
.VPFeatures.project-catalog :deep(.VPFeature.catalog-docs .box) {
  padding: 22px 24px;
}
.VPFeatures.project-catalog .catalog-project.has-experience :deep(.VPFeature.catalog-docs .box) {
  padding: 22px 24px 12px;
}
.catalog-experience { padding: 0 24px 20px; }
.VPFeatures.project-catalog .catalog-experience a { display: inline-flex; align-items: center; gap: 5px; color: var(--vp-c-brand-1); font-size: 13.5px; font-weight: 600; border-bottom: 0; text-decoration: none; }
.VPFeatures.project-catalog .catalog-experience a:hover { color: var(--vp-c-brand-2); border-bottom: 0; text-decoration: underline; text-underline-offset: 4px; }
:global(html.dark .VPFeatures.project-catalog .catalog-experience a:hover) { color: var(--adv-docs-primary-bright, #7fbcf0); }
:global(html.serious-mode:not(.dark) .VPFeatures.project-catalog .catalog-experience a),
:global(html.serious-mode:not(.dark) .VPFeatures.project-catalog .VPFeature.catalog-docs .link-text-value) { color: var(--vp-c-brand-2, #0369a1); }
:global(html.serious-mode:not(.dark) .VPFeatures.project-catalog .catalog-experience a:hover) { color: var(--vp-c-brand-3, #075985); }
.VPFeatures.project-catalog .catalog-experience a:focus-visible { outline: 2px solid var(--vp-c-brand-1); outline-offset: 4px; border-radius: 2px; }
.VPFeatures.project-catalog :deep(.VPFeature.catalog-docs .title) {
  margin: 0 !important;
  padding: 0 !important;
  border: 0 !important;
  border-bottom: 0 !important;
  font-size: 1rem;
  line-height: 1.5;
  letter-spacing: normal;
  color: var(--vp-c-text-1);
}
.VPFeatures.project-catalog :deep(.VPFeature.catalog-docs .title::after),
.VPFeatures.project-catalog :deep(.VPFeature.catalog-docs .title::before) { display: none; }
.VPFeatures.project-catalog :deep(.VPFeature.catalog-docs .details) { margin: 0; padding-top: .5rem; font-size: .875rem; line-height: 1.65; color: var(--vp-c-text-2); }
.VPFeatures.project-catalog :deep(.VPFeature.catalog-docs .link-text) { padding-top: 10px; }
.VPFeatures.project-catalog :deep(.VPFeature.catalog-docs .link-text-value) { margin: 0; font-size: .875rem; color: var(--vp-c-brand-1); }
@media (prefers-reduced-motion: reduce) {
  .catalog-project, .catalog-project:hover { transform: none; transition: none; }
}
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
