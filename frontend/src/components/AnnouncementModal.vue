<script setup>
import { computed, watch, onUnmounted } from 'vue';
import { Bell, AlertTriangle, Megaphone } from 'lucide-vue-next';

const props = defineProps({
  show: { type: Boolean, default: false },
  announcement: { type: Object, default: null },
  preview: { type: Boolean, default: false }
});

const emit = defineEmits(['close']);

const baseUrl = import.meta.env.BASE_URL;
const isPrank = computed(() => props.announcement?.level === 'prank');

const prankTheme = computed(() => {
  const key = props.announcement?.image_key || 'fat-fish';
  if (key === 'spooky-ghost') {
    return {
      img: `${baseUrl}spooky-ghost.png`,
      badge: '👻 午夜突脸警告',
      badgeCls: 'bg-red-700 text-red-100',
      cardCls: 'spooky-pop bg-linear-to-b from-zinc-950 via-slate-950 to-black border-4 border-red-900/90 text-slate-100',
      imgWrapCls: 'border-red-900/80 bg-black',
      imgCls: 'spooky-shake',
      titleCls: 'text-red-400',
      bodyCls: 'bg-white/5 text-slate-200 border-red-950',
      btnCls: 'bg-linear-to-r from-red-800 to-rose-700 hover:from-red-700 hover:to-rose-600 text-white',
      btnText: '😱 吓一跳！赶紧回去刷题压压惊'
    };
  }
  if (key === 'anime-ninja') {
    return {
      img: `${baseUrl}anime-ninja.png`,
      badge: '⚡ 动漫忍者突脸',
      badgeCls: 'bg-rose-600 text-white',
      cardCls: 'fat-fish-pop bg-linear-to-b from-slate-900 via-indigo-950 to-slate-950 border-4 border-rose-500/80 text-white',
      imgWrapCls: 'border-rose-400/70 bg-slate-900',
      imgCls: 'fat-fish-wobble',
      titleCls: 'text-rose-300',
      bodyCls: 'bg-white/10 text-slate-100 border-white/10',
      btnCls: 'bg-linear-to-r from-rose-600 via-red-600 to-indigo-600 hover:from-rose-500 hover:to-indigo-500 text-white',
      btnText: '⚡ 写轮眼凝视：这就回去继续刷题！'
    };
  }
  return {
    img: `${baseUrl}fat-fish.png`,
    badge: '🐟 大肥鱼突脸警告',
    badgeCls: 'bg-sky-500 text-white',
    cardCls: 'fat-fish-pop bg-linear-to-b from-sky-50 via-white to-cyan-50 border-4 border-sky-300/90 text-slate-900',
    imgWrapCls: 'border-white bg-sky-100',
    imgCls: 'fat-fish-wobble',
    titleCls: 'text-slate-900',
    bodyCls: 'bg-white/90 text-slate-700 border-sky-100',
    btnCls: 'bg-linear-to-r from-sky-500 via-cyan-500 to-teal-500 hover:from-sky-600 hover:to-teal-600 text-white',
    btnText: '🐟 摸摸大肥鱼，乖乖回去刷题'
  };
});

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
      class="fixed inset-0 z-[99999] flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-sm touch-none select-none"
      @wheel.prevent
      @touchmove.self.prevent
    >
      <!-- 搞怪 / 动漫 / 恐怖突脸模式 -->
      <div
        v-if="isPrank"
        class="rounded-3xl shadow-2xl w-full max-w-sm overflow-hidden select-text text-center p-5 space-y-4 relative"
        :class="prankTheme.cardCls"
        @click.stop
      >
        <div class="flex items-center justify-center gap-1.5">
          <span class="px-2.5 py-0.5 text-[11px] font-extrabold rounded-full shadow-2xs" :class="prankTheme.badgeCls">
            {{ prankTheme.badge }}
          </span>
          <span v-if="preview" class="px-2 py-0.5 text-[10px] font-bold rounded-full bg-slate-800 text-white">
            预览模式
          </span>
        </div>

        <div class="relative mx-auto w-60 h-60 sm:w-64 sm:h-64 rounded-3xl overflow-hidden border-4 shadow-xl" :class="prankTheme.imgWrapCls">
          <img
            :src="prankTheme.img"
            alt="突脸图片"
            class="w-full h-full object-cover"
            :class="prankTheme.imgCls"
          />
        </div>

        <div class="space-y-1.5">
          <h3 class="text-lg font-black tracking-tight" :class="prankTheme.titleCls">
            {{ announcement.title || '⚡ 突脸突击检查！' }}
          </h3>
          <p class="text-sm leading-relaxed whitespace-pre-wrap break-words rounded-2xl p-3 border shadow-2xs max-h-36 overflow-y-auto overscroll-contain" :class="prankTheme.bodyCls">
            {{ announcement.content }}
          </p>
        </div>

        <button
          type="button"
          @click="emit('close')"
          class="w-full py-3 px-5 text-sm font-extrabold rounded-2xl shadow-lg active:scale-95 transition cursor-pointer"
          :class="prankTheme.btnCls"
        >
          {{ prankTheme.btnText }}
        </button>
      </div>

      <!-- 标准公告弹窗模式 -->
      <div
        v-else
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

<style scoped>
@keyframes fatFishPop {
  0% { opacity: 0; transform: scale(0.12) rotate(-16deg) translateY(40px); }
  55% { opacity: 1; transform: scale(1.12) rotate(5deg) translateY(-8px); }
  78% { transform: scale(0.95) rotate(-3deg) translateY(2px); }
  100% { opacity: 1; transform: scale(1) rotate(0deg) translateY(0); }
}
@keyframes fatFishWobble {
  0%, 100% { transform: scale(1.03) rotate(-2deg); }
  50% { transform: scale(1.08) rotate(2.5deg); }
}
@keyframes spookyPop {
  0% { opacity: 0; transform: scale(0.3); filter: brightness(2.2); }
  35% { opacity: 1; transform: scale(1.14) rotate(-2deg); filter: brightness(1.3); }
  55% { transform: scale(1.04) rotate(2deg); }
  75% { transform: scale(1.02) rotate(-1deg); }
  100% { opacity: 1; transform: scale(1) rotate(0deg); filter: brightness(1); }
}
@keyframes spookyShake {
  0%, 100% { transform: scale(1.05) translate(0, 0); }
  25% { transform: scale(1.08) translate(-2px, 1px); }
  50% { transform: scale(1.06) translate(2px, -1px); }
  75% { transform: scale(1.09) translate(-1px, -2px); }
}
.fat-fish-pop { animation: fatFishPop 0.52s cubic-bezier(0.22, 1.35, 0.36, 1) forwards; }
.fat-fish-wobble { animation: fatFishWobble 1.8s ease-in-out infinite; }
.spooky-pop { animation: spookyPop 0.42s cubic-bezier(0.16, 1.2, 0.3, 1) forwards; }
.spooky-shake { animation: spookyShake 0.45s ease-in-out infinite; }
</style>
