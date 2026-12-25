import { computed, ref, watch } from 'vue'
import type { JobView } from '@/api/jxClient'
import { useJxJobStore } from '@/stores/useJxJobStore'

/** Follow one queued job so the workspace can show progress, cancel, and the finished result. */
export function useJxQueuedJob<T = Record<string, unknown>>() {
  const jobs = useJxJobStore()
  const jobId = ref('')
  const job = ref<JobView | null>(null)
  const result = ref<T | null>(null)
  const error = ref('')
  const cancelRequested = ref(false)
  const running = computed(() => job.value?.status === 'queued' || job.value?.status === 'running')
  const progress = computed(() => (running.value ? Math.max(0, Math.min(100, job.value?.progress ?? 0)) : result.value ? 100 : 0))

  watch(() => (jobId.value ? jobs.liveJobs[jobId.value] : null), view => {
    if (!view || view.id !== jobId.value) return
    job.value = view
    if (view.status === 'queued' || view.status === 'running') {
      if ((view.message || '').includes('正在取消')) cancelRequested.value = true
      return
    }
    cancelRequested.value = false
    if (view.status === 'succeeded' && view.result) {
      result.value = view.result as T
      error.value = ''
      return
    }
    if (view.status === 'cancelled') {
      error.value = ''
      return
    }
    error.value = view.error || view.message || '任务未完成'
  })

  function attach(queued: JobView | null) {
    if (!queued) return
    jobId.value = queued.id
    job.value = queued
    result.value = null
    error.value = ''
    cancelRequested.value = false
    jobs.followJob(queued)
  }

  function detach() {
    jobId.value = ''
    job.value = null
    cancelRequested.value = false
  }

  async function cancel() {
    if (!job.value || !running.value || cancelRequested.value) return
    cancelRequested.value = true
    await jobs.cancelQueueTask(job.value.id)
  }

  return { job, result, error, running, progress, cancelRequested, attach, detach, cancel }
}
