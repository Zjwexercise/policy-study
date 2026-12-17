<script setup>
import { ref, onMounted, onUnmounted } from 'vue';
import { api } from '../api';
import { Trophy, RefreshCw, Flame, Target, Clock } from 'lucide-vue-next';

const sortBy = ref('answered'); // 'answered' | 'accuracy' | 'study_time'
const loading = ref(false);
const data = ref(null);

const tabs = [
  { id: 'answered', label: '刷题量榜', icon: Flame },
  { id: 'accuracy', label: '正确率榜', icon: Target },
  { id: 'study_time', label: '专注时长榜', icon: Clock }
];

const loadLeaderboard = async (mode = sortBy.value) => {
  sortBy.value = mode;
  loading.value = true;
  try {
    data.value = await api.getLeaderboard(mode);
  } catch (e) {
    console.warn('加载排行榜失败:', e);
  } finally {
    loading.value = false;
  }
};

const formatDuration = (sec) => {
  const s = Number(sec || 0);
  if (s <= 0) return '0 分钟';
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} 分钟`;
  const h = Math.floor(m / 60);
  const rem = m % 60;
  return rem > 0 ? `${h}h ${rem}m` : `${h} 小时`;
};

const rankBadge = (rank) => {
  if (rank === 1) return { text: '🥇', cls: 'bg-amber-100 text-amber-800 border-amber-300' };
  if (rank === 2) return { text: '🥈', cls: 'bg-slate-200 text-slate-700 border-slate-300' };
  if (rank === 3) return { text: '🥉', cls: 'bg-orange-100 text-orange-800 border-orange-300' };
  return { text: `#${rank}`, cls: 'bg-slate-50 text-slate-500 border-slate-200' };
};

const handleSynced = () => loadLeaderboard(sortBy.value);

onMounted(() => {
  loadLeaderboard();
  window.addEventListener('policy-data-synced', handleSynced);
});
onUnmounted(() => {
  window.removeEventListener('policy-data-synced', handleSynced);
});
</script>

<template>
  <div class="bg-white rounded-2xl p-4 sm:p-5 border border-slate-200 shadow-2xs space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2.5">
        <div class="p-2 bg-amber-50 text-amber-600 rounded-xl border border-amber-200/70">
          <Trophy class="w-5 h-5" />
        </div>
        <div>
          <h3 class="text-sm sm:text-base font-bold text-slate-800 flex items-center gap-2">
            <span>全站考研政治排行榜</span>
            <span v-if="data && !data.offline" class="text-[11px] font-medium px-2 py-0.5 rounded-full bg-slate-100 text-slate-500">
              共 {{ data.total_participants }} 人上榜
            </span>
          </h3>
          <p class="text-[11px] text-slate-500">
            实时同步全站同学进度 · 正确率榜优先统计已刷满 20 题的同学
          </p>
        </div>
      </div>

      <div class="flex items-center gap-2">
        <span
          v-if="data?.my_rank"
          class="px-2.5 py-1 rounded-xl bg-rose-50 text-rose-700 border border-rose-200 text-xs font-bold"
        >
          我的排名：第 {{ data.my_rank.rank }} 名
        </span>
        <button
          type="button"
          @click="loadLeaderboard(sortBy)"
          :disabled="loading"
          class="p-2 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl transition cursor-pointer disabled:opacity-40"
          title="刷新排行榜"
        >
          <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': loading }" />
        </button>
      </div>
    </div>

    <!-- 排序切换 -->
    <div class="flex flex-wrap gap-2">
      <button
        v-for="t in tabs"
        :key="t.id"
        type="button"
        @click="loadLeaderboard(t.id)"
        class="px-3 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 border transition cursor-pointer"
        :class="sortBy === t.id
          ? 'bg-amber-50 text-amber-800 border-amber-300 shadow-2xs'
          : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'"
      >
        <component :is="t.icon" class="w-3.5 h-3.5" />
        <span>{{ t.label }}</span>
      </button>
    </div>

    <div v-if="loading && !data" class="py-8 text-center text-xs text-slate-400">
      正在加载排行榜...
    </div>

    <div v-else-if="data?.offline" class="py-6 text-center text-xs text-slate-400 bg-slate-50 rounded-xl border border-slate-100">
      当前为纯离线模式，连接服务器后即可查看全站实时排行榜。
    </div>

    <div v-else-if="data?.items?.length" class="divide-y divide-slate-100 border border-slate-100 rounded-xl overflow-hidden">
      <div
        v-for="item in data.items"
        :key="item.user_id"
        class="px-3.5 py-3 flex items-center justify-between gap-3 transition"
        :class="item.is_me ? 'bg-rose-50/70' : 'bg-white hover:bg-slate-50/70'"
      >
        <div class="flex items-center gap-3 min-w-0">
          <span
            class="w-8 h-8 rounded-xl border text-xs font-bold flex items-center justify-center shrink-0"
            :class="rankBadge(item.rank).cls"
          >
            {{ rankBadge(item.rank).text }}
          </span>

          <div class="relative shrink-0">
            <div
              class="w-8 h-8 rounded-full flex items-center justify-center font-bold text-xs text-white"
              :class="item.rank === 1 ? 'bg-amber-500' : item.rank === 2 ? 'bg-slate-500' : item.rank === 3 ? 'bg-orange-500' : 'bg-indigo-500'"
            >
              {{ item.avatar_char }}
            </div>
            <span
              v-if="item.is_online"
              class="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-emerald-500 ring-2 ring-white"
              title="当前在线"
            ></span>
          </div>

          <div class="min-w-0">
            <div class="flex items-center gap-1.5">
              <span class="font-bold text-xs sm:text-sm text-slate-800 truncate">{{ item.display_name }}</span>
              <span v-if="item.is_me" class="px-1.5 py-0.5 text-[10px] font-bold bg-rose-100 text-rose-700 rounded">我</span>
              <span v-if="item.is_online" class="text-[10px] text-emerald-600 font-medium">在线</span>
            </div>
            <div class="text-[11px] text-slate-400">
              答对 {{ item.correct_count }} / {{ item.answered_count }} 题 · 专注 {{ formatDuration(item.study_seconds) }}
            </div>
          </div>
        </div>

        <div class="text-right shrink-0">
          <template v-if="sortBy === 'answered'">
            <div class="text-sm sm:text-base font-extrabold text-slate-800 font-mono">{{ item.answered_count }} <span class="text-[11px] font-normal text-slate-400">题</span></div>
            <div class="text-[11px] font-mono" :class="item.accuracy >= 70 ? 'text-emerald-600' : 'text-slate-500'">正确率 {{ item.accuracy }}%</div>
          </template>
          <template v-else-if="sortBy === 'accuracy'">
            <div class="text-sm sm:text-base font-extrabold font-mono" :class="item.accuracy >= 70 ? 'text-emerald-600' : 'text-rose-600'">{{ item.accuracy }}%</div>
            <div class="text-[11px] text-slate-400 font-mono">已刷 {{ item.answered_count }} 题</div>
          </template>
          <template v-else>
            <div class="text-sm sm:text-base font-extrabold text-indigo-700 font-mono">{{ formatDuration(item.study_seconds) }}</div>
            <div class="text-[11px] text-slate-400 font-mono">已刷 {{ item.answered_count }} 题</div>
          </template>
        </div>
      </div>
    </div>

    <div v-else class="py-8 text-center text-xs text-slate-400">
      暂无上榜数据，快去刷几道题抢占榜首吧！
    </div>
  </div>
</template>
