import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { jxApi, type JobView, type RenderRequest, type TemplateRenderRequest } from '@/api/jxClient'
import { showToast } from '@/composables/useJxToast'
import { useJxCompletion } from '@/composables/useJxCompletion'

const sleep = (ms: number) => new Promise<void>(resolve => window.setTimeout(resolve, ms))

export const useJxJobStore = defineStore('jx-job', () => {
  const completion = useJxCompletion()
  const job = ref<JobView | null>(null)
  const result = ref<JobView['result']>(null)
  const error = ref<string | null>(null)
  const history = ref<JobView[]>([])
  const historyLoading = ref(false)
  const cancelRequested = ref(false)
  const activeQueue = ref<JobView[]>([])
  const liveJobs = ref<Record<string, JobView>>({})
  const queuedCount = computed(() => activeQueue.value.filter(j => j.status === 'queued').length)
  const runningCount = computed(() => activeQueue.value.filter(j => j.status === 'running').length)
  const trackedQueue = new Map<string, { title: string }>()
  let queueTimer: number | null = null
  let queuePollInFlight = false
  let queueSummary = { succeeded: 0, failed: 0, cancelled: 0, error: '' }

  const rendering = computed(() => job.value?.status === 'queued' || job.value?.status === 'running')
  const progress = computed(() => (rendering.value ? Math.max(0, Math.min(100, job.value?.progress ?? 0)) : 0))
  const stage = computed(() => job.value?.stage ?? '')
  const message = computed(() => job.value?.message ?? '')

  function clearResult() {
    if (rendering.value) return
    result.value = null
    error.value = null
    cancelRequested.value = false
    if (job.value?.status === 'succeeded') job.value = null
  }

  function adoptResult(source: JobView): boolean {
    if (rendering.value || source.status !== 'succeeded' || !source.result) return false
    job.value = source
    result.value = source.result
    error.value = null
    cancelRequested.value = false
    return true
  }

  function rememberJob(view: JobView | null | undefined) {
    if (!view?.id) return
    liveJobs.value = { ...liveJobs.value, [view.id]: view }
  }

  function followJob(view: JobView) {
    rememberJob(view)
    trackedQueue.set(view.id, { title: view.task_title || view.id })
    scheduleQueuePoll(220)
  }

  function syncBeatJob(queueItems: JobView[]) {
    const active = queueItems.find(item => item.kind === 'render' && item.status === 'running')
      || queueItems.find(item => item.kind === 'render' && item.status === 'queued')
    if (!active) return
    rememberJob(active)
    if (!job.value || job.value.kind === 'render' || job.value.status === 'succeeded' || job.value.status === 'failed' || job.value.status === 'cancelled') {
      job.value = active
      if (active.status === 'queued' || active.status === 'running') error.value = null
    }
  }

  async function loadHistory() {
    historyLoading.value = true
    try {
      const [response, queueResponse] = await Promise.all([jxApi.getJobs(50), jxApi.getJobQueue()])
      history.value = response.items
      activeQueue.value = queueResponse.items
      for (const item of response.items) rememberJob(item)
      for (const item of queueResponse.items) {
        rememberJob(item)
        if (item.status === 'queued' || item.status === 'running') trackedQueue.set(item.id, { title: item.task_title || item.id })
      }
      syncBeatJob(queueResponse.items)
      if (trackedQueue.size) scheduleQueuePoll(280)
    } catch {
      // History is a convenience; offline/interrupted requests never break the active project.
    } finally {
      historyLoading.value = false
    }
  }

  async function refreshQueue() {
    try { activeQueue.value = (await jxApi.getJobQueue()).items } catch { /* queue status is best-effort */ }
  }

  function scheduleQueuePoll(delay = 500) {
    if (queueTimer !== null) return
    queueTimer = window.setTimeout(() => { queueTimer = null; void pollTrackedQueue() }, delay)
  }

  async function pollTrackedQueue() {
    if (queuePollInFlight || !trackedQueue.size) return
    queuePollInFlight = true
    let finished = 0
    try {
      const queueResponse = await jxApi.getJobQueue()
      activeQueue.value = queueResponse.items
      for (const item of queueResponse.items) rememberJob(item)
      syncBeatJob(queueResponse.items)
      for (const id of [...trackedQueue.keys()]) {
        let view = queueResponse.items.find(j => j.id === id)
        if (!view) view = await jxApi.getJob(id)
        if (!view) { trackedQueue.delete(id); continue }
        rememberJob(view)
        if (view.status === 'queued' || view.status === 'running') {
          if (view.kind === 'render') job.value = view
          continue
        }
        trackedQueue.delete(id); finished++
        if (view.status === 'succeeded') {
          queueSummary.succeeded++
          if (view.kind === 'render' && view.result) { job.value = view; result.value = view.result; error.value = null; cancelRequested.value = false }
        } else if (view.status === 'cancelled') {
          queueSummary.cancelled++
          if (view.kind === 'render' && job.value?.id === view.id) { job.value = view; cancelRequested.value = false }
        } else {
          queueSummary.failed++
          if (!queueSummary.error) queueSummary.error = view.error || view.message || '渲染任务失败'
          if (view.kind === 'render' && job.value?.id === view.id) { job.value = view; error.value = view.error || view.message || '渲染任务失败'; cancelRequested.value = false }
        }
      }
      await loadHistory()
      if (trackedQueue.size) scheduleQueuePoll(650)
      else if (finished) {
        const { succeeded, failed, cancelled, error: firstError } = queueSummary
        queueSummary = { succeeded: 0, failed: 0, cancelled: 0, error: '' }
        const body = `成功 ${succeeded} 个${failed ? ` · 失败 ${failed} 个` : ''}${cancelled ? ` · 取消 ${cancelled} 个` : ''}`
        if (failed) showToast(`队列任务已结束：${body}${firstError ? ` · ${firstError}` : ''}`, { duration: 5200 })
        else if (!cancelled) showToast(`队列任务全部完成：${body}`, { success: true, duration: 4200 })
        else showToast(`队列已清空：${body}`, { duration: 3600 })
        await completion.complete('剑侠AI卡点工具 · 队列任务已结束', body)
      }
    } catch {
      if (trackedQueue.size) scheduleQueuePoll(1200)
    } finally { queuePollInFlight = false }
  }

  async function enqueueRenderBatch(payloads: RenderRequest[]): Promise<JobView[]> {
    try {
      const queued = payloads.length === 1 ? [await jxApi.createRender(payloads[0])] : (await jxApi.createRenderBatch(payloads)).items
      for (const item of queued) followJob(item)
      const ids = new Set(queued.map(j => j.id))
      activeQueue.value = [...activeQueue.value.filter(j => !ids.has(j.id)), ...queued]
      syncBeatJob(activeQueue.value)
      if (queued[0]) job.value = queued.find(item => item.status === 'running') || queued[0]
      await loadHistory()
      showToast(`已加入队列 · ${queued.length > 1 ? `${queued.length} 份同配置任务` : (queued[0].task_title || '卡点成片')} · 共 ${activeQueue.value.length} 个进行中`, { success: true, duration: 3200 })
      return queued
    } catch (exc) {
      showToast(`加入队列失败：${exc instanceof Error ? exc.message : String(exc)}`, { duration: 5000 })
      return []
    }
  }

  async function enqueueRender(payload: RenderRequest): Promise<JobView | null> { return (await enqueueRenderBatch([payload]))[0] || null }

  async function enqueueTemplate(payload: TemplateRenderRequest): Promise<JobView | null> {
    try {
      const queued = await jxApi.renderTemplate(payload)
      followJob(queued)
      activeQueue.value = [...activeQueue.value.filter(j => j.id !== queued.id), queued]
      await loadHistory()
      showToast(`已加入队列 · ${queued.task_title || '模板成片'} · 共 ${activeQueue.value.length} 个进行中`, { success: true, duration: 3200 })
      return queued
    } catch (exc) { showToast(`加入队列失败：${exc instanceof Error ? exc.message : String(exc)}`, { duration: 5000 }); return null }
  }

  async function enqueueApiJob(start: () => Promise<JobView>, fallbackTitle: string): Promise<JobView | null> {
    try {
      const queued = await start()
      followJob(queued)
      activeQueue.value = [...activeQueue.value.filter(j => j.id !== queued.id), queued]
      await loadHistory()
      showToast(`已加入队列 · ${queued.task_title || fallbackTitle} · 共 ${activeQueue.value.length} 个进行中`, { success: true, duration: 3200 })
      return queued
    } catch (exc) { showToast(`加入队列失败：${exc instanceof Error ? exc.message : String(exc)}`, { duration: 5000 }); return null }
  }

  async function retryQueueTask(jobId: string): Promise<JobView | null> {
    try {
      const queued = await jxApi.retryRenderJob(jobId)
      followJob(queued)
      activeQueue.value = [...activeQueue.value.filter(j => j.id !== queued.id), queued]
      await loadHistory()
      showToast('已按原配置重新加入队列', { success: true, duration: 2800 })
      return queued
    } catch (exc) { showToast(`重试失败：${exc instanceof Error ? exc.message : String(exc)}`, { duration: 4500 }); return null }
  }

  async function cancelQueueTask(jobId: string) {
    const target = activeQueue.value.find(j => j.id === jobId)
    try {
      const view = await jxApi.cancelJob(jobId)
      rememberJob(view)
      showToast(target?.status === 'running' ? '已请求停止当前任务' : '已取消排队任务', { duration: 2600 })
      await refreshQueue()
      await loadHistory()
      scheduleQueuePoll(350)
    } catch (exc) { showToast(exc instanceof Error ? exc.message : String(exc)) }
  }

  async function cancelRender() {
    if (!job.value || !rendering.value || cancelRequested.value) return
    cancelRequested.value = true
    try {
      const view = await jxApi.cancelJob(job.value.id)
      if (view) job.value = view
    } catch (exc) {
      cancelRequested.value = false
      showToast(exc instanceof Error ? exc.message : String(exc))
    }
  }

  async function deleteHistory(jobIds: string[]): Promise<{ deleted: string[]; skipped: string[] }> {
    const ids = Array.from(new Set(jobIds)).filter(Boolean)
    if (!ids.length) return { deleted: [], skipped: [] }
    try {
      const response = await jxApi.deleteJobs(ids)
      if (job.value && response.deleted.includes(job.value.id)) clearResult()
      await loadHistory()
      if (response.deleted.length) showToast(`已删除 ${response.deleted.length} 条任务记录`, { success: true })
      if (response.skipped.length) showToast(`${response.skipped.length} 条运行中的任务未删除`, { duration: 3600 })
      return response
    } catch (exc) {
      const message = exc instanceof Error ? exc.message : String(exc)
      showToast(`删除任务记录失败：${message}`, { duration: 4500 })
      return { deleted: [], skipped: ids }
    }
  }

  async function startRender(payload: RenderRequest): Promise<boolean> {
    if (rendering.value) return false
    error.value = null
    cancelRequested.value = false
    result.value = null
    try {
      job.value = await jxApi.createRender(payload)
      while (job.value && (job.value.status === 'queued' || job.value.status === 'running')) {
        await sleep(300)
        job.value = await jxApi.getJob(job.value.id)
      }
      if (job.value?.status === 'succeeded' && job.value.result) {
        result.value = job.value.result
        const body = `${job.value.result.width}×${job.value.result.height} · ${job.value.result.segments} 个镜头 · ${job.value.result.render_seconds.toFixed(1)} 秒`
        showToast(`成片已生成 · ${job.value.result.segments} 个镜头 · ${job.value.result.render_seconds.toFixed(1)} 秒`, { success: true, duration: 4200 })
        await completion.complete('剑侠AI卡点工具 · 成片已生成', body)
        return true
      }
      if (job.value?.status === 'cancelled') {
        error.value = null
        cancelRequested.value = false
        showToast('渲染已取消 · FFmpeg 已停止，临时文件已清理', { duration: 3600 })
        return false
      }
      error.value = job.value?.error || '渲染任务未完成'
      cancelRequested.value = false
      showToast(`渲染失败：${error.value}`, { duration: 5000 })
      return false
    } catch (exc) {
      error.value = exc instanceof Error ? exc.message : String(exc)
      cancelRequested.value = false
      showToast(`渲染失败：${error.value}`, { duration: 5000 })
      return false
    } finally {
      cancelRequested.value = false
      loadHistory()
    }
  }

  return {
    job, result, error, history, historyLoading, cancelRequested,
    rendering, progress, stage, message,
    activeQueue, queuedCount, runningCount,
    liveJobs, followJob, clearResult, adoptResult, loadHistory, refreshQueue, cancelQueueTask, retryQueueTask, cancelRender, startRender, enqueueRender, enqueueRenderBatch, enqueueTemplate, enqueueApiJob, deleteHistory,
  }
})
