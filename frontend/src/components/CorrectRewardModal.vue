<script setup>
import { watch, onUnmounted } from 'vue';
import { X, Sparkles, Flame, ArrowRight, BellOff } from 'lucide-vue-next';

const props = defineProps({
  show: { type: Boolean, default: false },
  reward: { type: Object, default: null },
  streak: { type: Number, default: 1 },
  hasNext: { type: Boolean, default: true }
});

const emit = defineEmits(['close', 'next', 'disable']);

const handleKey = (e) => {
  if (!props.show) return;
  if (e.key === 'Escape') {
    e.preventDefault();
    emit('close');
  } else if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault();
    if (props.hasNext) emit('next');
    else emit('close');
  }
};

watch(
  () => props.show,
  (visible) => {
    if (visible) {
      window.addEventListener('keydown', handleKey, true);
    } else {
      window.removeEventListener('keydown', handleKey, true);
    }
  },
  { immediate: true }
);

onUnmounted(() => {
  window.removeEventListener('keydown', handleKey, true);
});
</script>

<template>
  <Teleport to="body">
    <Transition name="reward-pop">
      <div
        v-if="show && reward"
        role="dialog"
        aria-modal="true"
        class="fixed inset-0 z-[9000] flex items-center justify-center p-4 bg-slate-950/55 backdrop-blur-xs"
        @click.self="emit('close')"
      >
        <div
          class="relative w-full max-w-[360px] rounded-3xl overflow-hidden bg-white dark:bg-slate-900 shadow-2xl border border-pink-200/80 dark:border-pink-900/50 reward-card-in"
          @click.stop
        >
          <!-- 顶部精美立绘海报区 -->
          <div class="relative w-full aspect-[4/4.6] bg-linear-to-b from-pink-50 to-rose-100 overflow-hidden">
            <img
              :src="reward.img"
              :alt="reward.name"
              class="w-full h-full object-cover object-top select-none"
            />
            <div class="absolute inset-x-0 bottom-0 h-28 bg-linear-to-t from-black/75 via-black/25 to-transparent pointer-events-none"></div>

            <!-- 左上角连胜 / 答对徽章 -->
            <div class="absolute top-3.5 left-3.5 flex items-center gap-1.5">
              <span class="px-3 py-1 rounded-full text-xs font-extrabold text-white bg-linear-to-r from-rose-500 to-pink-500 shadow-lg flex items-center gap-1">
                <Sparkles class="w-3.5 h-3.5" />
                <span>答对啦！</span>
              </span>
              <span
                v-if="streak >= 2"
                class="px-2.5 py-1 rounded-full text-xs font-extrabold text-amber-950 bg-amber-300/95 shadow-lg flex items-center gap-1"
              >
                <Flame class="w-3.5 h-3.5 text-orange-600" />
                <span>{{ streak }} 连胜</span>
              </span>
            </div>

            <!-- 右上角关闭按钮 -->
            <button
              type="button"
              @click="emit('close')"
              aria-label="关闭奖励弹窗"
              class="absolute top-3.5 right-3.5 w-8 h-8 rounded-full bg-black/45 hover:bg-black/70 text-white backdrop-blur-xs flex items-center justify-center transition active:scale-90 cursor-pointer"
            >
              <X class="w-4 h-4" />
            </button>

            <!-- 底部角色名与夸夸台词 -->
            <div class="absolute inset-x-0 bottom-0 p-4 text-white">
              <div class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold bg-white/20 backdrop-blur-xs border border-white/25 mb-1.5">
                <span>🌸 {{ reward.name }}</span>
              </div>
              <p class="text-sm sm:text-[15px] font-bold leading-snug drop-shadow-[0_2px_8px_rgba(0,0,0,0.7)]">
                {{ reward.quote }}
              </p>
            </div>
          </div>

          <!-- 底部操作区 -->
          <div class="p-3.5 bg-linear-to-b from-white to-rose-50/50 dark:from-slate-900 dark:to-slate-900 space-y-2.5">
            <div class="flex items-center gap-2">
              <button
                type="button"
                @click="emit('close')"
                class="px-3.5 py-2.5 text-xs font-semibold text-slate-600 dark:text-slate-300 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 rounded-xl transition cursor-pointer"
              >
                看解析
              </button>
              <button
                type="button"
                @click="hasNext ? emit('next') : emit('close')"
                class="flex-1 py-2.5 px-4 text-xs sm:text-sm font-extrabold text-white bg-linear-to-r from-rose-500 via-pink-500 to-fuchsia-500 hover:from-rose-600 hover:to-fuchsia-600 rounded-xl shadow-md shadow-pink-500/20 flex items-center justify-center gap-1.5 active:scale-[0.98] transition cursor-pointer"
              >
                <span>{{ hasNext ? '继续下一题 ✨' : '太棒啦 ✨' }}</span>
                <ArrowRight v-if="hasNext" class="w-4 h-4" />
              </button>
            </div>

            <div class="flex items-center justify-between text-[11px] text-slate-400 px-1">
              <span>按 Enter 快捷下一题 · Esc 关闭</span>
              <button
                type="button"
                @click="emit('disable')"
                class="flex items-center gap-1 text-slate-400 hover:text-rose-500 transition cursor-pointer"
              >
                <BellOff class="w-3 h-3" />
                <span>关闭奖励</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.reward-pop-enter-active {
  transition: opacity 0.2s ease;
}
.reward-pop-leave-active {
  transition: opacity 0.18s ease;
}
.reward-pop-enter-from,
.reward-pop-leave-to {
  opacity: 0;
}
@keyframes rewardCardIn {
  0% { opacity: 0; transform: scale(0.86) translateY(18px); }
  70% { opacity: 1; transform: scale(1.02) translateY(-2px); }
  100% { opacity: 1; transform: scale(1) translateY(0); }
}
.reward-card-in {
  animation: rewardCardIn 0.34s cubic-bezier(0.22, 1.3, 0.36, 1) forwards;
}
</style>
