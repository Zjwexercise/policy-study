<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { api } from '../api';
import { Activity, RefreshCw, Search } from 'lucide-vue-next';
const data = ref(null);
const error = ref('');
const busy = ref(false);
const autoRefresh = ref(true);
const ipInput = ref('');
const appliedIp = ref('');
const tab = ref('sessions');
const visitorType = ref('all');
const hideUnknownIps = ref(true);
const actionMsg = ref('');
const kickingIp = ref('');
let timer;
let controller;
let stopped = false;
const overview = computed(() => data.value?.overview || {});
const filteredIpActivity = computed(() => {
  const list = data.value?.ip_activity || [];
  if (!hideUnknownIps.value) return list;
  return list.filter(item => item.guest_sessions > 0 || item.account_sessions > 0 || item.page_views > 0 || item.is_banned);
});
const metrics = [ ['online_sessions','在线会话'], ['today_sessions','今日访问会话'], ['today_ips','今日独立IP'], ['today_page_views','今日页面浏览'], ['today_requests','今日服务请求'], ['today_errors','今日错误响应'] ];
const formatTime = value => value ? new Date(value * 1000).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) : '—';
const formatRemain = sec => {
  const s = Math.max(0, Number(sec || 0));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return m > 0 ? `${m}分${r}秒` : `${r}秒`;
};
async function kickTargetIp(ip) {
  const target = (ip || '').trim();
  if (!target || kickingIp.value) return;
  kickingIp.value = target;
  actionMsg.value = '';
  error.value = '';
  try {
    const res = await api.kickIp(target, 300);
    actionMsg.value = res.message || `已强制下线 ${target}（5分钟）`;
    await refresh();
  } catch (e) {
    error.value = e.message || '强制下线失败';
  } finally {
    kickingIp.value = '';
  }
}
async function unbanTargetIp(ip) {
  const target = (ip || '').trim();
  if (!target || kickingIp.value) return;
  kickingIp.value = target;
  actionMsg.value = '';
  error.value = '';
  try {
    const res = await api.unbanIp(target);
    actionMsg.value = res.message || `已解除 ${target} 限制`;
    await refresh();
  } catch (e) {
    error.value = e.message || '解除失败';
  } finally {
    kickingIp.value = '';
  }
}
async function refresh() {
  if (busy.value || stopped) return;
  busy.value = true;
  controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10000);
  try {
    const response = await api.getTraffic(appliedIp.value, controller.signal, visitorType.value);
    if (!stopped) { data.value = response; error.value = ''; }
  } catch (e) {
    if (!stopped) {
      error.value = e.name === 'AbortError' ? '访问统计请求超时，请重试。' : e.message;
      if ([401,403].includes(e.status)) { data.value = null; autoRefresh.value = false; }
    }
  } finally { clearTimeout(timeout); busy.value = false; }
}
function chooseVisitors(kind) { if (busy.value) return; visitorType.value = kind; refresh(); }
function search() { if (busy.value) return; appliedIp.value = ipInput.value.trim(); refresh(); }
function clearFilter() { if (busy.value) return; ipInput.value = ''; appliedIp.value = ''; refresh(); }
function visibilityChanged() { if (autoRefresh.value && document.visibilityState === 'visible') refresh(); }
onMounted(() => {
  refresh();
  timer = setInterval(() => { if (autoRefresh.value && document.visibilityState === 'visible') refresh(); }, 5000);
  document.addEventListener('visibilitychange', visibilityChanged);
});
onUnmounted(() => { stopped = true; clearInterval(timer); controller?.abort(); document.removeEventListener('visibilitychange', visibilityChanged); });
</script>

<template>
  <section class="bg-white rounded-2xl border border-slate-200 shadow-sm p-4 sm:p-5 space-y-4" aria-label="网站访问监控">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div><h2 class="text-lg font-bold text-slate-800 flex items-center gap-2"><Activity class="w-5 h-5 text-rose-600" />网站访问监控</h2><p class="text-xs text-slate-500 mt-1">仅管理员可见 · 默认展示全部在线会话（含已登录账号与手机动态IP识别） · 可一键强制下线</p></div>
      <div class="flex items-center gap-3 text-xs text-slate-600"><label class="flex items-center gap-1.5"><input type="checkbox" v-model="autoRefresh">每5秒刷新</label><button @click="refresh" :disabled="busy" aria-label="刷新访问统计" class="p-2 bg-slate-100 rounded-lg cursor-pointer disabled:opacity-40"><RefreshCw class="w-4 h-4" :class="{ 'animate-spin': busy }" /></button></div>
    </div>
    <p v-if="error" role="alert" class="p-3 rounded-xl bg-rose-50 text-rose-700 text-sm">{{ error }}</p>
    <p v-if="actionMsg" class="p-3 rounded-xl bg-emerald-50 text-emerald-700 text-xs">{{ actionMsg }}</p>
    <div v-if="data?.active_bans?.length" class="p-3 rounded-xl bg-amber-50 border border-amber-200 space-y-2">
      <p class="text-xs font-semibold text-amber-900">当前已强制下线 / 临时屏蔽中的 IP（对方页面仅显示“服务器异常”）：</p>
      <div class="flex flex-wrap gap-2">
        <span v-for="ban in data.active_bans" :key="ban.ip" class="inline-flex items-center gap-2 px-2.5 py-1 bg-white border border-amber-200 rounded-lg text-xs text-slate-700">
          <span class="font-mono font-semibold">{{ ban.ip }}</span>
          <span class="text-amber-700">剩余 {{ formatRemain(ban.remaining_seconds) }}</span>
          <button type="button" @click="unbanTargetIp(ban.ip)" :disabled="kickingIp === ban.ip" class="text-rose-600 hover:underline font-semibold cursor-pointer disabled:opacity-40">解除</button>
        </span>
      </div>
    </div>
    <form @submit.prevent="search" class="flex flex-wrap gap-2 items-center">
      <input v-model="ipInput" aria-label="筛选访问IP" placeholder="输入完整IPv4或IPv6地址" class="border border-slate-200 rounded-xl px-3 py-2 text-sm flex-1 min-w-0">
      <button type="submit" :disabled="busy" class="px-3 py-2 bg-slate-900 text-white rounded-xl text-xs cursor-pointer disabled:opacity-40"><Search class="inline w-3.5 h-3.5" /> 按IP筛选</button>
      <button v-if="ipInput.trim()" type="button" @click="kickTargetIp(ipInput)" :disabled="!!kickingIp" class="px-3 py-2 bg-rose-600 hover:bg-rose-700 text-white rounded-xl text-xs font-medium cursor-pointer disabled:opacity-40">强制下线 (5分钟)</button>
      <button v-if="appliedIp" type="button" @click="clearFilter" :disabled="busy" class="text-xs underline text-slate-500 cursor-pointer">查看全部</button>
    </form>
    <p v-if="appliedIp" class="text-xs text-slate-500">当前统计范围：{{ appliedIp }}</p>
    <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
      <div v-for="[key,label] in metrics" :key="key" class="p-3 rounded-xl bg-slate-50 border border-slate-100"><p class="text-[11px] text-slate-500">{{ label }}</p><p class="text-xl font-bold text-slate-800 mt-1">{{ data ? overview[key] : '—' }}</p></div>
    </div>
    <div class="flex flex-wrap gap-3 text-xs text-slate-600"><span>今日游客会话 <strong class="text-rose-600">{{ overview.today_guest_sessions ?? '—' }}</strong></span><span>在线游客会话 <strong class="text-emerald-700">{{ overview.online_guest_sessions ?? '—' }}</strong></span><span>今日请求来源IP（含未上报页面状态的访问） <strong>{{ overview.today_request_ips ?? '—' }}</strong></span></div>
    <p class="text-xs text-slate-500 leading-relaxed">在线表示最近60秒仍有可见页面心跳；心跳约每15秒一次。会话和IP均不等于人数，共享网络可能共用IP。今日按北京时间计算，心跳和监控轮询不计入服务请求数。</p>
    <div v-if="data?.top_pages?.length" class="flex flex-wrap gap-2 text-xs text-slate-600"><span class="font-semibold">今日页面：</span><span v-for="page in data.top_pages" :key="page.page" class="bg-slate-100 px-2 py-1 rounded-lg">{{ page.name }} {{ page.views }}</span></div>
    <div class="flex flex-wrap gap-2 text-xs"><button @click="tab = 'sessions'" :aria-pressed="tab === 'sessions'" class="px-3 py-2 rounded-xl cursor-pointer" :class="tab === 'sessions' ? 'bg-rose-50 text-rose-700 font-bold' : 'text-slate-500'">页面会话（最近100条）</button><button @click="tab = 'ips'" :aria-pressed="tab === 'ips'" class="px-3 py-2 rounded-xl cursor-pointer" :class="tab === 'ips' ? 'bg-rose-50 text-rose-700 font-bold' : 'text-slate-500'">所有来源IP（最近7天）</button><button @click="tab = 'requests'" :aria-pressed="tab === 'requests'" class="px-3 py-2 rounded-xl cursor-pointer" :class="tab === 'requests' ? 'bg-rose-50 text-rose-700 font-bold' : 'text-slate-500'">请求明细（最近100条）</button></div>
    <div v-if="tab === 'sessions'" class="flex flex-wrap gap-2 text-xs"><button v-for="item in [{id:'all',label:'全部会话'},{id:'account',label:'已登录用户'},{id:'guest',label:'仅游客'}]" :key="item.id" @click="chooseVisitors(item.id)" :disabled="busy" :aria-pressed="visitorType === item.id" class="px-3 py-1.5 border rounded-lg cursor-pointer disabled:opacity-40" :class="visitorType === item.id ? 'border-rose-400 text-rose-700 bg-rose-50' : 'border-slate-200 text-slate-500'">{{ item.label }}</button></div>
    <div v-if="tab === 'ips'" class="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
      <span>手机流量切换运营商会自动分配不同 IP，已登录访问会在“识别情况”标出；未知纯请求多为公网扫描器。</span>
      <label class="flex items-center gap-1.5 text-slate-700 font-medium cursor-pointer select-none"><input type="checkbox" v-model="hideUnknownIps">隐藏无页面会话的未知扫描IP</label>
    </div>
    <div class="overflow-x-auto max-h-[460px] overflow-y-auto border border-slate-100 rounded-xl">
      <table v-if="tab === 'sessions'" class="w-full text-xs text-left whitespace-nowrap">
        <thead class="bg-slate-50 text-slate-500 sticky top-0"><tr><th class="p-3">状态</th><th class="p-3">访问IP</th><th class="p-3">账号 / 访客</th><th class="p-3">最近页面</th><th class="p-3">浏览器 / 设备</th><th class="p-3">最近活动（北京时间）</th><th class="p-3">首次活动</th><th class="p-3">操作</th></tr></thead>
        <tbody class="text-slate-700"><tr v-for="session in data?.sessions || []" :key="session.visitor" class="border-t border-slate-100"><td class="p-3"><span :class="session.is_banned ? 'text-rose-600 font-semibold' : session.online ? 'text-emerald-700' : 'text-slate-400'">{{ session.is_banned ? '● 已限制' : session.online ? '● 在线' : session.visible ? '超时/离开' : '页面在后台' }}</span></td><td class="p-3 font-mono">{{ session.ip }} <span v-if="data?.current_admin_ip && session.ip === data.current_admin_ip" class="font-sans text-[10px] px-1.5 py-0.5 bg-amber-100 text-amber-800 rounded font-bold">本机</span></td><td class="p-3">{{ session.authenticated ? (session.username ? `${session.nickname || session.username}（${session.username}）` : '原登录账号已移除') : `游客 ${session.visitor}` }}</td><td class="p-3">{{ session.page_name }}</td><td class="p-3">{{ session.browser }} / {{ session.device }}</td><td class="p-3">{{ formatTime(session.last_seen) }}</td><td class="p-3">{{ formatTime(session.first_seen) }}</td><td class="p-3"><button v-if="session.is_banned" type="button" @click="unbanTargetIp(session.ip)" :disabled="kickingIp === session.ip" class="px-2 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium cursor-pointer disabled:opacity-40">解除</button><button v-else-if="data?.current_admin_ip && session.ip === data.current_admin_ip" type="button" disabled class="px-2 py-1 rounded-lg bg-slate-50 text-slate-400 text-[11px]">当前本机</button><button v-else type="button" @click="kickTargetIp(session.ip)" :disabled="kickingIp === session.ip" class="px-2 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 font-medium cursor-pointer disabled:opacity-40">强制下线 (5分钟)</button></td></tr><tr v-if="data && !data.sessions.length"><td colspan="8" class="p-6 text-center text-slate-400">{{ visitorType === 'guest' ? '暂无游客页面会话；可切换“所有来源IP”查看未上报在线状态的访问。' : '当前筛选下暂无会话。' }}</td></tr></tbody>
      </table>
      <table v-else-if="tab === 'ips'" class="w-full text-xs text-left whitespace-nowrap">
        <thead class="bg-slate-50 text-slate-500 sticky top-0"><tr><th class="p-3">来源IP</th><th class="p-3">识别情况</th><th class="p-3">游客 / 登录会话</th><th class="p-3">页面浏览</th><th class="p-3">服务请求</th><th class="p-3">最近活动（北京时间）</th><th class="p-3">首次记录</th><th class="p-3">操作</th></tr></thead>
        <tbody class="text-slate-700"><tr v-for="item in filteredIpActivity" :key="item.ip" class="border-t border-slate-100"><td class="p-3 font-mono">{{ item.ip }} <span v-if="data?.current_admin_ip && item.ip === data.current_admin_ip" class="font-sans text-[10px] px-1.5 py-0.5 bg-amber-100 text-amber-800 rounded font-bold">本机</span></td><td class="p-3">{{ item.source_type }}</td><td class="p-3">{{ item.guest_sessions }} / {{ item.account_sessions }}</td><td class="p-3">{{ item.page_views }}</td><td class="p-3">{{ item.requests }}</td><td class="p-3">{{ formatTime(item.last_seen) }}</td><td class="p-3">{{ formatTime(item.first_seen) }}</td><td class="p-3"><button v-if="item.is_banned" type="button" @click="unbanTargetIp(item.ip)" :disabled="kickingIp === item.ip" class="px-2 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium cursor-pointer disabled:opacity-40">解除</button><button v-else-if="data?.current_admin_ip && item.ip === data.current_admin_ip" type="button" disabled class="px-2 py-1 rounded-lg bg-slate-50 text-slate-400 text-[11px]">当前本机</button><button v-else type="button" @click="kickTargetIp(item.ip)" :disabled="kickingIp === item.ip" class="px-2 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 font-medium cursor-pointer disabled:opacity-40">强制下线 (5分钟)</button></td></tr><tr v-if="data && !filteredIpActivity.length"><td colspan="8" class="p-6 text-center text-slate-400">当前筛选下暂无来源IP记录（可取消勾选“隐藏未知扫描IP”查看全部）。</td></tr></tbody>
      </table>
      <table v-else class="w-full text-xs text-left whitespace-nowrap">
        <thead class="bg-slate-50 text-slate-500 sticky top-0"><tr><th class="p-3">时间（北京时间）</th><th class="p-3">IP</th><th class="p-3">方法</th><th class="p-3">请求路径</th><th class="p-3">状态</th><th class="p-3">耗时</th></tr></thead>
        <tbody class="text-slate-700"><tr v-for="(request,index) in data?.requests || []" :key="`${request.created_at}-${index}`" class="border-t border-slate-100"><td class="p-3">{{ formatTime(request.created_at) }}</td><td class="p-3 font-mono">{{ request.ip }}</td><td class="p-3">{{ request.method }}</td><td class="p-3 max-w-sm truncate" :title="request.path">{{ request.path }}</td><td class="p-3" :class="request.status >= 400 ? 'text-rose-600' : 'text-emerald-700'">{{ request.status }}</td><td class="p-3">{{ request.duration_ms }}ms</td></tr><tr v-if="data && !data.requests.length"><td colspan="6" class="p-6 text-center text-slate-400">暂无请求记录。</td></tr></tbody>
      </table>
    </div>
    <div class="flex flex-wrap justify-between gap-2 text-[11px] text-slate-400"><span>请求明细保留7天，页面与会话保留30天；浏览器类型根据请求头识别。</span><span v-if="data">更新于 {{ formatTime(data.generated_at) }}</span></div>
  </section>
</template>
