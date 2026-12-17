<script setup>
import { ref, computed, onMounted } from 'vue';
import { 
  Users, 
  UserCheck, 
  UserX, 
  ShieldCheck, 
  ShieldAlert, 
  BookOpen, 
  BarChart3, 
  RefreshCw, 
  Search, 
  Trash2, 
  Ban, 
  CheckCircle2, 
  AlertTriangle, 
  ArrowLeft,
  Key,
  Lock,
  Unlock,
  Sliders,
  Check,
  AlertCircle,
  Megaphone
} from 'lucide-vue-next';
import { api } from '../api';
import { auth } from '../auth';
import TrafficMonitor from './TrafficMonitor.vue';
import AnnouncementModal from './AnnouncementModal.vue';
import { playSpookySound, stopSpookyAudio } from '../utils/spookyAudio';

const emit = defineEmits(['switch-tab']);

const loading = ref(false);
const actionLoading = ref(false);
const toastMsg = ref('');
const toastType = ref('success'); // 'success' | 'error'

const stats = ref({
  total_users: 0,
  active_users: 0,
  banned_users: 0,
  total_questions: 3004,
  total_workbooks: 24,
  total_answers: 0
});

const settings = ref({
  allow_registration: true,
  invite_code_enabled: true,
  invite_code: ''
});

const users = ref([]);
const searchQuery = ref('');
const statusFilter = ref('all'); // 'all' | 'active' | 'banned'

const showDeleteConfirm = ref(false);
const userToDelete = ref(null);
const showResetPwdModal = ref(false);
const userToResetPwd = ref(null);
const resetPwdInput = ref('');
const resetPwdDone = ref('');

// 公告弹窗广播状态
const baseUrl = import.meta.env.BASE_URL;
const prankGallery = [
  { key: 'fat-fish', label: '🐟 大肥鱼（可爱）', img: `${baseUrl}fat-fish.png` },
  { key: 'anime-ninja', label: '⚡ 动漫忍者（佐助风）', img: `${baseUrl}anime-ninja.png` },
  { key: 'spooky-ghost', label: '👻 午夜鬼影（高能恐怖）', img: `${baseUrl}spooky-ghost.png` },
  { key: 'spooky-eyes', label: '👁️ 桌底窥视（高能恐怖）', img: `${baseUrl}spooky-eyes.png` },
  { key: 'spooky-shadow', label: '🎎 死寂人偶（高能恐怖）', img: `${baseUrl}spooky-shadow.png` },
  { key: 'spooky-smile', label: '🤡 贴脸小丑（高能恐怖）', img: `${baseUrl}spooky-smile.png` }
];
const spookyKeys = ['spooky-ghost', 'spooky-eyes', 'spooky-shadow', 'spooky-smile'];
const announcements = ref([]);
const editingAnnId = ref(null);
const annTitle = ref('系统公告');
const annContent = ref('');
const annLevel = ref('info');
const annScope = ref('all');
const annImageKey = ref('fat-fish');
const showAnnPreview = ref(false);
const previewAnnData = computed(() => {
  let resolvedImg = annImageKey.value;
  if (resolvedImg === 'random') {
    resolvedImg = prankGallery[Math.floor(Math.random() * prankGallery.length)].key;
  }
  return {
    id: editingAnnId.value || 0,
    title: annTitle.value.trim() || '系统公告',
    content: annContent.value.trim() || '（请填写公告内容）',
    level: annLevel.value,
    image_key: resolvedImg,
    updated_at: ''
  };
});

// 定时随机突脸配置
const prankCfg = ref({
  enabled: false,
  interval_seconds: 180,
  image_mode: 'random',
  selected_images: ['fat-fish', 'anime-ninja', 'spooky-ghost', 'spooky-eyes', 'spooky-shadow', 'spooky-smile'],
  target_scope: 'all',
  title: '⚡ 突脸突击检查！',
  content: '抓到你了！别摸鱼，快回去认真刷政治选择题！'
});

const showToast = (msg, type = 'success') => {
  toastMsg.value = msg;
  toastType.value = type;
  setTimeout(() => {
    toastMsg.value = '';
  }, 3500);
};

const loadData = async () => {
  loading.value = true;
  try {
    const [statsRes, settingsRes, usersRes, annRes, prankRes] = await Promise.all([
      api.getAdminStats(),
      api.getAdminSettings(),
      api.getAdminUsers(),
      api.getAdminAnnouncements().catch(() => ({ announcements: [] })),
      api.getPrankConfig().catch(() => null)
    ]);
    if (statsRes && statsRes.stats) stats.value = statsRes.stats;
    if (settingsRes && settingsRes.settings) settings.value = settingsRes.settings;
    if (usersRes && usersRes.users) users.value = usersRes.users;
    if (annRes && annRes.announcements) announcements.value = annRes.announcements;
    if (prankRes && prankRes.config) prankCfg.value = prankRes.config;
  } catch (err) {
    showToast(err.message || '加载后台数据失败，请确认是否具备超级管理员权限', 'error');
  } finally {
    loading.value = false;
  }
};

const handleSaveSettings = async () => {
  actionLoading.value = true;
  try {
    const res = await api.updateAdminSettings({
      allow_registration: !!settings.value.allow_registration,
      invite_code_enabled: !!settings.value.invite_code_enabled,
      invite_code: settings.value.invite_code.trim()
    });
    showToast(res.message || '全站安全与注册配置保存成功！');
  } catch (err) {
    showToast(err.message || '保存配置失败', 'error');
  } finally {
    actionLoading.value = false;
  }
};

const handleToggleStatus = async (user) => {
  if (user.is_current_admin) {
    showToast('不能对当前登录的超级管理员账号进行封禁操作', 'error');
    return;
  }

  const nextStatus = user.is_active === 1 ? 0 : 1;
  const actionText = nextStatus === 0 ? '封禁该账号（立刻吊销其Token并强制踢下线）' : '解封该账号（恢复正常登录与刷题）';

  if (!confirm(`确定要${actionText}【${user.username}】吗？`)) {
    return;
  }

  actionLoading.value = true;
  try {
    const res = await api.updateUserStatus(user.id, nextStatus);
    user.is_active = nextStatus;
    showToast(res.message || '操作成功');
    // 重新拉取统计数据
    const statsRes = await api.getAdminStats();
    if (statsRes && statsRes.stats) stats.value = statsRes.stats;
  } catch (err) {
    showToast(err.message || '操作失败', 'error');
  } finally {
    actionLoading.value = false;
  }
};

const confirmDeleteUser = (user) => {
  if (user.is_current_admin) {
    showToast('不能删除当前登录的管理员账号', 'error');
    return;
  }
  userToDelete.value = user;
  showDeleteConfirm.value = true;
};

const openResetPwdModal = (user) => {
  userToResetPwd.value = user;
  resetPwdInput.value = '';
  resetPwdDone.value = '';
  showResetPwdModal.value = true;
};

const generateTempPwd = () => {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789';
  let out = '';
  for (let i = 0; i < 8; i++) {
    out += chars[Math.floor(Math.random() * chars.length)];
  }
  resetPwdInput.value = out;
};

const executeResetPassword = async () => {
  if (!userToResetPwd.value) return;
  const pwd = resetPwdInput.value.trim();
  if (pwd.length < 4) {
    showToast('新密码长度不能少于 4 位', 'error');
    return;
  }
  actionLoading.value = true;
  try {
    const res = await api.resetUserPassword(userToResetPwd.value.id, pwd);
    resetPwdDone.value = pwd;
    showToast(res.message || '密码重置成功');
    await loadData();
  } catch (err) {
    showToast(err.message || '重置密码失败', 'error');
  } finally {
    actionLoading.value = false;
  }
};

const copyResetPwd = async () => {
  if (!resetPwdDone.value) return;
  try {
    await navigator.clipboard.writeText(resetPwdDone.value);
    showToast('已复制新临时密码');
  } catch {
    showToast('请手动复制上方密码', 'error');
  }
};

const handleKickUserIp = async (user) => {
  if (!user.last_ip || user.is_current_admin) return;
  actionLoading.value = true;
  try {
    const res = user.last_ip_banned ? await api.unbanIp(user.last_ip) : await api.kickIp(user.last_ip, 300);
    showToast(res.message || '操作成功');
    await loadData();
  } catch (err) {
    showToast(err.message || '操作失败', 'error');
  } finally {
    actionLoading.value = false;
  }
};

const resetAnnForm = () => {
  editingAnnId.value = null;
  annTitle.value = '系统公告';
  annContent.value = '';
  annLevel.value = 'info';
  annScope.value = 'all';
  annImageKey.value = 'fat-fish';
};

const fillFatFishPrank = (imgKey = 'random') => {
  editingAnnId.value = null;
  annLevel.value = 'prank';
  let picked = imgKey;
  if (imgKey === 'spooky-random') {
    picked = spookyKeys[Math.floor(Math.random() * spookyKeys.length)];
  }
  annImageKey.value = picked;
  if (picked === 'spooky-eyes') {
    annTitle.value = '👁️ 桌底窥视 · 别回头';
    annContent.value = '有人正扒在桌边盯着你刷题……点击右上角 ✕ 关闭';
  } else if (picked === 'spooky-shadow') {
    annTitle.value = '🎎 死寂人偶 · 盯住你了';
    annContent.value = '别走神……专心回去刷政治选择题！';
  } else if (picked === 'spooky-smile') {
    annTitle.value = '🤡 贴脸小丑 · 抓到你了';
    annContent.value = '嘿嘿嘿……抓到你分心了，快回去刷肖四！';
  } else if (picked === 'spooky-ghost') {
    annTitle.value = '👻 午夜突击检查！';
    annContent.value = '嘘……别回头，快专心回去刷政治选择题！';
  } else if (picked === 'anime-ninja') {
    annTitle.value = '⚡ 写轮眼凝视警告！';
    annContent.value = '你摸鱼的样子已经全部被我看穿了，快回去刷题！';
  } else {
    annTitle.value = '🐟 突脸警告！大肥鱼来监督学习啦';
    annContent.value = '被盯上了！别摸鱼啦，快乖乖回去刷政治选择题！';
  }
};

const selectSpookyPoolOnly = () => {
  prankCfg.value.selected_images = [...spookyKeys];
  showToast('已切换为 4 张恐怖渐变图池');
};

const togglePrankPoolImage = (key) => {
  const cur = new Set(prankCfg.value.selected_images || []);
  if (cur.has(key)) {
    if (cur.size <= 1) {
      showToast('图片池至少保留 1 张图片', 'error');
      return;
    }
    cur.delete(key);
  } else {
    cur.add(key);
  }
  prankCfg.value.selected_images = Array.from(cur);
};

const handleSavePrankConfig = async (overrideEnabled = null) => {
  if (overrideEnabled !== null) {
    prankCfg.value.enabled = overrideEnabled;
  }
  actionLoading.value = true;
  try {
    const res = await api.updatePrankConfig({
      enabled: !!prankCfg.value.enabled,
      interval_seconds: Number(prankCfg.value.interval_seconds) || 180,
      image_mode: prankCfg.value.image_mode || 'random',
      selected_images: prankCfg.value.selected_images,
      target_scope: prankCfg.value.target_scope || 'all',
      title: prankCfg.value.title || '⚡ 突脸突击检查！',
      content: prankCfg.value.content || '抓到你了！别摸鱼，快回去认真刷政治选择题！'
    });
    if (res && res.config) prankCfg.value = res.config;
    showToast(res.message || '定时突脸配置已生效');
  } catch (err) {
    showToast(err.message || '保存定时突脸配置失败', 'error');
  } finally {
    actionLoading.value = false;
  }
};

const startEditAnn = (ann) => {
  editingAnnId.value = ann.id;
  annTitle.value = ann.title || '系统公告';
  annContent.value = ann.content || '';
  annLevel.value = ann.level || 'info';
  annScope.value = ann.target_scope || 'all';
  annImageKey.value = ann.image_key || 'fat-fish';
};

const handlePublishAnn = async () => {
  if (!annContent.value.trim()) {
    showToast('请先输入公告正文内容', 'error');
    return;
  }
  actionLoading.value = true;
  try {
    const payload = {
      title: annTitle.value.trim() || '系统公告',
      content: annContent.value.trim(),
      level: annLevel.value,
      target_scope: annScope.value,
      image_key: annLevel.value === 'prank' ? annImageKey.value : 'fat-fish',
      is_active: true
    };
    const res = editingAnnId.value
      ? await api.updateAdminAnnouncement(editingAnnId.value, payload)
      : await api.createAdminAnnouncement(payload);
    showToast(res.message || '公告发布成功');
    resetAnnForm();
    await loadData();
  } catch (err) {
    showToast(err.message || '发布公告失败', 'error');
  } finally {
    actionLoading.value = false;
  }
};

const handleToggleAnnActive = async (ann) => {
  actionLoading.value = true;
  try {
    await api.updateAdminAnnouncement(ann.id, {
      title: ann.title,
      content: ann.content,
      level: ann.level || 'info',
      target_scope: ann.target_scope || 'all',
      is_active: !ann.is_active
    });
    showToast(!ann.is_active ? '公告已重新启用并推送' : '公告已停用撤回');
    await loadData();
  } catch (err) {
    showToast(err.message || '操作失败', 'error');
  } finally {
    actionLoading.value = false;
  }
};

const handleDeleteAnn = async (ann) => {
  if (!confirm(`确定删除公告「${ann.title}」吗？`)) return;
  actionLoading.value = true;
  try {
    const res = await api.deleteAdminAnnouncement(ann.id);
    showToast(res.message || '公告已删除');
    if (editingAnnId.value === ann.id) resetAnnForm();
    await loadData();
  } catch (err) {
    showToast(err.message || '删除失败', 'error');
  } finally {
    actionLoading.value = false;
  }
};

const formatAnnScope = (scope) => {
  if (!scope || scope === 'all') return '全部用户(含游客)';
  if (scope === 'logged_in') return '仅已登录用户';
  if (scope.startsWith('user:')) {
    const uid = Number(scope.slice(5));
    const u = users.value.find(item => item.id === uid);
    return u ? `定向: ${u.nickname || u.username}` : `定向用户 #${uid}`;
  }
  return scope;
};

const handleSyncKvdb = async () => {
  actionLoading.value = true;
  try {
    const res = await api.syncKvdbUsers();
    showToast(res.message || '已成功与公网云端合流注册考生！');
    await loadData();
  } catch (err) {
    showToast(err.message || '同步公网用户失败', 'error');
  } finally {
    actionLoading.value = false;
  }
};

const executeDeleteUser = async () => {
  if (!userToDelete.value) return;
  actionLoading.value = true;
  try {
    const res = await api.deleteUser(userToDelete.value.id);
    users.value = users.value.filter(u => u.id !== userToDelete.value.id);
    showToast(res.message || '用户已彻底删除');
    showDeleteConfirm.value = false;
    userToDelete.value = null;
    const statsRes = await api.getAdminStats();
    if (statsRes && statsRes.stats) stats.value = statsRes.stats;
  } catch (err) {
    showToast(err.message || '删除用户失败', 'error');
  } finally {
    actionLoading.value = false;
  }
};

const filteredUsers = computed(() => {
  return users.value.filter(u => {
    // 状态过滤
    if (statusFilter.value === 'active' && u.is_active !== 1) return false;
    if (statusFilter.value === 'banned' && u.is_active !== 0) return false;
    // 关键词搜索
    if (searchQuery.value.trim()) {
      const q = searchQuery.value.trim().toLowerCase();
      const matchUser = (u.username || '').toLowerCase().includes(q);
      const matchNick = (u.nickname || '').toLowerCase().includes(q);
      const matchId = String(u.id).includes(q);
      return matchUser || matchNick || matchId;
    }
    return true;
  });
});

onMounted(() => {
  loadData();
});
</script>

<template>
  <div class="max-w-7xl mx-auto px-3 sm:px-6 py-4 sm:py-6 pb-24 sm:pb-28 space-y-6">
    <!-- Toast 通知 -->
    <div 
      v-if="toastMsg" 
      class="fixed top-5 right-5 z-50 flex items-center gap-2.5 px-4 py-3 rounded-xl shadow-lg border text-sm font-medium animate-in fade-in slide-in-from-top-4 duration-200"
      :class="toastType === 'error' ? 'bg-rose-50 text-rose-800 border-rose-200' : 'bg-emerald-50 text-emerald-800 border-emerald-200'"
    >
      <AlertCircle v-if="toastType === 'error'" class="w-4 h-4 text-rose-600 shrink-0" />
      <CheckCircle2 v-else class="w-4 h-4 text-emerald-600 shrink-0" />
      <span>{{ toastMsg }}</span>
    </div>

    <!-- 顶部导航与操作栏 -->
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white p-4 sm:p-5 rounded-2xl border border-slate-200 shadow-2xs">
      <div class="flex items-center space-x-3">
        <div class="w-10 h-10 sm:w-12 sm:h-12 bg-linear-to-tr from-amber-500 to-orange-500 rounded-xl flex items-center justify-center text-white text-xl shadow-md font-bold">
          👑
        </div>
        <div>
          <div class="flex items-center gap-2">
            <h1 class="text-lg sm:text-xl font-bold text-slate-800">系统管理后台与安全防火墙</h1>
            <span class="px-2 py-0.5 text-xs font-semibold bg-amber-100 text-amber-800 border border-amber-300 rounded-full">
              超级管理员
            </span>
          </div>
          <p class="text-xs sm:text-sm text-slate-500 mt-0.5">
            监控注册考生、封禁恶意注水账号、配置全站注册安全验证与专属口令
          </p>
        </div>
      </div>

      <div class="flex items-center gap-2">
        <button
          @click="loadData"
          :disabled="loading"
          class="flex items-center space-x-1.5 px-3 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs sm:text-sm font-semibold rounded-xl transition cursor-pointer disabled:opacity-50"
        >
          <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': loading }" />
          <span>刷新</span>
        </button>

        <button
          @click="emit('switch-tab', 'practice')"
          class="flex items-center space-x-1.5 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs sm:text-sm font-semibold rounded-xl transition cursor-pointer shadow-xs"
        >
          <ArrowLeft class="w-4 h-4" />
          <span>返回刷题中心</span>
        </button>
      </div>
    </div>

    <TrafficMonitor v-if="auth.currentUser.value?.role === 'admin'" />

    <!-- 数据核心统计看板 -->
    <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
      <!-- 注册总人数 -->
      <div class="bg-white p-4 sm:p-5 rounded-2xl border border-slate-200 shadow-2xs flex items-center justify-between">
        <div>
          <p class="text-xs font-medium text-slate-500">全站注册用户</p>
          <p class="text-2xl sm:text-3xl font-extrabold text-slate-800 mt-1">{{ stats.total_users }}</p>
          <p class="text-[11px] text-slate-400 mt-0.5">总注册账号数</p>
        </div>
        <div class="w-11 h-11 bg-blue-50 text-blue-600 rounded-xl flex items-center justify-center">
          <Users class="w-6 h-6" />
        </div>
      </div>

      <!-- 活跃正常账号 -->
      <div class="bg-white p-4 sm:p-5 rounded-2xl border border-slate-200 shadow-2xs flex items-center justify-between">
        <div>
          <p class="text-xs font-medium text-slate-500">正常活跃状态</p>
          <p class="text-2xl sm:text-3xl font-extrabold text-emerald-600 mt-1">{{ stats.active_users }}</p>
          <p class="text-[11px] text-emerald-600/80 mt-0.5">具备正常答题权限</p>
        </div>
        <div class="w-11 h-11 bg-emerald-50 text-emerald-600 rounded-xl flex items-center justify-center">
          <UserCheck class="w-6 h-6" />
        </div>
      </div>

      <!-- 已封禁账号 -->
      <div class="bg-white p-4 sm:p-5 rounded-2xl border border-slate-200 shadow-2xs flex items-center justify-between">
        <div>
          <p class="text-xs font-medium text-slate-500">已封禁拦截账号</p>
          <p class="text-2xl sm:text-3xl font-extrabold text-rose-600 mt-1">{{ stats.banned_users }}</p>
          <p class="text-[11px] text-rose-500 mt-0.5">已被限制禁止登录</p>
        </div>
        <div class="w-11 h-11 bg-rose-50 text-rose-600 rounded-xl flex items-center justify-center">
          <UserX class="w-6 h-6" />
        </div>
      </div>

      <!-- 全站题库与作答总量 -->
      <div class="bg-white p-4 sm:p-5 rounded-2xl border border-slate-200 shadow-2xs flex items-center justify-between">
        <div>
          <p class="text-xs font-medium text-slate-500">题库与全站作答量</p>
          <p class="text-2xl sm:text-3xl font-extrabold text-indigo-600 mt-1">{{ stats.total_questions }}</p>
          <p class="text-[11px] text-indigo-500 mt-0.5">累计答题 {{ stats.total_answers }} 条记录</p>
        </div>
        <div class="w-11 h-11 bg-indigo-50 text-indigo-600 rounded-xl flex items-center justify-center">
          <BookOpen class="w-6 h-6" />
        </div>
      </div>
    </div>

    <!-- 公告弹窗广播编辑卡片 -->
    <div class="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200 shadow-2xs space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <div class="flex items-center space-x-2.5">
          <div class="w-8 h-8 rounded-lg bg-indigo-100 text-indigo-700 flex items-center justify-center font-bold">
            <Megaphone class="w-5 h-5 text-indigo-600" />
          </div>
          <div>
            <h2 class="text-base font-bold text-slate-800">全站弹窗公告广播</h2>
            <p class="text-xs text-slate-500">编辑公告后一键发送，在线用户 15 秒内自动弹窗提示，离线用户下次打开时自动看到</p>
          </div>
        </div>
        <span v-if="editingAnnId" class="px-2.5 py-1 bg-amber-50 text-amber-700 text-xs font-bold rounded-lg border border-amber-200">
          正在编辑公告 #{{ editingAnnId }}
        </span>
      </div>

      <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1">公告标题</label>
          <input
            v-model="annTitle"
            type="text"
            maxlength="80"
            placeholder="例如：肖四题库已更新 / 维护通知"
            class="w-full px-3 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:outline-hidden focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
          />
        </div>
        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1">样式级别</label>
          <select
            v-model="annLevel"
            class="w-full px-3 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:outline-hidden focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
          >
            <option value="info">普通通知（蓝色）</option>
            <option value="warning">重要提醒（琥珀色）</option>
            <option value="urgent">紧急公告（玫红色）</option>
            <option value="prank">🐟 搞怪突脸（大肥鱼！）</option>
          </select>
        </div>
        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1">发送对象</label>
          <select
            v-model="annScope"
            class="w-full px-3 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:outline-hidden focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
          >
            <option value="all">全部其他用户（含游客）</option>
            <option value="logged_in">仅已登录的其他用户</option>
            <option v-for="u in users.filter(x => !x.is_current_admin)" :key="u.id" :value="`user:${u.id}`">
              定向发送给：{{ u.nickname || u.username }} (@{{ u.username }})
            </option>
          </select>
        </div>
      </div>

      <!-- 搞怪突脸图片选择器（支持指定或随机） -->
      <div v-if="annLevel === 'prank'" class="p-3.5 bg-slate-50 border border-slate-200 rounded-xl space-y-2.5">
        <div class="text-xs font-semibold text-slate-700">选择本次突脸图片（可固定选图或每次随机）：</div>
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          <button
            v-for="img in prankGallery"
            :key="img.key"
            type="button"
            @click="annImageKey = img.key"
            class="p-2 rounded-xl border text-left transition cursor-pointer flex flex-col items-center gap-1.5"
            :class="annImageKey === img.key ? 'bg-indigo-50 border-indigo-400 ring-2 ring-indigo-500/20' : 'bg-white border-slate-200 hover:border-slate-300'"
          >
            <img :src="img.img" :alt="img.label" class="w-16 h-16 rounded-lg object-cover border border-slate-100" />
            <span class="text-[11px] font-semibold text-slate-700 text-center">{{ img.label }}</span>
          </button>
          <button
            type="button"
            @click="annImageKey = 'random'"
            class="p-2 rounded-xl border transition cursor-pointer flex flex-col items-center justify-center gap-1.5"
            :class="annImageKey === 'random' ? 'bg-indigo-50 border-indigo-400 ring-2 ring-indigo-500/20' : 'bg-white border-slate-200 hover:border-slate-300'"
          >
            <div class="w-16 h-16 rounded-lg bg-linear-to-tr from-sky-100 via-rose-100 to-slate-200 flex items-center justify-center text-2xl">🎲</div>
            <span class="text-[11px] font-semibold text-slate-700">随机抽图发送</span>
          </button>
        </div>
      </div>

      <div>
        <label class="block text-xs font-semibold text-slate-700 mb-1">公告正文内容（支持换行）</label>
        <textarea
          v-model="annContent"
          rows="3"
          maxlength="2000"
          placeholder="输入要弹窗通知给其他同学的内容..."
          class="w-full px-3.5 py-2.5 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:outline-hidden focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 resize-y"
        ></textarea>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-2">
          <button
            type="button"
            @click="fillFatFishPrank('fat-fish')"
            class="px-3 py-2 text-xs font-bold text-sky-800 bg-sky-50 hover:bg-sky-100 border border-sky-200 rounded-xl transition cursor-pointer"
          >
            🐟 大肥鱼
          </button>
          <button
            type="button"
            @click="fillFatFishPrank('anime-ninja')"
            class="px-3 py-2 text-xs font-bold text-rose-800 bg-rose-50 hover:bg-rose-100 border border-rose-200 rounded-xl transition cursor-pointer"
          >
            ⚡ 动漫忍者
          </button>
          <button
            type="button"
            @click="fillFatFishPrank('spooky-random')"
            class="px-3 py-2 text-xs font-bold text-red-900 bg-red-50 hover:bg-red-100 border border-red-200 rounded-xl transition cursor-pointer"
          >
            👁️ 恐怖渐变突脸
          </button>
          <button
            type="button"
            @click="fillFatFishPrank('random')"
            class="px-3 py-2 text-xs font-bold text-purple-800 bg-purple-50 hover:bg-purple-100 border border-purple-200 rounded-xl transition cursor-pointer"
          >
            🎲 随机突脸
          </button>
          <button
            type="button"
            @click="showAnnPreview = true"
            :disabled="!annContent.trim()"
            class="px-3 py-2 text-xs font-semibold text-indigo-700 bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 rounded-xl transition cursor-pointer disabled:opacity-40"
          >
            本地预览
          </button>
          <button
            type="button"
            @click="playSpookySound(annImageKey.startsWith('spooky-') ? annImageKey : 'spooky-ghost')"
            class="px-3 py-2 text-xs font-semibold text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 rounded-xl transition cursor-pointer"
          >
            🔊 试听恐怖音效
          </button>
          <button
            type="button"
            @click="stopSpookyAudio()"
            class="px-2.5 py-2 text-xs font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 border border-slate-200 rounded-xl transition cursor-pointer"
          >
            🔇 停音
          </button>
        </div>
        <div class="flex items-center gap-2">
          <button
            v-if="editingAnnId"
            type="button"
            @click="resetAnnForm"
            class="px-3.5 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-xl transition cursor-pointer"
          >
            取消编辑
          </button>
          <button
            type="button"
            @click="handlePublishAnn"
            :disabled="actionLoading || !annContent.trim()"
            class="px-4 py-2 text-xs font-bold text-white bg-indigo-600 hover:bg-indigo-700 rounded-xl shadow-xs transition cursor-pointer disabled:opacity-40"
          >
            {{ editingAnnId ? '保存修改并重新推送' : '立即发布弹窗公告' }}
          </button>
        </div>
      </div>

      <!-- 🎲 定时随机突脸控制台（启停 + 频率 + 图片池） -->
      <div class="pt-4 border-t border-slate-100 space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 class="text-sm font-bold text-slate-800 flex items-center gap-2">
              <span>🎲 定时随机突脸引擎（自动按频率弹出）</span>
              <span
                class="px-2 py-0.5 text-[11px] font-bold rounded-full"
                :class="prankCfg.enabled ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-100 text-slate-500'"
              >
                {{ prankCfg.enabled ? '● 运行中' : '已停止' }}
              </span>
            </h3>
            <p class="text-[11px] text-slate-500">开启后按设定频率自动向目标用户随机弹出勾选的图片，随时一键停止</p>
          </div>
          <div class="flex items-center gap-2">
            <button
              type="button"
              @click="handleSavePrankConfig(!prankCfg.enabled)"
              :disabled="actionLoading"
              class="px-3.5 py-1.5 text-xs font-bold rounded-xl transition cursor-pointer disabled:opacity-40"
              :class="prankCfg.enabled ? 'bg-rose-600 hover:bg-rose-700 text-white' : 'bg-emerald-600 hover:bg-emerald-700 text-white'"
            >
              {{ prankCfg.enabled ? '⏹ 立即停止' : '▶ 一键开启' }}
            </button>
          </div>
        </div>

        <div class="p-3.5 bg-slate-50 rounded-xl border border-slate-200/80 space-y-3">
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label class="block text-xs font-semibold text-slate-700 mb-1">触发频率</label>
              <select
                v-model.number="prankCfg.interval_seconds"
                class="w-full px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-lg"
              >
                <option :value="30">每 30 秒一次（高能整蛊）</option>
                <option :value="60">每 1 分钟一次</option>
                <option :value="180">每 3 分钟一次（推荐）</option>
                <option :value="300">每 5 分钟一次</option>
                <option :value="600">每 10 分钟一次</option>
                <option :value="1800">每 30 分钟一次</option>
              </select>
            </div>
            <div>
              <label class="block text-xs font-semibold text-slate-700 mb-1">选图方式</label>
              <select
                v-model="prankCfg.image_mode"
                class="w-full px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-lg"
              >
                <option value="random">🎲 从勾选图池中随机</option>
                <option value="fixed">📌 固定使用第一张勾选图</option>
              </select>
            </div>
            <div>
              <label class="block text-xs font-semibold text-slate-700 mb-1">作用对象</label>
              <select
                v-model="prankCfg.target_scope"
                class="w-full px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-lg"
              >
                <option value="all">全部其他用户（含游客）</option>
                <option value="logged_in">仅已登录的其他用户</option>
                <option v-for="u in users.filter(x => !x.is_current_admin)" :key="u.id" :value="`user:${u.id}`">
                  仅发给：{{ u.nickname || u.username }}
                </option>
              </select>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-2">
            <span class="text-xs font-semibold text-slate-600">参与图池：</span>
            <button
              v-for="img in prankGallery"
              :key="img.key"
              type="button"
              @click="togglePrankPoolImage(img.key)"
              class="px-2.5 py-1 rounded-lg border text-xs font-medium flex items-center gap-1.5 cursor-pointer transition"
              :class="(prankCfg.selected_images || []).includes(img.key) ? 'bg-indigo-50 border-indigo-300 text-indigo-800' : 'bg-white border-slate-200 text-slate-400'"
            >
              <img :src="img.img" :alt="img.label" class="w-5 h-5 rounded object-cover" />
              <span>{{ img.label }}</span>
            </button>
            <button
              type="button"
              @click="selectSpookyPoolOnly"
              class="px-2.5 py-1 rounded-lg border border-red-200 bg-red-50 hover:bg-red-100 text-red-700 text-xs font-bold cursor-pointer transition"
            >
              👻 仅选恐怖渐变图
            </button>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <input
              v-model="prankCfg.title"
              type="text"
              placeholder="定时弹窗标题"
              class="px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-lg"
            />
            <input
              v-model="prankCfg.content"
              type="text"
              placeholder="定时弹窗文案"
              class="px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-lg"
            />
          </div>

          <div class="flex justify-end">
            <button
              type="button"
              @click="handleSavePrankConfig(null)"
              :disabled="actionLoading"
              class="px-4 py-1.5 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-lg transition cursor-pointer disabled:opacity-40"
            >
              保存频率与图池设置
            </button>
          </div>
        </div>
      </div>

      <!-- 历史公告管理 -->
      <div v-if="announcements.length > 0" class="pt-3 border-t border-slate-100 space-y-2">
        <p class="text-xs font-semibold text-slate-600">已发布公告记录（最近 {{ announcements.length }} 条）</p>
        <div class="divide-y divide-slate-100 border border-slate-100 rounded-xl overflow-hidden">
          <div
            v-for="ann in announcements"
            :key="ann.id"
            class="p-3 bg-slate-50/60 hover:bg-slate-50 flex flex-wrap items-center justify-between gap-3 text-xs"
          >
            <div class="min-w-0 flex-1 space-y-0.5">
              <div class="flex flex-wrap items-center gap-1.5">
                <span
                  class="px-1.5 py-0.5 text-[10px] font-bold rounded"
                  :class="ann.is_active ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-200 text-slate-500'"
                >
                  {{ ann.is_active ? '生效中' : '已停用' }}
                </span>
                <span class="px-1.5 py-0.5 text-[10px] font-medium bg-indigo-50 text-indigo-700 rounded">
                  {{ formatAnnScope(ann.target_scope) }}
                </span>
                <span class="font-bold text-slate-800">{{ ann.title }}</span>
                <span class="text-[10px] text-slate-400">{{ ann.updated_at?.slice(0, 16) }}</span>
              </div>
              <p class="text-slate-600 truncate">{{ ann.content }}</p>
            </div>
            <div class="flex items-center gap-1.5 shrink-0">
              <button type="button" @click="startEditAnn(ann)" class="px-2 py-1 rounded-lg bg-white border border-slate-200 text-slate-700 hover:bg-slate-100 cursor-pointer">编辑</button>
              <button type="button" @click="handleToggleAnnActive(ann)" :disabled="actionLoading" class="px-2 py-1 rounded-lg bg-white border border-slate-200 text-amber-700 hover:bg-amber-50 cursor-pointer">
                {{ ann.is_active ? '停用' : '启用' }}
              </button>
              <button type="button" @click="handleDeleteAnn(ann)" :disabled="actionLoading" class="px-2 py-1 rounded-lg bg-white border border-rose-200 text-rose-600 hover:bg-rose-50 cursor-pointer">删除</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 防恶意注册防火墙与系统配置卡片 -->
    <div class="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200 shadow-2xs space-y-5">
      <div class="flex items-center justify-between border-b border-slate-100 pb-3">
        <div class="flex items-center space-x-2.5">
          <div class="w-8 h-8 rounded-lg bg-rose-100 text-rose-700 flex items-center justify-center font-bold">
            <ShieldCheck class="w-5 h-5 text-rose-600" />
          </div>
          <div>
            <h2 class="text-base font-bold text-slate-800">防恶意刷号防火墙与注册控制</h2>
            <p class="text-xs text-slate-500">配置新用户注册门槛，抵御爬虫脚本暴力灌水，保护服务器数据库安全</p>
          </div>
        </div>
        <span class="px-2.5 py-1 bg-emerald-50 text-emerald-700 text-xs font-bold rounded-lg border border-emerald-200 flex items-center gap-1">
          <Check class="w-3.5 h-3.5" /> 防护运行中 (同IP限速3次/分)
        </span>
      </div>

      <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <!-- 控制项 1: 全站注册总开关 -->
        <div class="p-4 bg-slate-50 rounded-xl border border-slate-200/80 space-y-2">
          <div class="flex items-center justify-between">
            <span class="text-sm font-bold text-slate-800">全站开放新用户注册</span>
            <label class="relative inline-flex items-center cursor-pointer">
              <input 
                type="checkbox" 
                v-model="settings.allow_registration" 
                class="sr-only peer"
              />
              <div class="w-11 h-6 bg-slate-300 peer-focus:outline-hidden rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-emerald-500"></div>
            </label>
          </div>
          <p class="text-xs text-slate-500 leading-relaxed">
            关闭后全站立即暂停任何新账号注册，已有注册考生仍可正常登录刷题。
          </p>
        </div>

        <!-- 控制项 2: 邀请码验证总开关 -->
        <div class="p-4 bg-slate-50 rounded-xl border border-slate-200/80 space-y-2">
          <div class="flex items-center justify-between">
            <span class="text-sm font-bold text-slate-800">强制要求专属邀请码</span>
            <label class="relative inline-flex items-center cursor-pointer">
              <input 
                type="checkbox" 
                v-model="settings.invite_code_enabled" 
                class="sr-only peer"
              />
              <div class="w-11 h-6 bg-slate-300 peer-focus:outline-hidden rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-emerald-500"></div>
            </label>
          </div>
          <p class="text-xs text-slate-500 leading-relaxed">
            开启后注册必须输入正确口令。关闭则所有人均可免邀请码注册。
          </p>
        </div>

        <!-- 控制项 3: 自定义专属注册口令 -->
        <div class="p-4 bg-slate-50 rounded-xl border border-slate-200/80 space-y-2">
          <label class="block text-sm font-bold text-slate-800">当前专属注册口令</label>
          <div class="relative">
            <input 
              v-model="settings.invite_code"
              type="text"
              placeholder="请输入自定义注册口令"
              class="w-full pl-8 pr-3 py-1.5 text-sm bg-white border border-slate-300 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500/20 focus:border-rose-500 font-mono"
            />
            <Key class="w-4 h-4 text-slate-400 absolute left-2.5 top-2.5" />
          </div>
          <p class="text-xs text-slate-500">
            可任意更改为您的专属考研群/自习室暗号口令。
          </p>
        </div>
      </div>

      <div class="flex justify-end pt-1">
        <button
          @click="handleSaveSettings"
          :disabled="actionLoading"
          class="flex items-center space-x-1.5 px-5 py-2.5 bg-linear-to-r from-emerald-600 to-teal-600 hover:from-emerald-700 hover:to-teal-700 text-white font-bold text-sm rounded-xl shadow-sm transition cursor-pointer disabled:opacity-50"
        >
          <RefreshCw v-if="actionLoading" class="w-4 h-4 animate-spin" />
          <CheckCircle2 v-else class="w-4 h-4" />
          <span>保存防火墙与安全配置</span>
        </button>
      </div>
    </div>

    <!-- 用户管理与防滥用列表 -->
    <div class="bg-white rounded-2xl border border-slate-200 shadow-2xs overflow-hidden">
      <!-- 列表标题与搜索过滤 -->
      <div class="p-4 sm:p-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div class="flex items-center space-x-2">
          <Users class="w-5 h-5 text-slate-600" />
          <h2 class="text-base font-bold text-slate-800">注册考生账号管理</h2>
          <span class="text-xs text-slate-400 font-medium">(共 {{ filteredUsers.length }} 位)</span>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <!-- 状态筛选按纽组 -->
          <div class="flex items-center bg-slate-100 p-0.5 rounded-lg text-xs font-semibold">
            <button
              @click="statusFilter = 'all'"
              class="px-2.5 py-1 rounded-md transition cursor-pointer"
              :class="statusFilter === 'all' ? 'bg-white text-slate-800 shadow-xs' : 'text-slate-500 hover:text-slate-800'"
            >
              全部
            </button>
            <button
              @click="statusFilter = 'active'"
              class="px-2.5 py-1 rounded-md transition cursor-pointer"
              :class="statusFilter === 'active' ? 'bg-white text-emerald-700 shadow-xs' : 'text-slate-500 hover:text-slate-800'"
            >
              正常
            </button>
            <button
              @click="statusFilter = 'banned'"
              class="px-2.5 py-1 rounded-md transition cursor-pointer"
              :class="statusFilter === 'banned' ? 'bg-white text-rose-700 shadow-xs' : 'text-slate-500 hover:text-slate-800'"
            >
              已封禁
            </button>
          </div>

          <!-- 搜索输入框 -->
          <div class="relative w-full sm:w-48">
            <input 
              v-model="searchQuery"
              type="text"
              placeholder="搜索账号 / 昵称 / ID / 手机"
              class="w-full pl-8 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-hidden focus:ring-2 focus:ring-rose-500/20 focus:border-rose-500"
            />
            <Search class="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
          </div>

          <!-- 同步公网注册考生按钮 -->
          <button
            @click="handleSyncKvdb"
            :disabled="actionLoading"
            class="px-2.5 py-1.5 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 text-xs font-semibold rounded-lg flex items-center gap-1 cursor-pointer transition shadow-2xs"
            title="合流 GitHub Pages / 手机网页端注册的考生与答题进度"
          >
            <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': actionLoading }" />
            <span>合流公网考生</span>
          </button>
        </div>
      </div>

      <!-- 表格内容 -->
      <div class="overflow-x-auto">
        <table class="w-full text-left text-xs sm:text-sm">
          <thead class="bg-slate-50/80 text-slate-500 font-semibold border-b border-slate-100 uppercase text-[11px] tracking-wider">
            <tr>
              <th class="px-4 py-3">ID</th>
              <th class="px-4 py-3">用户与昵称</th>
              <th class="px-4 py-3">角色权限</th>
              <th class="px-4 py-3">账号与登录状态</th>
              <th class="px-4 py-3">做题数据</th>
              <th class="px-4 py-3">注册 / 最后登录</th>
              <th class="px-4 py-3 text-right">安全操作</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100 text-slate-700">
            <tr v-if="filteredUsers.length === 0">
              <td colspan="7" class="px-4 py-12 text-center text-slate-400">
                <Users class="w-8 h-8 mx-auto mb-2 text-slate-300" />
                <span>没有匹配的注册用户</span>
              </td>
            </tr>

            <tr 
              v-for="user in filteredUsers" 
              :key="user.id"
              class="hover:bg-slate-50/70 transition"
              :class="{ 'bg-amber-50/30': user.is_current_admin }"
            >
              <!-- ID -->
              <td class="px-4 py-3 font-mono font-bold text-slate-500">
                #{{ user.id }}
              </td>

              <!-- 用户与昵称 -->
              <td class="px-4 py-3">
                <div class="flex items-center gap-2">
                  <div 
                    class="w-8 h-8 rounded-full flex items-center justify-center font-bold text-xs text-white shadow-2xs"
                    :class="user.role === 'admin' ? 'bg-amber-500' : 'bg-slate-400'"
                  >
                    {{ (user.nickname || user.username || '用').slice(0, 1) }}
                  </div>
                  <div>
                    <div class="font-bold text-slate-800 flex items-center gap-1">
                      <span>{{ user.nickname || user.username }}</span>
                      <span v-if="user.is_current_admin" class="text-[10px] text-amber-600 bg-amber-100 px-1 py-0.2 rounded font-bold">我</span>
                    </div>
                    <div class="text-[11px] text-slate-400">@{{ user.username }}</div>
                    <div v-if="user.phone" class="text-[10px] text-emerald-600 font-mono font-medium">📱 {{ user.phone }}</div>
                  </div>
                </div>
              </td>

              <!-- 角色权限 -->
              <td class="px-4 py-3">
                <span 
                  v-if="user.role === 'admin'"
                  class="px-2 py-0.5 text-xs font-bold bg-amber-100 text-amber-800 border border-amber-300 rounded-md inline-flex items-center gap-1"
                >
                  👑 超级管理员
                </span>
                <span 
                  v-else
                  class="px-2 py-0.5 text-xs font-medium bg-slate-100 text-slate-700 border border-slate-200 rounded-md inline-flex items-center"
                >
                  考生学员
                </span>
              </td>

              <!-- 账号与登录状态 -->
              <td class="px-4 py-3 space-y-1">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span 
                    v-if="user.is_active === 1"
                    class="px-2 py-0.5 text-xs font-bold bg-emerald-50 text-emerald-700 border border-emerald-200 rounded-md inline-flex items-center gap-1"
                  >
                    <span class="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
                    正常
                  </span>
                  <span 
                    v-else
                    class="px-2 py-0.5 text-xs font-bold bg-rose-50 text-rose-700 border border-rose-200 rounded-md inline-flex items-center gap-1"
                  >
                    <span class="w-1.5 h-1.5 rounded-full bg-rose-500"></span>
                    已封禁
                  </span>

                  <span
                    v-if="user.login_status === 'online'"
                    class="px-2 py-0.5 text-[11px] font-bold bg-sky-50 text-sky-700 border border-sky-200 rounded-md inline-flex items-center gap-1"
                  >
                    <span class="w-1.5 h-1.5 rounded-full bg-sky-500 animate-pulse"></span>
                    在线 · {{ user.current_page || '访问中' }}
                  </span>
                  <span
                    v-else-if="user.login_status === 'logged_in'"
                    class="px-2 py-0.5 text-[11px] font-medium bg-indigo-50 text-indigo-700 border border-indigo-200 rounded-md"
                  >
                    已登录 ({{ user.active_tokens }}台设备)
                  </span>
                  <span
                    v-else
                    class="px-2 py-0.5 text-[11px] font-medium bg-slate-100 text-slate-500 border border-slate-200 rounded-md"
                  >
                    未登录
                  </span>
                </div>
                <div v-if="user.last_ip" class="text-[11px] text-slate-400 font-mono flex items-center gap-1.5">
                  <span>IP: {{ user.last_ip }}</span>
                  <span v-if="user.device" class="font-sans text-slate-400">· {{ user.device }}</span>
                  <span v-if="user.last_ip_banned" class="font-sans text-rose-600 font-semibold">(已临时下线)</span>
                </div>
              </td>

              <!-- 做题记录 -->
              <td class="px-4 py-3">
                <div class="text-xs">
                  <span class="font-bold text-slate-800">{{ user.records_count || 0 }}</span> 题
                  <span class="text-slate-400 text-[11px] ml-1">({{ user.notes_count || 0 }}条笔记)</span>
                </div>
              </td>

              <!-- 时间 -->
              <td class="px-4 py-3 text-[11px] text-slate-500">
                <div>注册: {{ user.created_at ? user.created_at.slice(0, 16) : '未知' }}</div>
                <div class="text-slate-400">最后登录: {{ user.last_login ? user.last_login.slice(0, 16) : '未登录' }}</div>
              </td>

              <!-- 操作 -->
              <td class="px-4 py-3 text-right">
                <div class="flex items-center justify-end gap-1.5 flex-wrap">
                  <!-- 重置密码按钮 -->
                  <button
                    @click="openResetPwdModal(user)"
                    :disabled="actionLoading"
                    class="px-2.5 py-1 text-xs font-semibold rounded-lg border text-indigo-700 bg-indigo-50 hover:bg-indigo-100 border-indigo-200 transition cursor-pointer disabled:opacity-40"
                    title="为该用户设置新临时密码并令旧登录失效"
                  >
                    重置密码
                  </button>

                  <!-- 强制下线 IP (5分钟) 快捷按钮 -->
                  <button
                    v-if="!user.is_current_admin && user.last_ip"
                    @click="handleKickUserIp(user)"
                    :disabled="actionLoading"
                    class="px-2.5 py-1 text-xs font-semibold rounded-lg border transition cursor-pointer disabled:opacity-40"
                    :class="user.last_ip_banned ? 'text-slate-700 bg-slate-100 hover:bg-slate-200 border-slate-300' : 'text-amber-700 bg-amber-50 hover:bg-amber-100 border-amber-200'"
                    title="封禁该用户最近IP 5分钟，对方页面仅显示服务器异常"
                  >
                    {{ user.last_ip_banned ? '解除下线' : '强制下线' }}
                  </button>

                  <!-- 封禁 / 解封按钮 -->
                  <button
                    @click="handleToggleStatus(user)"
                    :disabled="user.is_current_admin || actionLoading"
                    class="px-2.5 py-1 text-xs font-semibold rounded-lg border transition cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                    :class="[
                      user.is_active === 1
                        ? 'text-rose-600 bg-rose-50 hover:bg-rose-100 border-rose-200'
                        : 'text-emerald-700 bg-emerald-50 hover:bg-emerald-100 border-emerald-200'
                    ]"
                    :title="user.is_current_admin ? '无法封禁当前登录的管理员' : ''"
                  >
                    {{ user.is_active === 1 ? '封禁' : '解封' }}
                  </button>

                  <!-- 彻底注销删除按钮 -->
                  <button
                    @click="confirmDeleteUser(user)"
                    :disabled="user.is_current_admin || actionLoading"
                    class="px-2 py-1 text-xs font-medium text-slate-500 hover:text-rose-700 hover:bg-rose-50 border border-slate-200 hover:border-rose-200 rounded-lg transition cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                    title="彻底物理删除此账号及其全站历史数据"
                  >
                    <Trash2 class="w-3.5 h-3.5" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 公告本地预览弹窗 -->
    <AnnouncementModal
      :show="showAnnPreview"
      :announcement="previewAnnData"
      :preview="true"
      @close="showAnnPreview = false"
    />

    <!-- 重置密码弹窗 -->
    <div 
      v-if="showResetPwdModal" 
      class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in"
      @click.self="showResetPwdModal = false"
    >
      <div class="bg-white rounded-2xl shadow-2xl border border-slate-100 w-full max-w-sm p-5 space-y-4">
        <div class="flex items-center gap-3 text-indigo-600">
          <div class="w-10 h-10 rounded-full bg-indigo-100 flex items-center justify-center shrink-0">
            <Key class="w-5 h-5 text-indigo-600" />
          </div>
          <div>
            <h3 class="font-bold text-slate-800 text-base">重置用户密码</h3>
            <p class="text-xs text-slate-500">账号 @{{ userToResetPwd?.username }}</p>
          </div>
        </div>

        <div class="space-y-2">
          <div class="flex items-center justify-between">
            <label class="text-xs font-semibold text-slate-700">设置新临时密码（至少4位）</label>
            <button type="button" @click="generateTempPwd" class="text-[11px] text-indigo-600 hover:underline font-medium cursor-pointer">
              随机生成
            </button>
          </div>
          <input
            v-model="resetPwdInput"
            type="text"
            placeholder="输入或点击随机生成新密码"
            class="w-full px-3 py-2 text-sm font-mono border border-slate-200 rounded-xl focus:outline-hidden focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
          />
          <p class="text-[11px] text-slate-400">
            重置后将按单向加盐哈希安全保存，并自动令该用户旧登录失效。
          </p>
        </div>

        <div v-if="resetPwdDone" class="p-3 bg-emerald-50 border border-emerald-200 rounded-xl flex items-center justify-between gap-2 text-xs text-emerald-800">
          <span>新密码：<strong class="font-mono text-sm">{{ resetPwdDone }}</strong></span>
          <button type="button" @click="copyResetPwd" class="px-2.5 py-1 bg-emerald-600 text-white rounded-lg font-semibold cursor-pointer">复制</button>
        </div>

        <div class="flex items-center justify-end gap-2 pt-1">
          <button
            type="button"
            @click="showResetPwdModal = false"
            class="px-3.5 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-xl transition cursor-pointer"
          >
            关闭
          </button>
          <button
            type="button"
            @click="executeResetPassword"
            :disabled="actionLoading || resetPwdInput.trim().length < 4"
            class="px-4 py-2 text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl shadow-xs transition cursor-pointer disabled:opacity-50"
          >
            {{ actionLoading ? '重置中...' : '确认重置密码' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 删除二次确认弹窗 -->
    <div 
      v-if="showDeleteConfirm" 
      class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in"
      @click.self="showDeleteConfirm = false"
    >
      <div class="bg-white rounded-2xl shadow-2xl border border-slate-100 w-full max-w-sm p-5 space-y-4">
        <div class="flex items-center gap-3 text-rose-600">
          <div class="w-10 h-10 rounded-full bg-rose-100 flex items-center justify-center shrink-0">
            <AlertTriangle class="w-5 h-5 text-rose-600" />
          </div>
          <div>
            <h3 class="font-bold text-slate-800 text-base">彻底删除此用户？</h3>
            <p class="text-xs text-slate-500">此操作不可撤销</p>
          </div>
        </div>

        <p class="text-xs text-slate-600 leading-relaxed bg-slate-50 p-3 rounded-xl border border-slate-200">
          确认删除用户 <strong class="text-rose-600 font-bold">@{{ userToDelete?.username }}</strong> 吗？<br />
          该用户的账号密码、登录令牌以及全部云端刷题记录将被永久从数据库物理抹除。
        </p>

        <div class="flex items-center justify-end gap-2 pt-2">
          <button 
            @click="showDeleteConfirm = false"
            class="px-3.5 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-xl transition cursor-pointer"
          >
            取消
          </button>
          <button 
            @click="executeDeleteUser"
            :disabled="actionLoading"
            class="px-4 py-2 text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white rounded-xl shadow-xs transition cursor-pointer disabled:opacity-50"
          >
            {{ actionLoading ? '正在注销...' : '确定彻底删除' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
