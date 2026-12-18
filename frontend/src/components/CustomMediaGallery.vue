<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue';
import {
  Upload,
  ClipboardPaste,
  Eye,
  EyeOff,
  Trash2,
  Image as ImageIcon,
  Sparkles,
  Ghost,
  FolderLock
} from 'lucide-vue-next';
import { api } from '../api';
import { auth } from '../auth';
import CorrectRewardModal from './CorrectRewardModal.vue';
import AnnouncementModal from './AnnouncementModal.vue';

const props = defineProps({
  mediaItems: { type: Array, default: () => [] },
  quizFeedbackConfig: { type: Object, required: true }
});

const emit = defineEmits(['refresh', 'toast', 'update:quizFeedbackConfig']);

const activeCat = ref('reward'); // 'reward' | 'prank'
const privacyBlur = ref(true);   // 默认隐私模糊，鼠标悬停或关闭模糊才显示清晰图
const uploading = ref(false);
const uploadProgress = ref('');
const customLabel = ref('');
const fileInputRef = ref(null);

const showRewardPreview = ref(false);
const rewardPreviewData = ref(null);
const showPrankPreview = ref(false);
const prankPreviewData = ref(null);

const resolveMediaUrl = (url) => {
  if (!url) return '';
  if (url.startsWith('http://') || url.startsWith('https://')) return url;
  const base = auth.getEffectiveApiBase();
  return base ? `${base}${url}` : url;
};

const rewardItems = computed(() => (props.mediaItems || []).filter((x) => x.category === 'reward'));
const prankItems = computed(() => (props.mediaItems || []).filter((x) => x.category === 'prank'));
const currentItems = computed(() => (activeCat.value === 'reward' ? rewardItems.value : prankItems.value));

const qfCfg = computed({
  get: () => props.quizFeedbackConfig,
  set: (v) => emit('update:quizFeedbackConfig', v)
});

// 前端画布自动压缩大图（保持清晰度，最大边 1400px，GIF 保持原样）
const compressImageToDataUrl = (file) => {
  return new Promise((resolve, reject) => {
    if (file.type === 'image/gif') {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = reject;
      reader.readAsDataURL(file);
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        const maxSide = 1400;
        let { width, height } = img;
        if (width > maxSide || height > maxSide) {
          if (width >= height) {
            height = Math.round((height * maxSide) / width);
            width = maxSide;
          } else {
            width = Math.round((width * maxSide) / height);
            height = maxSide;
          }
        }
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(img, 0, 0, width, height);
        const outMime = file.type === 'image/png' ? 'image/png' : 'image/jpeg';
        resolve(canvas.toDataURL(outMime, 0.88));
      };
      img.onerror = () => resolve(reader.result);
      img.src = reader.result;
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
};

const processFiles = async (fileList) => {
  const files = Array.from(fileList || []).filter((f) => f.type && f.type.startsWith('image/'));
  if (!files.length) {
    emit('toast', { msg: '请选择图片文件（JPG / PNG / WEBP / GIF）', type: 'error' });
    return;
  }
  uploading.value = true;
  let okCount = 0;
  try {
    for (let i = 0; i < files.length; i++) {
      const f = files[i];
      uploadProgress.value = `正在上传 ${i + 1} / ${files.length}...`;
      const dataUrl = await compressImageToDataUrl(f);
      const defaultName = f.name.replace(/\.[^.]+$/, '').slice(0, 30);
      await api.uploadAdminMedia({
        category: activeCat.value,
        label: customLabel.value.trim() || defaultName || (activeCat.value === 'reward' ? '专属奖励图' : '自定义突脸图'),
        data_url: dataUrl
      });
      okCount += 1;
    }
    customLabel.value = '';
    emit('toast', { msg: `成功上传 ${okCount} 张自定义图片！`, type: 'success' });
    emit('refresh');
  } catch (err) {
    emit('toast', { msg: err.message || '上传失败', type: 'error' });
  } finally {
    uploading.value = false;
    uploadProgress.value = '';
    if (fileInputRef.value) fileInputRef.value.value = '';
  }
};

const handleFileChange = (e) => {
  processFiles(e.target.files);
};

const handleDrop = (e) => {
  e.preventDefault();
  processFiles(e.dataTransfer?.files);
};

// 支持直接 Ctrl+V / 粘贴剪贴板图片入库
const handleWindowPaste = (e) => {
  if (uploading.value) return;
  const cd = e.clipboardData;
  if (!cd) return;
  const pastedImages = [];
  if (cd.items && cd.items.length > 0) {
    for (const item of Array.from(cd.items)) {
      if (item.kind === 'file' && item.type && item.type.startsWith('image/')) {
        const f = item.getAsFile();
        if (f) pastedImages.push(f);
      }
    }
  }
  if (pastedImages.length === 0 && cd.files && cd.files.length > 0) {
    for (const f of Array.from(cd.files)) {
      if (f.type && f.type.startsWith('image/')) pastedImages.push(f);
    }
  }
  if (pastedImages.length > 0) {
    e.preventDefault();
    processFiles(pastedImages);
  }
};

const handlePasteButtonClick = async () => {
  if (uploading.value) return;
  try {
    if (!navigator.clipboard || !navigator.clipboard.read) {
      emit('toast', { msg: '请直接按键盘 Ctrl + V 粘贴已复制的图片！', type: 'success' });
      return;
    }
    const items = await navigator.clipboard.read();
    const files = [];
    for (const ci of items) {
      const imgType = ci.types.find((t) => t.startsWith('image/'));
      if (imgType) {
        const blob = await ci.getType(imgType);
        const ext = imgType.split('/')[1] || 'png';
        files.push(new File([blob], `paste_${Date.now()}.${ext}`, { type: imgType }));
      }
    }
    if (files.length === 0) {
      emit('toast', { msg: '剪贴板里暂无图片，先复制图片或截图后再点粘贴 / 按 Ctrl+V', type: 'error' });
      return;
    }
    await processFiles(files);
  } catch {
    emit('toast', { msg: '浏览器限制按钮读取剪贴板，直接按 Ctrl + V 即可一键粘贴上传！', type: 'success' });
  }
};

onMounted(() => {
  window.addEventListener('paste', handleWindowPaste);
});

onUnmounted(() => {
  window.removeEventListener('paste', handleWindowPaste);
});

const handleDelete = async (item) => {
  if (!confirm(`确定删除自定义图片「${item.label}」吗？`)) return;
  try {
    await api.deleteAdminMedia(item.id);
    emit('toast', { msg: '已删除该图片', type: 'success' });
    emit('refresh');
  } catch (err) {
    emit('toast', { msg: err.message || '删除失败', type: 'error' });
  }
};

const handleChangeRewardMode = async (mode) => {
  const next = { ...qfCfg.value, reward_mode: mode };
  qfCfg.value = next;
  try {
    await api.updateQuizFeedbackConfig({
      reward_enabled: !!next.reward_enabled,
      punish_enabled: !!next.punish_enabled,
      reward_mode: mode,
      target_scope: next.target_scope || 'all',
      include_admin: !!next.include_admin,
      spooky_pool: next.spooky_pool || ['spooky-possessed']
    });
    const textMap = { custom: '仅使用自定义上传图', both: '自定义上传图 + 内置12张混合', builtin: '仅使用内置12张' };
    emit('toast', { msg: `答对奖励图源已切换：${textMap[mode]}`, type: 'success' });
  } catch (err) {
    emit('toast', { msg: err.message || '保存失败', type: 'error' });
  }
};

const previewItem = (item) => {
  if (item.category === 'reward') {
    rewardPreviewData.value = {
      img: resolveMediaUrl(item.url),
      name: item.label || '专属鼓励',
      quote: '太棒啦！这道题稳稳拿下，继续保持好状态！✨'
    };
    showRewardPreview.value = true;
  } else {
    prankPreviewData.value = {
      id: 0,
      title: '',
      content: '',
      level: 'prank',
      image_key: item.key,
      updated_at: ''
    };
    showPrankPreview.value = true;
  }
};
</script>

<template>
  <div class="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200 shadow-2xs space-y-5">
    <!-- 顶部标题 + 隐私遮罩总开关 -->
    <div class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
      <div class="flex items-center gap-3">
        <div class="w-10 h-10 rounded-xl bg-linear-to-tr from-fuchsia-600 to-pink-600 text-white flex items-center justify-center shadow-xs">
          <FolderLock class="w-5 h-5" />
        </div>
        <div>
          <h2 class="text-base sm:text-lg font-bold text-slate-800">私密自定义图库（独立页）</h2>
          <p class="text-xs text-slate-500 mt-0.5">
            仅在此独立页面管理与上传本地图片，后台首页不展示缩略图；上传后自动同步到答对奖励或全屏突脸池
          </p>
        </div>
      </div>

      <button
        type="button"
        @click="privacyBlur = !privacyBlur"
        class="flex items-center gap-1.5 px-3.5 py-2 text-xs font-bold rounded-xl border transition cursor-pointer"
        :class="privacyBlur ? 'bg-slate-900 text-white border-slate-900' : 'bg-slate-100 text-slate-700 border-slate-200 hover:bg-slate-200'"
      >
        <EyeOff v-if="privacyBlur" class="w-3.5 h-3.5" />
        <Eye v-else class="w-3.5 h-3.5" />
        <span>{{ privacyBlur ? '隐私模糊：已开启（悬停查看）' : '隐私模糊：已关闭' }}</span>
      </button>
    </div>

    <!-- 图库分类切换 -->
    <div class="grid grid-cols-2 gap-2 p-1 bg-slate-100 rounded-2xl border border-slate-200/70">
      <button
        type="button"
        @click="activeCat = 'reward'"
        class="flex items-center justify-center gap-2 py-2.5 px-3 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer"
        :class="activeCat === 'reward' ? 'bg-white text-pink-700 shadow-xs' : 'text-slate-600 hover:text-slate-800'"
      >
        <Sparkles class="w-4 h-4" />
        <span>答对奖励图库（{{ rewardItems.length }} 张）</span>
      </button>
      <button
        type="button"
        @click="activeCat = 'prank'"
        class="flex items-center justify-center gap-2 py-2.5 px-3 text-xs sm:text-sm font-bold rounded-xl transition cursor-pointer"
        :class="activeCat === 'prank' ? 'bg-white text-rose-700 shadow-xs' : 'text-slate-600 hover:text-slate-800'"
      >
        <Ghost class="w-4 h-4" />
        <span>突脸 / 鬼图图库（{{ prankItems.length }} 张）</span>
      </button>
    </div>

    <!-- 答对奖励图源策略（仅在奖励图库下显示） -->
    <div v-if="activeCat === 'reward'" class="p-3.5 bg-pink-50/60 border border-pink-200/80 rounded-2xl flex flex-wrap items-center justify-between gap-3">
      <div>
        <div class="text-xs font-extrabold text-pink-900">答对弹窗图片来源策略</div>
        <div class="text-[11px] text-pink-700/80">可选择只弹你上传的自定义图，或与内置 12 张混合随机</div>
      </div>
      <div class="flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          @click="handleChangeRewardMode('custom')"
          class="px-3 py-1.5 text-xs font-bold rounded-xl border transition cursor-pointer"
          :class="qfCfg.reward_mode === 'custom' ? 'bg-pink-600 text-white border-pink-600 shadow-2xs' : 'bg-white text-slate-600 border-slate-200 hover:bg-pink-50'"
        >
          仅用自定义图
        </button>
        <button
          type="button"
          @click="handleChangeRewardMode('both')"
          class="px-3 py-1.5 text-xs font-bold rounded-xl border transition cursor-pointer"
          :class="qfCfg.reward_mode === 'both' || !qfCfg.reward_mode ? 'bg-pink-600 text-white border-pink-600 shadow-2xs' : 'bg-white text-slate-600 border-slate-200 hover:bg-pink-50'"
        >
          自定义 + 内置混合
        </button>
        <button
          type="button"
          @click="handleChangeRewardMode('builtin')"
          class="px-3 py-1.5 text-xs font-bold rounded-xl border transition cursor-pointer"
          :class="qfCfg.reward_mode === 'builtin' ? 'bg-pink-600 text-white border-pink-600 shadow-2xs' : 'bg-white text-slate-600 border-slate-200 hover:bg-pink-50'"
        >
          仅用内置 12 张
        </button>
      </div>
    </div>

    <!-- 多图拖拽 / 点击上传区 -->
    <div
      @dragover.prevent
      @drop="handleDrop"
      class="p-5 rounded-2xl border-2 border-dashed border-slate-300 hover:border-indigo-400 bg-slate-50/70 transition text-center space-y-3"
    >
      <div class="max-w-xl mx-auto flex flex-col sm:flex-row items-center gap-2">
        <input
          v-model="customLabel"
          type="text"
          maxlength="40"
          :placeholder="activeCat === 'reward' ? '可选：给本次上传图片起个名称（如：专属鼓励）' : '可选：给本次上传突脸图起个名称'"
          class="flex-1 w-full px-3 py-2 text-xs bg-white border border-slate-200 rounded-xl focus:outline-hidden focus:ring-2 focus:ring-indigo-500/20"
        />
        <input
          ref="fileInputRef"
          type="file"
          accept="image/*"
          multiple
          class="hidden"
          @change="handleFileChange"
        />
        <button
          type="button"
          @click="handlePasteButtonClick"
          :disabled="uploading"
          class="w-full sm:w-auto flex items-center justify-center gap-1.5 px-3.5 py-2 text-xs font-bold text-indigo-700 bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 rounded-xl transition cursor-pointer disabled:opacity-50 shrink-0"
          title="读取剪贴板图片直接上传（也可直接按 Ctrl + V）"
        >
          <ClipboardPaste class="w-4 h-4" />
          <span>粘贴图片</span>
        </button>
        <button
          type="button"
          @click="fileInputRef?.click()"
          :disabled="uploading"
          class="w-full sm:w-auto flex items-center justify-center gap-1.5 px-4 py-2 text-xs font-extrabold text-white rounded-xl shadow-xs transition cursor-pointer disabled:opacity-50 shrink-0"
          :class="activeCat === 'reward' ? 'bg-pink-600 hover:bg-pink-700' : 'bg-rose-600 hover:bg-rose-700'"
        >
          <Upload class="w-4 h-4" />
          <span>{{ uploading ? uploadProgress : '选择图片（可多选）' }}</span>
        </button>
      </div>
      <p class="text-[11px] text-slate-400">
        支持直接按 <strong class="text-slate-600">Ctrl + V 复制粘贴</strong> 截图/网页图片、拖拽或批量多选 JPG / PNG / WEBP / GIF
      </p>
    </div>

    <!-- 已上传自定义图片网格 -->
    <div v-if="currentItems.length === 0" class="py-12 text-center text-slate-400 space-y-2 border border-slate-100 rounded-2xl bg-slate-50/40">
      <ImageIcon class="w-10 h-10 mx-auto text-slate-300" />
      <p class="text-xs font-medium">当前分类还没有上传自定义图片，点击上方按钮即可从本地批量添加</p>
    </div>

    <div v-else class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
      <div
        v-for="item in currentItems"
        :key="item.id"
        class="group relative rounded-2xl overflow-hidden border border-slate-200 bg-slate-900 shadow-2xs"
      >
        <div class="aspect-[4/5] w-full overflow-hidden bg-slate-950">
          <img
            :src="resolveMediaUrl(item.url)"
            :alt="item.label"
            class="w-full h-full object-cover object-top transition duration-300"
            :class="privacyBlur ? 'blur-lg scale-105 group-hover:blur-none group-hover:scale-100' : ''"
          />
        </div>
        <div class="p-2.5 bg-white flex items-center justify-between gap-2">
          <div class="min-w-0">
            <div class="text-xs font-bold text-slate-800 truncate">{{ item.label }}</div>
            <div class="text-[10px] text-slate-400">{{ (item.created_at || '').slice(0, 16) }}</div>
          </div>
          <div class="flex items-center gap-1 shrink-0">
            <button
              type="button"
              @click="previewItem(item)"
              class="p-1.5 rounded-lg bg-slate-100 hover:bg-indigo-50 text-slate-600 hover:text-indigo-700 cursor-pointer"
              title="放大预览"
            >
              <Eye class="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              @click="handleDelete(item)"
              class="p-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-600 cursor-pointer"
              title="删除"
            >
              <Trash2 class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 预览弹窗 -->
    <CorrectRewardModal
      :show="showRewardPreview"
      :reward="rewardPreviewData"
      :streak="3"
      :has-next="false"
      @close="showRewardPreview = false"
      @next="showRewardPreview = false"
    />
    <AnnouncementModal
      :show="showPrankPreview"
      :announcement="prankPreviewData"
      :preview="true"
      @close="showPrankPreview = false"
    />
  </div>
</template>
