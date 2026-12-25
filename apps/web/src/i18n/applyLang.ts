import { EN } from './en'

export type JxLang = 'zh-CN' | 'en'

const STORAGE_KEY = 'jianxia.preferences.v1'
const KEEP = new Set([
  '剑侠AI卡点工具',
  '剑侠君',
  '剑侠AI工具站',
  '剑侠AI工具站 · jianxiaym.com',
  '剑',
  '剑侠AI品牌标识',
  '剑',
])
const originals = new WeakMap<Text, string>()
const attrStore = { title: 'i18nTitle', 'aria-label': 'i18nAria', placeholder: 'i18nPlaceholder', alt: 'i18nAlt' } as const

let current: JxLang = 'zh-CN'
let observer: MutationObserver | null = null
let scheduled = 0
let applying = false

export function readStoredLang(): JxLang {
  try {
    const raw = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || '{}') as { lang?: string }
    return raw.lang === 'en' ? 'en' : 'zh-CN'
  } catch {
    return 'zh-CN'
  }
}

function looksLikeUserContent(text: string) {
  if (/^[a-zA-Z]:\\/.test(text) || text.includes('\\data\\') || text.includes('/data/')) return true
  if (/\.(mp4|mov|mkv|webm|mp3|wav|flac|m4a|aac|ogg|png|jpe?g|webp|gif)$/i.test(text)) return true
  return false
}

function translatePattern(text: string): string | null {
  const rules: Array<[RegExp, (...parts: string[]) => string]> = [
    [/^(\d+)\s*个文件$/, n => `${n} files`],
    [/^(\d+)\s*个素材$/, n => `${n} assets`],
    [/^(\d+)\s*个视频$/, n => `${n} videos`],
    [/^(\d+)\s*个$/, n => n],
    [/^(\d+)\s*切点$/, n => `${n} cuts`],
    [/^(\d+)\s*项$/, n => `${n} items`],
    [/^(\d+)\s*槽$/, n => `${n} slots`],
    [/^(\d+)\s*种$/, n => `${n} types`],
    [/^(\d+)\s*个提示$/, n => `${n} tips`],
    [/^(\d+)份$/, n => `${n} ${n === '1' ? 'copy' : 'copies'}`],
    [/^(\d+)\s*帧$/, n => `${n} frames`],
    [/^(\d+)帧$/, n => `${n} frames`],
    [/^第(\d+)槽 · (\d+)帧$/, (n, frames) => `Slot ${n} · ${frames} frames`],
    [/^轨道起\s*(\d+)帧$/, n => `Track start ${n} frames`],
    [/^(\d+)帧 · 轨道起(\d+) · (.+)$/, (frames, start, kind) => `${frames} frames · track ${start} · ${EN[kind] || kind}`],
    [/^拖动调整第(\d+)与第(\d+)槽边界$/, (a, b) => `Drag to adjust the boundary between slots ${a} and ${b}`],
    [/^(\d+)\s*\/\s*(\d+)\s*已选$/, (a, b) => `${a} / ${b} selected`],
    [/^\/\s*3\s*已选$/, () => '/ 3 selected'],
    [/^删除已选\s*(\d+)\s*条记录$/, n => `Delete ${n} selected records`],
    [/^已选\s*(\d+)\s*项：音乐\s*(\d+)\s*·\s*视频\s*(\d+)\s*·\s*图片\s*(\d+)$/, (all, audio, video, image) => `${all} selected: audio ${audio} · video ${video} · image ${image}`],
    [/^已选\s*(\d+)\s*槽 · 锁定\s*(\d+)$/, (slots, locked) => `${slots} slots selected · ${locked} locked`],
    [/^默认素材库 · (\d+) 个素材$/, n => `Default library · ${n} assets`],
    [/^全部模式 · (\d+) 条$/, n => `All modes · ${n}`],
    [/^(卡点成片|模板卡点|镜头分割|人声分离|画幅重构|音频工具箱) · (\d+) 条$/, (label, n) => `${EN[label] || label} · ${n}`],
    [/^筛选(.+)，(\d+) 条$/, (label, n) => `Filter ${EN[label] || label}, ${n}`],
    [/^(\d+)\s*\/\s*(\d+)\s*MB 可用$/, (a, b) => `${a} / ${b} MB free`],
    [/^(图片|视频|音乐) · (.+)$/, (kind, rest) => `${EN[kind] || kind} · ${rest}`],
    [/^拖动调整参数栏宽度（(\d+)px）· 双击恢复默认$/, n => `Drag to resize the parameter rail (${n}px) · double-click to reset`],
    [/^第\s*(\d+)\s*步\s*\/\s*共\s*(\d+)\s*步$/, (a, b) => `Step ${a} / ${b}`],
    [/^扫描到\s*(\d+)\s*个文件 · 外部识别目录\s*(\d+)\s*个$/, (files, dirs) => `Scanned ${files} files · ${dirs} external folders`],
    [/^已释放\s*(.+)$/, size => `Freed ${size}`],
    [/^诊断包已导出：(.+)$/, path => `Diagnostics exported: ${path}`],
    [/^当前默认：\s*(\d+)\s*FPS。$/, n => `Current default: ${n} FPS.`],
    [/^当前选择：(\d+)%$/, n => `Current choice: ${n}%`],
    [/^显存已用\s*(.+)$/, rest => `VRAM used ${rest}`],
    [/^本地持久化 · 最近\s*(\d+)\s*条 · 当前显示\s*(\d+)\s*条$/, (a, b) => `Saved locally · latest ${a} · showing ${b}`],
    [/^(\d+)\s*个入池$/, n => `${n} in pool`],
    [/^(\d+)\s*\/\s*(\d+)\s*已绑定$/, (a, b) => `${a} / ${b} bound`],
    [/^固定9:16 · 30FPS · (\d+)帧 · (.+)秒$/, (frames, seconds) => `Fixed 9:16 · 30FPS · ${frames} frames · ${seconds}s`],
    [/^(.+) · (\d+)槽$/, (name, slots) => `${translatePieces(name)} · ${slots} slots`],
    [/^智能阈值 · (.+)$/, value => `Smart threshold · ${value}`],
    [/^当前：(.+)$/, value => `Current: ${translatePieces(value)}`],
    [/^第(\d+)帧$/, n => `frame ${n}`],
    [/^(.+) · 第(\d+)帧$/, (head, n) => `${head} · frame ${n}`],
    [/^(\d+) 种处理模式 · (.+)$/, (n, formats) => `${n} processing modes · ${formats}`],
    [/^Demucs htdemucs · 双轨输出 · (.+)$/, rest => `Demucs htdemucs · dual-track output · ${rest}`],
    [/^随机点缀(\d+)%$/, n => `${n}% random accents`],
    [/^(\d+) 个镜头$/, n => `${n} shots`],
    [/^光效 (.+)$/, name => `Light effects ${EN[name] || name}`],
    [/^(模糊背景|三联同步|三联同步重复|三片分屏|纯黑留边|经典智能|强鼓点|极速脉冲|慢摇氛围|自定义|画幅重构|模板卡点|镜头分割|人声分离|音频工具箱|卡点创作) · (.+)$/, (label, rest) => `${EN[label] || label} · ${translatePieces(rest)}`],
    [/^已加入队列 · (.+) · 共 (\d+) 个进行中$/, (title, n) => `Queued · ${title} · ${n} in progress`],
    [/^已删除 (\d+) 条任务记录$/, n => `Deleted ${n} task records`],
    [/^(\d+) 条运行中的任务未删除$/, n => `${n} running tasks were kept`],
    [/^成片已生成 · (\d+) 个镜头 · (.+) 秒$/, (n, seconds) => `Video ready · ${n} shots · ${seconds}s`],
    [/^已导入 (\d+) 个视频$/, n => `Imported ${n} videos`],
    [/^已从目录读取 (\d+) 个视频，仅当前模式可用$/, n => `Loaded ${n} videos from the folder for this mode only`],
    [/^已从目录读取 (\d+) 个视频，最多载入前12个，仅当前模式可用$/, n => `Loaded ${n} videos from the folder, first 12 only, for this mode`],
    [/^已从目录读取 (\d+) 个图片／视频，仅当前模式可用$/, n => `Loaded ${n} images/videos from the folder for this mode only`],
    [/^已指定到 (\d+) 个槽位$/, n => `Assigned to ${n} slots`],
    [/^(\d+) 个排队，(\d+) 个运行中$/, (queued, running) => `${queued} queued, ${running} running`],
    [/^(.+) · 约 (\d+) 个提示$/, (label, n) => `${translateText(label, 'en')} · about ${n} tips`],
    [/^(\d+)\s*秒$/, n => `${n}s`],
    [/^(.+) · (\d+) 秒 · (\d+) 个镜头 · 渲染 (.+) 秒$/, (size, duration, shots, render) => `${size} · ${duration}s · ${shots} shots · rendered ${render}s`],
    [/^(.+) · (.+) 秒 · 实际 (.+) 秒$/, (head, duration, actual) => `${translatePieces(head)} · ${duration}s · actual ${actual}s`],
    [/^(.+) · (\d+) 个镜头 · (.+)$/, (head, shots, rest) => `${translatePieces(head)} · ${shots} shots · ${translatePieces(rest)}`],
  ]
  for (const [pattern, render] of rules) {
    const match = text.match(pattern)
    if (match) return render(...match.slice(1))
  }
  return null
}

function translatePieces(text: string): string {
  return text.split(' · ').map(part => {
    const trim = part.trim()
    return EN[trim] || translatePattern(trim) || part
  }).join(' · ')
}

export function translateText(source: string, lang: JxLang = current): string {
  if (lang !== 'en') return source
  const trim = source.trim()
  if (!trim || KEEP.has(trim) || looksLikeUserContent(trim)) return source
  const mapped = EN[trim] || translatePattern(trim)
  if (!mapped || mapped === trim) return source
  return source.replace(trim, mapped)
}

function paintText(node: Text) {
  const currentValue = node.nodeValue || ''
  if (!currentValue.trim()) return
  const parent = node.parentElement
  if (!parent || parent.closest('script, style, code, kbd, .path')) return
  if (current === 'en') {
    const translatedCurrent = translateText(currentValue, 'en')
    if (translatedCurrent !== currentValue) {
      originals.set(node, currentValue)
      node.nodeValue = translatedCurrent
      return
    }
    const saved = originals.get(node)
    if (saved && currentValue !== saved && currentValue !== translateText(saved, 'en')) originals.delete(node)
    return
  }
  const source = originals.get(node)
  if (!source || currentValue === source) return
  if (currentValue === translateText(source, 'en')) node.nodeValue = source
}

function paintAttributes(root: ParentNode) {
  root.querySelectorAll?.('[title], [aria-label], [placeholder], [alt]').forEach(element => {
    const el = element as HTMLElement
    ;(Object.keys(attrStore) as Array<keyof typeof attrStore>).forEach(attr => {
      const value = el.getAttribute(attr)
      if (!value) return
      const key = attrStore[attr]
      if (current === 'en') {
        const translatedCurrent = translateText(value, 'en')
        if (translatedCurrent !== value) {
          el.dataset[key] = value
          el.setAttribute(attr, translatedCurrent)
          return
        }
        const saved = el.dataset[key]
        if (saved && value !== saved && value !== translateText(saved, 'en')) delete el.dataset[key]
        return
      }
      const source = el.dataset[key]
      if (source && value !== source && value === translateText(source, 'en')) el.setAttribute(attr, source)
    })
  })
}

export function applyLang(lang: JxLang = readStoredLang()) {
  if (typeof document === 'undefined' || applying) return
  applying = true
  current = lang === 'en' ? 'en' : 'zh-CN'
  try {
    document.documentElement.lang = current
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
    let node: Node | null
    while ((node = walker.nextNode())) paintText(node as Text)
    paintAttributes(document)
  } finally {
    applying = false
  }
}

function scheduleApply() {
  if (scheduled) return
  // setTimeout keeps translating after Vue updates even when the desktop window is hidden and animation frames pause.
  scheduled = window.setTimeout(() => {
    scheduled = 0
    applyLang(current)
  }, 0)
}

export function startLangRuntime() {
  if (typeof window === 'undefined' || observer) return
  current = readStoredLang()
  const boot = () => {
    applyLang(current)
    observer = new MutationObserver(() => {
      if (!applying) scheduleApply()
    })
    observer.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['title', 'aria-label', 'placeholder', 'alt'] })
  }
  if (document.body) boot()
  else window.addEventListener('DOMContentLoaded', boot, { once: true })
}

export function setRuntimeLang(lang: JxLang) {
  current = lang === 'en' ? 'en' : 'zh-CN'
  applyLang(current)
}
