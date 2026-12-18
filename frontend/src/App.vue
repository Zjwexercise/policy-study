<script setup>
import { ref, watch, onMounted, onUnmounted } from 'vue';
import { api } from './api';
import HeaderNav from './components/HeaderNav.vue';
import WelcomeCoverView from './components/WelcomeCoverView.vue';
import PracticeView from './components/PracticeView.vue';
import WrongBookView from './components/WrongBookView.vue';
import KilledQuestionsView from './components/KilledQuestionsView.vue';
import NotesView from './components/NotesView.vue';
import WorkbooksView from './components/WorkbooksView.vue';
import RecallView from './components/RecallView.vue';
import MaterialLibraryView from './components/MaterialLibraryView.vue';
import StatsView from './components/StatsView.vue';
import MobileQrModal from './components/MobileQrModal.vue';
import SyncModal from './components/SyncModal.vue';
import LoginModal from './components/LoginModal.vue';
import AdminView from './components/AdminView.vue';
import AnnouncementModal from './components/AnnouncementModal.vue';
import { auth } from './auth';
import { startVisitorTracking } from './visitTelemetry.js';
let visitorTracker = null;

// 有效的标签页列表
const VALID_TABS = ['welcome', 'practice', 'wrong', 'killed', 'notes', 'workbooks', 'stats', 'admin', 'recall', 'materials', 'xiao8-essays', 'xiao4-essays'];

// 初始页面：多级持久化恢复（URL hash -> localStorage -> sessionStorage -> 默认 welcome）
// 彻底解决刷新、手机息屏、锁屏或后台切回时自动跳回首页欢迎界面的问题
const getInitialTab = () => {
  try {
    const hash = window.location.hash.replace(/^#\/?/, '').trim();
    if (hash && VALID_TABS.includes(hash)) {
      return hash;
    }
    const localSaved = localStorage.getItem('policy_current_tab');
    if (localSaved && VALID_TABS.includes(localSaved)) {
      return localSaved;
    }
    const sessionSaved = sessionStorage.getItem('policy_current_tab');
    if (sessionSaved && VALID_TABS.includes(sessionSaved)) {
      return sessionSaved;
    }
  } catch (e) {}
  return 'welcome';
};

const currentTab = ref(getInitialTab());
watch(currentTab, () => visitorTracker?.pageChanged());
watch(() => auth.currentUser.value?.username, () => visitorTracker?.pageChanged());

watch(currentTab, (val) => {
  if (val && VALID_TABS.includes(val)) {
    try {
      localStorage.setItem('policy_current_tab', val);
      sessionStorage.setItem('policy_current_tab', val);
      if (window.location.hash.replace(/^#\/?/, '') !== val) {
        window.location.hash = val;
      }
    } catch (e) {}
  }
}, { immediate: true });

// 监听浏览器前进/后退/URL Hash 变更
const handleHashChange = () => {
  try {
    const hash = window.location.hash.replace(/^#\/?/, '').trim();
    if (hash && VALID_TABS.includes(hash) && currentTab.value !== hash) {
      currentTab.value = hash;
    }
  } catch (e) {}
};

const workbooks = ref([]);
const activeWorkbookId = ref(localStorage.getItem('policy_active_wb_id') || 'all'); // 记忆用户最后打开的练习册
const showMobileQr = ref(false);
const serverUnavailable = ref(false);
const activeAnnouncement = ref(null);
const showAnnouncement = ref(false);
const quizFeedback = ref({
  reward_enabled: false,
  punish_enabled: false,
  reward_mode: 'both',
  custom_rewards: [],
  spooky_pool: ['spooky-possessed', 'spooky-exorcist', 'spooky-nun', 'spooky-grudge', 'spooky-peeker', 'spooky-cctv', 'spooky-penny', 'spooky-annabelle']
});
const handleServerError = () => {
  serverUnavailable.value = true;
};
const reloadPage = () => {
  window.location.reload();
};
const presentAnnouncement = (ann) => {
  if (!ann || !ann.id) return;
  if (ann.level !== 'prank' && !ann.content) return;
  if (showAnnouncement.value) return;
  const ver = `${ann.id}:${ann.updated_at || ''}`;
  const storeKey = ann.is_auto ? 'policy_dismissed_prank_ver' : 'policy_dismissed_ann_ver';
  try {
    if (localStorage.getItem(storeKey) === ver) return;
  } catch (e) {}
  activeAnnouncement.value = ann;
  showAnnouncement.value = true;
};
const dismissAnnouncement = () => {
  if (activeAnnouncement.value) {
    const ver = `${activeAnnouncement.value.id}:${activeAnnouncement.value.updated_at || ''}`;
    const storeKey = activeAnnouncement.value.is_auto ? 'policy_dismissed_prank_ver' : 'policy_dismissed_ann_ver';
    try { localStorage.setItem(storeKey, ver); } catch (e) {}
  }
  showAnnouncement.value = false;
};
const handleAnnouncementPayload = (payload) => {
  if (!payload) return;
  if (payload.quiz_feedback) {
    quizFeedback.value = {
      reward_enabled: !!payload.quiz_feedback.reward_enabled,
      punish_enabled: !!payload.quiz_feedback.punish_enabled,
      reward_mode: payload.quiz_feedback.reward_mode || 'both',
      custom_rewards: Array.isArray(payload.quiz_feedback.custom_rewards) ? payload.quiz_feedback.custom_rewards : [],
      spooky_pool: Array.isArray(payload.quiz_feedback.spooky_pool) && payload.quiz_feedback.spooky_pool.length > 0
        ? payload.quiz_feedback.spooky_pool
        : ['spooky-possessed', 'spooky-exorcist', 'spooky-nun', 'spooky-grudge', 'spooky-peeker', 'spooky-cctv', 'spooky-penny', 'spooky-annabelle']
    };
  }
  if (payload.announcement) {
    presentAnnouncement(payload.announcement);
  }
  if (!showAnnouncement.value && payload.auto_prank) {
    presentAnnouncement(payload.auto_prank);
  }
};
const handleAnnouncementEvent = (evt) => {
  if (evt && evt.detail) {
    if ('announcement' in evt.detail || 'auto_prank' in evt.detail || 'quiz_feedback' in evt.detail) {
      handleAnnouncementPayload(evt.detail);
    } else {
      presentAnnouncement(evt.detail);
    }
  }
};
const checkAnnouncement = async () => {
  try {
    const res = await api.getActiveAnnouncement();
    handleAnnouncementPayload(res);
  } catch (e) {}
};
const showSyncModal = ref(false);
const showLoginModal = ref(false);
const practiceInitialStatus = ref('all');
const practiceInitialRedo = ref(false);

const handleLoginSuccess = () => {
  loadWorkbooks();
  checkAnnouncement();
};

const loadWorkbooks = async () => {
  try {
    const list = await api.getWorkbooks();
    workbooks.value = list;
    if (!activeWorkbookId.value) {
      activeWorkbookId.value = localStorage.getItem('policy_active_wb_id') || 'all';
    }
  } catch (err) {
    console.error('加载练习册列表失败', err);
  }
};

const selectWorkbook = (id) => {
  activeWorkbookId.value = id;
  localStorage.setItem('policy_active_wb_id', String(id));
};

const startPractice = (options = {}) => {
  if (options && options.status) {
    practiceInitialStatus.value = options.status;
    practiceInitialRedo.value = !!options.redo;
  } else {
    practiceInitialStatus.value = 'all';
    practiceInitialRedo.value = false;
  }
  if (options && options.workbookId) {
    selectWorkbook(options.workbookId);
  }
  currentTab.value = 'practice';
};

// ==========================================
// 实时学习专注时长追踪逻辑 (防息屏、防挂机)
// ==========================================
let accumulatedSeconds = 0;
let lastActiveTime = Date.now();
let timerInterval = null;

const recordActivity = () => {
  lastActiveTime = Date.now();
};

const flushStudyTime = async () => {
  if (accumulatedSeconds >= 5) {
    const toReport = accumulatedSeconds;
    accumulatedSeconds = 0;
    try {
      await api.reportStudyTime(toReport);
    } catch (e) {
      accumulatedSeconds += toReport;
    }
  }
};

onMounted(() => {
  visitorTracker = startVisitorTracking({ getPage: () => currentTab.value, getToken: () => auth.authToken.value, getBase: () => auth.getEffectiveApiBase() });
  loadWorkbooks();
  window.addEventListener('hashchange', handleHashChange);
  window.addEventListener('policy-server-error', handleServerError);
  window.addEventListener('policy-announcement', handleAnnouncementEvent);
  auth.initAuth().then(() => {
    loadWorkbooks();
    checkAnnouncement();
  });

  // 监听用户活跃交互
  ['mousemove', 'keydown', 'touchstart', 'scroll', 'click'].forEach(evt => {
    window.addEventListener(evt, recordActivity, { passive: true });
  });

  // 每秒检测活跃状态并计时
  timerInterval = setInterval(() => {
    const isVisible = document.visibilityState === 'visible';
    const isRecentlyActive = (Date.now() - lastActiveTime) < 90 * 1000; // 90秒内有操作视为活跃
    if (isVisible && isRecentlyActive) {
      accumulatedSeconds++;
    }
    // 每 25 秒自动向后端/本地归档一次
    if (accumulatedSeconds >= 25) {
      flushStudyTime();
    }
  }, 1000);

  // 页面切出或关闭时自动提交当前累计
  window.addEventListener('beforeunload', flushStudyTime);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      flushStudyTime();
    } else {
      recordActivity();
    }
  });
});

onUnmounted(() => {
  visitorTracker?.stop();
  if (timerInterval) clearInterval(timerInterval);
  window.removeEventListener('hashchange', handleHashChange);
  window.removeEventListener('policy-server-error', handleServerError);
  window.removeEventListener('policy-announcement', handleAnnouncementEvent);
  flushStudyTime();
});
</script>

<template>
  <div v-if="serverUnavailable" class="min-h-screen bg-slate-50 flex items-center justify-center p-6">
    <div class="bg-white border border-slate-200 rounded-2xl p-8 max-w-sm w-full text-center shadow-sm space-y-3">
      <div class="text-4xl font-extrabold text-slate-500">503</div>
      <h1 class="text-lg font-bold text-slate-900">服务器异常</h1>
      <p class="text-xs text-slate-500 leading-relaxed">当前服务响应异常，请稍后刷新页面重试。</p>
      <button @click="reloadPage" class="mt-2 px-5 py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium rounded-xl cursor-pointer transition">
        重新加载
      </button>
    </div>
  </div>
  <div v-else class="min-h-screen bg-slate-50 dark:bg-slate-950 flex flex-col selection:bg-rose-500 selection:text-white transition-colors duration-200">
    <!-- Header Navigation: 仅在进入具体学习板块时显示完整工具栏与练习册下拉 -->
    <HeaderNav 
      v-if="currentTab !== 'welcome'"
      :current-tab="currentTab"
      :workbooks="workbooks"
      :active-workbook-id="activeWorkbookId"
      @update:current-tab="currentTab = $event"
      @select-workbook="selectWorkbook"
      @open-mobile-qr="showMobileQr = true"
      @open-sync="showSyncModal = true"
      @open-login="showLoginModal = true"
    />

    <!-- Main Content Area -->
    <main class="flex-1 w-full">
      <!-- 欢迎界面（独立首页门户：Logo + 登录系统 + 题库直通） -->
      <WelcomeCoverView 
        v-if="currentTab === 'welcome'"
        :workbooks="workbooks"
        :active-workbook-id="activeWorkbookId"
        @start-practice="startPractice"
        @select-workbook="selectWorkbook"
        @switch-tab="currentTab = $event"
        @open-mobile-qr="showMobileQr = true"
        @open-sync="showSyncModal = true"
        @open-login="showLoginModal = true"
      />

      <!-- 答题练习页面 -->
      <PracticeView 
        v-else-if="currentTab === 'practice'"
        :workbook-id="activeWorkbookId"
        :workbooks="workbooks"
        :initial-status="practiceInitialStatus"
        :initial-redo="practiceInitialRedo"
        :quiz-feedback="quizFeedback"
        @switch-tab="currentTab = $event"
        @switch-workbook="selectWorkbook"
        @refresh-workbooks="loadWorkbooks"
      />

      <WrongBookView 
        v-else-if="currentTab === 'wrong'"
        @start-practice="startPractice"
      />

      <KilledQuestionsView 
        v-else-if="currentTab === 'killed'"
        :workbook-id="activeWorkbookId"
        @start-practice="currentTab = 'practice'"
        @switch-tab="currentTab = $event"
      />

      <NotesView 
        v-else-if="currentTab === 'notes'"
        :workbook-id="activeWorkbookId"
        @switch-tab="currentTab = $event"
      />

      <MaterialLibraryView v-else-if="['materials','xiao8-essays','xiao4-essays'].includes(currentTab)" :key="currentTab" :initial-source-id="currentTab==='xiao8-essays'?'xiao8-full':currentTab==='xiao4-essays'?'xiao4-exam':''" @switch-tab="currentTab = $event" @open-login="showLoginModal = true" />

      <RecallView
        v-else-if="currentTab === 'recall'"
        @switch-tab="currentTab = $event"
      />

      <WorkbooksView 
        v-else-if="currentTab === 'workbooks'"
        :workbooks="workbooks"
        :active-workbook-id="activeWorkbookId"
        @switch-tab="currentTab = $event"
        @refresh-workbooks="loadWorkbooks"
        @select-workbook="selectWorkbook"
        @start-practice="startPractice"
      />

      <StatsView 
        v-else-if="currentTab === 'stats'"
        @open-sync="showSyncModal = true"
        @open-mobile-qr="showMobileQr = true"
        @switch-tab="currentTab = $event"
      />

      <AdminView 
        v-else-if="currentTab === 'admin'"
        @switch-tab="currentTab = $event"
      />
    </main>

    <!-- Mobile QR Modal -->
    <MobileQrModal 
      :show="showMobileQr"
      @close="showMobileQr = false"
      @open-sync="showSyncModal = true"
    />

    <!-- Cross-Device Data Sync Modal -->
    <SyncModal 
      :show="showSyncModal"
      @close="showSyncModal = false"
      @synced="loadWorkbooks"
    />

    <!-- User Login & Multi-Device Cloud Sync Modal -->
    <LoginModal 
      :show="showLoginModal"
      @close="showLoginModal = false"
      @login-success="handleLoginSuccess"
      @open-admin="currentTab = 'admin'"
    />

    <!-- Global Announcement Popup Modal -->
    <AnnouncementModal
      :show="showAnnouncement"
      :announcement="activeAnnouncement"
      @close="dismissAnnouncement"
    />
  </div>
</template>
