<script setup>
import { RotateCcw, X } from 'lucide-vue-next';

const props = defineProps({
  show: Boolean,
  title: {
    type: String,
    default: '确认操作'
  },
  message: {
    type: String,
    default: ''
  },
  confirmText: {
    type: String,
    default: '确认重置'
  },
  cancelText: {
    type: String,
    default: '取消'
  },
  loading: {
    type: Boolean,
    default: false
  }
});

const emit = defineEmits(['confirm', 'close']);
</script>

<template>
  <div
    v-if="show"
    class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-150"
    @click.self="!loading && emit('close')"
  >
    <div class="bg-white rounded-2xl max-w-md w-full p-5 sm:p-6 shadow-2xl border border-slate-200 relative">
      <button
        @click="!loading && emit('close')"
        class="absolute top-4 right-4 p-1.5 text-slate-400 hover:text-slate-600 rounded-full hover:bg-slate-100 transition cursor-pointer"
      >
        <X class="w-4 h-4" />
      </button>

      <div class="flex items-start gap-3.5 pr-6">
        <div class="p-2.5 rounded-xl bg-amber-50 text-amber-600 border border-amber-200 shrink-0">
          <RotateCcw class="w-5 h-5" />
        </div>
        <div>
          <h3 class="text-base font-bold text-slate-900 leading-snug">{{ title }}</h3>
          <p class="text-xs sm:text-sm text-slate-600 mt-2 leading-relaxed whitespace-pre-line">
            {{ message }}
          </p>
        </div>
      </div>

      <div class="mt-5 pt-3 border-t border-slate-100 flex items-center justify-end gap-2.5">
        <button
          @click="emit('close')"
          :disabled="loading"
          class="px-4 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs sm:text-sm font-medium transition cursor-pointer disabled:opacity-50"
        >
          {{ cancelText }}
        </button>
        <button
          @click="emit('confirm')"
          :disabled="loading"
          class="px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-700 active:bg-amber-800 text-white text-xs sm:text-sm font-bold shadow-xs transition flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
        >
          <span v-if="loading" class="inline-block w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin"></span>
          <span>{{ loading ? '正在重置...' : confirmText }}</span>
        </button>
      </div>
    </div>
  </div>
</template>
