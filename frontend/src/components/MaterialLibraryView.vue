<script setup>
import EssayShortcuts from './EssayShortcuts.vue';
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { auth } from '../auth';
import { readRecallEvents, latestRecallByCard } from '../recallStudy.js';
import RecallView from './RecallView.vue';
import { ArrowLeft, BookOpen, FileText, X, RefreshCw } from 'lucide-vue-next';
const emit=defineEmits(['switch-tab','open-login']);
const props=defineProps({initialSourceId:{type:String,default:''}});
const catalog=ref(null), selected=ref(null), initialUnit=ref(''), loading=ref(false), error=ref('');
const group=ref('全部'), topic=ref(''), search=ref(''), notesOnly=ref(false), events=ref([]);
const sortMode=ref('priority'), level=ref(0), anniversaryOpen=ref(false);
const pdfUrl=ref(''), pdfLoading=ref(false), pdfError=ref(''), pdfPage=ref(1);
let generation=0;
let pdfRequest=0;
const owner=computed(()=>auth.currentUser.value?.username || 'guest');
const selectionKey=computed(()=>`material_library_last_${owner.value}`);
const signedIn=computed(()=>!!auth.authToken.value && !!auth.currentUser.value);
const directTitle=computed(()=>props.initialSourceId==='xiao8-full'?'肖八大题助背':['xiao4-exam','xiao4-concise'].includes(props.initialSourceId)?'肖四大题助背':'');
const xiao4Sources=computed(()=>(catalog.value?.sources || []).filter(s=>['xiao4-exam','xiao4-concise','xiao4-outline'].includes(s.id)).sort((a,b)=>['xiao4-exam','xiao4-concise','xiao4-outline'].indexOf(a.id)-['xiao4-exam','xiao4-concise','xiao4-outline'].indexOf(b.id)));
const reviews=computed(()=>latestRecallByCard(events.value));
const noteList=computed(()=>{
 const latest=new Map();
 for(const e of events.value)if(e.material && typeof e.note==='string')latest.set(e.cardId,e);
 return [...latest.values()].filter(e=>e.note.trim()).reverse();
});
const topicInfo=computed(()=>catalog.value?.topics?.find(t=>t.name===topic.value));
const sources=computed(()=> [...(catalog.value?.sources || [])].sort((a,b)=>sortMode.value==='priority'?(a.studyLevel-b.studyLevel || a.studyOrder-b.studyOrder):(a.chapter || a.studyOrder)-(b.chapter || b.studyOrder)).filter(s=>(!level.value || Number(s.levelCounts?.[level.value])>0) && (group.value==='全部'||s.group===group.value) && (!search.value.trim()||`${s.name} ${s.studyKind}`.includes(search.value.trim())) && (!topicInfo.value||topicInfo.value.references.some(r=>r.source_id===s.id))));
const groups=['全部','主线背诵','分析题补充','选择题记忆','史纲思维导图'];
function reloadEvents(){events.value=readRecallEvents(localStorage,owner.value);}
function headers(){return {Authorization:`Bearer ${auth.authToken.value}`};}
async function loadCatalog(){
 const current=++generation;
 selected.value=null;initialUnit.value='';catalog.value=null;error.value='';closePdf();reloadEvents();
 if(!signedIn.value){loading.value=false;return;}
 loading.value=true;
 try{
  const r=await fetch(`${auth.getEffectiveApiBase()}/api/study-library`,{headers:headers(),cache:'no-store'});
  if(!r.ok)throw new Error(r.status===401?'请重新登录后打开资料库。':'资料库加载失败，请重试。');
  const data=await r.json();if(current===generation){
    catalog.value=data;
    const direct=data.sources.find(s=>s.id===props.initialSourceId);
    if(direct)openSource(direct);
    else try { const saved=sessionStorage.getItem(selectionKey.value); const source=data.sources.find(s=>s.id===saved); if(source)openSource(source); } catch {}
   }
 }catch(e){if(current===generation)error.value=e.message;}
 finally{if(current===generation)loading.value=false;}
}
watch([()=>auth.authToken.value,owner],loadCatalog,{immediate:true});
function openSource(source,unit=''){closePdf();try{sessionStorage.setItem(selectionKey.value,source.id);}catch{}selected.value=source;initialUnit.value=unit;notesOnly.value=false;}
function back(){closePdf();try{sessionStorage.removeItem(selectionKey.value);}catch{}selected.value=null;initialUnit.value='';reloadEvents();if(props.initialSourceId)emit('switch-tab','materials');}
function learned(source){return Object.values(reviews.value).filter(r=>r.material && source.coverage.some(p=>p.unit_ids?.includes(r.cardId))).length;}
async function openPdf(page=1){
 if(!selected.value)return;
 const source=selected.value;const current=generation;const request=++pdfRequest;
 pdfPage.value=page;pdfError.value='';pdfLoading.value=true;
 try{
  if(!pdfUrl.value){
   const r=await fetch(`${auth.getEffectiveApiBase()}/api/study-library/${source.id}/pdf`,{headers:headers(),cache:'no-store'});
   if(!r.ok)throw new Error('原PDF加载失败，请检查登录状态后重试。');
   const blob=await r.blob();if(current!==generation || request!==pdfRequest || selected.value?.id!==source.id)return;
   pdfUrl.value=URL.createObjectURL(blob);
  }
 }catch(e){pdfError.value=e.message;}
 finally{pdfLoading.value=false;}
}
function closePdf(){pdfRequest++;if(pdfUrl.value)URL.revokeObjectURL(pdfUrl.value);pdfUrl.value='';pdfLoading.value=false;pdfError.value='';}
function selectNote(note){topic.value='';const s=catalog.value.sources.find(s=>s.id===note.sourceId);if(s)openSource(s,note.cardId);}
onMounted(()=>window.addEventListener('policy-data-synced',reloadEvents));
onUnmounted(()=>{generation++;closePdf();window.removeEventListener('policy-data-synced',reloadEvents);});
</script>

<template>
  <div class="pb-24">
    <div v-if="!selected" class="max-w-5xl mx-auto px-3 sm:px-6 py-5 space-y-5">
      <header class="flex items-start gap-3"><button @click="emit('switch-tab','recall')" aria-label="返回精选助背" class="p-2 border border-slate-200 rounded-xl cursor-pointer"><ArrowLeft class="w-5 h-5" /></button><div class="flex-1"><p class="text-xs font-semibold text-rose-600">完整资料背诵库</p><h1 class="text-xl sm:text-2xl font-bold mt-1 text-slate-800 dark:text-slate-100">{{ directTitle || (catalog ? catalog.totals.sources + '份资料，' : '') + '按优先级分点背诵' }}</h1><p class="text-xs text-slate-500 mt-2">保留原来的30张精选卡；全部资料整理为分点提纲，默认按背诵优先级排序，支持挖空、口述回忆与笔记。需要登录后使用完整资料与原PDF。</p></div></header>
      <EssayShortcuts />
      <div v-if="!signedIn" class="p-6 bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 space-y-3"><p class="text-sm text-slate-600 dark:text-slate-300">{{ directTitle ? `登录后直接进入${directTitle}，查看分点提纲并练习。` : '登录后可使用完整背诵资料，练习记录与资料笔记随当前账号同步。' }}</p><button @click="emit('open-login')" class="px-5 py-2 bg-rose-600 text-white rounded-xl cursor-pointer">{{ directTitle ? `登录并打开${directTitle}` : '登录并打开资料库' }}</button><button @click="emit('switch-tab','recall')" class="ml-3 text-sm underline text-slate-500 cursor-pointer">先练精选卡</button></div>
      <p v-if="loading" class="text-sm text-slate-500">正在加载资料清单…</p>
      <p v-if="error" role="alert" class="p-3 bg-rose-50 text-rose-700 rounded-xl text-sm">{{ error }} <button @click="loadCatalog" class="underline cursor-pointer">重新加载</button></p>
      <template v-if="catalog && signedIn">
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-3"><div v-for="item in [[catalog.totals.sources,'份资料'],[catalog.totals.pages,'页原PDF'],[catalog.totals.study_pages,'页正文'],[catalog.totals.units,'节原文练习']]" :key="item[1]" class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-4"><strong class="text-2xl text-rose-600">{{ item[0] }}</strong><p class="text-xs text-slate-500 mt-1">{{ item[1] }}</p></div></div>
        <p class="text-xs text-slate-500 leading-relaxed">封面、目录及仅保留在原卷中的题目与解析共{{ catalog.totals.pages-catalog.totals.study_pages }}页，保留在原件中，不作为背诵任务。扫描识别与表格可能存在错字、跨列问题，均可打开对应原PDF页核对；资料原文不等于官方评分标准或押题保证。</p>
        <section class="rounded-2xl border border-rose-100 dark:border-rose-900 bg-rose-50 dark:bg-rose-950 p-4 space-y-3"><h2 class="font-bold">背诵顺序 · 全部内容都要背</h2><p class="text-xs text-slate-500 leading-relaxed">{{ catalog.studyGuide }}</p><div class="grid grid-cols-1 sm:grid-cols-3 gap-2"><button v-for="item in catalog.studyLevels" :key="item.level" @click="level=level===item.level?0:item.level;notesOnly=false" :aria-pressed="level===item.level" class="text-left bg-white dark:bg-slate-900 rounded-xl p-3 border cursor-pointer" :class="level===item.level?'border-rose-500':'border-transparent'"><strong class="text-sm" :class="item.level===1?'text-rose-600':item.level===2?'text-amber-700':'text-slate-600'">P{{ item.level }} · {{ item.label }} · {{ item.units }}节</strong><p class="text-xs mt-1 text-slate-500">{{ item.goal }}</p></button></div><p class="text-xs text-slate-500">著作按“书名—年份—结论”，周年按“事件—年份—周年—易混点”背；每节也单独标注优先级。{{ level ? `当前筛选含P${level}小节的资料；再次点同一级可查看全部。` : '当前显示全部资料。' }}</p></section>
        <section class="border border-slate-200 dark:border-slate-800 rounded-2xl p-4 space-y-3"><button @click="anniversaryOpen=!anniversaryOpen" :aria-expanded="anniversaryOpen" class="font-semibold text-left text-sm cursor-pointer">{{ anniversaryOpen?'收起':'展开' }}周年清单 · 24个事件与关联专题 · 先后顺序已标清</button><div v-if="anniversaryOpen" class="grid grid-cols-1 sm:grid-cols-2 gap-2"><button v-for="(item,index) in catalog.anniversaryIndex" :key="item.title" @click="openSource(catalog.sources.find(s=>s.id===item.source_id),item.card_id)" class="text-left rounded-xl bg-white dark:bg-slate-900 border border-slate-100 dark:border-slate-800 p-3 cursor-pointer"><p class="text-xs font-semibold" :class="item.level===1?'text-rose-600':item.level===2?'text-amber-700':'text-slate-500'">{{ index+1 }}. P{{ item.level }} · {{ item.level===1?'优先背':item.level===2?'重点巩固':'完整补充' }}</p><p class="text-sm font-semibold mt-1">{{ item.title }}</p><p class="text-xs text-slate-500 mt-1">{{ item.year ? `${item.year}年 → ${item.anniversary}周年（${item.referenceYear}年口径）` : '关联知识，单独辨析' }} · 原PDF第{{ item.page }}页</p></button></div></section>
        <div class="flex flex-wrap gap-2 text-sm"><button v-for="g in groups" :key="g" @click="group=g;notesOnly=false" class="px-3 py-2 rounded-xl border cursor-pointer" :class="group===g&&!notesOnly?'bg-slate-900 text-white border-transparent':'border-slate-200 text-slate-500'">{{ g }}</button><button @click="notesOnly=!notesOnly;reloadEvents()" class="px-3 py-2 rounded-xl border cursor-pointer" :class="notesOnly?'bg-rose-600 text-white border-transparent':'border-slate-200 text-slate-500'">我的资料笔记 {{ noteList.length }}</button></div>
        <template v-if="!notesOnly">
          <div class="flex items-center gap-3 text-xs"><label>资料顺序 <select v-model="sortMode" aria-label="资料排序" class="border border-slate-200 rounded-lg p-2 bg-transparent"><option value="priority">按背诵优先级（推荐）</option><option value="source">按资料／章节顺序</option></select></label><button v-if="level" @click="level=0" class="underline cursor-pointer">取消优先级筛选</button></div><div class="grid grid-cols-1 sm:grid-cols-2 gap-3"><input v-model="search" aria-label="搜索资料" placeholder="搜索资料名称" class="px-3 py-2 border border-slate-200 rounded-xl text-sm bg-transparent"><select v-model="topic" aria-label="按考点归类" class="px-3 py-2 border border-slate-200 rounded-xl text-sm bg-transparent"><option value="">全部考点 · 按资料查看</option><option v-for="t in catalog.topics || []" :key="t.name" :value="t.name">{{ t.name }}（{{ t.sources }}份资料）</option></select></div>
          <p v-if="topicInfo" class="text-xs text-slate-500">按原文关键词关联到{{ topicInfo.sources }}份资料。建议先练主线，再对照其他出处查漏；不同表述和论证不自动视为已经掌握。</p>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <article v-for="source in sources" :key="source.id" class="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-4 space-y-3">
              <p class="text-xs font-semibold" :class="source.studyLevel===1?'text-rose-600':source.studyLevel===2?'text-amber-700':'text-slate-500'">顺序 {{ source.studyOrder }} · P{{ source.studyLevel }} · {{ source.studyLabel }} · {{ source.studyKind }}</p><p class="text-xs font-semibold text-rose-600">{{ source.group }}{{ source.id==='xiao4-concise'?' · 建议先背':'' }}</p><h2 class="font-bold text-slate-800 dark:text-slate-100 break-words">{{ source.name }}</h2>
              <p class="text-xs text-slate-500">{{ source.pages }}页 · {{ source.study_pages }}页正文 · {{ source.units }}节 · 已练{{ learned(source) }}节</p>
              <p class="text-xs text-slate-500">{{ source.studyReason }}</p><p class="text-xs text-slate-500">本份小节：P1 {{ source.levelCounts?.[1] || 0 }} · P2 {{ source.levelCounts?.[2] || 0 }} · P3 {{ source.levelCounts?.[3] || 0 }}</p><p v-if="source.scopeNote" class="text-xs text-rose-600">{{ source.scopeNote }}</p><p v-if="source.mindmap" class="text-xs text-slate-500">第{{ source.chapter }}章 · 按主题分支回忆，保留原图对照</p><p v-if="source.ocr_pages" class="text-xs text-amber-700 dark:text-amber-300">含{{ source.ocr_pages }}页扫描识别{{ source.table?'，表格关系请对照原页':'' }}</p>
              <button @click="openSource(source)" class="px-4 py-2 rounded-xl bg-rose-600 text-white text-sm cursor-pointer">开始这份资料</button>
              <details class="text-xs text-slate-500"><summary class="cursor-pointer">查看逐页覆盖</summary><div class="mt-2 max-h-36 overflow-y-auto space-y-1"><p v-for="page in source.coverage" :key="page.page">第{{ page.page }}页：{{ page.kind }}{{ page.units ? `，${page.units}节` : '，原PDF保留' }}</p></div></details>
            </article>
          </div><p v-if="!sources.length" class="text-sm text-slate-500">当前筛选下没有资料，请调整分类或考点。</p>
        </template>
        <div v-else class="space-y-3"><p v-if="!noteList.length" class="text-sm text-slate-500">还没有资料笔记。进入任意小节，即可记录错点；原来的选择题笔记仍在考点笔记页。</p><button v-for="note in noteList" :key="note.cardId" @click="selectNote(note)" class="w-full text-left p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 cursor-pointer"><p class="text-xs text-slate-500">{{ catalog.sources.find(s=>s.id===note.sourceId)?.name }} · 第{{ note.page }}页</p><h2 class="text-sm font-bold mt-2 text-slate-800 dark:text-slate-100">{{ note.unitTitle }}</h2><p class="text-sm text-slate-600 dark:text-slate-300 whitespace-pre-wrap mt-2">{{ note.note }}</p></button></div>
      </template>
    </div>
    <template v-else>
      <div v-if="['xiao4-exam','xiao4-concise','xiao4-outline'].includes(selected.id)" class="max-w-4xl mx-auto px-4 pt-5"><p class="text-sm font-semibold mb-3">肖四专区 · 原卷以题代练 / 辅助背诵</p><div class="flex gap-2 flex-wrap"><button v-for="source in xiao4Sources" :key="source.id" @click="openSource(source)" :aria-pressed="selected.id===source.id" class="text-sm px-4 py-2 rounded-xl border cursor-pointer" :class="selected.id===source.id?'bg-rose-600 text-white border-transparent':'border-slate-200 text-slate-500'">{{ source.id==='xiao4-exam'?'原卷大题':source.id==='xiao4-concise'?'精简背诵':'完整提纲' }} · {{ source.units }}节</button></div></div>
    <RecallView :key="selected.id" :document-source="selected" :topic-filter="topic" :initial-unit-id="initialUnit" @back-library="back" @switch-tab="emit('switch-tab',$event)" @open-pdf="openPdf" />
    </template>
    <div v-if="selected" class="max-w-4xl mx-auto px-4"><button @click="openPdf(1)" class="text-sm text-slate-500 underline cursor-pointer">打开本份完整原PDF</button></div>
    <div v-if="pdfLoading || pdfUrl || pdfError" class="fixed inset-0 z-[100] bg-slate-950/80 flex flex-col p-2 sm:p-5" role="dialog" aria-modal="true" aria-label="原PDF对照">
      <header class="flex items-center gap-3 bg-white rounded-t-xl px-4 py-3"><span class="flex-1 text-sm truncate">{{ selected?.name }} · 第{{ pdfPage }}页</span><a v-if="pdfUrl" :href="pdfUrl" :download="selected?.name" class="text-xs underline text-slate-500">保存原件</a><button @click="closePdf" aria-label="关闭原PDF" class="p-2 cursor-pointer"><X class="w-5 h-5" /></button></header>
      <p v-if="pdfLoading" class="bg-white p-5 text-sm">正在加载原件…</p><p v-if="pdfError" role="alert" class="bg-white text-rose-600 p-5 text-sm">{{ pdfError }}</p>
      <iframe v-if="pdfUrl" :key="pdfPage" :src="pdfUrl+'#page='+pdfPage" title="资料原PDF" class="flex-1 w-full bg-white rounded-b-xl" />
    </div>
  </div>
</template>
