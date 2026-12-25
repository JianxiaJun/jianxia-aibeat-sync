import { useJxPreferencesStore } from '@/stores/useJxPreferencesStore'

/** Applies the operator's completion preferences uniformly to every module. */
export function useJxCompletion() {
  const prefs = useJxPreferencesStore()

  async function openOutputs() {
    try {
      if (window.jxDesktop?.openOutputs) await window.jxDesktop.openOutputs()
      else await fetch('/api/v1/system/open-outputs', { method: 'POST' })
    } catch {
      // The result toast still tells the operator where the files were saved.
    }
  }

  async function complete(title: string, body: string) {
    if (prefs.notifications && window.jxDesktop?.notify) {
      try { await window.jxDesktop.notify({ title, body }) } catch { /* notification is optional */ }
    }
    if (prefs.autoOpenOutputs) await openOutputs()
    const text = `${title}\n${body}`
    if (prefs.copyResult) {
      try {
        if (window.jxDesktop?.copyText) window.jxDesktop.copyText(text)
        else if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(text)
        else { const area=document.createElement('textarea'); area.value=text; area.style.position='fixed'; area.style.opacity='0'; document.body.appendChild(area); area.select(); document.execCommand('copy'); area.remove() }
      } catch { /* clipboard permission is optional */ }
    }
    if (prefs.completionSound) {
      try {
        const AudioCtor = window.AudioContext || (window as any).webkitAudioContext
        const ctx = new AudioCtor(); const gain = ctx.createGain(); const osc = ctx.createOscillator()
        osc.type = 'sine'; osc.frequency.setValueAtTime(660, ctx.currentTime); osc.frequency.exponentialRampToValueAtTime(990, ctx.currentTime + 0.16)
        gain.gain.setValueAtTime(0.0001, ctx.currentTime); gain.gain.exponentialRampToValueAtTime(0.12, ctx.currentTime + 0.025); gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.34)
        osc.connect(gain); gain.connect(ctx.destination); osc.start(); osc.stop(ctx.currentTime + 0.36); osc.onended = () => ctx.close().catch(() => undefined)
      } catch { /* audio output is optional */ }
    }
  }

  return { complete, openOutputs }
}
