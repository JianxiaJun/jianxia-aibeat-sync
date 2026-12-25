import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { startLangRuntime } from './i18n/applyLang'
import './styles/jx-ui.css'
import './styles/jx-modules.css'
import './styles/jx-v034-workbench.css'
import './styles/jx-v035-shell.css'
import './styles/jx-v035-production.css'
import './styles/jx-v035-reframe.css'

if (new URLSearchParams(window.location.search).has('mini_player')) {
  document.documentElement.dataset.miniPlayer = '1'
  import('./features/beat/JxMiniPlayer.vue').then(({ default: MiniPlayer }) => {
    createApp(MiniPlayer).mount('#app')
    startLangRuntime()
  })
} else {
  createApp(App).use(createPinia()).mount('#app')
  startLangRuntime()
}
