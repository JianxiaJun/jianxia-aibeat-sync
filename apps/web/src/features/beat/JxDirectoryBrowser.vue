<script setup lang="ts">
import { ref, watch } from 'vue'
import { jxApi } from '@/api/jxClient'
import { showToast } from '@/composables/useJxToast'
const props = defineProps<{ modelValue: boolean; kind: 'image' | 'video' | 'audio' | 'mixed' }>()
const emit = defineEmits<{ (e: 'update:modelValue', value: boolean): void; (e: 'selected', payload: any): void }>()
const data = ref<any>(null); const loading = ref(false); const confirming = ref(false)
const size = (n: number) => n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`
const close = () => { if (!loading.value && !confirming.value) emit('update:modelValue', false) }
async function browse(path: string | null = null) { loading.value = true; try { data.value = await jxApi.browseDirectory(path, props.kind) } catch (e) { showToast(e instanceof Error ? e.message : String(e), { duration: 4500 }) } finally { loading.value = false } }
watch(() => props.modelValue, visible => { if (visible) { data.value = null; browse() } }, { immediate: true })
async function confirm() {
  if (!data.value?.path || loading.value || confirming.value) return
  confirming.value = true; const path = data.value.path
  try {
    if (props.kind === 'audio') { const r = await jxApi.scanAudioDirectory(path); emit('selected', { path, kind: 'audio', items: r.items, count: r.count }) }
    else { const r = await jxApi.scanFolder(path); emit('selected', { path, kind: props.kind, items: r.items, count: r.items.length }) }
    emit('update:modelValue', false)
  } catch (e) { showToast(e instanceof Error ? e.message : String(e), { duration: 5000 }) } finally { confirming.value = false }
}
</script>
<template>
<Teleport to="body"><Transition name="jx-drawer"><div v-if="modelValue" class="jx-dirbrowser-backdrop" @click.self="close"><section class="jx-dirbrowser" role="dialog" aria-modal="true" aria-label="选择素材文件夹">
<header><div class="jx-dirbrowser-title"><span><svg class="jx-ic"><use :href="kind==='audio'?'#i-music':'#i-folder'"/></svg></span><div><h3>{{kind==='audio'?'选择音乐文件夹':kind==='video'?'选择视频文件夹':kind==='image'?'选择图片文件夹':'选择图片／视频文件夹'}}</h3><p>文件夹和支持的素材文件会同时显示；仅读取当前文件夹顶层内容，目录临时素材不进入我的素材。</p></div></div><button type="button" class="jx-dirbrowser-close" aria-label="关闭文件夹选择" :disabled="loading" @click="close">×</button></header>
<div class="jx-dirbrowser-roots"><button v-for="root in data?.roots||[]" :key="root.path" type="button" :title="root.path" :class="{ 'is-active':data?.path===root.path }" @click="browse(root.path)"><svg class="jx-ic"><use href="#i-folder"/></svg>{{root.name}}</button></div>
<div class="jx-dirbrowser-path"><button type="button" title="上一级文件夹" :disabled="loading||!data?.parent" @click="browse(data.parent)">↑ 上一级</button><div><svg class="jx-ic"><use href="#i-folder"/></svg><span>{{data?.path||'正在读取…'}}</span></div></div>
<div class="jx-dirbrowser-body"><div v-if="loading" class="jx-dirbrowser-loading"><svg class="jx-ic jx-spin-ic"><use href="#i-loader"/></svg>正在读取文件夹内容…</div><template v-else-if="data"><div v-if="data.directories.length" class="jx-dirbrowser-section"><b>子文件夹 <small>{{data.directories.length}}</small></b><div class="jx-dirbrowser-list"><button v-for="d in data.directories" :key="d.path" type="button" class="jx-dirbrowser-dir" :title="d.path" @click="browse(d.path)"><span><svg class="jx-ic"><use href="#i-folder"/></svg></span><b>{{d.name}}</b><i>进入 ›</i></button></div></div><div v-if="data.files.length" class="jx-dirbrowser-section"><b>支持的素材文件 <small>{{data.files.length}}</small></b><div class="jx-dirbrowser-list is-files"><div v-for="f in data.files" :key="f.path" class="jx-dirbrowser-file" :title="f.path"><span :class="'is-'+f.kind"><svg class="jx-ic"><use :href="f.kind==='audio'?'#i-music':f.kind==='video'?'#i-film':'#i-image'"/></svg></span><b>{{f.name}}</b><small>{{size(f.size)}}</small></div></div></div><div v-if="!data.directories.length&&!data.files.length" class="jx-dirbrowser-empty"><svg class="jx-ic"><use href="#i-folder"/></svg><b>当前文件夹里没有子文件夹或支持的素材</b><small>点击「上一级」或快捷位置继续查找；目录素材只供当前模式使用。</small></div></template></div>
<footer><div><span>将读取：</span><b :title="data?.path">{{data?.path||'—'}}</b></div><button type="button" class="jx-dirbrowser-cancel" :disabled="loading||confirming" @click="close">取消</button><button type="button" class="jx-dirbrowser-confirm" :disabled="loading||confirming||!data?.path" @click="confirm">{{confirming?'读取中…':'选择当前文件夹并读取'}}</button></footer>
</section></div></Transition></Teleport>
</template>
