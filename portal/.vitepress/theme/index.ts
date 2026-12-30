// Adapted from the shared PageHaven documentation theme; retain original license.
import DefaultTheme from 'vitepress/theme'
import type { Theme } from 'vitepress'
import Layout from './Layout.vue'
import Catalog from './Catalog.vue'
import './style.css'

// Toggle, motion, and language helpers mount inside Layout.vue onMounted() so
// they never mutate #app DOM before Vue 3 SSR hydration finishes.
const theme: Theme = {
  extends: DefaultTheme,
  Layout,
  enhanceApp({ app }) {
    app.component('ProjectCatalog', Catalog)
  },
}
export default theme
