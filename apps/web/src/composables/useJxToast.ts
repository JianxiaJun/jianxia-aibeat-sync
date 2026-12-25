import { reactive } from 'vue'

export const jxToastState = reactive({
  visible: false,
  text: '',
  success: false,
})

let timer = 0

export function showToast(text: string, options: { success?: boolean; duration?: number } = {}) {
  window.clearTimeout(timer)
  jxToastState.text = text
  jxToastState.success = Boolean(options.success)
  jxToastState.visible = true
  timer = window.setTimeout(() => {
    jxToastState.visible = false
  }, options.duration ?? 3000)
}
