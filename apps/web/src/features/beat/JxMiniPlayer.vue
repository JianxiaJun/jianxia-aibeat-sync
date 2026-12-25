<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
const params = new URLSearchParams(window.location.search)
const src = ref(params.get('src') || ''); const title = ref(params.get('title') || '剑侠AI卡点工具 · 小窗播放'); const pinned = ref(true); const playing = ref(false); const video = ref<HTMLVideoElement|null>(null)
function closeWindow(){ window.jxDesktop?.closeMiniPlayer?.() ?? window.close() }
async function togglePin(){ const next=await window.jxDesktop?.toggleMiniTop?.(); pinned.value = next === undefined ? !pinned.value : Boolean(next) }
function onMessage(event: MessageEvent){ const p=event.data; if(p&&p.type==='jx-mini-load'){src.value=String(p.src||'');title.value=String(p.title||'剑侠AI卡点工具 · 小窗播放');playing.value=false} }
onMounted(()=>window.addEventListener('message',onMessage));onBeforeUnmount(()=>window.removeEventListener('message',onMessage))
</script>
<template>
<div class="jx-mini-shell"><header><div class="jx-mini-drag"><span class="jx-mini-dot"></span><b>{{title}}</b></div><button type="button" class="jx-mini-pin" :class="{'is-active':pinned}" :title="pinned?'取消置顶':'保持置顶'" @click="togglePin">{{pinned?'已置顶':'置顶'}}</button><button type="button" class="jx-mini-close" title="关闭小窗" aria-label="关闭小窗" @click="closeWindow">×</button></header><div class="jx-mini-stage"><video ref="video" :src="src" controls autoplay playsinline preload="metadata" @play="playing=true" @pause="playing=false"></video></div><footer><span :class="{'is-playing':playing}">{{playing?'正在播放':'已暂停'}}</span><small>独立悬浮小窗 · 最小化主窗口后仍可继续观看</small></footer></div>
</template>
<style>
html[data-mini-player="1"],html[data-mini-player="1"] body,html[data-mini-player="1"] #app{margin:0;width:100%;height:100%;overflow:hidden;background:#080b12}
.jx-mini-shell{width:100vw;height:100vh;display:flex;flex-direction:column;background:#080b12;color:#e8efff;font-family:"Microsoft YaHei UI","Segoe UI",sans-serif;border:1px solid rgba(116,153,255,.38);box-sizing:border-box;user-select:none}
.jx-mini-shell header{height:38px;flex:none;display:flex;align-items:center;gap:5px;padding:0 7px 0 10px;background:linear-gradient(180deg,#182138,#101624);border-bottom:1px solid rgba(120,148,210,.2)}
.jx-mini-drag{flex:1;min-width:0;display:flex;align-items:center;gap:7px;-webkit-app-region:drag;height:100%}.jx-mini-dot{width:8px;height:8px;border-radius:50%;background:#5d9aff;box-shadow:0 0 8px #4f8cff;flex:none}.jx-mini-drag b{font-size:11px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.jx-mini-shell header button{-webkit-app-region:no-drag;height:25px;border-radius:6px;border:1px solid rgba(130,158,220,.2);background:rgba(33,45,72,.8);color:#b9c9e6;font-size:9px;cursor:pointer}.jx-mini-pin{padding:0 8px}.jx-mini-pin.is-active{color:#9fc2ff;border-color:rgba(90,143,255,.5);background:rgba(68,112,230,.24)}.jx-mini-close{width:27px;font-size:17px!important;line-height:1}.jx-mini-close:hover{background:#c94452!important;color:#fff!important}
.jx-mini-stage{flex:1;min-height:0;background:#000;display:grid;place-items:center;overflow:hidden}.jx-mini-stage video{display:block;width:100%;height:100%;object-fit:contain;background:#000}
.jx-mini-shell footer{height:26px;flex:none;display:flex;align-items:center;gap:8px;padding:0 9px;background:#0e1422;border-top:1px solid rgba(110,140,210,.16);color:#8fa1c2;font-size:8px}.jx-mini-shell footer span{display:flex;align-items:center;gap:4px;white-space:nowrap}.jx-mini-shell footer span::before{content:"";width:6px;height:6px;border-radius:50%;background:#60718e}.jx-mini-shell footer span.is-playing{color:#8fb8ff}.jx-mini-shell footer span.is-playing::before{background:#50a0ff;box-shadow:0 0 6px #4c96ff}.jx-mini-shell footer small{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
</style>
