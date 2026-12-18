<script setup>
import { ref, computed } from 'vue';
import {
  Megaphone,
  Ghost,
  Clock,
  Volume2,
  VolumeX,
  Eye,
  Send,
  RotateCw,
  PowerOff,
  Trash2,
  Edit3,
  Play,
  Square,
  Sparkles,
  FolderLock
} from 'lucide-vue-next';
import { api } from '../api';
import { auth } from '../auth';
import AnnouncementModal from './AnnouncementModal.vue';
import CorrectRewardModal from './CorrectRewardModal.vue';
import { playSpookySound, stopSpookyAudio } from '../utils/spookyAudio';

const props = defineProps({
  users: { type: Array, default: () => [] },
  announcements: { type: Array, default: () => [] },
  customMedia: { type: Array, default: () => [] },
  prankConfig: { type: Object, required: true },
  quizFeedbackConfig: {
    type: Object,
    default: () => ({
      reward_enabled: true,
      punish_enabled: true,
      reward_mode: 'both',
      target_scope: 'all',
      include_admin: false,
      spooky_pool: ['spooky-possessed', 'spooky-exorcist', 'spooky-nun', 'spooky-grudge', 'spooky-peeker', 'spooky-cctv', 'spooky-penny', 'spooky-annabelle']
    })
  },
  actionLoading: { type: Boolean, default: false }
});

const emit = defineEmits(['refresh', 'toast', 'open-gallery', 'update:prankConfig', 'update:quizFeedbackConfig']);

const baseUrl = import.meta.env.BASE_URL;
const extremeSpookyKeys = [
  'spooky-possessed',
  'spooky-exorcist',
  'spooky-nun',
  'spooky-grudge',
  'spooky-peeker',
  'spooky-cctv',
  'spooky-penny',
  'spooky-annabelle'
];
const builtinSpookyGallery = [
  { key: 'spooky-possessed', label: '🔥 附身裂笑', tag: '极恐', img: `${baseUrl}spooky-possessed.png` },
  { key: 'spooky-exorcist', label: '🔥 恶灵血口', tag: '极恐', img: `${baseUrl}spooky-exorcist.png` },
  { key: 'spooky-nun', label: '🔥 鬼修女', tag: '极恐', img: `${baseUrl}spooky-nun.png` },
  { key: 'spooky-grudge', label: '🔥 咒怨贴脸', tag: '极恐', img: `${baseUrl}spooky-grudge.png` },
  { key: 'spooky-peeker', label: '🔥 门缝伪人', tag: '极恐', img: `${baseUrl}spooky-peeker.png` },
  { key: 'spooky-cctv', label: '🔥 夜视监控', tag: '极恐', img: `${baseUrl}spooky-cctv.png` },
  { key: 'spooky-penny', label: '🔥 暗黑小丑', tag: '极恐', img: `${baseUrl}spooky-penny.png` },
  { key: 'spooky-annabelle', label: '🔥 诡异娃娃', tag: '极恐', img: `${baseUrl}spooky-annabelle.png` },
  { key: 'spooky-ghost', label: '午夜鬼影', tag: '恐怖', img: `${baseUrl}spooky-ghost.png` },
  { key: 'spooky-eyes', label: '桌底窥视', tag: '恐怖', img: `${baseUrl}spooky-eyes.png` },
  { key: 'spooky-shadow', label: '死寂人偶', tag: '恐怖', img: `${baseUrl}spooky-shadow.png` },
  { key: 'spooky-smile', label: '贴脸小丑', tag: '恐怖', img: `${baseUrl}spooky-smile.png` }
];
const funGallery = [
  { key: 'fat-fish', label: '大肥鱼', tag: '可爱', img: `${baseUrl}fat-fish.png` },
  { key: 'anime-ninja', label: '动漫忍者', tag: '动漫', img: `${baseUrl}anime-ninja.png` }
];
const resolveCustomUrl = (url) => {
  if (!url) return '';
  if (url.startsWith('http://') || url.startsWith('https://')) return url;
  const apiBase = auth.getEffectiveApiBase();
  return apiBase ? `${apiBase}${url}` : url;
};
const customPrankGallery = computed(() =>
  (props.customMedia || [])
    .filter((m) => m.category === 'prank')
    .map((m) => ({
      key: m.key,
      label: `⭐ ${m.label || '自定义图'}`,
      tag: '自定义',
      img: resolveCustomUrl(m.url)
    }))
);
const customRewardCount = computed(() => (props.customMedia || []).filter((m) => m.category === 'reward').length);
const spookyGallery = computed(() => [...customPrankGallery.value, ...builtinSpookyGallery]);
const allGallery = computed(() => [...spookyGallery.value, ...funGallery]);
const spookyKeys = computed(() => spookyGallery.value.map((x) => x.key));
const funKeys = funGallery.map((x) => x.key);
const showSpookyPoolGrid = ref(false);

// 顶部四模式页签：'notice' 正式公告 | 'prank' 即时突脸 | 'schedule' 定时引擎 | 'feedback' 刷题奖惩操控
const activeMode = ref('feedback');
const busy = ref(false);

// 通用编辑态
const editingId = ref(null);
const targetScope = ref('all');

// Tab 1: 正式公告表单
const noticeTitle = ref('系统公告');
const noticeLevel = ref('info'); // 'info' | 'warning' | 'urgent'
const noticeContent = ref('');

// Tab 2: 即时全屏突脸表单
const prankImageKey = ref('spooky-random'); // 'spooky-*' | 'spooky-random' | 'fat-fish' | 'anime-ninja' | 'random'
const prankTitle = ref('🐟 突脸警告！大肥鱼来监督学习啦');
const prankContent = ref('别摸鱼啦，快乖乖回去刷政治选择题！');

const isSelectedSpooky = computed(
  () => prankImageKey.value === 'spooky-random' || prankImageKey.value.startsWith('spooky-')
);

// Tab 3: 定时突脸配置（双向代理）
const cfg = computed({
  get: () => props.prankConfig,
  set: (v) => emit('update:prankConfig', v)
});

// Tab 4: 管理员专属「答对美少女 / 答错鬼图」操控配置
const qfCfg = computed({
  get: () => props.quizFeedbackConfig,
  set: (v) => emit('update:quizFeedbackConfig', v)
});

const rewardPreviewSamples = [
  { img: `${baseUrl}reward-1.jpg`, name: '元气学姐 · 晴夏', quote: '太稳啦！这道政治题直接秒杀，上岸稳稳的！✨' },
  { img: `${baseUrl}reward-2.jpg`, name: '银发学霸 · 艾莉', quote: '哇塞全对！肖四肖八在你面前都是小菜一碟～🌸' },
  { img: `${baseUrl}reward-3.jpg`, name: '比心应援 · 蓝莓', quote: '学姐给你比个大大的心！保持这个手感，政治 40+ 稳拿！💖' },
  { img: `${baseUrl}reward-4.jpg`, name: '送礼鼓励 · 桃奈', quote: '这波思路绝了！离一战成硕又迈进一大步啦～🎉' },
  { img: `${baseUrl}reward-5.jpg`, name: '清凉补给 · 柚子', quote: '完美作答！给你递一杯冰水润润嗓子，考研加油！🧊' },
  { img: `${baseUrl}reward-6.jpg`, name: '风纪监督 · 凛音', quote: '不愧是你！连干扰项都被一眼看穿，太强了！👏' },
  { img: `${baseUrl}reward-7.jpg`, name: '温柔同桌 · 汐颜', quote: '真棒呀！休息两秒看看美图，下一题继续轻松拿下！🌟' },
  { img: `${baseUrl}reward-8.jpg`, name: '高冷学姐 · 绯樱', quote: '状态火热！继续连胜，上岸通知书正在向你招手！🎓' },
  { img: `${baseUrl}reward-9.jpg`, name: '花信少女 · 薇尔', quote: '每一道答对的题，都是写给未来上岸自己的情书～💌' },
  { img: `${baseUrl}reward-10.jpg`, name: '紫发傲娇 · 晴璃', quote: '哼，才不是特意夸你呢……不过这题确实答得挺漂亮！✨' },
  { img: `${baseUrl}reward-11.jpg`, name: '甜酷应援 · 露娜', quote: '耶！连胜气势拉满，今天刷题状态简直封神！✌️' },
  { img: `${baseUrl}reward-12.jpg`, name: '红发眨眼 · 绯月', quote: '嘘～悄悄给你加满幸运值，下一题也稳稳拿下哦！😉' }
];
const showRewardPreview = ref(false);
const rewardPreviewData = ref(null);

const openRewardPreview = () => {
  const customList = (props.customMedia || [])
    .filter((m) => m.category === 'reward')
    .map((m) => ({ img: resolveCustomUrl(m.url), name: m.label || '专属奖励', quote: '太稳啦！这道政治题直接秒杀，上岸稳稳的！✨' }));
  const mode = qfCfg.value.reward_mode || 'both';
  let pool = rewardPreviewSamples;
  if (mode === 'custom' && customList.length > 0) pool = customList;
  else if (mode === 'both' && customList.length > 0) pool = [...customList, ...rewardPreviewSamples];
  rewardPreviewData.value = pool[Math.floor(Math.random() * pool.length)];
  showRewardPreview.value = true;
};

const openPunishPreview = () => {
  const pool = (qfCfg.value.spooky_pool && qfCfg.value.spooky_pool.length > 0) ? qfCfg.value.spooky_pool : extremeSpookyKeys;
  const picked = pool[Math.floor(Math.random() * pool.length)];
  previewData.value = {
    id: 0,
    title: '',
    content: '',
    level: 'prank',
    image_key: picked,
    updated_at: ''
  };
  showPreview.value = true;
};

const toggleQfSpookyImage = (key) => {
  const cur = new Set(qfCfg.value.spooky_pool || []);
  if (cur.has(key)) {
    if (cur.size <= 1) {
      emit('toast', { msg: '答错惩罚池至少保留 1 张鬼图', type: 'error' });
      return;
    }
    cur.delete(key);
  } else {
    cur.add(key);
  }
  qfCfg.value = { ...qfCfg.value, spooky_pool: Array.from(cur) };
};

const handleSaveQuizFeedback = async (patch = {}) => {
  const next = { ...qfCfg.value, ...patch };
  qfCfg.value = next;
  busy.value = true;
  try {
    const res = await api.updateQuizFeedbackConfig({
      reward_enabled: !!next.reward_enabled,
      punish_enabled: !!next.punish_enabled,
      reward_mode: next.reward_mode || 'both',
      target_scope: next.target_scope || 'all',
      include_admin: !!next.include_admin,
      spooky_pool: next.spooky_pool && next.spooky_pool.length > 0 ? next.spooky_pool : extremeSpookyKeys
    });
    if (res && res.config) qfCfg.value = res.config;
    emit('toast', { msg: res.message || '刷题奖惩操控已生效！', type: 'success' });
  } catch (err) {
    emit('toast', { msg: err.message || '保存刷题奖惩配置失败', type: 'error' });
  } finally {
    busy.value = false;
  }
};

// 预览弹窗状态
const showPreview = ref(false);
const previewData = ref(null);

// 历史筛选
const historyFilter = ref('all'); // 'all' | 'active' | 'notice' | 'prank'

const nonAdminUsers = computed(() => (props.users || []).filter((u) => !u.is_current_admin));
const activeAnnCount = computed(() => (props.announcements || []).filter((a) => a.is_active).length);

const filteredAnnouncements = computed(() => {
  return (props.announcements || []).filter((a) => {
    if (historyFilter.value === 'active') return a.is_active;
    if (historyFilter.value === 'notice') return a.level !== 'prank';
    if (historyFilter.value === 'prank') return a.level === 'prank';
    return true;
  });
});

const isBusy = computed(() => props.actionLoading || busy.value);

const resolvePreviewImage = (key) => {
  if (key === 'spooky-random') {
    const sk = spookyKeys.value;
    return sk[Math.floor(Math.random() * sk.length)];
  }
  if (key === 'random') {
    const ag = allGallery.value;
    return ag[Math.floor(Math.random() * ag.length)].key;
  }
  return key || 'fat-fish';
};

const getGalleryMeta = (key) => {
  if (key === 'spooky-random') return { label: '随机恐怖图', img: `${baseUrl}spooky-possessed.png`, isSpooky: true };
  if (key === 'random') return { label: '全图库随机', img: `${baseUrl}fat-fish.png`, isSpooky: false };
  const found = allGallery.value.find((g) => g.key === key);
  if (found) return { ...found, isSpooky: found.key.startsWith('spooky-') };
  return { label: '大肥鱼', img: `${baseUrl}fat-fish.png`, isSpooky: false };
};

const getLevelBadge = (ann) => {
  if (ann.level === 'prank') {
    const spooky = ann.image_key === 'spooky-random' || (ann.image_key || '').startsWith('spooky-');
    return spooky
      ? { text: '👻 高能恐怖', cls: 'bg-red-100 text-red-700 border border-red-200' }
      : { text: '🐟 搞怪突脸', cls: 'bg-sky-100 text-sky-700 border border-sky-200' };
  }
  if (ann.level === 'urgent') return { text: '紧急公告', cls: 'bg-rose-100 text-rose-700 border border-rose-200' };
  if (ann.level === 'warning') return { text: '重要提醒', cls: 'bg-amber-100 text-amber-800 border border-amber-200' };
  return { text: '普通通知', cls: 'bg-indigo-100 text-indigo-700 border border-indigo-200' };
};

const formatScope = (scope) => {
  if (!scope || scope === 'all') return '全部用户(含游客)';
  if (scope === 'logged_in') return '仅已登录用户';
  if (scope.startsWith('user:')) {
    const uid = Number(scope.slice(5));
    const u = (props.users || []).find((item) => item.id === uid);
    return u ? `定向: ${u.nickname || u.username}` : `定向用户 #${uid}`;
  }
  return scope;
};

// 快捷正式公告模板
const applyNoticeTemplate = (type) => {
  editingId.value = null;
  if (type === 'exam') {
    noticeLevel.value = 'info';
    noticeTitle.value = '📚 题库更新通知：2025/2026 真题已上线';
    noticeContent.value = '最新 2025 年与 2026 年全国考研政治真题（共 66 道选择题含完整解析）已同步上线，欢迎在刷题中心切换「历年真题」体验！';
  } else if (type === 'maint') {
    noticeLevel.value = 'warning';
    noticeTitle.value = '🔧 站点短暂维护提醒';
    noticeContent.value = '系统即将进行功能升级与题库同步，请大家先完成当前题目，若遇到短暂断连刷新页面即可恢复，刷题记录不会丢失。';
  } else {
    noticeLevel.value = 'urgent';
    noticeTitle.value = '🔥 考研政治冲刺提醒';
    noticeContent.value = '冲刺阶段每天坚持刷完一套选择题 + 复盘错题本，肖四、肖八和近 8 年真题都要滚瓜烂熟，祝大家政治稳拿 40+！';
  }
};

const selectPrankKey = (key) => {
  prankImageKey.value = key;
  if (key === 'anime-ninja') {
    prankTitle.value = '⚡ 写轮眼凝视警告！';
    prankContent.value = '你摸鱼的样子已经全部被我看穿了，快回去刷题！';
  } else if (key === 'fat-fish' || key === 'random') {
    prankTitle.value = '🐟 突脸警告！大肥鱼来监督学习啦';
    prankContent.value = '被盯上了！别摸鱼啦，快乖乖回去刷政治选择题！';
  }
};

const resetForm = () => {
  editingId.value = null;
  noticeTitle.value = '系统公告';
  noticeLevel.value = 'info';
  noticeContent.value = '';
  prankTitle.value = '🐟 突脸警告！大肥鱼来监督学习啦';
  prankContent.value = '别摸鱼啦，快乖乖回去刷政治选择题！';
};

// 预览
const openCurrentPreview = () => {
  if (activeMode.value === 'notice') {
    previewData.value = {
      id: editingId.value || 0,
      title: noticeTitle.value.trim() || '系统公告',
      content: noticeContent.value.trim() || '（请填写公告内容）',
      level: noticeLevel.value,
      image_key: 'fat-fish',
      updated_at: ''
    };
  } else if (activeMode.value === 'prank') {
    const resolved = resolvePreviewImage(prankImageKey.value);
    const meta = getGalleryMeta(resolved);
    previewData.value = {
      id: editingId.value || 0,
      title: meta.isSpooky ? `👻 ${meta.label}` : prankTitle.value.trim() || '⚡ 突脸突击检查！',
      content: meta.isSpooky ? '' : prankContent.value.trim(),
      level: 'prank',
      image_key: resolved,
      updated_at: ''
    };
  } else {
    const pool = (cfg.value.selected_images && cfg.value.selected_images.length > 0) ? cfg.value.selected_images : spookyKeys.value;
    const picked = pool[Math.floor(Math.random() * pool.length)];
    previewData.value = {
      id: 0,
      title: cfg.value.title || '⚡ 突脸突击检查！',
      content: picked.startsWith('spooky-') ? '' : (cfg.value.content || ''),
      level: 'prank',
      image_key: picked,
      updated_at: ''
    };
  }
  showPreview.value = true;
};

const previewHistoryAnn = (ann) => {
  previewData.value = {
    ...ann,
    image_key: ann.level === 'prank' ? resolvePreviewImage(ann.image_key) : ann.image_key
  };
  showPreview.value = true;
};

// 发布 / 保存正式公告
const handlePublishNotice = async () => {
  if (!noticeContent.value.trim()) {
    emit('toast', { msg: '请先输入正式公告正文内容', type: 'error' });
    return;
  }
  busy.value = true;
  try {
    const payload = {
      title: noticeTitle.value.trim() || '系统公告',
      content: noticeContent.value.trim(),
      level: noticeLevel.value,
      target_scope: targetScope.value,
      image_key: 'fat-fish',
      is_active: true
    };
    const res = editingId.value
      ? await api.updateAdminAnnouncement(editingId.value, payload)
      : await api.createAdminAnnouncement(payload);
    emit('toast', { msg: res.message || '正式公告发布成功！', type: 'success' });
    resetForm();
    emit('refresh');
  } catch (err) {
    emit('toast', { msg: err.message || '发布公告失败', type: 'error' });
  } finally {
    busy.value = false;
  }
};

// 发布 / 保存即时全屏突脸（恐怖图免填文案，一键直发）
const handlePublishPrank = async () => {
  busy.value = true;
  try {
    const meta = getGalleryMeta(prankImageKey.value);
    const payload = {
      title: isSelectedSpooky.value
        ? `👻 恐怖突脸 · ${meta.label}`
        : (prankTitle.value.trim() || '⚡ 突脸突击检查！'),
      content: isSelectedSpooky.value ? '' : prankContent.value.trim(),
      level: 'prank',
      target_scope: targetScope.value,
      image_key: prankImageKey.value,
      is_active: true
    };
    const res = editingId.value
      ? await api.updateAdminAnnouncement(editingId.value, payload)
      : await api.createAdminAnnouncement(payload);
    emit('toast', { msg: res.message || '全屏突脸已发出！', type: 'success' });
    editingId.value = null;
    emit('refresh');
  } catch (err) {
    emit('toast', { msg: err.message || '发送突脸失败', type: 'error' });
  } finally {
    busy.value = false;
  }
};

// 编辑历史条目（自动切到对应 Tab）
const startEdit = (ann) => {
  editingId.value = ann.id;
  targetScope.value = ann.target_scope || 'all';
  if (ann.level === 'prank') {
    activeMode.value = 'prank';
    prankImageKey.value = ann.image_key || 'fat-fish';
    prankTitle.value = ann.title || '';
    prankContent.value = ann.content || '';
  } else {
    activeMode.value = 'notice';
    noticeLevel.value = ann.level || 'info';
    noticeTitle.value = ann.title || '系统公告';
    noticeContent.value = ann.content || '';
  }
};

// 停用 / 启用（修复：完整保留 image_key！）
const handleToggleActive = async (ann) => {
  busy.value = true;
  try {
    await api.updateAdminAnnouncement(ann.id, {
      title: ann.title || '系统公告',
      content: ann.content || '',
      level: ann.level || 'info',
      target_scope: ann.target_scope || 'all',
      image_key: ann.image_key || 'fat-fish',
      is_active: !ann.is_active
    });
    emit('toast', { msg: !ann.is_active ? '已重新启用并推送' : '已停用撤回', type: 'success' });
    emit('refresh');
  } catch (err) {
    emit('toast', { msg: err.message || '操作失败', type: 'error' });
  } finally {
    busy.value = false;
  }
};

// 一键重推（刷新时间戳，让已关闭过的用户再次收到）
const handleRepush = async (ann) => {
  busy.value = true;
  try {
    const res = await api.repushAdminAnnouncement(ann.id);
    emit('toast', { msg: res.message || '已重新推送！', type: 'success' });
    emit('refresh');
  } catch (err) {
    emit('toast', { msg: err.message || '重新推送失败', type: 'error' });
  } finally {
    busy.value = false;
  }
};

const handleDelete = async (ann) => {
  if (!confirm(`确定彻底删除「${ann.title}」吗？`)) return;
  busy.value = true;
  try {
    const res = await api.deleteAdminAnnouncement(ann.id);
    if (editingId.value === ann.id) resetForm();
    emit('toast', { msg: res.message || '已删除', type: 'success' });
    emit('refresh');
  } catch (err) {
    emit('toast', { msg: err.message || '删除失败', type: 'error' });
  } finally {
    busy.value = false;
  }
};

// 一键全部紧急停用（全部公告 + 定时突脸引擎）
const handleStopAll = async () => {
  if (!confirm('确定一键停用当前所有生效中的公告/突脸，并关闭定时突脸引擎吗？')) return;
  busy.value = true;
  try {
    const res = await api.stopAllAnnouncements();
    emit('toast', { msg: res.message || '已全部停用', type: 'success' });
    emit('refresh');
  } catch (err) {
    emit('toast', { msg: err.message || '停用失败', type: 'error' });
  } finally {
    busy.value = false;
  }
};

// 定时图池切换与预设
const togglePoolImage = (key) => {
  const cur = new Set(cfg.value.selected_images || []);
  if (cur.has(key)) {
    if (cur.size <= 1) {
      emit('toast', { msg: '定时图池至少保留 1 张图片', type: 'error' });
      return;
    }
    cur.delete(key);
  } else {
    cur.add(key);
  }
  cfg.value = { ...cfg.value, selected_images: Array.from(cur) };
};

const setPoolPreset = (preset) => {
  if (preset === 'extreme') {
    cfg.value = { ...cfg.value, selected_images: [...extremeSpookyKeys] };
    emit('toast', { msg: `已勾选 ${extremeSpookyKeys.length} 张最新极恐写实图池`, type: 'success' });
  } else if (preset === 'spooky') {
    cfg.value = { ...cfg.value, selected_images: [...spookyKeys.value] };
    emit('toast', { msg: `已勾选全部 ${spookyKeys.value.length} 张恐怖图池（纯净无字 + 音效）`, type: 'success' });
  } else if (preset === 'fun') {
    cfg.value = { ...cfg.value, selected_images: [...funKeys] };
    emit('toast', { msg: '已勾选搞怪动漫图池', type: 'success' });
  } else {
    cfg.value = { ...cfg.value, selected_images: allGallery.value.map((g) => g.key) };
    emit('toast', { msg: `已全选全部 ${allGallery.value.length} 张图`, type: 'success' });
  }
};

const handleSaveSchedule = async (overrideEnabled = null) => {
  const nextEnabled = overrideEnabled !== null ? overrideEnabled : !!cfg.value.enabled;
  busy.value = true;
  try {
    const res = await api.updatePrankConfig({
      enabled: nextEnabled,
      interval_seconds: Number(cfg.value.interval_seconds) || 180,
      image_mode: cfg.value.image_mode || 'random',
      selected_images: cfg.value.selected_images,
      target_scope: cfg.value.target_scope || 'all',
      title: cfg.value.title || '⚡ 突脸突击检查！',
      content: cfg.value.content || ''
    });
    if (res && res.config) {
      cfg.value = res.config;
    }
    emit('toast', { msg: res.message || '定时突脸配置已生效', type: 'success' });
    emit('refresh');
  } catch (err) {
    emit('toast', { msg: err.message || '保存定时突脸配置失败', type: 'error' });
  } finally {
    busy.value = false;
  }
};
</script>

<template>
  <div class="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200 shadow-2xs space-y-5">
    <!-- 顶部控制台标题 + 实时状态 + 紧急全停 -->
    <div class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
      <div class="flex items-center gap-3">
        <div class="w-10 h-10 rounded-xl bg-linear-to-tr from-indigo-600 to-violet-600 text-white flex items-center justify-center shadow-xs">
          <Megaphone class="w-5 h-5" />
        </div>
        <div>
          <div class="flex flex-wrap items-center gap-2">
            <h2 class="text-base sm:text-lg font-bold text-slate-800">全站广播与突脸控制台</h2>
            <span
              class="px-2 py-0.5 text-[11px] font-bold rounded-full"
              :class="activeAnnCount > 0 ? 'bg-indigo-100 text-indigo-700' : 'bg-slate-100 text-slate-500'"
            >
              生效广播 {{ activeAnnCount }} 条
            </span>
            <span
              class="px-2 py-0.5 text-[11px] font-bold rounded-full"
              :class="cfg.enabled ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-100 text-slate-500'"
            >
              定时突脸：{{ cfg.enabled ? `● 每 ${cfg.interval_seconds}s` : '已停止' }}
            </span>
            <span
              class="px-2 py-0.5 text-[11px] font-bold rounded-full"
              :class="qfCfg.reward_enabled || qfCfg.punish_enabled ? 'bg-pink-100 text-pink-700' : 'bg-slate-100 text-slate-500'"
            >
              奖惩：对{{ qfCfg.reward_enabled ? '🌸开' : '关' }} / 错{{ qfCfg.punish_enabled ? '👻开' : '关' }}
            </span>
          </div>
          <p class="text-xs text-slate-500 mt-0.5">
            管理员独享控制权：刷题答对美少女/答错鬼图、正式公告、即时突脸与定时引擎统一操控，8 秒内同步至目标屏幕
          </p>
        </div>
      </div>

      <button
        v-if="activeAnnCount > 0 || cfg.enabled"
        type="button"
        @click="handleStopAll"
        :disabled="isBusy"
        class="flex items-center gap-1.5 px-3 py-2 text-xs font-bold text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 rounded-xl transition cursor-pointer disabled:opacity-40"
      >
        <PowerOff class="w-3.5 h-3.5" />
        <span>一键全部停用</span>
      </button>
    </div>

    <!-- 4 模式切换器（管理员专属刷题奖惩 / 正式公告 / 即时突脸 / 定时引擎） -->
    <div class="grid grid-cols-2 sm:grid-cols-4 gap-1.5 p-1 bg-slate-100/90 rounded-2xl border border-slate-200/70">
      <button
        type="button"
        @click="activeMode = 'feedback'"
        class="flex items-center justify-center gap-1.5 py-2.5 px-2 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer"
        :class="activeMode === 'feedback' ? 'bg-white text-pink-700 shadow-xs' : 'text-slate-600 hover:text-slate-800'"
      >
        <Sparkles class="w-4 h-4 shrink-0" />
        <span>刷题奖惩操控</span>
        <span v-if="qfCfg.reward_enabled || qfCfg.punish_enabled" class="w-2 h-2 rounded-full bg-pink-500"></span>
      </button>
      <button
        type="button"
        @click="activeMode = 'notice'"
        class="flex items-center justify-center gap-1.5 py-2.5 px-2 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer"
        :class="activeMode === 'notice' ? 'bg-white text-indigo-700 shadow-xs' : 'text-slate-600 hover:text-slate-800'"
      >
        <Megaphone class="w-4 h-4 shrink-0" />
        <span>正式公告</span>
      </button>
      <button
        type="button"
        @click="activeMode = 'prank'"
        class="flex items-center justify-center gap-1.5 py-2.5 px-2 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer"
        :class="activeMode === 'prank' ? 'bg-white text-rose-700 shadow-xs' : 'text-slate-600 hover:text-slate-800'"
      >
        <Ghost class="w-4 h-4 shrink-0" />
        <span>即时全屏突脸</span>
      </button>
      <button
        type="button"
        @click="activeMode = 'schedule'"
        class="flex items-center justify-center gap-1.5 py-2.5 px-2 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer"
        :class="activeMode === 'schedule' ? 'bg-white text-emerald-700 shadow-xs' : 'text-slate-600 hover:text-slate-800'"
      >
        <Clock class="w-4 h-4 shrink-0" />
        <span>定时随机引擎</span>
        <span v-if="cfg.enabled" class="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
      </button>
    </div>

    <!-- 编辑状态提示条 -->
    <div
      v-if="editingId && (activeMode === 'notice' || activeMode === 'prank')"
      class="flex items-center justify-between px-3.5 py-2 bg-amber-50 border border-amber-200 rounded-xl text-xs text-amber-800"
    >
      <span class="font-semibold">正在编辑历史记录 #{{ editingId }}（保存后将立即覆盖并重新推送）</span>
      <button type="button" @click="resetForm" class="font-bold underline cursor-pointer">取消编辑</button>
    </div>

    <!-- ==================== TAB 0: 管理员专属「刷题奖惩操控」 ==================== -->
    <div v-if="activeMode === 'feedback'" class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
        <!-- 答对美少女奖励卡片开关 -->
        <div
          class="p-4 rounded-2xl border flex items-center justify-between gap-3 transition"
          :class="qfCfg.reward_enabled ? 'bg-pink-50/70 border-pink-200' : 'bg-slate-50 border-slate-200'"
        >
          <div class="space-y-1">
            <div class="text-sm font-extrabold text-slate-800 flex items-center gap-1.5">
              <span>🌸 答对弹美少女奖励</span>
              <span
                class="px-2 py-0.5 text-[10px] font-bold rounded-full"
                :class="qfCfg.reward_enabled ? 'bg-pink-600 text-white' : 'bg-slate-200 text-slate-500'"
              >
                {{ qfCfg.reward_enabled ? '已开启' : '已关闭' }}
              </span>
            </div>
            <p class="text-[11px] text-slate-500">目标用户每答对一题弹出 8 张元气美少女夸夸卡 + 连胜徽章（用户无法关闭）</p>
            <button
              type="button"
              @click="openRewardPreview"
              class="mt-1 inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-bold text-pink-700 bg-white border border-pink-200 hover:bg-pink-100 rounded-lg cursor-pointer"
            >
              <Eye class="w-3 h-3" />
              <span>预览美少女卡片</span>
            </button>
          </div>
          <button
            type="button"
            @click="handleSaveQuizFeedback({ reward_enabled: !qfCfg.reward_enabled })"
            :disabled="isBusy"
            class="px-4 py-2 text-xs font-extrabold rounded-xl shrink-0 transition cursor-pointer disabled:opacity-40"
            :class="qfCfg.reward_enabled ? 'bg-pink-600 hover:bg-pink-700 text-white shadow-xs' : 'bg-slate-200 hover:bg-slate-300 text-slate-700'"
          >
            {{ qfCfg.reward_enabled ? '点击关闭' : '一键开启' }}
          </button>
        </div>

        <!-- 答错极恐鬼图惩罚开关 -->
        <div
          class="p-4 rounded-2xl border flex items-center justify-between gap-3 transition"
          :class="qfCfg.punish_enabled ? 'bg-zinc-950 border-red-900/70 text-white' : 'bg-slate-50 border-slate-200 text-slate-800'"
        >
          <div class="space-y-1">
            <div class="text-sm font-extrabold flex items-center gap-1.5">
              <span>👻 答错弹极恐鬼图惩罚</span>
              <span
                class="px-2 py-0.5 text-[10px] font-bold rounded-full"
                :class="qfCfg.punish_enabled ? 'bg-red-600 text-white' : 'bg-slate-200 text-slate-500'"
              >
                {{ qfCfg.punish_enabled ? '已开启' : '已关闭' }}
              </span>
            </div>
            <p class="text-[11px]" :class="qfCfg.punish_enabled ? 'text-red-200/80' : 'text-slate-500'">
              目标用户每答错一题直接满屏渐显极恐鬼图 + 影院恐怖音效（用户无法关闭）
            </p>
            <button
              type="button"
              @click="openPunishPreview"
              class="mt-1 inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-bold rounded-lg cursor-pointer"
              :class="qfCfg.punish_enabled ? 'text-red-200 bg-red-950 border border-red-800 hover:bg-red-900' : 'text-slate-700 bg-white border border-slate-200 hover:bg-slate-100'"
            >
              <Eye class="w-3 h-3" />
              <span>预览答错鬼图+音效</span>
            </button>
          </div>
          <button
            type="button"
            @click="handleSaveQuizFeedback({ punish_enabled: !qfCfg.punish_enabled })"
            :disabled="isBusy"
            class="px-4 py-2 text-xs font-extrabold rounded-xl shrink-0 transition cursor-pointer disabled:opacity-40"
            :class="qfCfg.punish_enabled ? 'bg-red-600 hover:bg-red-700 text-white shadow-xs' : 'bg-slate-200 hover:bg-slate-300 text-slate-700'"
          >
            {{ qfCfg.punish_enabled ? '点击关闭' : '一键开启' }}
          </button>
        </div>
      </div>

      <!-- 作用对象 + 管理员自己体验开关 -->
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3.5 bg-slate-50 rounded-2xl border border-slate-200">
        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1">生效目标对象（仅管理员可见可调）</label>
          <select
            v-model="qfCfg.target_scope"
            class="w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl"
          >
            <option value="all">全部其他用户（含游客）</option>
            <option value="logged_in">仅已登录的其他用户</option>
            <option v-for="u in nonAdminUsers" :key="u.id" :value="`user:${u.id}`">
              精准锁定：{{ u.nickname || u.username }} (@{{ u.username }})
            </option>
          </select>
        </div>
        <div class="flex items-center justify-between gap-3 px-3 py-2 bg-white rounded-xl border border-slate-200">
          <div>
            <div class="text-xs font-bold text-slate-800">我自己刷题也同步生效</div>
            <div class="text-[11px] text-slate-400">勾选后你回刷题页也能亲自体验奖惩弹窗</div>
          </div>
          <label class="relative inline-flex items-center cursor-pointer shrink-0">
            <input type="checkbox" v-model="qfCfg.include_admin" class="sr-only peer" />
            <div class="w-10 h-5 bg-slate-300 rounded-full peer peer-checked:after:translate-x-full after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-pink-600"></div>
          </label>
        </div>
      </div>

      <!-- 答错触发的鬼图池（默认收起缩略图不外露，点开才选） -->
      <div class="p-3.5 bg-zinc-950 rounded-2xl border border-red-900/50 space-y-2.5">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <span class="text-xs font-bold text-red-200">
            答错惩罚鬼图池（已选 {{ (qfCfg.spooky_pool || []).length }} / {{ spookyGallery.length }} 张）：
          </span>
          <div class="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              @click="qfCfg = { ...qfCfg, spooky_pool: [...extremeSpookyKeys] }"
              class="px-2.5 py-1 text-[11px] font-extrabold bg-red-600 hover:bg-red-700 text-white rounded-lg cursor-pointer"
            >
              🔥 仅极恐 {{ extremeSpookyKeys.length }} 张
            </button>
            <button
              type="button"
              @click="qfCfg = { ...qfCfg, spooky_pool: [...spookyKeys] }"
              class="px-2.5 py-1 text-[11px] font-bold bg-zinc-800 hover:bg-zinc-700 text-red-100 rounded-lg cursor-pointer"
            >
              全选 {{ spookyKeys.length }} 张
            </button>
            <button
              type="button"
              @click="showSpookyPoolGrid = !showSpookyPoolGrid"
              class="px-2.5 py-1 text-[11px] font-bold bg-zinc-800 hover:bg-zinc-700 text-amber-200 rounded-lg cursor-pointer border border-zinc-700"
            >
              {{ showSpookyPoolGrid ? '收起图池' : '展开微调图池' }}
            </button>
          </div>
        </div>
        <div v-if="showSpookyPoolGrid" class="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1">
          <button
            v-for="img in spookyGallery"
            :key="img.key"
            type="button"
            @click="toggleQfSpookyImage(img.key)"
            class="p-2 rounded-xl border transition cursor-pointer flex items-center gap-2 text-left"
            :class="(qfCfg.spooky_pool || []).includes(img.key) ? 'bg-red-950/90 border-red-400 text-red-100' : 'bg-zinc-900/80 border-zinc-800 text-zinc-500 opacity-55'"
          >
            <img :src="img.img" :alt="img.label" class="w-11 h-11 rounded-lg object-cover shrink-0" />
            <span class="text-[11px] font-bold leading-tight">{{ img.label }}</span>
          </button>
        </div>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          @click="emit('open-gallery')"
          class="flex items-center gap-1.5 px-4 py-2 text-xs font-bold text-pink-700 bg-pink-50 hover:bg-pink-100 border border-pink-200 rounded-xl transition cursor-pointer"
        >
          <FolderLock class="w-4 h-4" />
          <span>进入独立自定义图库（上传奖励/突脸图 · 现有 {{ customRewardCount }} 张奖励图）→</span>
        </button>
        <button
          type="button"
          @click="handleSaveQuizFeedback()"
          :disabled="isBusy"
          class="px-5 py-2.5 text-xs font-extrabold text-white bg-linear-to-r from-pink-600 to-rose-600 hover:from-pink-500 hover:to-rose-500 rounded-xl shadow-xs transition cursor-pointer disabled:opacity-40"
        >
          保存奖惩目标与鬼图池设置
        </button>
      </div>
    </div>

    <!-- ==================== TAB 1: 正式公告 ==================== -->
    <div v-else-if="activeMode === 'notice'" class="space-y-4">
      <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1.5">公告级别</label>
          <div class="grid grid-cols-3 gap-1.5">
            <button
              type="button"
              @click="noticeLevel = 'info'"
              class="py-2 text-xs font-bold rounded-xl border transition cursor-pointer"
              :class="noticeLevel === 'info' ? 'bg-indigo-600 text-white border-indigo-600 shadow-xs' : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'"
            >
              普通
            </button>
            <button
              type="button"
              @click="noticeLevel = 'warning'"
              class="py-2 text-xs font-bold rounded-xl border transition cursor-pointer"
              :class="noticeLevel === 'warning' ? 'bg-amber-500 text-white border-amber-500 shadow-xs' : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'"
            >
              重要
            </button>
            <button
              type="button"
              @click="noticeLevel = 'urgent'"
              class="py-2 text-xs font-bold rounded-xl border transition cursor-pointer"
              :class="noticeLevel === 'urgent' ? 'bg-rose-600 text-white border-rose-600 shadow-xs' : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'"
            >
              紧急
            </button>
          </div>
        </div>

        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1.5">公告标题</label>
          <input
            v-model="noticeTitle"
            type="text"
            maxlength="80"
            placeholder="例如：2026真题已上线 / 维护通知"
            class="w-full px-3 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:outline-hidden focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
          />
        </div>

        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1.5">发送对象</label>
          <select
            v-model="targetScope"
            class="w-full px-3 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:outline-hidden focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
          >
            <option value="all">全部其他用户（含游客）</option>
            <option value="logged_in">仅已登录的其他用户</option>
            <option v-for="u in nonAdminUsers" :key="u.id" :value="`user:${u.id}`">
              定向发送给：{{ u.nickname || u.username }} (@{{ u.username }})
            </option>
          </select>
        </div>
      </div>

      <div>
        <div class="flex flex-wrap items-center justify-between gap-2 mb-1.5">
          <label class="text-xs font-semibold text-slate-700">公告正文（支持换行）</label>
          <div class="flex flex-wrap items-center gap-1.5">
            <span class="text-[11px] text-slate-400">快捷模板：</span>
            <button type="button" @click="applyNoticeTemplate('exam')" class="px-2 py-0.5 text-[11px] font-medium bg-indigo-50 text-indigo-700 hover:bg-indigo-100 rounded-lg cursor-pointer">📚 题库上新</button>
            <button type="button" @click="applyNoticeTemplate('maint')" class="px-2 py-0.5 text-[11px] font-medium bg-amber-50 text-amber-800 hover:bg-amber-100 rounded-lg cursor-pointer">🔧 维护提醒</button>
            <button type="button" @click="applyNoticeTemplate('cheer')" class="px-2 py-0.5 text-[11px] font-medium bg-rose-50 text-rose-700 hover:bg-rose-100 rounded-lg cursor-pointer">🔥 冲刺打气</button>
          </div>
        </div>
        <textarea
          v-model="noticeContent"
          rows="3"
          maxlength="2000"
          placeholder="输入要弹窗通知给同学们的正文内容..."
          class="w-full px-3.5 py-2.5 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:outline-hidden focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 resize-y"
        ></textarea>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2 pt-1">
        <button
          type="button"
          @click="openCurrentPreview"
          :disabled="!noticeContent.trim()"
          class="flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold text-indigo-700 bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 rounded-xl transition cursor-pointer disabled:opacity-40"
        >
          <Eye class="w-3.5 h-3.5" />
          <span>本地预览效果</span>
        </button>

        <button
          type="button"
          @click="handlePublishNotice"
          :disabled="isBusy || !noticeContent.trim()"
          class="flex items-center gap-1.5 px-5 py-2.5 text-xs font-bold text-white bg-indigo-600 hover:bg-indigo-700 rounded-xl shadow-xs transition cursor-pointer disabled:opacity-40"
        >
          <Send class="w-3.5 h-3.5" />
          <span>{{ editingId ? '保存修改并重推' : '立即发布正式公告' }}</span>
        </button>
      </div>
    </div>

    <!-- ==================== TAB 2: 即时全屏突脸 ==================== -->
    <div v-else-if="activeMode === 'prank'" class="space-y-4">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1.5">突脸目标对象</label>
          <select
            v-model="targetScope"
            class="w-full px-3 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-xl focus:outline-hidden focus:ring-2 focus:ring-rose-500/20 focus:border-rose-500"
          >
            <option value="all">全部其他用户（含游客）</option>
            <option value="logged_in">仅已登录的其他用户</option>
            <option v-for="u in nonAdminUsers" :key="u.id" :value="`user:${u.id}`">
              精准定向：{{ u.nickname || u.username }} (@{{ u.username }})
            </option>
          </select>
        </div>
        <div class="flex items-end gap-2">
          <button
            type="button"
            @click="playSpookySound(prankImageKey.startsWith('spooky-') ? prankImageKey : 'spooky-ghost')"
            class="flex-1 flex items-center justify-center gap-1.5 py-2 px-3 text-xs font-bold text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 rounded-xl transition cursor-pointer"
          >
            <Volume2 class="w-4 h-4" />
            <span>试听恐怖音效</span>
          </button>
          <button
            type="button"
            @click="stopSpookyAudio()"
            class="flex items-center justify-center gap-1 py-2 px-3 text-xs font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 border border-slate-200 rounded-xl transition cursor-pointer"
          >
            <VolumeX class="w-4 h-4" />
            <span>停音</span>
          </button>
        </div>
      </div>

      <!-- 高能恐怖组（纯净无字 + 渐变 + 音效） -->
      <div class="p-3.5 bg-zinc-950 rounded-2xl border border-red-900/50 space-y-2.5">
        <div class="flex items-center justify-between gap-2">
          <span class="text-xs font-bold text-red-300 flex items-center gap-1.5">
            <Ghost class="w-4 h-4 text-red-400" />
            高能恐怖组（纯净无字满屏 + 渐变闪爆 + 影院音效，仅右上角 ✕ 关闭）
          </span>
        </div>
        <div class="grid grid-cols-2 sm:grid-cols-5 gap-2">
          <button
            v-for="img in spookyGallery"
            :key="img.key"
            type="button"
            @click="selectPrankKey(img.key)"
            class="p-2 rounded-xl border transition cursor-pointer flex flex-col items-center gap-1.5"
            :class="prankImageKey === img.key ? 'bg-red-950/90 border-red-400 ring-2 ring-red-500/40' : 'bg-zinc-900/90 border-zinc-800 hover:border-red-800'"
          >
            <img :src="img.img" :alt="img.label" class="w-16 h-16 rounded-lg object-cover border border-white/10" />
            <span class="text-[11px] font-bold text-red-100">{{ img.label }}</span>
          </button>
          <button
            type="button"
            @click="selectPrankKey('spooky-random')"
            class="p-2 rounded-xl border transition cursor-pointer flex flex-col items-center justify-center gap-1.5"
            :class="prankImageKey === 'spooky-random' ? 'bg-red-950/90 border-red-400 ring-2 ring-red-500/40' : 'bg-zinc-900/90 border-zinc-800 hover:border-red-800'"
          >
            <div class="w-16 h-16 rounded-lg bg-linear-to-tr from-red-950 via-zinc-900 to-rose-900 flex items-center justify-center text-2xl border border-red-800/60">🎲</div>
            <span class="text-[11px] font-bold text-red-200">随机恐怖图</span>
          </button>
        </div>
      </div>

      <!-- 搞怪动漫组（带趣味文案） -->
      <div class="p-3.5 bg-slate-50 rounded-2xl border border-slate-200 space-y-2.5">
        <div class="text-xs font-bold text-slate-700 flex items-center gap-1.5">
          <Sparkles class="w-4 h-4 text-sky-500" />
          搞怪 / 动漫组（满屏弹出 + 可配趣味文案）
        </div>
        <div class="grid grid-cols-3 gap-2">
          <button
            v-for="img in funGallery"
            :key="img.key"
            type="button"
            @click="selectPrankKey(img.key)"
            class="p-2 rounded-xl border transition cursor-pointer flex flex-col items-center gap-1.5"
            :class="prankImageKey === img.key ? 'bg-sky-50 border-sky-400 ring-2 ring-sky-500/20' : 'bg-white border-slate-200 hover:border-slate-300'"
          >
            <img :src="img.img" :alt="img.label" class="w-14 h-14 rounded-lg object-cover border border-slate-100" />
            <span class="text-[11px] font-bold text-slate-700">{{ img.label }}</span>
          </button>
          <button
            type="button"
            @click="selectPrankKey('random')"
            class="p-2 rounded-xl border transition cursor-pointer flex flex-col items-center justify-center gap-1.5"
            :class="prankImageKey === 'random' ? 'bg-purple-50 border-purple-400 ring-2 ring-purple-500/20' : 'bg-white border-slate-200 hover:border-slate-300'"
          >
            <div class="w-14 h-14 rounded-lg bg-linear-to-tr from-sky-100 via-rose-100 to-zinc-200 flex items-center justify-center text-xl">🎲</div>
            <span class="text-[11px] font-bold text-slate-700">全图库随机</span>
          </button>
        </div>

        <!-- 仅非恐怖图显示标题/文案输入框；恐怖图保持纯净无字免填写 -->
        <div v-if="!isSelectedSpooky" class="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2 border-t border-slate-200/70">
          <input
            v-model="prankTitle"
            type="text"
            maxlength="80"
            placeholder="突脸标题（可选）"
            class="px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl"
          />
          <input
            v-model="prankContent"
            type="text"
            maxlength="500"
            placeholder="底部搞怪文案（可选，留空则仅展示图片与按钮）"
            class="px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl"
          />
        </div>
        <p v-else class="text-[11px] text-red-700 bg-red-50 border border-red-100 rounded-xl px-3 py-2">
          已选高能恐怖模式：无需填写任何文字，发送后目标屏幕将直接纯净无字渐变浮现恐怖人脸 + 恐怖音效！
        </p>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          @click="openCurrentPreview"
          class="flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 border border-slate-200 rounded-xl transition cursor-pointer"
        >
          <Eye class="w-3.5 h-3.5" />
          <span>本地满屏预览</span>
        </button>

        <button
          type="button"
          @click="handlePublishPrank"
          :disabled="isBusy"
          class="flex items-center gap-1.5 px-5 py-2.5 text-xs font-extrabold text-white rounded-xl shadow-sm transition cursor-pointer disabled:opacity-40"
          :class="isSelectedSpooky ? 'bg-linear-to-r from-red-700 to-rose-700 hover:from-red-600 hover:to-rose-600' : 'bg-linear-to-r from-sky-600 to-indigo-600 hover:from-sky-500 hover:to-indigo-500'"
        >
          <Ghost class="w-4 h-4" />
          <span>{{ editingId ? '保存并重新突脸' : (isSelectedSpooky ? '⚡ 立即发送恐怖突脸' : '⚡ 立即发送全屏突脸') }}</span>
        </button>
      </div>
    </div>

    <!-- ==================== TAB 3: 定时随机引擎 ==================== -->
    <div v-else class="space-y-4">
      <div
        class="p-4 rounded-2xl border flex flex-wrap items-center justify-between gap-3"
        :class="cfg.enabled ? 'bg-emerald-50/70 border-emerald-200' : 'bg-slate-50 border-slate-200'"
      >
        <div>
          <div class="text-sm font-bold text-slate-800 flex items-center gap-2">
            <span>自动定时突脸调度器</span>
            <span
              class="px-2 py-0.5 text-[11px] font-bold rounded-full"
              :class="cfg.enabled ? 'bg-emerald-600 text-white' : 'bg-slate-200 text-slate-600'"
            >
              {{ cfg.enabled ? '● 运行中' : '已停止' }}
            </span>
          </div>
          <p class="text-xs text-slate-500 mt-0.5">
            开启后将按设定周期自动向目标用户弹出图池中的图片；其中恐怖图自动启用无字渐变 + 音效
          </p>
        </div>
        <button
          type="button"
          @click="handleSaveSchedule(!cfg.enabled)"
          :disabled="isBusy"
          class="flex items-center gap-1.5 px-4 py-2 text-xs font-extrabold text-white rounded-xl shadow-xs transition cursor-pointer disabled:opacity-40"
          :class="cfg.enabled ? 'bg-rose-600 hover:bg-rose-700' : 'bg-emerald-600 hover:bg-emerald-700'"
        >
          <Square v-if="cfg.enabled" class="w-3.5 h-3.5" />
          <Play v-else class="w-3.5 h-3.5" />
          <span>{{ cfg.enabled ? '立即停止引擎' : '一键开启引擎' }}</span>
        </button>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1">触发频率</label>
          <select
            v-model.number="cfg.interval_seconds"
            class="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
          >
            <option :value="15">每 15 秒一次（极速测试/高能）</option>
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
            v-model="cfg.image_mode"
            class="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
          >
            <option value="random">🎲 从勾选图池中随机</option>
            <option value="fixed">📌 固定第一张勾选图</option>
          </select>
        </div>
        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1">作用对象</label>
          <select
            v-model="cfg.target_scope"
            class="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
          >
            <option value="all">全部其他用户（含游客）</option>
            <option value="logged_in">仅已登录的其他用户</option>
            <option v-for="u in nonAdminUsers" :key="u.id" :value="`user:${u.id}`">
              仅发给：{{ u.nickname || u.username }}
            </option>
          </select>
        </div>
      </div>

      <div class="p-3.5 bg-slate-50 rounded-2xl border border-slate-200 space-y-2.5">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <span class="text-xs font-bold text-slate-700">参与定时图池（已选 {{ (cfg.selected_images || []).length }} / {{ allGallery.length }}）：</span>
          <div class="flex flex-wrap items-center gap-1.5">
            <button type="button" @click="setPoolPreset('extreme')" class="px-2.5 py-1 text-[11px] font-extrabold bg-red-600 text-white hover:bg-red-700 rounded-lg cursor-pointer shadow-2xs">🔥 仅极恐 {{ extremeSpookyKeys.length }} 张</button>
            <button type="button" @click="setPoolPreset('spooky')" class="px-2.5 py-1 text-[11px] font-bold bg-red-50 text-red-700 border border-red-200 hover:bg-red-100 rounded-lg cursor-pointer">👻 全部恐怖 {{ spookyKeys.length }} 张</button>
            <button type="button" @click="setPoolPreset('fun')" class="px-2.5 py-1 text-[11px] font-bold bg-sky-50 text-sky-700 border border-sky-200 hover:bg-sky-100 rounded-lg cursor-pointer">🐟 仅搞怪动漫</button>
            <button type="button" @click="setPoolPreset('all')" class="px-2.5 py-1 text-[11px] font-bold bg-slate-200/70 text-slate-700 hover:bg-slate-200 rounded-lg cursor-pointer">✨ 全选 {{ allGallery.length }} 张</button>
          </div>
        </div>
        <div class="grid grid-cols-2 sm:grid-cols-5 gap-2">
          <button
            v-for="img in allGallery"
            :key="img.key"
            type="button"
            @click="togglePoolImage(img.key)"
            class="p-2 rounded-xl border text-center transition cursor-pointer flex flex-col items-center gap-1"
            :class="(cfg.selected_images || []).includes(img.key) ? 'bg-indigo-50 border-indigo-400 ring-2 ring-indigo-500/15 text-indigo-900' : 'bg-white border-slate-200 text-slate-400 opacity-60'"
          >
            <img :src="img.img" :alt="img.label" class="w-12 h-12 rounded-lg object-cover" />
            <span class="text-[11px] font-bold">{{ img.label }}</span>
          </button>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2 border-t border-slate-200/70">
          <input
            v-model="cfg.title"
            type="text"
            placeholder="非恐怖图时的弹窗标题"
            class="px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-xl"
          />
          <input
            v-model="cfg.content"
            type="text"
            placeholder="非恐怖图时的弹窗文案（恐怖图自动无字）"
            class="px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-xl"
          />
        </div>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          @click="openCurrentPreview"
          class="flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 border border-slate-200 rounded-xl transition cursor-pointer"
        >
          <Eye class="w-3.5 h-3.5" />
          <span>随机抽图预览</span>
        </button>
        <button
          type="button"
          @click="handleSaveSchedule(null)"
          :disabled="isBusy"
          class="px-5 py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold rounded-xl transition cursor-pointer disabled:opacity-40"
        >
          保存频率与图池设置
        </button>
      </div>
    </div>

    <!-- ==================== 历史记录与生效管理 ==================== -->
    <div v-if="announcements.length > 0" class="pt-4 border-t border-slate-100 space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <p class="text-xs font-bold text-slate-700">历史广播记录（{{ filteredAnnouncements.length }} / {{ announcements.length }} 条）</p>
        <div class="flex items-center gap-1 bg-slate-100 p-0.5 rounded-xl text-[11px] font-semibold">
          <button type="button" @click="historyFilter = 'all'" class="px-2.5 py-1 rounded-lg cursor-pointer transition" :class="historyFilter === 'all' ? 'bg-white text-slate-800 shadow-2xs' : 'text-slate-500'">全部</button>
          <button type="button" @click="historyFilter = 'active'" class="px-2.5 py-1 rounded-lg cursor-pointer transition" :class="historyFilter === 'active' ? 'bg-white text-emerald-700 shadow-2xs' : 'text-slate-500'">生效中</button>
          <button type="button" @click="historyFilter = 'notice'" class="px-2.5 py-1 rounded-lg cursor-pointer transition" :class="historyFilter === 'notice' ? 'bg-white text-indigo-700 shadow-2xs' : 'text-slate-500'">正式公告</button>
          <button type="button" @click="historyFilter = 'prank'" class="px-2.5 py-1 rounded-lg cursor-pointer transition" :class="historyFilter === 'prank' ? 'bg-white text-rose-700 shadow-2xs' : 'text-slate-500'">全屏突脸</button>
        </div>
      </div>

      <div class="divide-y divide-slate-100 border border-slate-200/80 rounded-2xl overflow-hidden">
        <div
          v-for="ann in filteredAnnouncements"
          :key="ann.id"
          class="p-3 bg-slate-50/50 hover:bg-slate-50 flex flex-wrap items-center justify-between gap-3 text-xs transition"
        >
          <div class="flex items-center gap-3 min-w-0 flex-1">
            <!-- 突脸图缩略图预览 -->
            <img
              v-if="ann.level === 'prank'"
              :src="getGalleryMeta(ann.image_key).img"
              :alt="ann.title"
              class="w-10 h-10 rounded-lg object-cover shrink-0 border"
              :class="getGalleryMeta(ann.image_key).isSpooky ? 'border-red-400' : 'border-sky-200'"
            />
            <div class="min-w-0 flex-1 space-y-0.5">
              <div class="flex flex-wrap items-center gap-1.5">
                <span
                  class="px-1.5 py-0.5 text-[10px] font-bold rounded"
                  :class="ann.is_active ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-200 text-slate-500'"
                >
                  {{ ann.is_active ? '● 生效中' : '已停用' }}
                </span>
                <span class="px-1.5 py-0.5 text-[10px] font-bold rounded" :class="getLevelBadge(ann).cls">
                  {{ getLevelBadge(ann).text }}
                </span>
                <span class="px-1.5 py-0.5 text-[10px] font-medium bg-slate-100 text-slate-600 rounded">
                  {{ formatScope(ann.target_scope) }}
                </span>
                <span class="font-bold text-slate-800 truncate">{{ ann.title }}</span>
                <span class="text-[10px] text-slate-400">{{ (ann.updated_at || '').slice(0, 16) }}</span>
              </div>
              <p class="text-slate-500 truncate">
                {{ ann.content || (ann.level === 'prank' ? `（纯净无字全屏图：${getGalleryMeta(ann.image_key).label}）` : '—') }}
              </p>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-1.5 shrink-0">
            <button
              type="button"
              @click="previewHistoryAnn(ann)"
              class="px-2 py-1 rounded-lg bg-white border border-slate-200 text-slate-600 hover:bg-slate-100 cursor-pointer flex items-center gap-1"
              title="预览"
            >
              <Eye class="w-3 h-3" />
              <span>预览</span>
            </button>
            <button
              type="button"
              @click="handleRepush(ann)"
              :disabled="isBusy"
              class="px-2 py-1 rounded-lg bg-indigo-50 border border-indigo-200 text-indigo-700 hover:bg-indigo-100 cursor-pointer flex items-center gap-1 disabled:opacity-40"
              title="重新推送给在线用户"
            >
              <RotateCw class="w-3 h-3" />
              <span>重推</span>
            </button>
            <button
              type="button"
              @click="startEdit(ann)"
              class="px-2 py-1 rounded-lg bg-white border border-slate-200 text-slate-700 hover:bg-slate-100 cursor-pointer flex items-center gap-1"
            >
              <Edit3 class="w-3 h-3" />
              <span>编辑</span>
            </button>
            <button
              type="button"
              @click="handleToggleActive(ann)"
              :disabled="isBusy"
              class="px-2 py-1 rounded-lg bg-white border border-slate-200 text-amber-700 hover:bg-amber-50 cursor-pointer disabled:opacity-40"
            >
              {{ ann.is_active ? '停用' : '启用' }}
            </button>
            <button
              type="button"
              @click="handleDelete(ann)"
              :disabled="isBusy"
              class="px-2 py-1 rounded-lg bg-white border border-rose-200 text-rose-600 hover:bg-rose-50 cursor-pointer flex items-center"
              title="删除"
            >
              <Trash2 class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 本地预览弹窗 -->
    <AnnouncementModal
      :show="showPreview"
      :announcement="previewData"
      :preview="true"
      @close="showPreview = false"
    />

    <!-- 美少女奖励预览弹窗 -->
    <CorrectRewardModal
      :show="showRewardPreview"
      :reward="rewardPreviewData"
      :streak="3"
      :has-next="false"
      @close="showRewardPreview = false"
      @next="showRewardPreview = false"
    />
  </div>
</template>
