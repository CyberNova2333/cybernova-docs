import { defineConfig } from 'vitepress'

export default defineConfig({
  title: 'CyberNova Docs',
  description: 'CyberNova 项目文档中心 / Project documentation',
  cleanUrls: true,
  lastUpdated: false,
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
