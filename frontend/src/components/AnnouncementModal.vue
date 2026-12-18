<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue';
import { Bell, AlertTriangle, Megaphone, X } from 'lucide-vue-next';
import { initSpookyAudioUnlock, playSpookySound, stopSpookyAudio } from '../utils/spookyAudio';

const props = defineProps({
  show: { type: Boolean, default: false },
  announcement: { type: Object, default: null },
  preview: { type: Boolean, default: false }
});

const emit = defineEmits(['close']);

const baseUrl = import.meta.env.BASE_URL;
const isPrank = computed(() => props.announcement?.level === 'prank');
const isSpooky = computed(() => (props.announcement?.image_key || '').startsWith('spooky-'));

const prankTheme = computed(() => {
  const key = props.announcement?.image_key || 'fat-fish';
  if (key === 'spooky-exorcist') {
    return {
      img: `${baseUrl}spooky-exorcist.png`,
      badge: '🩸 恶灵血口',
      badgeCls: 'bg-red-950/90 text-red-100',
      imgCls: 'spooky-creep',
      btnCls: 'bg-red-950/85 hover:bg-red-900 text-red-100',
      btnText: '关闭'
    };
  }
  if (key === 'spooky-nun') {
    return {
      img: `${baseUrl}spooky-nun.png`,
      badge: '⛪ 鬼修女',
      badgeCls: 'bg-zinc-950/90 text-slate-100',
      imgCls: 'spooky-creep',
      btnCls: 'bg-zinc-950/85 hover:bg-zinc-900 text-slate-100',
      btnText: '关闭'
    };
  }
  if (key === 'spooky-penny') {
    return {
      img: `${baseUrl}spooky-penny.png`,
      badge: '🤡 暗黑小丑',
      badgeCls: 'bg-red-950/90 text-red-100',
      imgCls: 'spooky-creep',
      btnCls: 'bg-red-950/85 hover:bg-red-900 text-red-100',
      btnText: '关闭'
    };
  }
  if (key === 'spooky-annabelle') {
    return {
      img: `${baseUrl}spooky-annabelle.png`,
      badge: '🎎 诡异娃娃',
      badgeCls: 'bg-zinc-950/90 text-slate-100',
      imgCls: 'spooky-creep',
      btnCls: 'bg-zinc-950/85 hover:bg-zinc-900 text-slate-100',
      btnText: '关闭'
    };
  }
  if (key === 'spooky-grudge') {
    return {
      img: `${baseUrl}spooky-grudge.png`,
      badge: '🖤 咒怨贴脸',
      badgeCls: 'bg-red-950/90 text-red-100',
      imgCls: 'spooky-creep',
      btnCls: 'bg-red-950/85 hover:bg-red-900 text-red-100',
      btnText: '关闭'
    };
  }
  if (key === 'spooky-peeker') {
    return {
      img: `${baseUrl}spooky-peeker.png`,
      badge: '🚪 门缝伪人',
      badgeCls: 'bg-red-950/90 text-red-100',
      imgCls: 'spooky-creep',
      btnCls: 'bg-red-950/85 hover:bg-red-900 text-red-100',
      btnText: '关闭'
    };
  }
  if (key === 'spooky-possessed') {
    return {
      img: `${baseUrl}spooky-possessed.png`,
      badge: '🩸 附身裂笑',
      badgeCls: 'bg-red-950/90 text-red-100',
      imgCls: 'spooky-creep',
      btnCls: 'bg-red-950/85 hover:bg-red-900 text-red-100',
      btnText: '关闭'
    };
  }
  if (key === 'spooky-cctv') {
    return {
      img: `${baseUrl}spooky-cctv.png`,
      badge: '📹 夜视监控',
      badgeCls: 'bg-emerald-950/90 text-emerald-100',
      imgCls: 'spooky-creep',
      btnCls: 'bg-emerald-950/85 hover:bg-emerald-900 text-emerald-100',
      btnText: '关闭'
    };
  }
  if (key === 'spooky-eyes') {
    return {
      img: `${baseUrl}spooky-eyes.png`,
      badge: '👁️ 桌底窥视 · 高能预警',
      badgeCls: 'bg-red-900/80 text-red-100 border border-red-500/40',
      imgCls: 'spooky-creep',
      btnCls: 'bg-red-950/85 hover:bg-red-900 text-red-100 border-red-500/40',
      btnText: '👁️ 别盯着我！关闭回去刷题'
    };
  }
  if (key === 'spooky-shadow') {
    return {
      img: `${baseUrl}spooky-shadow.png`,
      badge: '🎎 死寂人偶 · 高能预警',
      badgeCls: 'bg-zinc-900/80 text-slate-100 border border-slate-500/40',
      imgCls: 'spooky-creep',
      btnCls: 'bg-zinc-900/85 hover:bg-zinc-800 text-slate-100 border-slate-500/40',
      btnText: '🎎 快关掉！马上专心刷题'
    };
  }
  if (key === 'spooky-smile') {
    return {
      img: `${baseUrl}spooky-smile.png`,
      badge: '🤡 贴脸小丑 · 高能预警',
      badgeCls: 'bg-rose-950/80 text-rose-100 border border-rose-500/40',
      imgCls: 'spooky-creep',
      btnCls: 'bg-rose-950/85 hover:bg-rose-900 text-rose-100 border-rose-500/40',
      btnText: '😱 溜了溜了，回去认真刷题'
    };
  }
  if (key === 'spooky-ghost') {
    return {
      img: `${baseUrl}spooky-ghost.png`,
      badge: '👻 午夜鬼影 · 高能预警',
      badgeCls: 'bg-red-900/80 text-red-100 border border-red-500/40',
      imgCls: 'spooky-creep',
      btnCls: 'bg-red-950/85 hover:bg-red-900 text-red-100 border-red-500/40',
      btnText: '😱 吓一跳！赶紧回去刷题压压惊'
    };
  }
  if (key === 'anime-ninja') {
    return {
      img: `${baseUrl}anime-ninja.png`,
      badge: '⚡ 动漫忍者突脸',
      badgeCls: 'bg-rose-600 text-white',
      imgCls: 'fat-fish-wobble',
      btnCls: 'bg-linear-to-r from-rose-600 via-red-600 to-indigo-600 hover:from-rose-500 hover:to-indigo-500 text-white',
      btnText: '⚡ 写轮眼凝视：这就回去继续刷题！'
    };
  }
  return {
    img: `${baseUrl}fat-fish.png`,
    badge: '🐟 大肥鱼突脸警告',
    badgeCls: 'bg-sky-500 text-white',
    imgCls: 'fat-fish-wobble',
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

const showSpookyClose = ref(false);
let spookyCloseTimer = null;

const clearSpookyCloseTimer = () => {
  if (spookyCloseTimer) {
    clearTimeout(spookyCloseTimer);
    spookyCloseTimer = null;
  }
};

onMounted(() => {
  initSpookyAudioUnlock();
});

watch(
  () => [Boolean(props.show && props.announcement), props.announcement?.id, props.announcement?.image_key],
  ([active]) => {
    setPageLock(active);
    clearSpookyCloseTimer();
    if (active && isPrank.value && isSpooky.value) {
      showSpookyClose.value = false;
      playSpookySound(props.announcement?.image_key || 'spooky-ghost');
      spookyCloseTimer = setTimeout(() => {
        showSpookyClose.value = true;
      }, 1500);
    } else {
      showSpookyClose.value = true;
      stopSpookyAudio();
    }
  },
  { immediate: true }
);

onUnmounted(() => {
  setPageLock(false);
  clearSpookyCloseTimer();
  stopSpookyAudio();
});
</script>

<template>
  <Teleport to="body">
    <Transition name="ann-fade">
      <div
        v-if="show && announcement"
        role="dialog"
        aria-modal="true"
        class="fixed inset-0 z-[99999] flex items-center justify-center p-4 touch-none select-none"
        :class="isPrank && isSpooky ? 'bg-transparent' : 'bg-slate-950/80 backdrop-blur-sm'"
        @wheel.prevent
        @touchmove.self.prevent
      >
      <!-- 搞怪 / 动漫 / 恐怖：真·全屏占满屏幕（恐怖图瞬间突脸闪爆 + 1.5秒后弹出右上角 X） -->
      <div
        v-if="isPrank"
        class="fixed inset-0 w-screen h-screen overflow-hidden select-text bg-black"
        :class="isSpooky ? 'spooky-jumpscare' : 'fat-fish-pop'"
        @click.stop
      >
        <!-- 全屏铺满突脸大图 -->
        <img
          :src="prankTheme.img"
          alt="突脸图片"
          class="absolute inset-0 w-full h-full object-cover object-center"
          :class="isSpooky ? 'spooky-jolt' : prankTheme.imgCls"
        />

        <!-- 上下轻微暗角渐变（仅普通搞怪图显示，恐怖模式保留纯净满屏画面） -->
        <div
          v-if="!isSpooky"
          class="absolute inset-0 bg-linear-to-b from-black/65 via-transparent to-black/80 pointer-events-none"
        ></div>

        <!-- 右上角 X 快捷关闭按钮（恐怖模式 1.5 秒后才弹出） -->
        <Transition name="close-pop">
          <button
            v-if="!isSpooky || showSpookyClose"
            type="button"
            @click="emit('close')"
            title="关闭"
            aria-label="关闭弹窗"
            class="absolute top-4 right-4 sm:top-6 sm:right-6 z-20 w-11 h-11 rounded-full flex items-center justify-center shadow-2xl transition active:scale-90 cursor-pointer"
            :class="isSpooky ? 'bg-black/50 hover:bg-black/80 text-white/85 hover:text-white border border-white/25 backdrop-blur-xs' : 'bg-black/55 hover:bg-black/80 text-white/90 hover:text-white border border-white/30 backdrop-blur-md'"
          >
            <X class="w-5 h-5" />
          </button>
        </Transition>

        <!-- 顶部悬浮标题（恐怖模式彻底隐藏，零字迹） -->
        <div v-if="!isSpooky" class="relative z-10 pt-8 sm:pt-10 px-5 text-center space-y-2">
          <div class="flex items-center justify-center gap-2">
            <span class="px-3 py-1 text-xs font-extrabold rounded-full shadow-lg" :class="prankTheme.badgeCls">
              {{ prankTheme.badge }}
            </span>
            <span v-if="preview" class="px-2.5 py-1 text-[11px] font-bold rounded-full bg-black/60 text-white border border-white/20">
              预览模式
            </span>
          </div>
          <h3 class="text-2xl sm:text-3xl font-black text-white drop-shadow-[0_3px_12px_rgba(0,0,0,0.85)] tracking-tight">
            {{ announcement.title || '⚡ 突脸突击检查！' }}
          </h3>
        </div>

        <!-- 底部悬浮文案与关闭按钮（恐怖模式彻底隐藏，纯画面 + 右上角 X 关闭） -->
        <div v-if="!isSpooky" class="absolute bottom-5 sm:bottom-8 inset-x-0 z-10 px-5 flex flex-col items-center gap-2.5">
          <p
            v-if="announcement.content"
            class="max-w-md w-full text-center text-sm sm:text-base font-semibold text-white leading-relaxed whitespace-pre-wrap break-words bg-black/55 backdrop-blur-xs rounded-2xl px-4 py-2.5 border border-white/20 shadow-2xl max-h-28 overflow-y-auto overscroll-contain"
          >
            {{ announcement.content }}
          </p>
          <button
            type="button"
            @click="emit('close')"
            class="max-w-md w-full py-3 px-6 text-xs sm:text-sm font-extrabold rounded-2xl shadow-2xl active:scale-95 transition cursor-pointer border border-white/20"
            :class="prankTheme.btnCls"
          >
            {{ prankTheme.btnText }}
          </button>
        </div>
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
          <button
            type="button"
            @click="emit('close')"
            title="关闭"
            aria-label="关闭公告"
            class="w-8 h-8 rounded-lg bg-white/15 hover:bg-white/25 text-white flex items-center justify-center shrink-0 transition cursor-pointer"
          >
            <X class="w-4 h-4" />
          </button>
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
    </Transition>
  </Teleport>
</template>

<style scoped>
.ann-fade-leave-active {
  transition: opacity 0.22s ease;
}
.ann-fade-leave-to {
  opacity: 0;
}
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
.close-pop-enter-active {
  transition: opacity 0.22s ease, transform 0.22s cubic-bezier(0.22, 1.3, 0.36, 1);
}
.close-pop-enter-from {
  opacity: 0;
  transform: scale(0.6);
}
@keyframes spookyJumpscare {
  0% { opacity: 1; transform: scale(1.48); filter: brightness(2.5) contrast(1.55); }
  16% { opacity: 1; transform: scale(0.97) rotate(-2.4deg); filter: brightness(1.35) contrast(1.3); }
  32% { transform: scale(1.14) rotate(2.4deg); filter: brightness(0.9) contrast(1.25); }
  50% { transform: scale(1.02) rotate(-1.6deg); filter: brightness(1.2) contrast(1.2); }
  72% { transform: scale(1.07) rotate(1.1deg); filter: brightness(0.95) contrast(1.15); }
  100% { opacity: 1; transform: scale(1) rotate(0deg); filter: brightness(1) contrast(1.08); }
}
@keyframes spookyJolt {
  0%, 100% { transform: scale(1.04) translate(0, 0); filter: brightness(0.95) contrast(1.14); }
  20% { transform: scale(1.11) translate(-4px, 3px); filter: brightness(1.12) contrast(1.24); }
  45% { transform: scale(1.07) translate(4px, -3px); filter: brightness(0.9) contrast(1.16); }
  70% { transform: scale(1.13) translate(-3px, -2px); filter: brightness(1.08) contrast(1.22); }
}
.fat-fish-pop { animation: fatFishPop 0.52s cubic-bezier(0.22, 1.35, 0.36, 1) forwards; }
.fat-fish-wobble { animation: fatFishWobble 1.8s ease-in-out infinite; }
.spooky-jumpscare { animation: spookyJumpscare 0.36s cubic-bezier(0.12, 1, 0.28, 1) forwards; }
.spooky-jolt { animation: spookyJolt 0.55s ease-in-out infinite; }
</style>
