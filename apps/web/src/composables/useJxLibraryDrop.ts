import { onBeforeUnmount, ref } from 'vue'
import { jxApi, type LibraryAsset } from '@/api/jxClient'
import { useJxLibrary } from '@/composables/useJxLibrary'
import { showToast } from '@/composables/useJxToast'

/** Drop files onto a mode preview: classify into My Assets, then let the mode auto-fill with the imported assets. */
export function useJxLibraryDrop(kinds: Array<'audio'|'image'|'video'>, accept: (assets: LibraryAsset[]) => void | Promise<void>) {
  const library = useJxLibrary()
  const dropActive = ref(false)
  const uploading = ref(false)
  let depth = 0
  function enter() { depth++; dropActive.value = true }
  function leave() { depth = Math.max(0, depth - 1); if (!depth) dropActive.value = false }
  async function drop(event: DragEvent) {
    depth = 0; dropActive.value = false
    if (uploading.value) return
    const files = Array.from(event.dataTransfer?.files || [])
    if (!files.length) return
    uploading.value = true
    try {
      const response = await jxApi.uploadLibraryFiles(files)
      const imported = response.imported || []
      const accepted = imported.filter(a => kinds.includes(a.kind as 'audio'|'image'|'video'))
      const rejected = response.rejected || []
      await library.refresh()
      if (accepted.length) await accept(accepted)
      if (rejected.length && !accepted.length) showToast(`没有可用的${kinds.includes('audio') ? '音频' : '视频'}：${rejected[0]?.reason || '文件格式不支持'}`, { duration: 4800 })
      else if (rejected.length) showToast(`已导入${accepted.length}个，忽略${rejected.length}个不支持的文件`, { success: true, duration: 3800 })
    } catch (exc) { showToast(`拖入导入失败：${exc instanceof Error ? exc.message : String(exc)}`, { duration: 5000 }) }
    finally { uploading.value = false }
  }
  onBeforeUnmount(() => { dropActive.value = false })
  return { dropActive, dropUploading: uploading, dropEnter: enter, dropLeave: leave, dropFiles: drop }
}
