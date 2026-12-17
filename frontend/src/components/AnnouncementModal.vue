<script setup>
import { computed, watch, onUnmounted } from 'vue';
import { Bell, AlertTriangle, Megaphone } from 'lucide-vue-next';

const props = defineProps({
  show: { type: Boolean, default: false },
  announcement: { type: Object, default: null },
  preview: { type: Boolean, default: false }
});

const emit = defineEmits(['close']);

const styleCfg = computed(() => {
  const lv = props.announcement?.level || 'info';
  if (lv === 'urgent') {
    return {
      icon: AlertTriangle,
      headerBg: 'from-rose-600 to-red-500',
      badgeBg: 'bg-white/20 text-white',
      badgeText: '紧急公告',
      btnBg: 'bg-rose-600 hover:bg-rose-700'
    };
  }
  if (lv === 'warning') {
    return {
      icon: Bell,
      headerBg: 'from-amber-500 to-orange-500',
      badgeBg: 'bg-white/20 text-white',
      badgeText: '重要提醒',
      btnBg: 'bg-amber-600 hover:bg-amber-700'
    };
  }
  return {
    icon: Megaphone,
    headerBg: 'from-indigo-600 to-blue-600',
    badgeBg: 'bg-white/20 text-white',
    badgeText: '站点公告',
    btnBg: 'bg-indigo-600 hover:bg-indigo-700'
  };
});

// 弹窗展示期间最高优先级锁定页面滚动与所有快捷键，防止穿透操作背后页面
const blockBackgroundKeys = (e) => {
  if (!props.show || !props.announcement) return;
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault();
    e.stopImmediatePropagation();
    return;
  }
  e.preventDefault();
  e.stopImmediatePropagation();
};

const setPageLock = (locked) => {
  try {
    document.body.style.overflow = locked ? 'hidden' : '';
    document.documentElement.style.overflow = locked ? 'hidden' : '';
  } catch (e) {}
  if (locked) {
    window.addEventListener('keydown', blockBackgroundKeys, true);
  } else {
    window.removeEventListener('keydown', blockBackgroundKeys, true);
  }
};

watch(
  () => Boolean(props.show && props.announcement),
  (active) => setPageLock(active),
  { immediate: true }
);

onUnmounted(() => setPageLock(false));
</script>

<template>
  <Teleport to="body">
    <div
      v-if="show && announcement"
      role="dialog"
      aria-modal="true"
      class="fixed inset-0 z-[99999] flex items-center justify-center p-4 bg-slate-950/70 backdrop-blur-sm touch-none select-none"
      @wheel.prevent
      @touchmove.self.prevent
    >
      <div
        class="bg-white dark:bg-slate-900 rounded-2xl shadow-2xl border border-slate-200 dark:border-slate-800 w-full max-w-md overflow-hidden select-text"
        @click.stop
      >
        <div class="px-5 py-4 bg-linear-to-r text-white flex items-center justify-between gap-3" :class="styleCfg.headerBg">
          <div class="flex items-center gap-2.5 min-w-0">
            <div class="w-9 h-9 rounded-xl bg-white/20 flex items-center justify-center shrink-0">
              <component :is="styleCfg.icon" class="w-5 h-5" />
            </div>
            <div class="min-w-0">
              <div class="flex items-center gap-1.5">
                <span class="px-1.5 py-0.5 text-[10px] font-bold rounded" :class="styleCfg.badgeBg">{{ styleCfg.badgeText }}</span>
                <span v-if="preview" class="px-1.5 py-0.5 text-[10px] font-bold rounded bg-black/25 text-white">预览模式</span>
              </div>
              <h3 class="font-bold text-base truncate mt-0.5">{{ announcement.title || '系统公告' }}</h3>
            </div>
          </div>
        </div>

        <div class="p-5 space-y-4">
          <div class="text-sm text-slate-700 dark:text-slate-200 leading-relaxed whitespace-pre-wrap break-words max-h-[55vh] overflow-y-auto overscroll-contain bg-slate-50 dark:bg-slate-800/60 rounded-xl p-4 border border-slate-100 dark:border-slate-800">
            {{ announcement.content }}
          </div>

          <div class="flex items-center justify-between gap-2 pt-1">
            <span class="text-[11px] text-slate-400">
              {{ announcement.updated_at ? `发布时间：${announcement.updated_at.slice(0, 16)}` : '刚刚发布' }}
            </span>
            <button
              type="button"
              @click="emit('close')"
              class="px-5 py-2.5 text-xs font-bold text-white rounded-xl shadow-xs transition cursor-pointer"
              :class="styleCfg.btnBg"
            >
              我知道了
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>
