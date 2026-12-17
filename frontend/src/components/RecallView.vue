<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { auth } from '../auth';
import { studyDate } from '../dailyStats.js';
import { appendRecallEvent, readRecallEvents, reviewSchedule, latestRecallByCard, checkRecallBlanks, checkRecallPoints, recallSegments, literalCloze } from '../recallStudy.js';
import { ArrowLeft, ArrowRight, BookOpen, Check, Eye, Lightbulb, RefreshCw } from 'lucide-vue-next';
import MaterialOutline from './MaterialOutline.vue';

const props = defineProps({ documentSource: { type: Object, default: null }, topicFilter: { type: String, default: '' }, initialUnitId: { type: String, default: '' } });
const examMode=computed(()=>!!props.documentSource?.examMode);
const emit = defineEmits(['switch-tab', 'back-library', 'open-pdf']);
const manualTerms = ref([]);
const manualTerm = ref('');
const termError = ref('');
const owner = computed(() => auth.currentUser.value?.username || 'guest');
const cards = ref([]);
const paperFilter=ref(0), questionMaterialOpen=ref(false);
const studyLevel = ref(0), unitSearch = ref(''), showOutlines = ref(!props.documentSource?.examMode), outlineOpen = ref(false);
const seenOutlines = new Set();
const deckScope = ref(props.documentSource ? 'all' : 'concise');
const answerEdition = ref('concise');
const subject = ref('全部');
const subjects = computed(() => props.documentSource ? ['全部', ...new Set(cards.value.map(c=>c.subject))] : ['全部', '马原', '习思想', '史纲', '思修', '当代']);
const pendingDraft = ref(null);
const variant = ref('main');
const methodHintOpen = ref(false);
const loading = ref(true);
const error = ref('');
const feedback = ref('');
const events = ref([]);
const activeId = ref(null);
const phase = ref('think');
const thought = ref('');
const oral = ref(false);
const thoughtChecked = ref(false);
const difficulty = ref('light');
const answers = ref({});
const hints = ref({});
const blankChecked = ref(false);
const recall = ref('');
const recalledOrally = ref(false);
const recallChecked = ref(false);
const assisted = ref(false);
const sourceOpen = ref(false);
const personalNote = ref('');
const clock = ref(Date.now());
let timer;
const active = computed(() => cards.value.find(card => card.id === activeId.value));
const trainingCard = computed(() => {
  const base = active.value;
  const card = base?.study ? {...base,...base.study} : base;
  if (card && props.documentSource && manualTerms.value.length) return { ...card, ...literalCloze(card.excerpt, manualTerms.value) };
  if (!card || answerEdition.value !== 'concise' || !card.concise) return card;
  return { ...card, ...card.concise, excerpt: card.concise.answer };
});
const reviews = computed(() => latestRecallByCard(events.value));
const todayCount = computed(() => events.value.filter(e => e.kind === 'review' && studyDate(e.createdAt) === studyDate()).length);
const conciseCount = computed(() => cards.value.filter(c => c.concise).length);
const basicCount = computed(() => cards.value.filter(c => !c.focus && !c.conciseOnly).length);
const focusCount = computed(() => cards.value.filter(c => c.focus).length);
const eligibleCards = computed(() => cards.value.filter(c => (deckScope.value === 'all' || (deckScope.value === 'concise' ? c.concise : deckScope.value === 'focus' ? c.focus : !c.focus && !c.conciseOnly)) && (subject.value === '全部' || c.subject === subject.value) && (!props.topicFilter || c.topics?.includes(props.topicFilter))));
const orderedCards = computed(() => [...eligibleCards.value].filter(c=>(!props.documentSource || !studyLevel.value || c.studyLevel===studyLevel.value) && (!paperFilter.value || c.paper===paperFilter.value) && (!unitSearch.value.trim() || `${c.title} ${c.excerpt}`.includes(unitSearch.value.trim()))).sort((a, b) => (a.priority || 100) - (b.priority || 100) || (reviews.value[a.id]?.dueAt || 0) - (reviews.value[b.id]?.dueAt || 0)));
const dueCards = computed(() => orderedCards.value.filter(card => !reviews.value[card.id] || reviews.value[card.id].dueAt <= clock.value));
watch([orderedCards,showOutlines],()=>{if(props.documentSource && showOutlines.value)for(const c of orderedCards.value)seenOutlines.add(c.id);});
const thoughtPoints = computed(() => active.value ? checkRecallPoints(trainingCard.value, thought.value) : []);
const recallPoints = computed(() => active.value ? checkRecallPoints(trainingCard.value, recall.value) : []);
const blankResults = computed(() => active.value ? checkRecallBlanks(trainingCard.value, answers.value) : []);
const segments = computed(() => active.value ? recallSegments(difficulty.value === 'deep' ? trainingCard.value.deepTemplate : trainingCard.value.template) : []);
const displayPrompt = computed(() => variant.value === 'transfer' && active.value?.transfer ? active.value.transfer : active.value?.prompt);
const sourceLabel = computed(() => active.value ? `${trainingCard.value.source.file} · PDF第${trainingCard.value.source.pages?.join('、') || trainingCard.value.source.page}页` : '');
const draftKey = computed(() => props.documentSource ? `recall_material_draft_${owner.value}_${props.documentSource.id}` : `recall_pilot_draft_${owner.value}`);
function reloadEvents() { events.value = readRecallEvents(localStorage, owner.value); clock.value = Date.now(); }
watch(owner, () => { activeId.value = null; feedback.value = ''; error.value = ''; reloadEvents(); }, { immediate: true });
function draftState() {
  return { manualTerms: manualTerms.value, edition: answerEdition.value, variant: variant.value, methodHintOpen: methodHintOpen.value, cardId: activeId.value, phase: phase.value, thought: thought.value, oral: oral.value, thoughtChecked: thoughtChecked.value,
    difficulty: difficulty.value, answers: answers.value, hints: hints.value, blankChecked: blankChecked.value,
    recall: recall.value, recalledOrally: recalledOrally.value, recallChecked: recallChecked.value, assisted: assisted.value, personalNote: personalNote.value };
}
watch([activeId, phase, thought, oral, thoughtChecked, difficulty, answers, hints, blankChecked, recall, recalledOrally, recallChecked, assisted, personalNote, variant, methodHintOpen, answerEdition, manualTerms], () => {
  if (!activeId.value || phase.value === 'done') return;
  try { sessionStorage.setItem(draftKey.value, JSON.stringify(draftState())); } catch { /* 无存储时仍可练习 */ }
}, { deep: true, flush: 'post' });
function start(card, restore = false, mode = 'main') {
  error.value = ''; feedback.value = ''; sourceOpen.value = false; outlineOpen.value=false;questionMaterialOpen.value=examMode.value;
  let draft;
  try { draft = JSON.parse(sessionStorage.getItem(draftKey.value) || 'null'); } catch {}
  const resume = restore && draft?.cardId === card.id && ['think', 'cloze', 'recall'].includes(draft.phase);
  answerEdition.value = resume ? draft.edition || 'original' : (deckScope.value === 'concise' || card.conciseOnly) ? 'concise' : 'original';
  variant.value = resume ? draft.variant || 'main' : mode; methodHintOpen.value = resume ? !!draft.methodHintOpen : false;
  manualTerms.value = resume ? draft.manualTerms || [] : []; manualTerm.value = ''; termError.value = '';
  pendingDraft.value = null;
  activeId.value = card.id; phase.value = resume ? draft.phase : 'think';
  thought.value = resume ? draft.thought || '' : ''; oral.value = resume ? !!draft.oral : false;
  thoughtChecked.value = resume ? !!draft.thoughtChecked : false;
  difficulty.value = resume ? draft.difficulty || 'light' : 'light'; answers.value = resume ? draft.answers || {} : {};
  hints.value = resume ? draft.hints || {} : {}; blankChecked.value = resume ? !!draft.blankChecked : false;
  recall.value = resume ? draft.recall || '' : ''; recalledOrally.value = resume ? !!draft.recalledOrally : false;
  recallChecked.value = resume ? !!draft.recallChecked : false; assisted.value = resume ? !!draft.assisted : seenOutlines.has(card.id);
  const savedNote = [...events.value].reverse().find(e => e.cardId === card.id && typeof e.note === 'string');
  personalNote.value = resume ? draft.personalNote || '' : savedNote?.note || '';
}
function showHint(id) { assisted.value = true; hints.value[id] = Math.min((hints.value[id] || 0) + 1, 2); }
function openSource() { if (!sourceOpen.value) assisted.value = true; sourceOpen.value = !sourceOpen.value; }
function beginRecall() { phase.value = 'recall'; sourceOpen.value = false; outlineOpen.value=false; questionMaterialOpen.value=examMode.value; }
function saveEvent(payload) {
  try {
    appendRecallEvent(localStorage, owner.value, { ...payload, ...(props.documentSource ? { material:true, sourceId: props.documentSource.id, unitTitle: active.value.title, page: active.value.source.page } : {}) }); reloadEvents();
    if (owner.value !== 'guest') auth.triggerAutoSync(500);
    return true;
  } catch { error.value = '浏览器存储不可用，本次记录未保存。请先复制你的回答或笔记，再重试。'; return false; }
}
function finish(rating) {
  if (!recallChecked.value || phase.value !== 'recall') return;
  const schedule = reviewSchedule(rating, assisted.value);
  if (!saveEvent({ kind: 'review', edition: answerEdition.value, variant: variant.value, cardId: activeId.value, ...schedule, assisted: assisted.value,
    thought: thought.value, oral: oral.value, answers: { ...answers.value }, recall: recall.value,
    recalledOrally: recalledOrally.value, note: personalNote.value })) return;
  phase.value = 'done';
  try { sessionStorage.removeItem(draftKey.value); } catch {}
}
function saveNote() {
  if (saveEvent({ kind: 'note', cardId: activeId.value, note: personalNote.value })) feedback.value = '本卡笔记已保存';
}
function nextCard() {
  const next = dueCards.value.find(c => c.id !== activeId.value);
  if (next) start(next); else activeId.value = null;
}
function label(review) { return !review ? '未练习' : review.rating === 'again' ? '还不会' : review.rating === 'assisted' ? '提示后会' : '自评独立会'; }
async function loadCards() {
  loading.value = true; error.value = '';
  try {
    const response = props.documentSource
      ? await fetch(`${auth.getEffectiveApiBase()}/api/study-library/${props.documentSource.id}/units`, { headers: { Authorization: `Bearer ${auth.authToken.value}` }, cache:'no-store' })
      : await fetch(`${import.meta.env.BASE_URL}data/recall_pilot.json`, { cache: 'no-cache' });
    if (!response.ok) throw new Error();
    const data = await response.json();
    if (!Array.isArray(data.cards)) throw new Error();
    cards.value = data.cards;
    let draft;
    try { draft = JSON.parse(sessionStorage.getItem(draftKey.value) || 'null'); } catch {}
    const card = cards.value.find(c => c.id === draft?.cardId);
    const initial = cards.value.find(c => c.id === props.initialUnitId);
    if (initial) start(initial, card?.id === initial.id);
    else if (card && (props.documentSource || draft.edition === 'concise')) start(card, true);
    else if (card) pendingDraft.value = card;
  } catch { error.value = props.documentSource ? '资料小节加载失败，请检查登录状态后重试。' : '助背卡片加载失败，请重试。'; }
  finally { loading.value = false; }
}
function addTerm(value) {
  const term=String(value || '').trim();
  if (!term || term.length>40 || !trainingCard.value?.excerpt.includes(term)) { termError.value='请输入本节原文中存在的1—40字短语。'; return; }
  if (!manualTerms.value.length) manualTerms.value=trainingCard.value.blanks.map(b=>b.answer);
  if (!manualTerms.value.includes(term)) manualTerms.value.push(term);
  assisted.value=true;blankChecked.value=false;answers.value={};hints.value={};manualTerm.value='';termError.value='';
}
function openOriginal() { assisted.value=true;emit('open-pdf', active.value?.source.page || 1); }
onMounted(() => {
  loadCards();
  window.addEventListener('policy-data-synced', reloadEvents);
  window.addEventListener('storage', reloadEvents);
  timer = setInterval(() => { clock.value = Date.now(); }, 60000);
});
onUnmounted(() => { clearInterval(timer); window.removeEventListener('policy-data-synced', reloadEvents); window.removeEventListener('storage', reloadEvents); });
</script>

<template>
  <div class="max-w-4xl mx-auto px-3 sm:px-6 py-5 pb-32 text-slate-800 dark:text-slate-100">
    <header class="mb-5 flex items-start gap-3">
      <button @click="props.documentSource ? emit('back-library') : emit('switch-tab', 'workbooks')" aria-label="返回资料或题库列表" class="p-2 rounded-xl border border-slate-200 dark:border-slate-700 cursor-pointer"><ArrowLeft class="w-5 h-5" /></button>
      <div v-if="props.documentSource" class="flex-1"><p class="text-xs text-rose-600 font-semibold">完整资料 · 原文分节练习</p><h1 class="text-xl sm:text-2xl font-bold mt-1 break-words">{{ props.documentSource.id==='xiao8-full'?'肖八大题助背':props.documentSource.id==='xiao4-exam'?'肖四原卷 · 以题代练':props.documentSource.id==='xiao4-concise'?'肖四大题助背 · 精简背诵':props.documentSource.id==='xiao4-outline'?'肖四大题助背 · 完整提纲':props.documentSource.name }}</h1><p class="text-xs text-slate-500 mt-2">共{{ props.documentSource.pages }}页，其中{{ props.documentSource.study_pages }}页正文已整理为{{ props.documentSource.units }}节；封面目录可打开原PDF查看。按原文助记，不代表官方判分或押题保证。</p><p v-if="props.documentSource.scopeNote" class="text-xs text-rose-600 mt-2">{{ props.documentSource.scopeNote }}</p><p v-if="props.topicFilter" class="text-sm text-rose-600 mt-2">考点归类：{{ props.topicFilter }}</p></div>
      <div v-else class="flex-1"><p class="text-xs text-rose-600 font-semibold">分析题助背 · 肖四精简版已接入</p><h1 class="text-xl sm:text-2xl font-bold mt-1">先抓重点，再练答题骨架</h1><p class="text-xs text-slate-500 dark:text-slate-400 mt-2">7页精简背诵资料已对应到{{ conciseCount }}张练习卡，保留原有{{ focusCount }}个重点专题。精简版按原文关键短语挖空，完整版保留分层理解；反馈供自评使用。</p></div>
    </header>
    <button v-if="!props.documentSource" @click="emit('switch-tab','materials')" class="w-full text-left mb-5 p-4 rounded-2xl bg-slate-900 text-white cursor-pointer"><span class="text-xs text-rose-300">完整资料入口 · 含史纲八章导图</span><p class="font-bold mt-1">按原页分节背诵，时政、周年、著作、时间线、会议和史纲导图也在这里 →</p><p class="text-xs text-slate-300 mt-2">精选卡继续保留；完整资料与原PDF需要登录。</p></button>
    <p v-if="error" role="alert" class="mb-4 p-3 rounded-xl bg-rose-50 text-rose-700 text-sm">{{ error }} <button v-if="!cards.length" @click="loadCards" class="underline cursor-pointer">重新加载</button></p>
    <p v-if="loading" class="text-sm text-slate-500">正在加载试点卡片…</p>
    <template v-else-if="!active">
      <div v-if="!props.documentSource" class="flex gap-2 flex-wrap mb-3 text-sm">
        <button v-for="item in [{id:'concise',label:`精简版 ${conciseCount}`},{id:'focus',label:`重点专题 ${focusCount}`},{id:'basic',label:`基础串联 ${basicCount}`},{id:'all',label:`全部 ${cards.length}`}]" :key="item.id" @click="deckScope = item.id" :aria-pressed="deckScope === item.id" class="px-4 py-2 rounded-xl border font-semibold cursor-pointer" :class="deckScope === item.id ? 'bg-slate-900 dark:bg-rose-700 text-white border-transparent' : 'border-slate-200 dark:border-slate-700'">{{ item.label }}</button>
      </div>
      <div class="flex gap-2 flex-wrap mb-5 text-xs"><button v-for="item in subjects" :key="item" @click="subject = item" :aria-pressed="subject === item" class="px-3 py-1.5 rounded-full cursor-pointer" :class="subject === item ? 'bg-rose-100 dark:bg-rose-950 text-rose-700 dark:text-rose-300 font-bold' : 'bg-slate-100 dark:bg-slate-800 text-slate-500'">{{ item }}</button></div>
      <div v-if="props.documentSource" class="mb-5 space-y-3"><div v-if="props.documentSource.papers" class="flex flex-wrap gap-2"><button v-for="n in Array.from({length:props.documentSource.papers+1},(_,i)=>i)" :key="n" @click="paperFilter=n" :aria-pressed="paperFilter===n" class="text-xs border rounded-lg px-3 py-2 cursor-pointer" :class="paperFilter===n?'bg-rose-600 text-white':'border-slate-200'">{{ n?`第${n}套`:'全部套卷' }}</button></div><p class="text-xs text-slate-500">本资料按 P1优先背 → P2重点巩固 → P3完整补充 排序。全部内容都保留，分点提纲与原文可对照；看过提纲再测背会记为使用提示。</p><div class="flex gap-2 flex-wrap text-xs"><button v-for="item in [{level:0,label:'全部内容'},{level:1,label:'P1 · 优先背'},{level:2,label:'P2 · 重点巩固'},{level:3,label:'P3 · 完整补充'}]" :key="item.level" @click="studyLevel=item.level" :aria-pressed="studyLevel===item.level" class="border rounded-xl px-3 py-2 cursor-pointer" :class="studyLevel===item.level?'bg-slate-900 text-white':'border-slate-200'">{{ item.label }} {{ item.level?cards.filter(c=>c.studyLevel===item.level).length:cards.length }}</button></div><div class="flex gap-2 flex-wrap"><input v-model="unitSearch" aria-label="搜索资料要点" placeholder="搜索事件、著作、会议或关键词" class="flex-1 min-w-0 text-sm border border-slate-200 rounded-xl p-2 bg-transparent"><button @click="showOutlines=!showOutlines" class="text-xs border border-slate-200 rounded-xl px-3 cursor-pointer">{{ showOutlines?'收起分点提纲，切换测背':'展开分点提纲' }}</button></div></div><p v-if="pendingDraft" class="mb-4 p-3 bg-amber-50 dark:bg-amber-950 text-amber-800 dark:text-amber-200 rounded-xl text-sm">上次的草稿仍保留：{{ pendingDraft.title }} <button @click="start(pendingDraft, true)" class="underline cursor-pointer">继续上次练习</button></p>
      <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 mb-5">
        <div class="flex flex-wrap gap-5 mb-4"><p><strong class="text-2xl text-rose-600">{{ dueCards.length }}</strong><span class="text-sm ml-2">{{ props.documentSource ? '节待复习 / 新小节' : '张本专题待背 / 新卡' }}</span></p><p><strong class="text-2xl">{{ todayCount }}</strong><span class="text-sm ml-2">次今日练习</span></p></div>
        <button v-if="dueCards.length" @click="start(dueCards[0])" class="px-5 py-2.5 bg-rose-600 text-white rounded-xl font-semibold cursor-pointer">{{ examMode ? '开始原卷作答' : props.documentSource ? '开始本资料助背' : deckScope === 'concise' ? '开始精简版助背' : '开始重点助背' }} <ArrowRight class="w-4 h-4 inline" /></button>
        <p v-else class="text-sm text-emerald-700">本轮待背已完成，也可以选择下面的卡片继续练习。</p>
        <p class="text-xs text-slate-500 dark:text-slate-400 mt-3">{{ owner === 'guest' ? '当前为访客，完成记录保存在本机，不会混入登录账号。' : '完成记录与本卡笔记随当前账号同步。' }} 未完成的进度暂存在当前标签页，刷新可继续。</p>
      </div>
      <p v-if="!orderedCards.length" class="text-sm text-slate-500 p-4">这个筛选下暂无卡片，可以切换其他科目。</p>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <component :is="props.documentSource ? 'article' : 'button'" v-for="(card,index) in orderedCards" :key="card.id" @click="!props.documentSource && start(card)" class="w-full text-left bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 cursor-pointer hover:border-rose-300">
          <div class="flex justify-between gap-2"><span class="text-xs text-slate-500">{{ card.subject }} · {{ card.source.kind }}{{ card.table ? ' · 表格需对照原页' : '' }}</span><span class="text-xs text-rose-600">{{ label(reviews[card.id]) }}</span></div>
          <p v-if="card.mindmap" class="text-xs text-slate-500 mt-2 leading-relaxed">{{ card.branchPath?.slice(1,-1).join(" → ") || "章节主分支" }}</p><p v-if="card.examRef" class="text-xs text-rose-600 mt-2 font-semibold">{{ card.examRef }}</p>
          <p v-if="props.documentSource" class="text-xs mt-2 font-semibold" :class="card.studyLevel===1?'text-rose-600':card.studyLevel===2?'text-amber-700':'text-slate-500'">{{ index+1 }}. P{{ card.studyLevel }} · {{ card.studyLabel }}</p><h2 class="font-bold mt-2">{{ card.title }}</h2><p v-if="props.documentSource && !examMode" class="text-xs text-slate-500 mt-2">{{ card.studyReason }}</p><div v-if="props.documentSource && showOutlines" class="mt-4 border-t border-slate-100 dark:border-slate-800 pt-3"><MaterialOutline :points="card.outline" /></div><button v-if="props.documentSource" @click.stop="start(card)" class="mt-3 px-3 py-2 rounded-xl bg-rose-600 text-white text-sm cursor-pointer">{{ examMode?'独立作答这道题':props.documentSource?'测背这一节':'开始这张卡' }}</button>
          <p v-if="card.whyImportant" class="text-xs text-slate-500 mt-2 leading-relaxed">{{ card.whyImportant }}</p><p class="text-xs text-slate-500 mt-1">{{ deckScope === 'concise' ? card.concise.source.file : card.source.file }} · PDF第{{ deckScope === 'concise' ? card.concise.source.pages.join('、') : card.source.page }}页</p>
          <p v-if="reviews[card.id]" class="text-xs text-slate-500 mt-2">下次复习：{{ new Date(reviews[card.id].dueAt).toLocaleString('zh-CN') }}</p>
        </component>
      </div>
    </template>
    <template v-else>
      <div class="flex justify-between gap-2 mb-3 text-xs text-slate-500"><button @click="activeId = null" class="underline cursor-pointer">返回卡片列表</button><span>{{ sourceLabel }}</span></div>
      <ol class="grid grid-cols-3 gap-2 mb-4 text-xs font-semibold"><li v-for="(step,index) in ['think','cloze','recall']" :key="step" class="rounded-xl py-2 text-center" :class="phase === step ? 'bg-rose-600 text-white' : 'bg-slate-100 dark:bg-slate-800 text-slate-500'">{{ index + 1 }} · {{ (examMode?['独立作答','查漏挖空','再答巩固']:['想思路','挖空补全','脱稿回忆'])[index] }}</li></ol>
      <section class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 sm:p-6 space-y-4">
        <p class="text-xs text-rose-600">{{ active.subject }} · {{ trainingCard.source.kind }}</p><p v-if="active.ocr || active.table" class="text-xs text-amber-700 dark:text-amber-300">{{ active.study ? '本节已按原表分点整理，年份、周年和易混项分开记；可打开原表对照。' : active.table ? '表格OCR可能跨列，日期与事件关系请以原PDF为准。' : '本节由扫描页识别，遇到疑似错字、年份请核对原页。' }}</p><button v-if="props.documentSource" @click="openOriginal" class="text-xs underline text-slate-500 cursor-pointer">打开原PDF第{{ active.source.page }}页（记为使用提示）</button><div v-if="active.questionText" class="space-y-2"><button @click="questionMaterialOpen=!questionMaterialOpen;if(!examMode)assisted=true" class="text-sm text-rose-600 underline cursor-pointer">{{ questionMaterialOpen?'收起题目材料':examMode?'阅读题目材料':'查看本题完整文字材料（记为使用提示）' }}</button><p v-if="questionMaterialOpen" class="whitespace-pre-wrap text-sm leading-relaxed p-3 bg-slate-50 dark:bg-slate-800 rounded-xl">{{ active.questionText }}</p></div><button v-if="active.questionPages" @click="if(!examMode)assisted=true;emit('open-pdf',active.questionPages[0])" class="text-xs underline text-rose-600 cursor-pointer">打开本题原卷材料第{{ active.questionPages[0] }}页{{ examMode?'':'（记为使用提示）' }}</button><p v-if="active.examRef" class="text-xs text-slate-500">{{ active.examRef }} · {{ active.paper ? (active.originalQuestion?'原卷分析题小问，完整材料见原卷':'根据参考答案回忆要点') : variant === 'transfer' ? '同考点迁移追问' : '结合提纲改编设问' }}</p><h2 class="font-bold text-base sm:text-lg leading-relaxed">{{ displayPrompt }}</h2>
        <div v-if="props.documentSource" class="space-y-3"><p class="text-xs font-semibold" :class="active.studyLevel===1?'text-rose-600':active.studyLevel===2?'text-amber-700':'text-slate-500'">P{{ active.studyLevel }} · {{ active.studyLabel }}：{{ active.studyReason }}</p><button @click="outlineOpen=!outlineOpen;assisted=true" class="text-sm underline text-rose-600 cursor-pointer">{{ outlineOpen?'收起分点提纲':'查看分点提纲（记为使用提示）' }}</button><MaterialOutline v-if="outlineOpen" :points="active.outline" /></div><p v-if="active.mindmap" class="text-xs text-slate-500 leading-relaxed">分支路径：{{ active.branchPath?.join(" → ") }}。上下级关系与旁注可打开原图核对。</p><p v-if="active.whyImportant" class="text-xs text-slate-500 border-l-2 border-rose-300 pl-3">选题依据：{{ active.whyImportant }}</p>
        <template v-if="phase === 'think'">
          <p class="text-sm text-slate-500">{{ examMode ? "先阅读完整材料，按小问独立写出答案：知识点或原理 → 分层论证 → 材料依据。提交后再对照参考答案。" : active.mindmap ? "先不看原图：这一分支的上级主题是什么？下级有哪些事件、措施或意义？先按层级说出来。" : "先不看答案：用什么原理？分几个方面？准备怎样联系材料？" }}</p>
          <div v-if="active.thinkingHint && !thoughtChecked" class="text-sm"><button @click="methodHintOpen = true; assisted = true" class="text-amber-700 dark:text-amber-300 underline cursor-pointer">给我一点审题方向（记为使用提示）</button><p v-if="methodHintOpen" class="mt-2 p-3 rounded-xl bg-amber-50 dark:bg-amber-950">{{ active.thinkingHint }}</p></div>
          <textarea v-model="thought" :disabled="thoughtChecked" :aria-label="examMode?'我的独立答案':'我的答题思路'" :placeholder="examMode?'（1）……\n（2）……请分条作答，并联系材料。':'写几个关键词或答题提纲即可…'" :rows="examMode?8:4" class="w-full p-3 border border-slate-200 dark:border-slate-700 rounded-xl bg-transparent text-sm" />
          <div v-if="!thoughtChecked" class="flex flex-wrap gap-2"><button @click="thoughtChecked = true" :disabled="!thought.trim()" class="px-4 py-2 rounded-xl bg-rose-600 text-white disabled:opacity-40 cursor-pointer">{{ examMode?'提交答案，对照要点':'提交思路' }}</button><button @click="oral = true; thoughtChecked = true" class="px-4 py-2 border border-slate-200 dark:border-slate-700 rounded-xl cursor-pointer">我已口述，自己对照</button></div>
          <div v-else class="space-y-3"><p class="text-xs text-slate-500">{{ oral ? '未录音识别，请自行对照下面要点。' : '下面只检索关键词，未检出不代表答错；出现关键词也不代表论证完整。' }}</p><div v-if="trainingCard.answerPlan" class="rounded-xl p-4 bg-rose-50 dark:bg-rose-950 space-y-3"><h3 class="font-bold text-sm">{{ examMode ? '原卷参考答案 · 按小问对照查漏' : props.documentSource ? '本节原文要点（非自动评分标准）' : answerEdition === 'concise' ? '精简版必背句（按资料原文拆分）' : '这道题的答题骨架' }}</h3><div v-for="(step,index) in trainingCard.answerPlan" :key="step.title" class="flex gap-3"><span class="shrink-0 w-6 h-6 rounded-full bg-rose-600 text-white text-xs flex items-center justify-center">{{ index+1 }}</span><div><h4 class="font-semibold text-sm">{{ step.title }}</h4><p class="text-sm leading-relaxed whitespace-pre-wrap break-words mt-1 text-slate-600 dark:text-slate-300">{{ step.text }}</p></div></div></div><ul class="space-y-2 text-sm"><li v-for="point in thoughtPoints" :key="point.label" class="p-2 rounded-lg bg-slate-50 dark:bg-slate-800">{{ point.label }} <span class="text-xs text-slate-500">{{ point.found.length ? `检出：${point.found.join('、')}` : '请核对是否涉及' }}</span></li></ul><button @click="phase = 'cloze';questionMaterialOpen=false;outlineOpen=false" class="px-4 py-2 bg-rose-600 text-white rounded-xl cursor-pointer">进入挖空补全 <ArrowRight class="inline w-4 h-4" /></button></div>
        </template>
        <template v-else-if="phase === 'cloze'">
          <div class="flex gap-2 text-sm"><button @click="difficulty = 'light'" :aria-pressed="difficulty === 'light'" class="px-3 py-1.5 border rounded-lg cursor-pointer" :class="difficulty === 'light' ? 'border-rose-500 text-rose-600' : 'border-slate-200 dark:border-slate-700'">浅挖空</button><button @click="difficulty = 'deep'" :aria-pressed="difficulty === 'deep'" class="px-3 py-1.5 border rounded-lg cursor-pointer" :class="difficulty === 'deep' ? 'border-rose-500 text-rose-600' : 'border-slate-200 dark:border-slate-700'">深挖空 / 提纲</button></div>
          <div v-if="props.documentSource" class="rounded-xl border border-slate-200 dark:border-slate-700 p-3 space-y-2 text-xs"><p class="text-slate-500">默认空取自原文。可增加容易忘的词；重新选词会清空本轮填空，记为使用提示，不影响已保存记录。</p><div class="flex gap-2"><input v-model="manualTerm" aria-label="自定义原文挖空词" placeholder="输入本节原文中的短语" class="flex-1 min-w-0 px-2 py-1.5 border rounded-lg bg-transparent"><button @click="addTerm(manualTerm)" class="px-3 py-1.5 border rounded-lg cursor-pointer">设为空</button></div><p v-if="termError" class="text-rose-600">{{ termError }}</p><p v-if="manualTerms.length" class="text-slate-500">已自选 {{ manualTerms.length }} 词。<button @click="manualTerms=[];answers={};blankChecked=false" class="underline cursor-pointer">恢复默认空</button></p></div>
          <p v-if="!trainingCard.blanks.length" class="text-sm text-slate-500">本节未自动选出合适的关键词。你可以选词挖空，也可以先读原文，再脱稿复述。</p>
          <div class="text-sm leading-loose whitespace-pre-wrap bg-slate-50 dark:bg-slate-800 p-4 rounded-xl"><template v-for="(segment,index) in segments" :key="`${difficulty}-${index}`"><span v-if="!segment.blank">{{ segment.text }}</span><input v-else v-model="answers[segment.blank]" :aria-label="`第${segment.blank}空`" :disabled="blankChecked" class="inline-block max-w-full w-32 mx-1 px-2 py-1 border-b-2 border-rose-300 bg-white dark:bg-slate-900 rounded text-rose-700 dark:text-rose-300" /></template></div>
          <div class="space-y-2"><div v-for="blank in trainingCard.blanks" :key="blank.id" class="flex flex-wrap items-center gap-2 text-xs"><span>第{{ blank.id }}空</span><button v-if="!blankChecked" @click="showHint(blank.id)" class="text-amber-700 dark:text-amber-400 underline cursor-pointer"><Lightbulb class="w-3 h-3 inline" /> {{ !hints[blank.id] ? '首字提示' : '显示答案' }}</button><span v-if="hints[blank.id] && !blankChecked" class="text-amber-700 dark:text-amber-400">{{ hints[blank.id] === 1 ? blank.answer.slice(0,1) + '…' : blank.answer }}</span></div></div>
          <button v-if="!blankChecked" @click="blankChecked = true" class="px-4 py-2 bg-rose-600 text-white rounded-xl cursor-pointer">核对填空</button>
          <div v-else class="space-y-3"><p class="text-sm">关键词匹配 {{ blankResults.filter(b => b.correct).length }}/{{ trainingCard.blanks.length }}，不计作考试分数。</p><ul class="text-sm space-y-1"><li v-for="blank in blankResults" :key="blank.id" :class="blank.correct ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-600'">第{{ blank.id }}空：{{ blank.correct ? '匹配' : '请核对' }} · 参考：{{ blank.answer }} · 我的填写：{{ blank.value || '未填' }}</li></ul><button @click="beginRecall" class="px-4 py-2 bg-rose-600 text-white rounded-xl cursor-pointer">隐藏答案，脱稿回忆</button></div>
        </template>
        <template v-else-if="phase === 'recall'">
          <p class="text-sm text-slate-500">{{ examMode ? "再次只看题目材料，按小问重新作答，补齐上一轮漏掉的知识点、论证和材料联系。" : active.mindmap ? "现在不看原图，按上级主题 → 下级要点复述，检查时间、事件和意义是否对应。" : "现在不看答案，重新写出完整提纲，尽量补上联系材料的句子。" }}</p>
          <textarea v-model="recall" :disabled="recallChecked" aria-label="我的脱稿回答" rows="6" placeholder="原理是什么 → 怎样展开 → 怎样联系材料…" class="w-full p-3 border border-slate-200 dark:border-slate-700 rounded-xl bg-transparent text-sm" />
          <div v-if="!recallChecked" class="flex flex-wrap gap-2"><button @click="recallChecked = true" :disabled="!recall.trim()" class="px-4 py-2 bg-rose-600 text-white rounded-xl disabled:opacity-40 cursor-pointer">提交回忆，对照要点</button><button @click="recalledOrally = true; recallChecked = true" class="px-4 py-2 border border-slate-200 dark:border-slate-700 rounded-xl cursor-pointer">已口头复述，自己对照</button></div>
          <div v-else class="space-y-3"><p class="text-xs text-slate-500">{{ recalledOrally ? '未录音识别，请自行检查下面的论证要点。' : '关键词核对不能识别否定、逻辑错误或材料分析是否充分，请对照要点自评。' }}</p><ul class="space-y-2 text-sm"><li v-for="point in recallPoints" :key="point.label" class="p-2 rounded-lg bg-slate-50 dark:bg-slate-800">{{ point.label }} · {{ point.found.length ? '检出相关关键词，仍需核对论证' : '未检出关键词，请自行核对' }}</li></ul><p v-if="assisted" class="text-xs text-amber-700 dark:text-amber-400">本轮查看过提示或原文，最高记录为“提示后会”。</p><div class="flex flex-wrap gap-2"><button @click="finish('again')" class="px-4 py-2 border border-slate-200 dark:border-slate-700 rounded-xl cursor-pointer">还不会 · 10分钟后再背</button><button @click="finish('assisted')" class="px-4 py-2 border border-amber-300 text-amber-700 dark:text-amber-400 rounded-xl cursor-pointer">提示后会 · 明天复习</button><button @click="finish('independent')" :disabled="assisted" class="px-4 py-2 bg-rose-600 text-white rounded-xl cursor-pointer disabled:opacity-40 disabled:cursor-default">{{ assisted ? '本轮用过提示，暂不记独立会' : '自评独立会 · 3天后复习' }}</button></div></div>
        </template>
        <template v-else-if="phase === 'done'"><div class="p-5 bg-emerald-50 dark:bg-emerald-950 rounded-xl"><h3 class="font-bold text-emerald-800 dark:text-emerald-300"><Check class="w-5 h-5 inline" /> 本轮记录已保存</h3><p class="text-sm text-emerald-700 dark:text-emerald-400 mt-2">{{ label(reviews[activeId]) }} · 下次复习 {{ new Date(reviews[activeId]?.dueAt).toLocaleString('zh-CN') }}</p><p class="text-xs text-slate-500 mt-2">{{ owner === 'guest' ? '访客记录保存在本机。' : '已交给当前账号的云同步队列。' }}</p></div><button @click="nextCard" class="px-4 py-2 bg-rose-600 text-white rounded-xl cursor-pointer">{{ dueCards.some(c => c.id !== activeId) ? '下一张待背卡' : '返回卡片列表' }}</button></template>
        <div v-if="active.commonMistake && (recallChecked || phase === 'done')" class="p-4 bg-amber-50 dark:bg-amber-950 rounded-xl"><h3 class="text-sm font-bold text-amber-800 dark:text-amber-200">这题最容易丢的点</h3><p class="text-sm text-amber-800 dark:text-amber-200 mt-2 leading-relaxed">{{ active.commonMistake }}</p></div>
        <button v-if="phase === 'done' && active.transfer && variant !== 'transfer'" @click="start(active, false, 'transfer')" class="w-full p-4 text-left border border-rose-200 dark:border-rose-800 rounded-xl cursor-pointer"><span class="text-sm text-rose-600 font-semibold">换个问法，再检验一次 →</span><p class="text-sm mt-2">{{ active.transfer }}</p></button>
        <div class="border-t border-slate-100 dark:border-slate-800 pt-4 space-y-3">
          <button @click="openSource" :aria-expanded="sourceOpen" class="text-sm text-slate-500 underline cursor-pointer"><BookOpen class="inline w-4 h-4" /> {{ sourceOpen ? '收起资料摘录' : '查看资料摘录（记为使用提示）' }}</button>
          <div v-if="sourceOpen" class="p-3 rounded-xl bg-slate-50 dark:bg-slate-800 text-sm whitespace-pre-wrap leading-relaxed"><p class="text-xs text-slate-500 mb-2">{{ sourceLabel }} · {{ answerEdition === 'concise' ? '精简版对应原文' : '摘录仅用于本卡对照' }}</p>{{ trainingCard.excerpt }}<ul v-if="trainingCard.sourceRefs" class="text-xs mt-4 space-y-1 text-slate-500"><li v-for="ref in trainingCard.sourceRefs" :key="ref.file + ref.page">交叉出处：{{ ref.file }} · PDF第{{ ref.page }}页 · {{ ref.kind }}</li></ul></div>
          <label class="block text-sm font-semibold" for="recall-note">本卡错点 / 个人笔记</label><textarea id="recall-note" v-model="personalNote" rows="2" placeholder="例如：总是漏掉联系材料；把两种尺度写反了…" class="w-full p-3 border border-slate-200 dark:border-slate-700 rounded-xl bg-transparent text-sm" />
          <div class="flex items-center gap-3"><button @click="saveNote" class="px-3 py-2 text-sm border border-slate-200 dark:border-slate-700 rounded-xl cursor-pointer">保存本卡笔记</button><span v-if="feedback" role="status" class="text-xs text-emerald-700 dark:text-emerald-400">{{ feedback }}</span></div>
        </div>
      </section>
    </template>
  </div>
</template>
