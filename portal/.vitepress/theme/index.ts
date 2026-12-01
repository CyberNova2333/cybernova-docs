// Adapted from the shared PageHaven documentation theme; retain original license.
import DefaultTheme from 'vitepress/theme'
import type { Theme } from 'vitepress'
import Layout from './Layout.vue'
import Catalog from './Catalog.vue'
import { checkAndApplyLanguageRedirect, setupLanguageSwitcherListener } from './i18n'
import './style.css'
const theme: Theme = {
  extends: DefaultTheme, Layout,
  enhanceApp({app, router, siteData}) {
    app.component('ProjectCatalog', Catalog)
    if (typeof window === 'undefined') return
    setupLanguageSwitcherListener()
    checkAndApplyLanguageRedirect(siteData.value?.base || '/')
    void import('./toggle').then(({setupAppearanceToggle}) => setupAppearanceToggle()).catch(() => undefined)
    void Promise.all([import('./vendor/animejs/anime.esm.min.js'), import('./motion')])
      .then(([anime, {setupDocsMotion}]) => setupDocsMotion(router, anime)).catch(() => undefined)
  },
}
export default theme
