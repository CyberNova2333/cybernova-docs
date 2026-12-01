<!-- SPDX-License-Identifier: MIT -->
<script setup lang="ts">
import { computed, ref } from 'vue'
import { useData } from 'vitepress'
import registry from '../../../manifests/projects.json'
const {lang} = useData()
const english = computed(() => lang.value.startsWith('en'))
const language = computed(() => english.value ? 'en' : 'zh')
const query = ref('')
const groups = [
  {id:'development',zh:'开发工具与 Agent',en:'Development & agents'},
  {id:'media',zh:'媒体、阅读与运行时',en:'Media & runtimes'},
  {id:'infrastructure',zh:'云与网络基础设施',en:'Cloud & network'},
  {id:'systems',zh:'系统与工具',en:'Systems & tools'},
]
const filtered = computed(() => {
  const terms = query.value.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean)
  return groups.map(group => ({
    ...group,
    projects: registry.projects.filter(p => p.category === group.id &&
      terms.every(term => [p.slug, p.name.zh, p.name.en,p.summary.zh,p.summary.en].join(' ').toLocaleLowerCase().includes(term)))
  })).filter(g => g.projects.length)
})
</script>
<template>
  <section class="project-catalog" id="projects" aria-labelledby="catalog-title">
    <div class="catalog-heading">
      <h2 id="catalog-title">{{english?'Project documentation':'项目文档'}}</h2>
      <label class="catalog-search">
        <span>{{english?'Find a project':'查找项目'}}</span>
        <input id="project-query" v-model="query" type="search" :placeholder="english?'Name or keyword':'项目名称或关键词'" autocomplete="off" />
      </label>
    </div>
    <section v-for="group in filtered" :key="group.id" class="catalog-group">
      <h3>{{group[language]}}</h3>
      <div class="catalog-grid">
        <article v-for="p in group.projects" :key="p.slug" class="catalog-project">
          <h4><a :href="'/'+p.slug+'/'+(english?'en/':'')" target="_self">{{p.name[language]}}</a></h4>
          <p>{{p.summary[language]}}</p>
          <div class="catalog-links">
            <a :href="'/'+p.slug+'/'+(english?'en/':'')" target="_self">{{english?'Read docs':'阅读文档'}} <span aria-hidden="true">→</span></a>
            <a :href="'https://github.com/'+p.repository">{{english?'Source':'源码'}}</a>
          </div>
        </article>
      </div>
    </section>
    <p v-if="!filtered.length" role="status">{{english?'No matching projects.':'没有匹配的项目。'}}</p>
  </section>
</template>
<style scoped>
.project-catalog{max-width:1152px;padding:24px 0 64px;margin:0 auto}
.catalog-heading{display:flex;align-items:flex-end;justify-content:space-between;gap:20px;margin-bottom:24px}
.catalog-heading h2{font-size:26px;font-weight:650;letter-spacing:-.02em;margin:0}
.catalog-search{display:flex;align-items:center;gap:12px;font-size:14px}
.catalog-search input{background:var(--vp-c-bg-alt);color:var(--vp-c-text-1);border:1px solid var(--vp-c-divider);border-radius:8px;padding:9px 12px;width:min(260px,45vw)}
.catalog-search input:focus-visible,a:focus-visible{outline:2px solid var(--vp-c-brand-1);outline-offset:3px}
.catalog-group{margin:24px 0 30px}
.catalog-group h3{font-size:16px;font-weight:600;margin-bottom:12px;color:var(--vp-c-text-2)}
.catalog-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px}
.catalog-project{padding:22px 24px;background:var(--vp-c-bg-soft);border:1px solid var(--vp-c-divider);border-radius:12px;display:flex;flex-direction:column;min-height:148px}
.catalog-project h4{margin:0;font-size:18px;font-weight:600;color:var(--vp-c-text-1)}
.catalog-project p{margin:8px 0 18px;color:var(--vp-c-text-2);font-size:14px;line-height:1.65;flex:1}
.catalog-links{display:flex;gap:18px;font-size:14px;color:var(--vp-c-brand-1);font-weight:600}
.catalog-project a:hover{text-decoration:underline}
@media(max-width:767px){.project-catalog{padding:10px 24px 40px}.catalog-heading{align-items:flex-start;flex-direction:column}.catalog-search{width:100%;align-items:flex-start;flex-direction:column}.catalog-search input{width:100%}.catalog-grid{grid-template-columns:1fr}}
@media(min-width:768px) and (max-width:1279px){.project-catalog{padding-left:48px;padding-right:48px}}
</style>
