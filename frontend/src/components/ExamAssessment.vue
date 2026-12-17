<script setup>
import { computed, ref, watch } from 'vue';
import { api } from '../api';
import { auth } from '../auth';
import { isXiao4Workbook, isXiao8Workbook } from '../workbookUtils';
import { gradePaper } from '../examScoring';

const props = defineProps({ workbooks: { type: Array, default: () => [] } });
const papers = computed(() => props.workbooks.filter(w => (isXiao4Workbook(w) || isXiao8Workbook(w)) && !/合集|合并/.test(w.name)));
const selected = ref('');
const questions = ref([]);
const answers = ref({});
const activePaper = ref(null);
const result = ref(null);
const busy = ref(false);
const error = ref('');
const notice = ref('');
const confirmSubmit = ref(false);
const onlyWrong = ref(false);
const history = ref([]);
const owner = computed(() => auth.currentUser.value?.username || 'guest');
const storageKey = computed(() => `policy_exam_history_${owner.value}`);
watch(owner, () => {
  questions.value = []; activePaper.value = null; result.value = null; answers.value = {}; error.value = ''; notice.value = ''; confirmSubmit.value = false;
  try { const saved = JSON.parse(localStorage.getItem(storageKey.value) || '[]'); history.value = Array.isArray(saved) ? saved : []; }
  catch { history.value = []; }
}, { immediate: true });
const answered = computed(() => questions.value.filter(q => answers.value[q.id]?.length).length);
const rows = computed(() => result.value ? result.value.rows.filter(q => !onlyWrong.value || !q.correct) : questions.value);

async function start() {
  if (!selected.value || busy.value) return;
  busy.value = true; error.value = ''; notice.value = '';
  const startedOwner = owner.value;
  try {
    const paper = papers.value.find(w => String(w.id) === String(selected.value));
    if (!paper) throw new Error('请选择一套试卷');
    const list = await api.getQuestions(paper.id, { status: 'all' });
    if (owner.value !== startedOwner) return;
    const check = gradePaper(list, {});
    if (list.length !== 33 || check.maxScore !== 50 || list.filter(q => q.question_type === 'single').length !== 16 || new Set(list.map(q => q.id)).size !== 33) {
      throw new Error('本卷不是完整的 16 道单选 + 17 道多选，请先在题库中校对后再测评');
    }
    activePaper.value = { id: paper.id, name: paper.name, startedAt: Date.now() };
    questions.value = list; answers.value = {}; result.value = null; confirmSubmit.value = false; onlyWrong.value = false;
  } catch (e) { error.value = e.message || '加载失败，请重试'; }
  finally { busy.value = false; }
}
function choose(q, key) {
  if (result.value) return;
  const current = answers.value[q.id] || '';
  answers.value[q.id] = q.question_type === 'single' ? (current === key ? '' : key) :
    (current.includes(key) ? current.replace(key, '') : current + key);
}
function submit() {
  if (result.value) return;
  try {
    result.value = gradePaper(questions.value, answers.value);
    confirmSubmit.value = false;
    const record = { id: Date.now(), name: activePaper.value.name, score: result.value.score, maxScore: result.value.maxScore,
      date: new Date().toISOString(), seconds: Math.round((Date.now() - activePaper.value.startedAt) / 1000) };
    history.value = [record, ...history.value].slice(0, 50);
    try { localStorage.setItem(storageKey.value, JSON.stringify(history.value)); }
    catch { notice.value = '本次成绩已生成，但浏览器存储不可用，成绩记录未能保存。'; }
  } catch (e) { error.value = e.message; }
}
</script>

<template>
  <section class="bg-white border border-rose-200 rounded-2xl p-4 sm:p-6 mb-6 space-y-4">
    <div>
      <h2 class="text-lg font-bold text-slate-800">肖四肖八 · 整卷测评</h2>
      <p class="text-xs text-slate-500 mt-1">选择题满分 50 分：单选每题 1 分，多选每题 2 分，少选、多选、错选及未答均为 0 分。交卷后显示答案与解析。主观题不计入。</p>
    </div>
    <div v-if="!activePaper || result" class="flex flex-wrap gap-2">
      <select v-model="selected" aria-label="选择测评试卷" class="border border-slate-200 rounded-xl p-2 text-sm flex-1 min-w-0">
        <option value="">请选择肖四或肖八的一套试卷</option>
        <option v-for="w in papers" :key="w.id" :value="w.id">{{ w.name }}</option>
      </select>
      <button @click="start" :disabled="!selected || busy" class="bg-rose-600 text-white rounded-xl px-4 py-2 disabled:opacity-50 cursor-pointer">{{ busy ? '加载中…' : '开始新测评' }}</button>
      <p v-if="!papers.length" class="w-full text-sm text-slate-500">暂无可用试卷，请先导入肖四或肖八分卷。</p>
    </div>
    <p v-if="error" role="alert" class="text-sm text-rose-600">{{ error }}</p>
    <p v-if="notice" role="status" class="text-sm text-amber-700">{{ notice }}</p>
    <template v-if="activePaper">
      <h3 class="font-bold text-slate-800">{{ activePaper.name }}</h3>
      <div v-if="result" class="bg-rose-50 p-4 rounded-xl space-y-2" aria-live="polite">
        <p class="text-3xl font-bold text-rose-600">{{ result.score }} <span class="text-sm">/ {{ result.maxScore }} 分</span></p>
        <p class="text-sm text-slate-700">单选 {{ result.singleScore }}/16 分 · 多选 {{ result.multipleScore }}/34 分 · 答对 {{ result.correctCount }}/33 题 · 未答 {{ result.unanswered }} 题</p>
        <label class="text-sm flex items-center gap-2"><input type="checkbox" v-model="onlyWrong">只看错题与未答题</label>
      </div>
      <p v-else class="text-sm text-slate-600">已答 {{ answered }}/{{ questions.length }} 题 · 答案暂存于当前页面，离开或刷新将丢失未交卷作答。</p>
      <div class="max-h-[65vh] overflow-y-auto space-y-5 pr-1">
        <article v-for="q in rows" :key="q.id" class="border border-slate-200 rounded-xl p-3 sm:p-4 space-y-3">
          <p class="text-xs text-slate-500">第 {{ q.question_num }} 题 · {{ q.question_type === 'single' ? '单选（1分）' : '多选（2分）' }}</p>
          <p class="text-sm text-slate-800 whitespace-pre-wrap">{{ q.stem }}</p>
          <div class="space-y-2">
            <button v-for="o in q.options" :key="o.key" @click="choose(q, o.key)" :disabled="!!result" :aria-pressed="(answers[q.id] || '').includes(o.key)" class="w-full text-left text-sm border rounded-xl p-3 disabled:cursor-default cursor-pointer" :class="(answers[q.id] || '').includes(o.key) ? 'border-rose-500 bg-rose-50 text-rose-800' : 'border-slate-200 text-slate-700'">{{ o.key }}. {{ o.value }}</button>
          </div>
          <div v-if="result" class="text-sm space-y-2">
            <p :class="q.correct ? 'text-emerald-700' : 'text-rose-700'">{{ q.correct ? '正确' : '未得分' }} · 得分 {{ q.earned }}/{{ q.points }} · 我的答案：{{ q.userAnswer || '未答' }} · 正确答案：{{ q.answer }}</p>
            <p class="text-slate-600 whitespace-pre-wrap">{{ q.explanation || '暂无解析' }}</p>
          </div>
        </article>
        <p v-if="result && !rows.length" class="text-sm text-emerald-700">全部答对，没有错题！</p>
      </div>
      <div v-if="!result" class="space-y-2">
        <button v-if="!confirmSubmit" @click="confirmSubmit = true" class="bg-rose-600 text-white rounded-xl px-5 py-2 cursor-pointer">交卷判分</button>
        <div v-else class="bg-amber-50 p-3 rounded-xl text-sm space-y-2">
          <p>还有 {{ questions.length - answered }} 题未答，交卷后不能修改本次答案。确认交卷？</p>
          <button @click="submit" class="bg-rose-600 text-white rounded-lg px-4 py-2 mr-2 cursor-pointer">确认交卷</button>
          <button @click="confirmSubmit = false" class="px-4 py-2 border rounded-lg cursor-pointer">继续作答</button>
        </div>
      </div>
    </template>
    <details v-if="history.length" class="border-t border-slate-100 pt-3">
      <summary class="text-sm font-bold text-slate-700 cursor-pointer">本机成绩记录（最近 {{ history.length }} 次）</summary>
      <p class="text-xs text-slate-500 my-2">按当前账号保存在此浏览器，暂不跨设备同步。</p>
      <ul class="space-y-2 max-h-56 overflow-y-auto">
        <li v-for="h in history" :key="h.id" class="text-xs text-slate-600 border-b border-slate-100 pb-2">{{ h.name }} · <strong>{{ h.score }}/{{ h.maxScore }} 分</strong> · {{ new Date(h.date).toLocaleString('zh-CN') }} · 用时 {{ Math.floor(h.seconds / 60) }}分{{ h.seconds % 60 }}秒</li>
      </ul>
    </details>
  </section>
</template>
