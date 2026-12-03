import { defineConfig } from 'vitepress'
import { execFileSync } from 'node:child_process'
import { writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../../', import.meta.url))
const selectionArgs = process.env.DOCS_SELECTION ? ['--selection', process.env.DOCS_SELECTION] : []
const publication = JSON.parse(execFileSync('python3', [join(root, 'scripts/publication.py'), ...selectionArgs], { cwd: root, encoding: 'utf8' }))

export default defineConfig({
  title: 'CyberNova Docs',
  description: 'CyberNova 项目文档中心 / Project documentation',
  cleanUrls: true,
  lastUpdated: false,
  vite: { define: { __DOCS_PUBLICATION__: JSON.stringify(publication) } },
  async buildEnd(config) {
    await writeFile(join(config.outDir, 'catalog-selection.json'), JSON.stringify(publication, null, 2) + '\n', 'utf8')
  },
  head: [['link', { rel: 'license', href: '/licenses/CC-BY-SA-4.0.txt' }]],
  locales: {
    root: {
      label: '简体中文', lang: 'zh-CN',
      themeConfig: {
        nav: [{text: '文档中心',link:'/'},{text:'项目门户',link:'https://cbnv.me/'},{text:'许可与来源',link:'/licenses/',target:'_self'}],
      },
    },
    en: {
      label: 'English', lang: 'en-US', link: '/en/',
      themeConfig: {
        nav: [{text:'Documentation',link:'/en/'},{text:'Project portal',link:'https://cbnv.me/'},{text:'Licensing',link:'/licenses/',target:'_self'}],
      },
    },
  },
  themeConfig: {
    siteTitle: 'CyberNova Docs',
    search: { provider: 'local' },
    socialLinks: [{icon:'github',link:'https://github.com/CyberNova2333/cybernova-docs'}],
    footer: { message: 'CC BY-SA 4.0 · MIT · Original third-party licenses preserved.', copyright: 'Copyright © 2026 CyberNova and respective rights holders' },
  },
})
