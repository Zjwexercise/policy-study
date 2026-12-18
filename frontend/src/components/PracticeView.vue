<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue';
import { api, normalizeQuestion } from '../api';
import confetti from 'canvas-confetti';
import { 
  Check, 
  X, 
  Star, 
  FileText, 
  ChevronLeft, 
  ChevronRight, 
  RotateCcw, 
  Shuffle, 
  LayoutGrid, 
  HelpCircle,
  Eye,
  Send,
  Sparkles,
  BookOpen,
  Swords,
  CheckSquare,
  CheckCircle2,
  Dices,
  Copy,
  Languages
} from 'lucide-vue-next';
import AnswerSheetModal from './AnswerSheetModal.vue';
import NoteModal from './NoteModal.vue';
import ConfirmModal from './ConfirmModal.vue';
import CorrectRewardModal from './CorrectRewardModal.vue';
import AnnouncementModal from './AnnouncementModal.vue';
import { Ghost } from 'lucide-vue-next';
import { currentLang, isThai, t } from '../i18n';
import { translateQuestion } from '../translateService';
import {
  isXiao4Workbook,
  isXiao8Workbook,
  is1000Workbook as checkIs1000Workbook,
  isZhentiWorkbook,
  isTaojuanWorkbook
} from '../workbookUtils';

const props = defineProps({
  workbookId: {
    type: [Number, String],
    default: null
  },
  workbooks: {
    type: Array,
    default: () => []
  },
  initialStatus: {
    type: String,
    default: 'all'
  },
  initialRedo: {
    type: Boolean,
    default: false
  }
});

const emit = defineEmits(['switch-tab', 'switch-workbook', 'refresh-workbooks']);

const questions = ref([]);
const loading = ref(false);
const currentIndex = ref(0);
const selectedOptions = ref([]); // For multiple choice
const showAnswerSheet = ref(false);
const showNoteModal = ref(false);
const showResetModal = ref(false);
const resettingWorkbook = ref(false);
const hideKilled = ref(true); // 隐藏已斩熟题（熟题不再重复刷）
const toastMsg = ref('');

const showToast = (msg) => {
  toastMsg.value = msg;
  setTimeout(() => {
    if (toastMsg.value === msg) {
      toastMsg.value = '';
    }
  }, 2200);
};

// 单选题作答模式：false 为按 Enter/确认作答提交 (防手抖误触，支持改选)；true 为即选即判
const singleAutoSubmit = ref(localStorage.getItem('policy_single_auto_submit') === 'true');
const toggleSingleAutoSubmit = () => {
  singleAutoSubmit.value = !singleAutoSubmit.value;
  localStorage.setItem('policy_single_auto_submit', String(singleAutoSubmit.value));
  showToast(singleAutoSubmit.value ? '已切换为：单选题点击立即判题' : '已切换为：单选题按Enter确认提交');
};

// ==========================================
// 🌐 智能泰语自动翻译系统 (Thai Bilingual Translation)
// ==========================================
const showTranslation = ref(localStorage.getItem('policy_show_trans') === 'true' || currentLang.value === 'th');
const autoTranslate = ref(localStorage.getItem('policy_auto_trans') !== 'false');
const isTranslating = ref(false);
const translationsCache = ref({}); // { [qid]: { stem, options, explanation } }

const currentTranslation = computed(() => {
  if (!currentQuestion.value) return null;
  return translationsCache.value[currentQuestion.value.id] || null;
});

const loadQuestionTranslation = async (q = currentQuestion.value, force = false) => {
  if (!q) return;
  if (!force && translationsCache.value[q.id]) return;

  isTranslating.value = true;
  try {
    const data = await translateQuestion(q, 'th');
    if (data) {
      translationsCache.value[q.id] = data;
    }
  } catch (err) {
    console.warn('获取题目泰语翻译失败:', err);
  } finally {
    isTranslating.value = false;
  }
};

const toggleTranslation = async () => {
  showTranslation.value = !showTranslation.value;
  try {
    localStorage.setItem('policy_show_trans', String(showTranslation.value));
  } catch (e) {}
  if (showTranslation.value && currentQuestion.value) {
    await loadQuestionTranslation(currentQuestion.value);
  }
};

const toggleAutoTranslate = () => {
  autoTranslate.value = !autoTranslate.value;
  try {
    localStorage.setItem('policy_auto_trans', String(autoTranslate.value));
  } catch (e) {}
  showToast(autoTranslate.value ? '已开启：切换题目自动翻译为泰语' : '已关闭：切换题目自动翻译');
  if (autoTranslate.value && !showTranslation.value) {
    showTranslation.value = true;
    loadQuestionTranslation();
  }
};

// ==========================================
// 📋 一键复制解析与完整题目逻辑
// ==========================================
const copySuccess = ref(false);

const copyTextToClipboard = async (text, toastMessage = '解析已复制到剪贴板') => {
  if (!text) return;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
    } else {
      const textArea = document.createElement('textarea');
      textArea.value = text;
      textArea.style.position = 'fixed';
      textArea.style.left = '-999999px';
      textArea.style.top = '-999999px';
      document.body.appendChild(textArea);
      textArea.focus();
      textArea.select();
      document.execCommand('copy');
      textArea.remove();
    }
    copySuccess.value = true;
    showToast(toastMessage);
    setTimeout(() => {
      copySuccess.value = false;
    }, 2000);
  } catch (err) {
    console.error('复制失败', err);
    showToast('已选中文本，请使用 Ctrl+C 复制');
  }
};

const copyExplanation = () => {
  if (!currentQuestion.value) return;
  const exp = currentQuestion.value.explanation || '暂无解析';
  copyTextToClipboard(exp, '📋 考点深度解析已复制到剪贴板！');
};

const copyFullQuestion = () => {
  if (!currentQuestion.value) return;
  const q = currentQuestion.value;
  const opts = (q.options || []).map((o, idx) => {
    const key = o && typeof o === 'object' ? o.key : String.fromCharCode(65 + idx);
    const val = o && typeof o === 'object' ? o.value : o;
    return `${key}. ${val}`;
  }).join('\n');
  const typeText = q.question_type === 'multiple' ? '多项选择题' : '单项选择题';
  const fullText = `【${typeText}】第${q.question_num}题：${q.stem}\n\n${opts}\n\n【官方正确答案】${q.answer}\n\n【考点深度精析】\n${q.explanation || '暂无详细解析'}`;
  copyTextToClipboard(fullText, '📋 完整试题、选项与解析已一键复制！');
};

// 当前练习册名称与是否属于1000题
const currentWorkbookName = computed(() => {
  if (props.workbookId === 'all') return '🌟 全部题库大综合';
  if (props.workbookId === 'random') return '🎲 跨题库·盲盒随机抽题';
  const wb = props.workbooks.find(w => w.id === props.workbookId || String(w.id) === String(props.workbookId));
  return wb ? wb.name : '练习题库';
});

const is1000Workbook = computed(() => {
  if (props.workbookId === 'all') return false;
  const name = currentWorkbookName.value;
  return name.includes('1000题') || (typeof props.workbookId === 'number' && props.workbookId >= 34 && props.workbookId <= 39);
});

const totalQuestionsAll = computed(() => {
  return props.workbooks.reduce((sum, w) => sum + (w.total_questions || 0), 0);
});

const xiao4Workbooks = computed(() => {
  return props.workbooks.filter(isXiao4Workbook);
});

const xiao8Workbooks = computed(() => {
  return props.workbooks.filter(isXiao8Workbook);
});

const ti1000Workbooks = computed(() => {
  return props.workbooks.filter(checkIs1000Workbook);
});

const zhentiWorkbooks = computed(() => {
  return props.workbooks.filter(isZhentiWorkbook);
});

const taojuanWorkbooks = computed(() => {
  return props.workbooks.filter(isTaojuanWorkbook);
});

const handleWorkbookSelectChange = (val) => {
  emit('switch-workbook', val === 'all' || val === 'random' ? val : Number(val));
};

// ========================================================
// 独立挑战自测状态隔离 (Drill Session)
// 用于：跨题库抽题自测、错题专攻演练与单题随时重新自测
// 铁律：自测作答独立判题对比，绝不清空原试卷历史做题记录！
// ========================================================
const drillStates = ref({});
const getDrillState = (qid) => {
  if (!qid) return { active: false, selected: [], isSubmitted: false, isCorrect: null, userAns: '' };
  if (!drillStates.value[qid]) {
    drillStates.value[qid] = {
      active: false,
      selected: [],
      isSubmitted: false,
      isCorrect: null,
      userAns: ''
    };
  }
  return drillStates.value[qid];
};

const isRandomOrder = ref(false);

// 跨题库全局随机盲盒抽题
const triggerGlobalRandomQuestion = async () => {
  emit('switch-workbook', 'all');
  isRandomOrder.value = true;
  await loadQuestions();
  if (questions.value.length > 0) {
    const rIdx = Math.floor(Math.random() * questions.value.length);
    currentIndex.value = rIdx;
    const q = questions.value[rIdx];
    // 盲盒抽题：若该题已作答，开启独立挑战自测，让考生真正能动脑挑战
    if (q && q.user_answer) {
      const ds = getDrillState(q.id);
      ds.active = true;
      ds.selected = [];
      ds.isSubmitted = false;
      ds.isCorrect = null;
      ds.userAns = '';
    }
    showToast(`🎲 全真盲盒抽题：已为你随机抽取【${q.workbook_name || '全真合集'}】第 ${q.question_num} 题！`);
  }
};

// 筛选条件
const selectedCategory = ref('全部');
const selectedType = ref('全部');
const selectedStatus = ref(props.initialStatus || 'all'); // all, unattempted, wrong, starred
const redoWrongMode = ref(props.initialRedo || false);

watch(() => props.initialStatus, (newVal) => {
  if (newVal) selectedStatus.value = newVal;
});

watch(() => props.initialRedo, (newVal) => {
  redoWrongMode.value = !!newVal;
});

const defaultCategories = ['全部', '马原', '毛中特', '习思想', '史纲', '思修', '时政'];
const categories = computed(() => {
  const wbId = Number(props.workbookId);
  // 单学科 1000 题分册（34马原、35毛中特、36习思想、37史纲、38思修）：自适应显示章节标签
  if (wbId >= 34 && wbId <= 38) {
    const chapters = new Set();
    questions.value.forEach(q => {
      if (q.category && q.category !== '综合') {
        chapters.add(q.category);
      }
    });
    if (chapters.size > 0) {
      const sorted = Array.from(chapters).sort((a, b) => {
        if (a === '导论' || a === '序章') return -1;
        if (b === '导论' || b === '序章') return 1;
        const numA = parseInt(a.replace(/\D/g, '')) || 0;
        const numB = parseInt(b.replace(/\D/g, '')) || 0;
        return numA - numB;
      });
      return ['全部', ...sorted];
    }
  }
  return defaultCategories;
});
const types = [
  { id: '全部', label: '全部题型' },
  { id: 'single', label: '单选题' },
  { id: 'multiple', label: '多选题' }
];

const currentQuestion = computed(() => {
  if (questions.value.length === 0) return null;
  return questions.value[currentIndex.value] || null;
});

const hasAnsweredCurrent = computed(() => {
  if (!currentQuestion.value) return false;
  return currentQuestion.value.user_answer !== null && 
         currentQuestion.value.user_answer !== undefined && 
         currentQuestion.value.user_answer !== '';
});

// 加载题目
const loadQuestions = async () => {
  if (!props.workbookId) return;
  loading.value = true;
  try {
    const isRandomWb = props.workbookId === 'random';
    const targetWbId = isRandomWb ? 'all' : props.workbookId;
    if (isRandomWb) {
      isRandomOrder.value = true;
    }

    const params = {};
    if (selectedCategory.value !== '全部') params.category = selectedCategory.value;
    if (selectedType.value !== '全部') params.question_type = selectedType.value;
    if (selectedStatus.value !== 'all') params.status = selectedStatus.value;
    if (redoWrongMode.value) {
      params.redo = true;
    }
    params.hide_killed = hideKilled.value;

    let data = await api.getQuestions(targetWbId, params);
    // 仅当用户明确点击“清空重做”触发 redoWrongMode 时，才清空前端回填选项
    if (redoWrongMode.value) {
      data = data.map(q => ({
        ...q,
        user_answer: null,
        is_correct: null
      }));
    }
    if (isRandomOrder.value) {
      data = [...data].sort(() => Math.random() - 0.5);
    }
    questions.value = (data || []).map(normalizeQuestion);
    
    // 刷新或切回时精准保留用户当前作答题号，绝不再倒退回第 1 题
    if (redoWrongMode.value) {
      currentIndex.value = 0;
    } else {
      const savedIdxStr = localStorage.getItem('policy_practice_idx_' + targetWbId);
      const savedIdx = parseInt(savedIdxStr, 10);
      if (!isNaN(savedIdx) && savedIdx >= 0 && savedIdx < questions.value.length) {
        currentIndex.value = savedIdx;
      } else {
        currentIndex.value = 0;
      }
    }
    resetSelection();
  } catch (err) {
    console.error('加载题目失败', err);
  } finally {
    loading.value = false;
  }
};

// 监听题号切换并持久化记忆当前题号
watch(currentIndex, (newIdx) => {
  resetSelection(newIdx);
  if (props.workbookId) {
    const isRandomWb = props.workbookId === 'random';
    const targetWbId = isRandomWb ? 'all' : props.workbookId;
    try {
      localStorage.setItem('policy_practice_idx_' + targetWbId, String(newIdx));
    } catch (e) {}
  }
});

const resetSelection = (targetIdx = currentIndex.value) => {
  selectedOptions.value = [];
  const q = questions.value && questions.value[targetIdx];
  if (q && q.user_answer) {
    selectedOptions.value = String(q.user_answer).split('');
  }
};

// 监听练习册或筛选改变
watch(() => props.workbookId, () => {
  selectedCategory.value = '全部';
  selectedType.value = '全部';
  loadQuestions();
});

watch([selectedCategory, selectedType, selectedStatus, isRandomOrder, hideKilled], () => {
  loadQuestions();
});

// 监听题目切换自动触发泰语翻译
watch(() => currentQuestion.value?.id, (newQid) => {
  if (newQid && (showTranslation.value || autoTranslate.value || currentLang.value === 'th')) {
    loadQuestionTranslation();
  }
}, { immediate: true });

// 监听语言切换至泰语时自动启动翻译
watch(currentLang, (newLang) => {
  if (newLang === 'th') {
    showTranslation.value = true;
    loadQuestionTranslation(currentQuestion.value, true);
  }
});

// 当前题目的独立自测计算属性
const currentDrill = computed(() => getDrillState(currentQuestion.value?.id));

// 当前模式下题目是否已处于揭晓/判定状态
const isCurrentQuestionResolved = computed(() => {
  if (!currentQuestion.value) return false;
  const ds = getDrillState(currentQuestion.value.id);
  if (ds.active) {
    return ds.isSubmitted;
  }
  return hasAnsweredCurrent.value;
});

// 当前模式下的判题结果与作答文字
const currentEvalResult = computed(() => {
  if (!currentQuestion.value) return { isCorrect: false, userAns: '' };
  const ds = getDrillState(currentQuestion.value.id);
  if (ds.active && ds.isSubmitted) {
    return {
      isCorrect: ds.isCorrect,
      userAns: ds.userAns
    };
  }
  return {
    isCorrect: currentQuestion.value.is_correct,
    userAns: currentQuestion.value.user_answer
  };
});

// 当前待提交的选项集合（支持普通模式、挑战自测模式）
const currentPendingSelection = computed(() => {
  if (!currentQuestion.value) return [];
  const ds = getDrillState(currentQuestion.value.id);
  if (ds.active) {
    return ds.selected;
  }
  return selectedOptions.value;
});

// 计算选项的独立呈现状态
const getOptionStatus = (optKey) => {
  if (!currentQuestion.value) return { isSelected: false, isCorrect: false, isWrong: false, isResolved: false };

  const stdAns = currentQuestion.value.answer || '';

  // 1. 独立自测挑战模式
  const ds = getDrillState(currentQuestion.value.id);
  if (ds.active) {
    if (!ds.isSubmitted) {
      return {
        isSelected: ds.selected.includes(optKey),
        isCorrect: false,
        isWrong: false,
        isResolved: false
      };
    }
    return {
      isSelected: ds.selected.includes(optKey),
      isCorrect: stdAns.includes(optKey),
      isWrong: ds.userAns.includes(optKey) && !stdAns.includes(optKey),
      isResolved: true
    };
  }

  // 2. 正式题库刷题模式
  if (hasAnsweredCurrent.value) {
    const userAns = currentQuestion.value.user_answer || '';
    return {
      isSelected: userAns.includes(optKey),
      isCorrect: stdAns.includes(optKey),
      isWrong: userAns.includes(optKey) && !stdAns.includes(optKey),
      isResolved: true
    };
  }

  return {
    isSelected: selectedOptions.value.includes(optKey),
    isCorrect: false,
    isWrong: false,
    isResolved: false
  };
};

// 点击选项
const handleOptionClick = (key) => {
  if (!currentQuestion.value) return;

  // 1. 独立挑战自测模式
  const ds = getDrillState(currentQuestion.value.id);
  if (ds.active) {
    if (ds.isSubmitted) return;
    const isMulti = currentQuestion.value.question_type === 'multiple';
    if (!isMulti) {
      ds.selected = [key];
      if (singleAutoSubmit.value) {
        submitDrill();
      }
    } else {
      const idx = ds.selected.indexOf(key);
      if (idx > -1) ds.selected.splice(idx, 1);
      else {
        ds.selected.push(key);
        ds.selected.sort();
      }
    }
    return;
  }

  // 2. 正式题库刷题模式
  if (hasAnsweredCurrent.value) {
    return;
  }

  const isMulti = currentQuestion.value.question_type === 'multiple';
  if (!isMulti) {
    if (singleAutoSubmit.value) {
      selectedOptions.value = [key];
      doSubmit(key);
    } else {
      selectedOptions.value = [key];
    }
  } else {
    const idx = selectedOptions.value.indexOf(key);
    if (idx > -1) {
      selectedOptions.value.splice(idx, 1);
    } else {
      selectedOptions.value.push(key);
      selectedOptions.value.sort();
    }
  }
};

// 手动提交答案（单选或多选通用）
const submitAnswerManual = () => {
  if (!currentQuestion.value) return;

  const ds = getDrillState(currentQuestion.value.id);
  if (ds.active) {
    if (ds.selected.length === 0) {
      showToast('请先选择答案后再确认作答');
      return;
    }
    submitDrill();
    return;
  }

  if (selectedOptions.value.length === 0) {
    showToast('请先选择答案后再确认作答');
    return;
  }
  const ans = selectedOptions.value.join('');
  doSubmit(ans);
};

// 提交多选题答案（向后兼容）
const submitMultiple = () => {
  submitAnswerManual();
};

// 独立挑战自测专用函数
const submitDrill = () => {
  if (!currentQuestion.value) return;
  const ds = getDrillState(currentQuestion.value.id);
  const userAns = ds.selected.join('');
  const cleanUser = Array.from(userAns.toUpperCase()).sort().join('');
  const cleanStd = Array.from(currentQuestion.value.answer.toUpperCase()).sort().join('');
  const isCorrect = cleanUser === cleanStd;

  ds.isSubmitted = true;
  ds.userAns = userAns;
  ds.isCorrect = isCorrect;

  if (isCorrect) {
    confetti({
      particleCount: 25,
      spread: 40,
      origin: { y: 0.8 }
    });
    showToast('🎯 挑战成功！回答正确！');
    triggerCorrectReward();
  } else {
    correctStreak.value = 0;
    showToast('❌ 挑战未通过，建议查看解析复习！');
    triggerWrongPunish();
  }
};

const startDrillOnCurrent = () => {
  if (!currentQuestion.value) return;
  const ds = getDrillState(currentQuestion.value.id);
  ds.active = true;
  ds.selected = [];
  ds.isSubmitted = false;
  ds.isCorrect = null;
  ds.userAns = '';
  showToast('🎯 已开启独立自测：请重新作答（原试卷记录安全完好）');
};

const exitDrillOnCurrent = () => {
  if (!currentQuestion.value) return;
  const ds = getDrillState(currentQuestion.value.id);
  ds.active = false;
  resetSelection();
  showToast('已返回正式答卷视图');
};

const syncDrillToOfficial = async () => {
  if (!currentQuestion.value) return;
  const ds = getDrillState(currentQuestion.value.id);
  if (!ds.userAns) return;
  await doSubmit(ds.userAns);
  ds.active = false;
  showToast('✅ 已将本次自测结果同步为正式答卷记录！');
};

// 提交核心逻辑（正式题库刷题）
const doSubmit = async (answer) => {
  if (!currentQuestion.value) return;
  const curQ = questions.value[currentIndex.value] || currentQuestion.value;
  
  // 1. 同步立即判题与响应式刷新（0毫秒立即出结果与解析，绝不卡顿或等待网络）
  const cleanUser = Array.from(String(answer).toUpperCase()).sort().join('');
  const cleanStd = Array.from(String(curQ.answer || '').toUpperCase()).sort().join('');
  const isCorrect = cleanUser === cleanStd;

  // 强响应式同步：直接更新当前题目对象与当前选中
  curQ.user_answer = answer;
  curQ.is_correct = isCorrect;
  selectedOptions.value = String(answer).split('');

  // 触发小烟花与答对元气鼓励 / 答错鬼图惩罚
  if (isCorrect) {
    confetti({
      particleCount: 25,
      spread: 40,
      origin: { y: 0.8 }
    });
    triggerCorrectReward();
  } else {
    correctStreak.value = 0;
    triggerWrongPunish();
  }

  // 2. 本地持久化（双重保障，即时生效）
  try {
    const targetWbId = curQ.workbook_id || props.workbookId;
    localStorage.setItem(`policy_ans_${targetWbId}_${curQ.id}`, answer);
    localStorage.setItem(`policy_wb_ans_at_${targetWbId}`, String(Date.now()));
    localStorage.setItem(`policy_cor_${curQ.id}`, isCorrect ? '1' : '0');
    if (!isCorrect) {
      const curWrong = Number(localStorage.getItem(`policy_wrong_cnt_${targetWbId}_${curQ.id}`) || 0);
      localStorage.setItem(`policy_wrong_cnt_${targetWbId}_${curQ.id}`, String(curWrong + 1));
      localStorage.setItem(`policy_wrong_master_${curQ.id}`, '0');
    }
  } catch (e) {
    console.warn('本地保存作答失败', e);
  }

  // 3. 后台异步提交与云端同步（网络慢或离线时绝不阻塞当前页面）
  try {
    const targetWbId = curQ.workbook_id || props.workbookId;
    api.submitAnswer(targetWbId, curQ.id, answer).then(() => {
      emit('refresh-workbooks');
    }).catch(err => {
      console.warn('后台同步失败（本地已保存）:', err);
    });
  } catch (err) {
    // 忽略异步网络错误
  }
};

// 错题专攻：开启当前练习列表中所有错题的全新自测轮次（绝不抹除正式答卷数据）
const handleResetWrongPractice = () => {
  if (!confirm('确定开启错题全新挑战演练吗？\n\n所有错题将进入独立重测模式，供你全新作答！\n（安全保障：原练习册正式答题记录与答卷完整保留）')) return;
  for (const q of questions.value) {
    const ds = getDrillState(q.id);
    ds.active = true;
    ds.selected = [];
    ds.isSubmitted = false;
    ds.isCorrect = null;
    ds.userAns = '';
  }
  currentIndex.value = 0;
  resetSelection();
  showToast('✨ 错题挑战演练已开启，请开始全新作答！');
};

// 打开重刷本卷确认弹窗
const handleResetCurrentWorkbook = () => {
  if (!props.workbookId || props.workbookId === 'all' || props.workbookId === 'random') return;
  showResetModal.value = true;
};

// 执行重置当前试卷进度（二刷/全新重做本卷）
const confirmResetCurrentWorkbook = async () => {
  if (!props.workbookId || props.workbookId === 'all' || props.workbookId === 'random') return;
  const name = currentWorkbookName.value;
  resettingWorkbook.value = true;
  try {
    loading.value = true;
    await api.resetWorkbook(props.workbookId);
    drillStates.value = {};
    selectedOptions.value = [];
    selectedStatus.value = 'all';
    selectedCategory.value = '全部';
    selectedType.value = '全部';
    redoWrongMode.value = false;
    currentIndex.value = 0;
    try {
      localStorage.removeItem('policy_practice_idx_' + props.workbookId);
    } catch (e) {}
    await loadQuestions();
    emit('refresh-workbooks');
    showResetModal.value = false;
    showToast(`🎉【${name}】已成功重置！已回到第 1 题，开启全新二刷！`);
  } catch (err) {
    showToast('重置失败: ' + err.message);
  } finally {
    resettingWorkbook.value = false;
    loading.value = false;
  }
};

// 收藏切换
const toggleStar = async () => {
  if (!currentQuestion.value) return;
  const nextVal = !currentQuestion.value.is_starred;
  try {
    const targetWbId = currentQuestion.value.workbook_id || props.workbookId;
    await api.toggleStar(targetWbId, currentQuestion.value.id, nextVal);
    currentQuestion.value.is_starred = nextVal;
  } catch (err) {
    console.error('收藏失败', err);
  }
};

// 斩杀/复活熟题切换
const toggleKill = async () => {
  if (!currentQuestion.value) return;
  const nextVal = !currentQuestion.value.is_killed;
  try {
    const targetWbId = currentQuestion.value.workbook_id || props.workbookId;
    await api.toggleKillQuestion(targetWbId, currentQuestion.value.id, nextVal);
    currentQuestion.value.is_killed = nextVal ? 1 : 0;
    if (nextVal) {
      showToast('⚔️ 熟题已斩杀！后续刷题将自动跳过此题');
    } else {
      showToast('🛡️ 题目已复活，已重新加入练习题库');
    }
  } catch (err) {
    console.error('斩题操作失败', err);
    showToast('操作失败，请重试');
  }
};

// 移出错题本 / 重新收录
const toggleMasterFromPractice = async () => {
  if (!currentQuestion.value) return;
  const nextStatus = !currentQuestion.value.is_mastered;
  try {
    await api.toggleMasterWrong(currentQuestion.value.id, nextStatus);
    currentQuestion.value.is_mastered = nextStatus;
    showToast(nextStatus ? '🏆 已成功移出错题集！' : '已重新收录进错题集');
  } catch (err) {
    showToast('操作失败: ' + err.message);
  }
};

// 切换上/下一题
const prevQuestion = () => {
  if (document.activeElement && typeof document.activeElement.blur === 'function') {
    document.activeElement.blur();
  }
  if (currentIndex.value > 0) {
    currentIndex.value--;
    resetSelection(currentIndex.value);
  }
};

const nextQuestion = () => {
  if (document.activeElement && typeof document.activeElement.blur === 'function') {
    document.activeElement.blur();
  }
  if (currentIndex.value < questions.value.length - 1) {
    currentIndex.value++;
    resetSelection(currentIndex.value);
  }
};

// 答对夸夸鼓励奖励机制（可随时手动一键开关）
const rewardBaseUrl = import.meta.env.BASE_URL;
const REWARD_CARDS = [
  { img: `${rewardBaseUrl}reward-1.jpg`, name: '元气学姐 · 晴夏' },
  { img: `${rewardBaseUrl}reward-2.jpg`, name: '银发学霸 · 艾莉' },
  { img: `${rewardBaseUrl}reward-3.jpg`, name: '比心应援 · 蓝莓' },
  { img: `${rewardBaseUrl}reward-4.jpg`, name: '送礼鼓励 · 桃奈' },
  { img: `${rewardBaseUrl}reward-5.jpg`, name: '清凉补给 · 柚子' },
  { img: `${rewardBaseUrl}reward-6.jpg`, name: '风纪监督 · 凛音' },
  { img: `${rewardBaseUrl}reward-7.jpg`, name: '温柔同桌 · 汐颜' },
  { img: `${rewardBaseUrl}reward-8.jpg`, name: '高冷学姐 · 绯樱' }
];
const REWARD_QUOTES = [
  '太稳啦！这道政治题直接秒杀，上岸稳稳的！✨',
  '哇塞全对！肖四肖八在你面前都是小菜一碟～🌸',
  '学姐给你比个大大的心！保持这个手感，政治 40+ 稳拿！💖',
  '这波思路绝了！离一战成硕又迈进一大步啦～🎉',
  '答得又快又准！偷偷给你加满今日份元气值 ⚡',
  '真棒呀！休息两秒看看美图，下一题继续轻松拿下！🌟',
  '厉害厉害！这个考点已经彻底焊死在脑子里啦～📚',
  '状态火热！继续连胜，上岸通知书正在向你招手！🎓',
  '完美作答！给你递一杯冰水润润嗓子，考研加油！🧊',
  '不愧是你！连干扰项都被一眼看穿，太强了！👏'
];
const rewardEnabled = ref(localStorage.getItem('policy_reward_cheer_enabled') !== 'false');
const showRewardModal = ref(false);
const activeReward = ref(null);
const correctStreak = ref(0);
let lastRewardIdx = -1;

const toggleRewardCheer = () => {
  rewardEnabled.value = !rewardEnabled.value;
  try { localStorage.setItem('policy_reward_cheer_enabled', String(rewardEnabled.value)); } catch (e) {}
  showToast(rewardEnabled.value ? '🌸 已开启答对夸夸奖励：每答对一题弹出元气鼓励！' : '🔕 已关闭答对夸夸奖励弹窗');
};

const disableRewardFromModal = () => {
  showRewardModal.value = false;
  rewardEnabled.value = false;
  try { localStorage.setItem('policy_reward_cheer_enabled', 'false'); } catch (e) {}
  showToast('🔕 已关闭答对夸夸奖励（顶部工具栏可随时重新开启）');
};

const triggerCorrectReward = () => {
  correctStreak.value += 1;
  if (!rewardEnabled.value) return;
  let idx = Math.floor(Math.random() * REWARD_CARDS.length);
  if (REWARD_CARDS.length > 1 && idx === lastRewardIdx) {
    idx = (idx + 1) % REWARD_CARDS.length;
  }
  lastRewardIdx = idx;
  const card = REWARD_CARDS[idx];
  const quote = REWARD_QUOTES[Math.floor(Math.random() * REWARD_QUOTES.length)];
  activeReward.value = { ...card, quote };
  showRewardModal.value = true;
};

const handleRewardNext = () => {
  showRewardModal.value = false;
  nextQuestion();
};

// 答错极恐鬼图惩罚机制（与答对美少女奖励配对，默认开启，支持随时一键开关）
const PUNISH_SPOOKY_KEYS = [
  'spooky-grudge',
  'spooky-peeker',
  'spooky-possessed',
  'spooky-cctv',
  'spooky-ghost'
];
const punishEnabled = ref(localStorage.getItem('policy_wrong_punish_enabled') !== 'false');
const showPunishModal = ref(false);
const activePunish = ref(null);
let lastPunishIdx = -1;

const toggleWrongPunish = () => {
  punishEnabled.value = !punishEnabled.value;
  try { localStorage.setItem('policy_wrong_punish_enabled', String(punishEnabled.value)); } catch (e) {}
  showToast(punishEnabled.value ? '👻 已开启答错鬼图惩罚：每答错一题触发极恐贴脸 + 恐怖音效！' : '🕊️ 已关闭答错鬼图惩罚');
};

const triggerWrongPunish = () => {
  if (!punishEnabled.value) return;
  let idx = Math.floor(Math.random() * PUNISH_SPOOKY_KEYS.length);
  if (PUNISH_SPOOKY_KEYS.length > 1 && idx === lastPunishIdx) {
    idx = (idx + 1) % PUNISH_SPOOKY_KEYS.length;
  }
  lastPunishIdx = idx;
  activePunish.value = {
    id: `punish-${Date.now()}`,
    title: '',
    content: '',
    level: 'prank',
    image_key: PUNISH_SPOOKY_KEYS[idx],
    updated_at: ''
  };
  showPunishModal.value = true;
};

// 快捷键支持
const handleKeyDown = (e) => {
  if (showNoteModal.value || showAnswerSheet.value || showRewardModal.value || showPunishModal.value) return;
  
  // 排除输入框内的按键
  if (['INPUT', 'TEXTAREA'].includes(e.target.tagName)) return;

  // 必须忽略 Ctrl / Command / Alt 组合键（严防选中文本按 Ctrl+C 复制题目、Ctrl+A 全选等误触选项）
  if (e.ctrlKey || e.metaKey || e.altKey) return;

  const key = e.key.toUpperCase();
  if (['A', 'B', 'C', 'D'].includes(key)) {
    e.preventDefault();
    handleOptionClick(key);
  } else if (['1', '2', '3', '4'].includes(e.key)) {
    e.preventDefault();
    const map = { '1': 'A', '2': 'B', '3': 'C', '4': 'D' };
    handleOptionClick(map[e.key]);
  } else if (e.key === 'Enter') {
    // 阻止浏览器把 Enter 转发给焦点按钮（防止误触发下一题跳题）
    e.preventDefault();
    e.stopPropagation();
    if (document.activeElement && typeof document.activeElement.blur === 'function') {
      document.activeElement.blur();
    }

    if (!isCurrentQuestionResolved.value) {
      // 1. 本题在当前模式下未提交：执行提交（停留在本题，显示判题结果与考点精析，绝不跳题）
      submitAnswerManual();
    } else {
      // 2. 本题已作答且已显示解析：再次按 Enter 顺畅进入下一题
      if (currentIndex.value < questions.value.length - 1) {
        nextQuestion();
      } else {
        showToast('已经是最后一题了');
      }
    }
  } else if (e.key === 'ArrowLeft' || e.key === 'j') {
    e.preventDefault();
    prevQuestion();
  } else if (e.key === 'ArrowRight' || e.key === 'k') {
    e.preventDefault();
    nextQuestion();
  }
};

onMounted(() => {
  window.addEventListener('keydown', handleKeyDown);
  loadQuestions();
});

onUnmounted(() => {
  window.removeEventListener('keydown', handleKeyDown);
});
</script>

<template>
  <div class="max-w-4xl mx-auto px-3 sm:px-6 py-4 pb-24 sm:pb-28">
    <!-- Filter and Toolbar Area -->
    <div class="bg-white rounded-2xl p-3 sm:p-4 border border-slate-200 shadow-2xs mb-4">
      <!-- 当前练习册下拉切换与快捷切换 1000 题 -->
      <div class="flex items-center justify-between pb-2.5 mb-2.5 border-b border-slate-100 flex-wrap gap-2">
        <div class="flex items-center gap-1.5 min-w-[220px] flex-1">
          <BookOpen class="w-4 h-4 text-rose-600 shrink-0" />
          <span class="text-xs font-semibold text-slate-500 shrink-0 hidden sm:inline">正在练习：</span>
          <div class="relative flex items-center min-w-0 flex-1 sm:flex-initial sm:w-[270px]">
            <select
              :value="String(props.workbookId)"
              @change="handleWorkbookSelectChange($event.target.value)"
              class="w-full min-w-0 bg-slate-50 hover:bg-slate-100 text-slate-900 text-xs sm:text-sm font-bold py-1 px-2.5 rounded-lg border border-slate-200 focus:outline-hidden focus:ring-2 focus:ring-rose-500/20 truncate cursor-pointer transition shadow-2xs"
            >
              <option value="all" class="font-bold text-rose-600">
                🌟 全部题库大综合 ({{ totalQuestionsAll }}题)
              </option>
              <option value="random" class="font-bold text-indigo-600">
                🎲 跨题库·盲盒随机抽题 ({{ totalQuestionsAll }}题无序)
              </option>
              <optgroup v-if="xiao4Workbooks.length > 0" label="── 🚨 2027 肖秀荣终极预测4套卷 (肖4) ──">
                <option v-for="wb in xiao4Workbooks" :key="wb.id" :value="String(wb.id)">
                  {{ wb.name }}
                </option>
              </optgroup>
              <optgroup v-if="xiao8Workbooks.length > 0" label="── 🔥 2027 肖秀荣冲刺8套卷 (肖8) ──">
                <option v-for="wb in xiao8Workbooks" :key="wb.id" :value="String(wb.id)">
                  {{ wb.name }}
                </option>
              </optgroup>
              <optgroup v-if="ti1000Workbooks.length > 0" label="── 🎯 2027 精雕细刻1000题 ──">
                <option v-for="wb in ti1000Workbooks" :key="wb.id" :value="String(wb.id)">
                  {{ wb.name }}
                </option>
              </optgroup>
              <optgroup v-if="zhentiWorkbooks.length > 0" label="── 🏛️ 2019-2026 全国历年真题 ──">
                <option v-for="wb in zhentiWorkbooks" :key="wb.id" :value="String(wb.id)">
                  {{ wb.name }}
                </option>
              </optgroup>
              <optgroup v-if="taojuanWorkbooks.length > 0" label="── 📚 考研政治冲刺10套卷 ──">
                <option v-for="wb in taojuanWorkbooks" :key="wb.id" :value="String(wb.id)">
                  {{ wb.name }}
                </option>
              </optgroup>
            </select>
          </div>
          <span class="px-1.5 py-0.5 text-[10px] rounded-md font-bold bg-slate-100 text-slate-600 shrink-0">
            共 {{ questions.length }} 题
          </span>
        </div>

        <div class="flex items-center gap-2 shrink-0">
          <!-- 重做本卷/二刷重置按钮 -->
          <button
            v-if="props.workbookId && props.workbookId !== 'all' && props.workbookId !== 'random'"
            @click="handleResetCurrentWorkbook"
            class="px-2.5 py-1 text-xs font-semibold rounded-lg bg-amber-50 hover:bg-amber-100 active:bg-amber-200 text-amber-700 border border-amber-200 transition flex items-center gap-1 cursor-pointer shadow-2xs"
            title="清空当前试卷全部做题记录与错题，从第 1 题开始全新二刷"
          >
            <RotateCcw class="w-3.5 h-3.5 text-amber-600" />
            <span>重新刷本卷</span>
          </button>

          <!-- 快捷一键切换至1000题 -->
          <button
            v-if="!is1000Workbook"
            @click="emit('switch-workbook', 39)"
            class="px-2.5 py-1 text-xs font-bold rounded-lg bg-rose-50 hover:bg-rose-100 active:bg-rose-200 text-rose-700 border border-rose-200 transition flex items-center gap-1 cursor-pointer shadow-2xs"
            title="一键切换至2027精雕细刻1000题全科目精选合集"
          >
            <span class="hidden sm:inline">🎯 一键刷1000题</span>
            <span class="sm:hidden">🎯 1000题</span>
          </button>
          <button
            v-else
            @click="emit('switch-tab', 'workbooks')"
            class="px-2.5 py-1 text-xs font-bold rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 transition flex items-center gap-1 cursor-pointer"
            title="前往练习册中心切换分科"
          >
            <span>📚 换其它科目</span>
          </button>
        </div>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-3">
        <!-- 学科分类过滤 -->
        <div class="flex items-center gap-1 overflow-x-auto py-0.5 no-scrollbar">
          <button
            v-for="cat in categories"
            :key="cat"
            @click="selectedCategory = cat"
            class="px-2.5 py-1 text-xs font-medium rounded-lg shrink-0 transition cursor-pointer"
            :class="[
              selectedCategory === cat 
                ? 'bg-rose-600 text-white shadow-2xs font-semibold' 
                : 'text-slate-600 hover:bg-slate-100'
            ]"
          >
            {{ cat }}
          </button>
        </div>

        <!-- 辅助按钮与筛选 -->
        <div class="flex items-center gap-2 flex-wrap">
          <!-- 跨题库随机盲盒抽题 -->
          <button
            @click="triggerGlobalRandomQuestion"
            class="px-2.5 py-1.5 rounded-lg border text-xs font-semibold flex items-center gap-1 transition cursor-pointer bg-gradient-to-r from-indigo-50 to-purple-50 hover:from-indigo-100 hover:to-purple-100 border-indigo-200 text-indigo-700 active:scale-95 shadow-2xs select-none"
            title="打破题库限制，在全国真题与10套卷共528题大题库中随机盲盒抽题"
          >
            <Dices class="w-3.5 h-3.5 text-indigo-600" />
            <span class="hidden sm:inline">跨库抽题</span>
          </button>

          <!-- 刷题范围：全部、错题、未做、收藏 -->
          <select 
            v-model="selectedStatus"
            class="text-xs bg-slate-50 border border-slate-200 rounded-lg px-2 py-1 text-slate-700 cursor-pointer font-medium"
            :class="selectedStatus === 'wrong' ? 'border-rose-400 bg-rose-50 text-rose-700 font-bold' : ''"
          >
            <option value="all">全部题目</option>
            <option value="wrong">🎯 错题专攻</option>
            <option value="unattempted">未答题目</option>
            <option value="starred">⭐ 我的收藏</option>
          </select>

          <!-- 题型筛选 -->
          <select 
            v-model="selectedType"
            class="text-xs bg-slate-50 border border-slate-200 rounded-lg px-2 py-1 text-slate-700 cursor-pointer"
          >
            <option v-for="t in types" :key="t.id" :value="t.id">{{ t.label }}</option>
          </select>

          <!-- 乱序开关 -->
          <button
            @click="isRandomOrder = !isRandomOrder"
            class="p-1.5 rounded-lg border text-xs font-medium flex items-center gap-1 transition cursor-pointer"
            :class="[
              isRandomOrder 
                ? 'bg-indigo-50 border-indigo-200 text-indigo-700' 
                : 'bg-slate-50 border-slate-200 text-slate-600 hover:bg-slate-100'
            ]"
            title="开启/关闭随机乱序"
          >
            <Shuffle class="w-3.5 h-3.5" />
            <span class="hidden sm:inline">乱序</span>
          </button>

          <!-- 隐藏已斩熟题开关 -->
          <button
            @click="hideKilled = !hideKilled"
            class="px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1 transition cursor-pointer select-none"
            :class="[
              hideKilled 
                ? 'bg-rose-50 border-rose-200 text-rose-700 font-semibold' 
                : 'bg-slate-50 border-slate-200 text-slate-600 hover:bg-slate-100'
            ]"
            :title="hideKilled ? '已开启熟题过滤：斩杀的熟题不会再出现' : '已关闭熟题过滤：所有题目均会出现'"
          >
            <Swords class="w-3.5 h-3.5" :class="{ 'text-rose-600': hideKilled }" />
            <span>{{ hideKilled ? '已隐藏熟题' : '显示熟题' }}</span>
          </button>

          <!-- 单选作答模式切换 (Enter确认提交 vs 即选即判) -->
          <button
            @click="toggleSingleAutoSubmit"
            class="px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1 transition cursor-pointer select-none"
            :class="[
              singleAutoSubmit 
                ? 'bg-slate-50 border-slate-200 text-slate-600 hover:bg-slate-100' 
                : 'bg-emerald-50 border-emerald-200 text-emerald-700 font-semibold'
            ]"
            :title="singleAutoSubmit ? '当前模式：单选点击选项立即判题（点击可切换为Enter确认提交）' : '当前模式：单选按Enter确认提交（支持选定、改选，按Enter才提交，点击可切换为即选即判）'"
          >
            <CheckSquare class="w-3.5 h-3.5" :class="{ 'text-emerald-600': !singleAutoSubmit }" />
            <span class="hidden sm:inline">{{ singleAutoSubmit ? '单选即选即答' : '单选Enter提交' }}</span>
            <span class="sm:hidden">{{ singleAutoSubmit ? '即答' : 'Enter' }}</span>
          </button>

          <!-- 答对美少女奖励开关 -->
          <button
            @click="toggleRewardCheer"
            class="px-2.5 py-1.5 rounded-lg border text-xs font-semibold flex items-center gap-1 transition cursor-pointer select-none"
            :class="[
              rewardEnabled
                ? 'bg-pink-50 border-pink-200 text-pink-700 hover:bg-pink-100 shadow-2xs'
                : 'bg-slate-50 border-slate-200 text-slate-500 hover:bg-slate-100'
            ]"
            :title="rewardEnabled ? '已开启：每答对一题弹出元气美少女夸夸鼓励卡片（点击关闭）' : '已关闭：点击开启答对元气美少女奖励'"
          >
            <Sparkles class="w-3.5 h-3.5" :class="{ 'text-pink-500': rewardEnabled }" />
            <span>{{ rewardEnabled ? '答对奖励:开' : '答对奖励:关' }}</span>
          </button>

          <!-- 答错鬼图惩罚开关 -->
          <button
            @click="toggleWrongPunish"
            class="px-2.5 py-1.5 rounded-lg border text-xs font-semibold flex items-center gap-1 transition cursor-pointer select-none"
            :class="[
              punishEnabled
                ? 'bg-zinc-900 border-red-800 text-red-300 hover:bg-zinc-800 shadow-2xs'
                : 'bg-slate-50 border-slate-200 text-slate-500 hover:bg-slate-100'
            ]"
            :title="punishEnabled ? '已开启：每答错一题触发满屏极恐鬼图 + 恐怖音效惩罚（点击关闭）' : '已关闭：点击开启答错鬼图惩罚'"
          >
            <Ghost class="w-3.5 h-3.5" :class="{ 'text-red-400': punishEnabled }" />
            <span>{{ punishEnabled ? '答错鬼图:开' : '答错鬼图:关' }}</span>
          </button>

          <!-- 答题卡抽屉触发 -->
          <button
            @click="showAnswerSheet = true"
            class="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 text-xs font-medium flex items-center gap-1 transition cursor-pointer"
          >
            <LayoutGrid class="w-3.5 h-3.5 text-slate-500" />
            <span>答题卡</span>
          </button>
        </div>
      </div>
    </div>

    <!-- 错题专项重做横幅提示 -->
    <div 
      v-if="selectedStatus === 'wrong' && questions.length > 0"
      class="bg-gradient-to-r from-rose-50 via-rose-50/80 to-amber-50/40 border border-rose-200 rounded-2xl p-3 sm:p-4 mb-4 flex items-center justify-between gap-3 shadow-2xs"
    >
      <div class="flex items-center gap-2.5 text-rose-950 text-xs sm:text-sm">
        <span class="text-lg">🎯</span>
        <div>
          <div class="font-bold flex items-center gap-2">
            <span>错题专项重练模式</span>
            <span class="px-2 py-0.5 rounded-full text-xs bg-rose-100 text-rose-700 font-bold">
              共 {{ questions.length }} 题
            </span>
          </div>
          <p class="text-xs text-rose-700 mt-0.5">历史选项已自动为你清空，请全新作答测试！</p>
        </div>
      </div>
      <button
        @click="handleResetWrongPractice"
        class="px-3 py-1.5 bg-white hover:bg-rose-50 border border-rose-300 text-rose-700 text-xs font-semibold rounded-xl transition cursor-pointer flex items-center gap-1 shrink-0 shadow-2xs active:scale-95"
        title="清空当前所有错题的历史作答状态"
      >
        <RotateCcw class="w-3.5 h-3.5" />
        <span>清空重做错题</span>
      </button>
    </div>

    <!-- Main Question Box -->
    <div v-if="loading" class="bg-white rounded-2xl p-12 text-center border border-slate-200 shadow-2xs">
      <div class="inline-block animate-spin w-8 h-8 border-3 border-rose-500 border-t-transparent rounded-full mb-3"></div>
      <p class="text-sm text-slate-500">正在调取题目，准备刷题...</p>
    </div>

    <div v-else-if="!currentQuestion" class="bg-white rounded-2xl p-12 text-center border border-slate-200 shadow-2xs">
      <BookOpen class="w-12 h-12 text-slate-300 mx-auto mb-3" />
      <h3 class="text-base font-bold text-slate-700">暂无符合条件的题目</h3>
      <p class="text-xs text-slate-400 mt-1">请尝试切换分类或导入新的政治练习册PDF</p>
      <button 
        @click="emit('switch-tab', 'workbooks')"
        class="mt-4 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded-xl transition cursor-pointer"
      >
        前往上传练习册
      </button>
    </div>

    <div v-else class="space-y-4">
      <!-- Question Card -->
      <div :key="currentQuestion ? currentQuestion.id : ('q_' + currentIndex)" class="bg-white rounded-2xl p-4 sm:p-6 border border-slate-200 shadow-2xs relative">
        <!-- Question Meta Info -->
        <div class="flex items-center justify-between pb-3 mb-4 border-b border-slate-100 gap-2">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="text-xs font-bold text-slate-400">
              第 {{ currentIndex + 1 }} / {{ questions.length }} 题
            </span>
            <!-- 来源练习册标签（综合练习模式下格外清晰） -->
            <span 
              v-if="currentQuestion.workbook_name"
              class="px-2 py-0.5 text-xs font-semibold rounded-md bg-purple-50 text-purple-700 border border-purple-200 shrink-0"
            >
              📖 {{ currentQuestion.workbook_name }}
            </span>
            <span class="px-2 py-0.5 text-xs font-semibold rounded-md bg-blue-50 text-blue-700 border border-blue-100">
              {{ currentQuestion.category }}
            </span>
            <span 
              class="px-2 py-0.5 text-xs font-semibold rounded-md"
              :class="[
                currentQuestion.question_type === 'multiple' 
                  ? 'bg-amber-50 text-amber-700 border border-amber-200' 
                  : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
              ]"
            >
              {{ currentQuestion.question_type === 'multiple' ? '多选题 (2分)' : '单选题 (1分)' }}
            </span>
          </div>

          <!-- Question Actions -->
          <div class="flex items-center gap-1.5">
            <!-- 独立自测重练触发按钮 (保护正式答卷) -->
            <button
              v-if="hasAnsweredCurrent && !currentDrill.active"
              @click="startDrillOnCurrent"
              class="px-2 sm:px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs font-medium text-slate-600 hover:text-indigo-600 hover:bg-indigo-50 hover:border-indigo-200 transition cursor-pointer flex items-center gap-1"
              title="在不改变原试卷正式答卷的前提下，独立重新做本题测试自己"
            >
              <RotateCcw class="w-3.5 h-3.5 text-indigo-500" />
              <span class="hidden sm:inline">自测重练</span>
            </button>
            <button
              v-else-if="currentDrill.active"
              @click="exitDrillOnCurrent"
              class="px-2 sm:px-2.5 py-1.5 rounded-lg border border-indigo-200 bg-indigo-50 text-xs font-medium text-indigo-700 transition cursor-pointer flex items-center gap-1"
              title="退出自测模式，返回原试卷答卷记录"
            >
              <span>退出自测</span>
            </button>

            <!-- 错题专攻/错题移除按钮 -->
            <button
              v-if="currentQuestion.wrong_count > 0 || selectedStatus === 'wrong' || currentQuestion.is_mastered"
              @click="toggleMasterFromPractice"
              class="px-2 sm:px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1 transition cursor-pointer active:scale-95"
              :class="[
                currentQuestion.is_mastered 
                  ? 'bg-emerald-50 border-emerald-300 text-emerald-700 font-semibold' 
                  : 'border-slate-200 text-slate-600 hover:text-rose-700 hover:bg-rose-50 hover:border-rose-200'
              ]"
              :title="currentQuestion.is_mastered ? '已移出错题集，点击可重新收录' : '已攻克？点击直接移出错题集'"
            >
              <CheckCircle2 class="w-3.5 h-3.5" :class="currentQuestion.is_mastered ? 'text-emerald-600' : 'text-slate-400'" />
              <span class="hidden sm:inline">{{ currentQuestion.is_mastered ? '已移出错题' : '移出错题' }}</span>
            </button>

            <!-- 斩杀熟题按钮 -->
            <button
              @click="toggleKill"
              class="px-2 sm:px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1 transition cursor-pointer"
              :class="[
                currentQuestion.is_killed 
                  ? 'bg-rose-900 border-rose-900 text-rose-100 shadow-2xs font-semibold' 
                  : 'border-slate-200 text-slate-500 hover:text-rose-700 hover:bg-rose-50 hover:border-rose-200'
              ]"
              :title="currentQuestion.is_killed ? '已斩杀！点击可复活' : '已熟练掌握？点击斩杀，后续刷题不再出现'"
            >
              <Swords class="w-3.5 h-3.5" :class="currentQuestion.is_killed ? 'text-rose-200' : 'text-slate-400'" />
              <span class="hidden sm:inline">{{ currentQuestion.is_killed ? '已斩熟题' : '斩熟题' }}</span>
            </button>

            <button
              @click="toggleStar"
              class="p-1.5 rounded-lg border transition cursor-pointer"
              :class="[
                currentQuestion.is_starred 
                  ? 'bg-amber-50 border-amber-200 text-amber-500' 
                  : 'border-slate-200 text-slate-400 hover:text-slate-600 hover:bg-slate-50'
              ]"
              title="收藏本题"
            >
              <Star class="w-4 h-4" :class="{ 'fill-amber-500': currentQuestion.is_starred }" />
            </button>
            <button
              @click="showNoteModal = true"
              class="p-1.5 rounded-lg border transition cursor-pointer"
              :class="[
                currentQuestion.has_note || currentQuestion.note_content
                  ? 'bg-blue-50 border-blue-200 text-blue-600'
                  : 'border-slate-200 text-slate-400 hover:text-slate-600 hover:bg-slate-50'
              ]"
              title="记录考点笔记"
            >
              <FileText class="w-4 h-4" />
            </button>

            <!-- 🌐 泰语自动翻译 / 译文开关 -->
            <button
              @click="toggleTranslation"
              class="px-2 sm:px-2.5 py-1.5 rounded-lg border text-xs font-semibold transition cursor-pointer flex items-center gap-1 shadow-2xs"
              :class="[
                showTranslation
                  ? 'bg-indigo-50 border-indigo-300 text-indigo-700 dark:bg-indigo-950/40 dark:border-indigo-800 dark:text-indigo-300'
                  : 'border-slate-200 text-slate-500 hover:text-indigo-600 hover:bg-indigo-50 hover:border-indigo-200'
              ]"
              :title="showTranslation ? '点击隐藏泰语对照' : '点击开启泰语翻译对照 (แปลไทย)'"
            >
              <Languages class="w-3.5 h-3.5" :class="{ 'animate-spin': isTranslating }" />
              <span class="hidden sm:inline">{{ isTranslating ? t('translating_btn') : (showTranslation ? t('hide_trans_btn') : t('translate_btn')) }}</span>
              <span class="sm:hidden">{{ isTranslating ? '...' : (showTranslation ? 'ซ่อน' : 'แปล') }}</span>
            </button>
          </div>
        </div>

        <!-- Question Stem (题干) -->
        <div class="text-base sm:text-lg font-medium text-slate-900 leading-relaxed tracking-wide select-text cursor-text whitespace-pre-line break-words">
          <span class="font-bold text-rose-600 mr-1.5">{{ currentQuestion.question_num }}.</span>
          <span>{{ currentQuestion.stem }}</span>
        </div>

        <!-- 🇹🇭 泰语题干对照翻译 -->
        <div 
          v-if="showTranslation && currentTranslation?.stem" 
          class="mt-3 p-3 sm:p-3.5 rounded-xl bg-indigo-50/80 dark:bg-indigo-950/40 border border-indigo-100 dark:border-indigo-900/50 text-indigo-950 dark:text-indigo-200 text-xs sm:text-sm leading-relaxed animate-in fade-in"
        >
          <div class="text-[11px] font-bold text-indigo-600 dark:text-indigo-400 mb-1 flex items-center gap-1">
            <span>🇹🇭 {{ t('thai_stem_title') }}</span>
          </div>
          <p class="select-text whitespace-pre-line">{{ currentTranslation.stem }}</p>
        </div>

        <!-- Options List -->
        <div class="mt-6 space-y-3 animate-in fade-in duration-200">
          <div
            v-for="(opt, oIdx) in currentQuestion.options"
            :key="currentQuestion ? (currentQuestion.id + '_' + (opt && typeof opt === 'object' ? opt.key : oIdx)) : ('opt_' + oIdx)"
            @click="handleOptionClick(opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx))"
            class="group p-3.5 sm:p-4 rounded-xl border-2 transition-all flex items-start gap-3 cursor-pointer select-text"
            :class="[
              getOptionStatus(opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)).isResolved
                ? (
                    getOptionStatus(opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)).isCorrect
                      ? 'border-emerald-500 bg-emerald-50/70 text-emerald-950 font-medium'
                      : (getOptionStatus(opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)).isWrong
                          ? 'border-rose-500 bg-rose-50/70 text-rose-950'
                          : 'border-slate-200/80 bg-slate-50/50 text-slate-400 opacity-60')
                  )
                : (
                    getOptionStatus(opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)).isSelected
                      ? 'border-rose-500 bg-rose-50/40 text-slate-900 shadow-xs'
                      : 'border-slate-200 hover:border-slate-300 hover:bg-slate-50 text-slate-800'
                  )
            ]"
          >
            <!-- Option Key Badge (A, B, C, D) -->
            <div
              class="w-7 h-7 rounded-lg flex items-center justify-center font-bold text-sm shrink-0 transition"
              :class="[
                getOptionStatus(opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)).isResolved
                  ? (
                      getOptionStatus(opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)).isCorrect
                        ? 'bg-emerald-600 text-white'
                        : (getOptionStatus(opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)).isWrong
                            ? 'bg-rose-600 text-white'
                            : 'bg-slate-200 text-slate-600')
                    )
                  : (
                      getOptionStatus(opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)).isSelected
                        ? 'bg-rose-600 text-white'
                        : 'bg-slate-100 group-hover:bg-slate-200 text-slate-700'
                    )
              ]"
            >
              <span>{{ opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx) }}</span>
            </div>

            <!-- Option Text -->
            <div class="text-sm sm:text-base leading-relaxed pt-0.5 flex-1">
              <div>{{ opt && typeof opt === 'object' ? opt.value : opt }}</div>
              <!-- 🇹🇭 选项泰语对照 -->
              <div 
                v-if="showTranslation && currentTranslation?.options?.[opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)]"
                class="mt-1 text-xs text-indigo-700 dark:text-indigo-300 font-normal leading-relaxed select-text"
              >
                🇹🇭 {{ currentTranslation.options[opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)] }}
              </div>
            </div>

            <!-- Feedback Icon -->
            <div v-if="getOptionStatus(opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)).isResolved" class="shrink-0 pt-0.5">
              <Check v-if="getOptionStatus(opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)).isCorrect" class="w-5 h-5 text-emerald-600 font-bold" />
              <X v-else-if="getOptionStatus(opt && typeof opt === 'object' ? opt.key : String.fromCharCode(65 + oIdx)).isWrong" class="w-5 h-5 text-rose-600 font-bold" />
            </div>
          </div>
        </div>

        <!-- Submit Button (提交作答按钮：多选题 或 单选确认模式) -->
        <div 
          v-if="!isCurrentQuestionResolved && (currentQuestion.question_type === 'multiple' || !singleAutoSubmit)"
          class="mt-6 pt-4 border-t border-slate-100 flex items-center justify-between gap-3"
        >
          <div class="text-xs text-slate-500">
            已选：<span class="font-bold text-rose-600 font-mono text-sm">{{ currentPendingSelection.join('') || '未选' }}</span>
            <span class="hidden sm:inline text-slate-400 ml-2">（支持按 Enter 回车键快捷提交作答）</span>
          </div>
          <button
            @click="(e) => { e.currentTarget.blur(); submitAnswerManual(); }"
            :disabled="currentPendingSelection.length === 0"
            class="px-5 py-2.5 bg-rose-600 hover:bg-rose-700 active:bg-rose-800 disabled:opacity-40 disabled:pointer-events-none text-white font-semibold text-sm rounded-xl shadow-xs flex items-center gap-1.5 transition cursor-pointer"
          >
            <Send class="w-4 h-4" />
            <span>确认作答</span>
          </button>
        </div>
      </div>

      <!-- Navigation Bar (Previous / Next Buttons - 位于解析上方，答完可直接无须滚动切题) -->
      <div class="flex items-center justify-between gap-3 pt-1">
        <button
          @click="(e) => { e.currentTarget.blur(); prevQuestion(); }"
          :disabled="currentIndex === 0"
          class="flex-1 sm:flex-none px-5 py-2.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 disabled:pointer-events-none text-slate-700 text-sm font-medium flex items-center justify-center gap-1.5 shadow-2xs transition cursor-pointer"
        >
          <ChevronLeft class="w-4 h-4" />
          <span>上一题</span>
        </button>

        <!-- 中间进度指示与快捷键 -->
        <div class="hidden sm:flex items-center gap-2 text-xs text-slate-500">
          <span>键盘快捷键：A/B/C/D 选答案 · Enter 提交/下一题 · ←/→ 翻题</span>
        </div>

        <button
          @click="(e) => { e.currentTarget.blur(); nextQuestion(); }"
          :disabled="currentIndex >= questions.length - 1"
          class="flex-1 sm:flex-none px-5 py-2.5 rounded-xl text-white text-sm font-semibold flex items-center justify-center gap-1.5 shadow-2xs transition cursor-pointer disabled:opacity-40 disabled:pointer-events-none"
          :class="[
            isCurrentQuestionResolved 
              ? 'bg-rose-600 hover:bg-rose-700 active:bg-rose-800 shadow-rose-200 ring-2 ring-rose-200' 
              : 'bg-slate-900 hover:bg-slate-800 active:bg-slate-950'
          ]"
        >
          <span>下一题</span>
          <ChevronRight class="w-4 h-4" />
        </button>
      </div>

      <!-- Result & Explanation Box (即时解析区域) -->
      <div 
        v-if="isCurrentQuestionResolved"
        class="bg-white rounded-2xl p-4 sm:p-6 border border-slate-200 shadow-2xs animate-in slide-in-from-bottom-2 duration-300"
      >
        <!-- Result Banner (根据模式独立展示判题与历史答卷比对) -->
        <div 
          class="p-4 rounded-xl flex items-center justify-between gap-3 mb-4"
          :class="[
            currentEvalResult.isCorrect 
              ? 'bg-emerald-50 border border-emerald-200 text-emerald-800' 
              : 'bg-rose-50 border border-rose-200 text-rose-800'
          ]"
        >
          <div class="flex items-center gap-2.5">
            <div 
              class="w-8 h-8 rounded-full flex items-center justify-center font-bold text-white shrink-0"
              :class="currentEvalResult.isCorrect ? 'bg-emerald-600' : 'bg-rose-600'"
            >
              <Check v-if="currentEvalResult.isCorrect" class="w-5 h-5" />
              <X v-else class="w-5 h-5" />
            </div>
            <div>
              <div class="font-bold text-sm sm:text-base">
                <span v-if="currentDrill.active">
                  {{ currentEvalResult.isCorrect ? '🎯 独立自测成功！回答正确 🎉' : '🎯 本次自测未通过，已为你生成对比解析' }}
                </span>
                <span v-else>
                  {{ currentQuestion.is_correct ? '回答正确！' : '回答错误！已自动收录到错题本' }}
                </span>
              </div>
              <div class="text-xs mt-0.5 opacity-90 flex items-center gap-3 flex-wrap">
                <span>{{ currentDrill.active ? '本次自测：' : '你的作答：' }}<strong class="font-mono text-sm underline">{{ currentEvalResult.userAns || '未选' }}</strong></span>
                <span>正确答案：<strong class="font-mono text-sm underline">{{ currentQuestion.answer }}</strong></span>
                <span v-if="currentDrill.active && currentQuestion.user_answer" class="text-slate-600 bg-white/80 px-2 py-0.5 rounded border border-slate-200/80 font-medium">
                  📖 正式答卷曾选：<strong class="font-mono">{{ currentQuestion.user_answer }}</strong> ({{ currentQuestion.is_correct ? '当时答对' : '当时错选' }})
                </span>
              </div>
            </div>
          </div>

          <div class="flex items-center gap-1.5 shrink-0 flex-wrap justify-end">
            <!-- 自测挑战模式专用按钮 -->
            <template v-if="currentDrill.active">
              <button
                @click="startDrillOnCurrent"
                class="px-2 py-1 text-xs font-medium rounded-lg bg-white/90 hover:bg-white text-slate-700 border border-slate-200 transition cursor-pointer flex items-center gap-1"
                title="清空自测选项，重新再测一次"
              >
                <RotateCcw class="w-3.5 h-3.5" />
                <span>再测一次</span>
              </button>
              <button
                @click="syncDrillToOfficial"
                class="px-2.5 py-1 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white shadow-2xs transition cursor-pointer flex items-center gap-1"
                title="将本次自测的答案覆盖同步为正式答题卡记录"
              >
                <CheckCircle2 class="w-3.5 h-3.5" />
                <span>更新为正式答卷</span>
              </button>
              <button
                @click="exitDrillOnCurrent"
                class="px-2 py-1 text-xs font-medium rounded-lg bg-white/90 hover:bg-white text-slate-600 border border-slate-200 transition cursor-pointer"
                title="退出自测模式，返回原试卷记录"
              >
                <span>退出自测</span>
              </button>
            </template>

            <!-- 正式题库刷题模式专用按钮 -->
            <template v-else>
              <!-- 斩熟题快捷按钮 -->
              <button
                @click="toggleKill"
                class="px-2.5 py-1 text-xs font-medium rounded-lg transition cursor-pointer flex items-center gap-1 border shadow-2xs"
                :class="[
                  currentQuestion.is_killed
                    ? 'bg-rose-900 text-white border-rose-900 font-semibold'
                    : 'bg-white/90 hover:bg-white text-slate-700 border-slate-200 hover:text-rose-700 hover:border-rose-200'
                ]"
                :title="currentQuestion.is_killed ? '已斩杀，点击可复活' : '完全熟练？一键斩杀不再重复刷此题'"
              >
                <Swords class="w-3.5 h-3.5" :class="currentQuestion.is_killed ? 'text-rose-200' : 'text-rose-600'" />
                <span>{{ currentQuestion.is_killed ? '已斩熟题' : '斩掉此题' }}</span>
              </button>

              <!-- 独立自测本题 (不破坏历史记录) -->
              <button
                @click="startDrillOnCurrent"
                class="px-2.5 py-1 text-xs font-medium rounded-lg bg-white/80 hover:bg-white text-slate-700 border border-slate-200 transition cursor-pointer flex items-center gap-1"
                title="不破坏当前正式答卷记录的前提下，重新自测本题"
              >
                <RotateCcw class="w-3.5 h-3.5" />
                <span>重新自测本题</span>
              </button>
            </template>

            <!-- 答案栏内直达下一题按钮 -->
            <button
              @click="(e) => { e.currentTarget.blur(); nextQuestion(); }"
              :disabled="currentIndex >= questions.length - 1"
              class="px-3 py-1 text-xs font-semibold rounded-lg bg-slate-900 hover:bg-slate-800 text-white shadow-2xs transition cursor-pointer flex items-center gap-1 disabled:opacity-40"
              title="直接进入下一题"
            >
              <span>下一题</span>
              <ChevronRight class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <!-- 详细考点解析 -->
        <div class="space-y-2">
          <div class="flex items-center justify-between flex-wrap gap-2">
            <span class="text-xs font-bold text-slate-700 flex items-center gap-1">
              <Sparkles class="w-3.5 h-3.5 text-amber-500" /> 考点精析
            </span>
            <div class="flex items-center gap-1.5 sm:gap-2">
              <!-- 一键复制解析 -->
              <button
                @click="copyExplanation"
                class="px-2.5 py-1 rounded-lg border border-slate-200 hover:border-slate-300 bg-white hover:bg-slate-50 text-xs text-slate-700 hover:text-rose-600 font-medium flex items-center gap-1.5 cursor-pointer transition shadow-2xs"
                title="一键复制解析文本到剪贴板，方便粘贴到笔记中"
              >
                <Check v-if="copySuccess" class="w-3.5 h-3.5 text-emerald-600" />
                <Copy v-else class="w-3.5 h-3.5" />
                <span>{{ copySuccess ? '已复制！' : '复制解析' }}</span>
              </button>

              <!-- 复制整题 -->
              <button
                @click="copyFullQuestion"
                class="px-2.5 py-1 rounded-lg border border-slate-200 hover:border-slate-300 bg-white hover:bg-slate-50 text-xs text-slate-700 hover:text-indigo-600 font-medium flex items-center gap-1.5 cursor-pointer transition shadow-2xs"
                title="一键复制题干、选项、答案与考点解析（整理错题专用）"
              >
                <FileText class="w-3.5 h-3.5" />
                <span class="hidden sm:inline">复制整题</span>
              </button>

              <!-- 添加笔记 -->
              <button
                @click="showNoteModal = true"
                class="px-2.5 py-1 rounded-lg border border-rose-200 hover:border-rose-300 bg-rose-50 hover:bg-rose-100 text-xs text-rose-600 hover:text-rose-700 font-medium flex items-center gap-1.5 cursor-pointer transition shadow-2xs"
              >
                <FileText class="w-3.5 h-3.5" />
                <span>{{ currentQuestion.has_note ? '编辑笔记' : '添加笔记' }}</span>
              </button>
            </div>
          </div>
          <div class="p-3.5 bg-slate-50 dark:bg-slate-900/60 border border-slate-100 dark:border-slate-800 rounded-xl text-xs sm:text-sm text-slate-700 dark:text-slate-200 leading-relaxed whitespace-pre-line font-normal select-text cursor-text">
            <div>{{ currentQuestion.explanation || '暂无针对本题的详细解析' }}</div>
            <!-- 🇹🇭 解析泰语对照 -->
            <div 
              v-if="showTranslation && currentTranslation?.explanation"
              class="mt-3 pt-3 border-t border-slate-200/80 dark:border-slate-700/80 text-indigo-900 dark:text-indigo-200"
            >
              <div class="font-bold text-indigo-600 dark:text-indigo-400 mb-1 flex items-center gap-1">
                <span>🇹🇭 {{ t('thai_exp_title') }}</span>
              </div>
              <div class="whitespace-pre-line">{{ currentTranslation.explanation }}</div>
            </div>
          </div>
        </div>

        <!-- 笔记预览（若有） -->
        <div v-if="currentQuestion.note_content" class="mt-3 p-3 bg-amber-50/70 border border-amber-200/80 rounded-xl text-xs text-amber-900">
          <div class="font-bold flex items-center gap-1 mb-1 text-amber-800">
            <FileText class="w-3.5 h-3.5" /> 我的备考笔记：
          </div>
          <p class="whitespace-pre-line">{{ currentQuestion.note_content }}</p>
        </div>

        <!-- 底部快捷跳转（阅读完长解析后直接前往下一题，避免向上滚动） -->
        <div class="pt-3 mt-4 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
          <button
            @click="(e) => { e.currentTarget.blur(); prevQuestion(); }"
            :disabled="currentIndex === 0"
            class="px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 text-slate-600 flex items-center gap-1 cursor-pointer"
          >
            <ChevronLeft class="w-3.5 h-3.5" />
            <span>上一题</span>
          </button>
          <button
            @click="(e) => { e.currentTarget.blur(); nextQuestion(); }"
            :disabled="currentIndex >= questions.length - 1"
            class="px-4 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 active:bg-slate-950 disabled:opacity-40 text-white font-medium flex items-center gap-1 shadow-2xs cursor-pointer"
          >
            <span>下一题</span>
            <ChevronRight class="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </div>

    <!-- Modals -->
    <AnswerSheetModal 
      :show="showAnswerSheet"
      :questions="questions"
      :current-index="currentIndex"
      :can-reset="Boolean(props.workbookId && props.workbookId !== 'all' && props.workbookId !== 'random')"
      @close="showAnswerSheet = false"
      @jump="currentIndex = $event"
      @reset-workbook="handleResetCurrentWorkbook"
    />

    <NoteModal 
      :show="showNoteModal"
      :question="currentQuestion"
      @close="showNoteModal = false"
      @saved="currentQuestion.note_content = $event.content; currentQuestion.has_note = true;"
    />

    <ConfirmModal
      :show="showResetModal"
      :title="`重置【${currentWorkbookName}】`"
      message="确定要清空这套试卷的所有已选答案、对错状态与错题记录，并回到第 1 题开启全新二刷吗？&#10;&#10;（注：您的考点笔记和收藏夹仍会安全保留）"
      confirm-text="确定重新刷"
      :loading="resettingWorkbook"
      @close="showResetModal = false"
      @confirm="confirmResetCurrentWorkbook"
    />

    <CorrectRewardModal
      :show="showRewardModal"
      :reward="activeReward"
      :streak="correctStreak"
      :has-next="currentIndex < questions.length - 1"
      @close="showRewardModal = false"
      @next="handleRewardNext"
      @disable="disableRewardFromModal"
    />

    <!-- 答错极恐鬼图惩罚全屏弹窗 -->
    <AnnouncementModal
      :show="showPunishModal"
      :announcement="activePunish"
      @close="showPunishModal = false"
    />

    <!-- Floating Toast Notification -->
    <transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="transform -translate-y-2 opacity-0"
      enter-to-class="transform translate-y-0 opacity-100"
      leave-active-class="transition duration-150 ease-in"
      leave-from-class="transform translate-y-0 opacity-100"
      leave-to-class="transform -translate-y-2 opacity-0"
    >
      <div 
        v-if="toastMsg"
        class="fixed top-18 left-1/2 -translate-x-1/2 z-50 bg-slate-900/95 backdrop-blur-md text-white text-xs sm:text-sm font-semibold px-4 py-2.5 rounded-xl shadow-xl border border-slate-700/80 flex items-center gap-2 pointer-events-none"
      >
        <span>{{ toastMsg }}</span>
      </div>
    </transition>
  </div>
</template>
