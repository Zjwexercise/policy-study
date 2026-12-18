<script setup>
import { watch, onUnmounted } from 'vue';
import { X, Sparkles, Flame, ArrowRight } from 'lucide-vue-next';

const props = defineProps({
  show: { type: Boolean, default: false },
  reward: { type: Object, default: null },
  streak: { type: Number, default: 1 },
  hasNext: { type: Boolean, default: true }
});

const emit = defineEmits(['close', 'next']);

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
          class="relative w-[94vw] max-w-[660px] h-[88vh] max-h-[860px] rounded-3xl overflow-hidden bg-slate-950 shadow-2xl border border-pink-300/40 reward-card-in"
          @click.stop
        >
          <!-- 满屏沉浸大立绘（占满整张超大海报弹窗） -->
          <img
            :src="reward.img"
            :alt="reward.name"
            class="absolute inset-0 w-full h-full object-cover object-top select-none"
          />

          <!-- 底部柔和渐变，保证台词与悬浮按钮清晰可读 -->
          <div class="absolute inset-x-0 bottom-0 h-56 bg-linear-to-t from-black/85 via-black/40 to-transparent pointer-events-none"></div>

          <!-- 左上角连胜 / 答对徽章 -->
          <div class="absolute top-4 left-4 z-10 flex items-center gap-2">
            <span class="px-3.5 py-1.5 rounded-full text-xs sm:text-sm font-extrabold text-white bg-linear-to-r from-rose-500 to-pink-500 shadow-lg flex items-center gap-1.5">
              <Sparkles class="w-4 h-4" />
              <span>答对啦！</span>
            </span>
            <span
              v-if="streak >= 2"
              class="px-3 py-1.5 rounded-full text-xs sm:text-sm font-extrabold text-amber-950 bg-amber-300/95 shadow-lg flex items-center gap-1"
            >
              <Flame class="w-4 h-4 text-orange-600" />
              <span>{{ streak }} 连胜</span>
            </span>
          </div>

          <!-- 右上角关闭按钮 -->
          <button
            type="button"
            @click="emit('close')"
            aria-label="关闭奖励弹窗"
            class="absolute top-4 right-4 z-10 w-10 h-10 rounded-full bg-black/45 hover:bg-black/75 text-white border border-white/25 backdrop-blur-md flex items-center justify-center transition active:scale-90 cursor-pointer shadow-lg"
          >
            <X class="w-5 h-5" />
          </button>

          <!-- 底部悬浮角色台词 + 磨砂操作栏 -->
          <div class="absolute inset-x-0 bottom-0 z-10 p-4 sm:p-5 space-y-3 text-white">
            <div>
              <div class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-white/20 backdrop-blur-md border border-white/25 mb-1.5">
                <span>🌸 {{ reward.name }}</span>
              </div>
              <p class="text-base sm:text-lg font-extrabold leading-snug drop-shadow-[0_2px_10px_rgba(0,0,0,0.85)]">
                {{ reward.quote }}
              </p>
            </div>

            <div class="flex items-center gap-2.5">
              <button
                type="button"
                @click="emit('close')"
                class="px-4 py-3 text-xs sm:text-sm font-bold text-white bg-white/15 hover:bg-white/25 border border-white/25 backdrop-blur-md rounded-2xl transition cursor-pointer"
              >
                看解析
              </button>
              <button
                type="button"
                @click="hasNext ? emit('next') : emit('close')"
                class="flex-1 py-3 px-5 text-sm sm:text-base font-extrabold text-white bg-linear-to-r from-rose-500 via-pink-500 to-fuchsia-500 hover:from-rose-400 hover:to-fuchsia-400 rounded-2xl shadow-xl shadow-pink-500/30 flex items-center justify-center gap-1.5 active:scale-[0.98] transition cursor-pointer"
              >
                <span>{{ hasNext ? '继续下一题 ✨' : '太棒啦 ✨' }}</span>
                <ArrowRight v-if="hasNext" class="w-4 h-4" />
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
