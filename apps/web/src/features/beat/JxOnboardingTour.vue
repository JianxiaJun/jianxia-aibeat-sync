<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref } from 'vue'
import { guideById, writeGuideStatus, type GuideId } from '@/onboarding/guides'
const emit = defineEmits<{(e:'finished', payload:{id:GuideId;status:'skipped'|'completed'}):void}>()
const open=ref(false), guideId=ref<GuideId>('beat'), index=ref(0), hasSpot=ref(false), cardRef=ref<HTMLElement|null>(null), nextRef=ref<HTMLButtonElement|null>(null)
const spotStyle=ref<Record<string,string>>({}), cardStyle=ref<Record<string,string>>({}); let frame=0, targetEl:Element|null=null
const guide=()=>guideById(guideId.value); const step=()=>guide().steps[index.value]
function rect(){const el=targetEl&&targetEl.isConnected?targetEl:document.querySelector(step().target);targetEl=el;if(!el)return null;const r=el.getBoundingClientRect();return r.width>=8&&r.height>=8?r:null}
function position(){if(!open.value)return;const r=rect(),c=cardRef.value;if(!r||!c){hasSpot.value=false;cardStyle.value={left:'50%',top:'50%',transform:'translate(-50%,-50%)'};return}hasSpot.value=true;const z=Number(getComputedStyle(document.documentElement).zoom)||1,pad=7*z,vw=innerWidth,vh=innerHeight,gap=15,m=12;const l=Math.max(6,r.left-pad),t=Math.max(6,r.top-pad),rr=Math.min(vw-6,r.right+pad),b=Math.min(vh-6,r.bottom+pad);spotStyle.value={left:`${l/z}px`,top:`${t/z}px`,width:`${Math.max(28,rr-l)/z}px`,height:`${Math.max(28,b-t)/z}px`};const cw=(c.offsetWidth||334)*z,ch=(c.offsetHeight||220)*z,cx=(v:number)=>Math.max(m,Math.min(vw-cw-m,v)),cy=(v:number)=>Math.max(m,Math.min(vh-ch-m,v));let x=0,y=0;if(r.left<vw*.34&&r.right+gap+cw<=vw-m){x=r.right+gap;y=cy(r.top+Math.min(r.height*.22,180))}else if(r.bottom+gap+ch<=vh-m){x=cx(r.left);y=r.bottom+gap}else if(r.top-gap-ch>=m){x=cx(r.left);y=r.top-gap-ch}else{x=cx(r.right+gap+cw<=vw-m?r.right+gap:(vw-cw)/2);y=cy(r.top)}cardStyle.value={left:`${Math.round(x/z)}px`,top:`${Math.round(y/z)}px`,transform:'none'}}
function schedule(){cancelAnimationFrame(frame);frame=requestAnimationFrame(position)}
function ensureVisible(){const r=rect();if(!r)return;if(r.top<18||r.bottom>innerHeight-18||r.left<12||r.right>innerWidth-12){targetEl?.scrollIntoView({block:'center',inline:'nearest',behavior:'smooth'});setTimeout(schedule,160);setTimeout(schedule,320)}}
function focusStep(){nextTick(()=>{ensureVisible();schedule();nextRef.value?.focus({preventScroll:true})})}
async function start(id:GuideId){guideId.value=id;index.value=0;targetEl=null;open.value=true;document.addEventListener('keydown',onKey,true);addEventListener('resize',schedule);addEventListener('scroll',schedule,true);await nextTick();requestAnimationFrame(()=>{ensureVisible();schedule();setTimeout(schedule,180);focusStep()})}
function finish(status:'skipped'|'completed',persist=true){if(!open.value)return;if(persist)writeGuideStatus(guideId.value,status);const id=guideId.value;open.value=false;cancelAnimationFrame(frame);document.removeEventListener('keydown',onKey,true);removeEventListener('resize',schedule);removeEventListener('scroll',schedule,true);emit('finished',{id,status})}
function next(){if(index.value>=guide().steps.length-1){finish('completed');return}index.value++;targetEl=null;focusStep()}
function prev(){if(index.value<=0)return;index.value--;targetEl=null;focusStep()}
function onKey(e:KeyboardEvent){if(!open.value)return;if(e.key==='Escape'){e.preventDefault();e.stopPropagation();finish('skipped')}else if(e.key==='ArrowRight'){e.preventDefault();e.stopPropagation();next()}else if(e.key==='ArrowLeft'){e.preventDefault();e.stopPropagation();prev()}else if(e.key==='Tab'){const card=cardRef.value;if(!card)return;const bs=[...card.querySelectorAll<HTMLButtonElement>('button:not(:disabled)')];if(!bs.length)return;const f=bs[0],l=bs[bs.length-1];if(e.shiftKey&&document.activeElement===f){e.preventDefault();l.focus()}else if(!e.shiftKey&&document.activeElement===l){e.preventDefault();f.focus()}}}
onBeforeUnmount(()=>{if(open.value)finish('skipped',false)})
defineExpose({start,close:()=>finish('skipped',false)})
</script>
<template>
<Teleport to="body"><Transition name="jx-tour-fade"><div v-if="open" class="jx-tour-layer" role="presentation">
 <div v-if="hasSpot" class="jx-tour-spot" :style="spotStyle" aria-hidden="true"></div>
 <section ref="cardRef" class="jx-tour-card" :class="{ 'is-centered':!hasSpot }" :style="cardStyle" role="dialog" aria-modal="true" aria-labelledby="jxTourTitle" aria-describedby="jxTourText">
  <div class="jx-tour-card-top"><span class="jx-tour-kicker">{{ guide().label }} · 界面引导</span><span class="jx-tour-step-no">第 {{ index+1 }} 步 / 共 {{ guide().steps.length }} 步</span></div>
  <h2 id="jxTourTitle">{{ step().title }}</h2><p id="jxTourText">{{ step().text }}</p>
  <div class="jx-tour-dots" aria-hidden="true"><i v-for="(s,i) in guide().steps" :key="i" :class="{ 'is-active':i===index,'is-done':i<index }"></i></div>
  <div class="jx-tour-actions"><button type="button" class="jx-tour-skip" @click="finish('skipped')">跳过</button><span class="jx-tour-progress" aria-live="polite">{{ index+1 }} / {{ guide().steps.length }}</span><div class="jx-tour-nav"><button v-if="index>0" type="button" class="jx-tour-prev" @click="prev">上一步</button><button ref="nextRef" type="button" class="jx-tour-next" @click="next">{{ index===guide().steps.length-1?'完成':'下一步' }}</button></div></div>
 </section>
</div></Transition></Teleport>
</template>
