import { ref } from 'vue'
import { jxApi, type AudioAsset, type LibraryAsset } from '@/api/jxClient'

/** All feature workspaces read their materials from the folder-backed My Assets library. */
export function useJxLibrary() {
  const audio = ref<LibraryAsset[]>([])
  const videos = ref<LibraryAsset[]>([])
  const images = ref<LibraryAsset[]>([])
  const loading = ref(false)

  async function refresh() {
    loading.value = true
    try {
      const scan = await jxApi.libraryItems()
      audio.value = scan.items.filter(item => item.kind === 'audio')
      videos.value = scan.items.filter(item => item.kind === 'video')
      images.value = scan.items.filter(item => item.kind === 'image')
    } finally {
      loading.value = false
    }
  }

  async function uploadAudio(file: File): Promise<AudioAsset | null> {
    const response = await jxApi.uploadLibraryFiles([file])
    const asset = response.imported.find(item => item.kind === 'audio') as AudioAsset | undefined
    if (!asset) throw new Error(response.rejected[0]?.reason || '音频导入失败')
    await refresh()
    return asset
  }

  async function uploadVideos(files: File[]): Promise<number> {
    const response = await jxApi.uploadLibraryFiles(files)
    await refresh()
    return response.imported.filter(i => i.kind === 'video').length
  }

  return { audio, videos, images, loading, refresh, uploadAudio, uploadVideos }
}
