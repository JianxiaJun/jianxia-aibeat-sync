import { computed, ref } from 'vue'
import { jxApi, type JobView } from '@/api/jxClient'

const sleep = (ms: number) => new Promise<void>(resolve => window.setTimeout(resolve, ms))

/** Shared polling/cancellation controller for the v0.3 feature workspaces. */
export function useJxAsyncJob<T = Record<string, unknown>>() {
  const job = ref<JobView | null>(null)
  const result = ref<T | null>(null)
  const error = ref('')
  const cancelRequested = ref(false)
  const running = computed(() => job.value?.status === 'queued' || job.value?.status === 'running')
  const progress = computed(() => (running.value ? Math.max(0, Math.min(100, job.value?.progress ?? 0)) : 0))

  async function run(start: () => Promise<JobView>): Promise<T | null> {
    if (running.value) return null
    error.value = ''
    result.value = null
    cancelRequested.value = false
    try {
      job.value = await start()
      while (job.value && (job.value.status === 'queued' || job.value.status === 'running')) {
        await sleep(350)
        job.value = await jxApi.getJob(job.value.id)
      }
      if (job.value?.status === 'succeeded' && job.value.result) {
        result.value = job.value.result as T
        return result.value
      }
      if (job.value?.status === 'cancelled') {
        error.value = ''
        return null
      }
      error.value = job.value?.error || '任务未完成'
      return null
    } catch (exc) {
      error.value = exc instanceof Error ? exc.message : String(exc)
      return null
    } finally {
      cancelRequested.value = false
    }
  }

  async function cancel() {
    if (!job.value || !running.value || cancelRequested.value) return
    cancelRequested.value = true
    try { job.value = await jxApi.cancelJob(job.value.id) } catch { cancelRequested.value = false }
  }

  return { job, result, error, running, progress, cancelRequested, run, cancel }
}
