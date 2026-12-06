import { ref } from 'vue';
import { localStore, purgeWorkbookKeysFromMap } from './localStore';

// 永久免费免开机公网云端数据库 (24小时全天候在线，手机4G/5G、自习室、电脑关机均可秒级直连)
const CLOUD_BUCKET = 'GoHbGrRznWpJGpLFkLSwRZ';
const CLOUD_BASE_URL = `https://kvdb.io/${CLOUD_BUCKET}`;

const TOKEN_KEY = 'policy_auth_token';
const USER_KEY = 'policy_auth_user';
const PWD_KEY = 'policy_auth_pwd';
const SALT_KEY = 'policy_auth_salt';
const REMEMBER_KEY = 'policy_auth_remember';

function readAuthStorage(key) {
  try {
    return sessionStorage.getItem(key) || localStorage.getItem(key) || '';
  } catch (e) {
    return '';
  }
}

function isAuthPersisted() {
  try {
    return localStorage.getItem(REMEMBER_KEY) === '1' && (!!localStorage.getItem(TOKEN_KEY) || !!localStorage.getItem(USER_KEY));
  } catch (e) {
    return false;
  }
}

function writeAuthStorage(key, value, rememberMe = true) {
  try {
    if (rememberMe) {
      sessionStorage.removeItem(key);
      localStorage.setItem(key, value);
    } else {
      localStorage.removeItem(key);
      sessionStorage.setItem(key, value);
    }
  } catch (e) {}
}

function clearAuthStorage() {
  for (const key of [TOKEN_KEY, USER_KEY, PWD_KEY, SALT_KEY]) {
    try { localStorage.removeItem(key); } catch (e) {}
    try { sessionStorage.removeItem(key); } catch (e) {}
  }
  try { localStorage.removeItem(REMEMBER_KEY); } catch (e) {}
}

// 认证状态与云端同步响应式对象（未登录默认处于访客模式，绝不自动登录他人账号）
const currentUser = ref(null);
const authToken = ref(readAuthStorage(TOKEN_KEY));
const customServerUrl = ref(localStorage.getItem('policy_custom_server_url') || '');
const syncStatus = ref('idle'); // 'idle' | 'syncing' | 'synced' | 'error'
const lastSyncTime = ref(localStorage.getItem('policy_last_sync_time') || '');
const syncError = ref('');

// 清理 URL 中残留的敏感认证查询参数，严禁通过 URL 参数免密登录
if (typeof window !== 'undefined' && window.location && window.location.search) {
  try {
    const sp = new URLSearchParams(window.location.search);
    if (sp.has('u') || sp.has('t')) {
      sp.delete('u');
      sp.delete('t');
      const nextSearch = sp.toString();
      const cleanUrl = `${window.location.pathname}${nextSearch ? '?' + nextSearch : ''}${window.location.hash || ''}`;
      window.history.replaceState({}, '', cleanUrl);
    }
  } catch (e) {}
}

// 仅从合法持久/会话缓存恢复已认证用户，绝不硬编码提权或默认登录特定账号
try {
  const cachedUser = readAuthStorage(USER_KEY);
  if (cachedUser) {
    const parsed = JSON.parse(cachedUser);
    const hasBackendToken = !!readAuthStorage(TOKEN_KEY);
    const hasOfflineCred = !!readAuthStorage(PWD_KEY);
    if (parsed && parsed.username && (hasBackendToken || hasOfflineCred)) {
      currentUser.value = {
        id: parsed.id,
        username: parsed.username,
        phone: parsed.phone || '',
        nickname: parsed.nickname || parsed.username,
        role: parsed.role || 'user'
      };
    } else {
      clearAuthStorage();
    }
  }
} catch (e) {
  clearAuthStorage();
  currentUser.value = null;
}

// 全平台 100% 兼容的纯 JavaScript SHA-256 实现
// 解决在普通 HTTP 环境 (如直接使用 IP 访问 http://47.93.172.13:8000、手机浏览器或局域网访问) 下
// window.crypto.subtle 为 undefined 导致 "Cannot read properties of undefined (reading 'digest')" 的致命报错
function pureJsSha256(ascii) {
  function rightRotate(value, amount) {
    return (value >>> amount) | (value << (32 - amount));
  }
  var mathPow = Math.pow;
  var maxWord = mathPow(2, 32);
  var lengthProperty = 'length';
  var i, j;
  var result = '';

  var words = [];
  var hash = [];
  var k = [];
  var primeCounter = 0;

  var isComposite = {};
  for (var candidate = 2; primeCounter < 64; candidate++) {
    if (!isComposite[candidate]) {
      for (i = candidate * candidate; i < 312; i += candidate) {
        isComposite[i] = true;
      }
      hash[primeCounter] = (mathPow(candidate, 0.5) * maxWord) | 0;
      k[primeCounter++] = (mathPow(candidate, 1 / 3) * maxWord) | 0;
    }
  }

  ascii = unescape(encodeURIComponent(ascii || ''));
  var asciiBitLength = ascii[lengthProperty] * 8;
  ascii += '\x80';
  while (ascii[lengthProperty] % 64 - 56) ascii += '\x00';
  for (i = 0; i < ascii[lengthProperty]; i++) {
    j = ascii.charCodeAt(i);
    words[i >> 2] |= j << ((3 - i) % 4) * 8;
  }
  words[words[lengthProperty]] = (asciiBitLength / maxWord) | 0;
  words[words[lengthProperty]] = asciiBitLength;

  for (j = 0; j < words[lengthProperty];) {
    var w = words.slice(j, j += 16);
    var oldHash = hash;
    hash = hash.slice(0, 8);

    for (i = 0; i < 64; i++) {
      var w15 = w[i - 15], w2 = w[i - 2];
      var s0 = rightRotate(w15, 7) ^ rightRotate(w15, 18) ^ (w15 >>> 3);
      var s1 = rightRotate(w2, 17) ^ rightRotate(w2, 19) ^ (w2 >>> 10);
      var ch = (hash[4] & hash[5]) ^ (~hash[4] & hash[6]);
      var maj = (hash[0] & hash[1]) ^ (hash[0] & hash[2]) ^ (hash[1] & hash[2]);
      var temp1 = hash[7] + (rightRotate(hash[4], 6) ^ rightRotate(hash[4], 11) ^ rightRotate(hash[4], 25)) + ch + k[i] + (w[i] = (i < 16) ? w[i] : (w[i - 16] + s0 + w[i - 7] + s1) | 0);
      var temp2 = (rightRotate(hash[0], 2) ^ rightRotate(hash[0], 13) ^ rightRotate(hash[0], 22)) + maj;

      hash = [(temp1 + temp2) | 0].concat(hash);
      hash[4] = (hash[4] + temp1) | 0;
    }

    for (i = 0; i < 8; i++) {
      hash[i] = (hash[i] + oldHash[i]) | 0;
    }
  }

  for (i = 0; i < 8; i++) {
    for (j = 3; j >= 0; j--) {
      var b = (hash[i] >> (8 * j)) & 255;
      result += (b < 16 ? '0' : '') + b.toString(16);
    }
  }
  return result;
}

// 统一对外异步/同步兼容接口（优先 Web Crypto，非安全 HTTP 下自动无缝降级为 pureJsSha256）
async function sha256Hex(str) {
  try {
    if (typeof crypto !== 'undefined' && crypto && crypto.subtle && typeof crypto.subtle.digest === 'function') {
      const enc = new TextEncoder();
      const data = enc.encode(str);
      const hashBuf = await crypto.subtle.digest('SHA-256', data);
      return Array.from(new Uint8Array(hashBuf))
        .map(b => b.toString(16).padStart(2, '0'))
        .join('');
    }
  } catch (e) {
    // 降级使用纯 JS 实现
  }
  return pureJsSha256(str);
}

// 用户账号云端存储 Key 生成（哈希转义，防止特殊字符）
async function getUserCloudKey(username) {
  const clean = username.trim().toLowerCase();
  const hex = await sha256Hex(clean);
  return `pm_u_${hex.slice(0, 24)}`;
}

// 获取当前后端服务器地址
function getBackendBaseUrl() {
  if (customServerUrl.value) {
    return customServerUrl.value.replace(/\/+$/, '');
  }
  if (typeof window !== 'undefined' && window.location) {
    const origin = window.location.origin || '';
    if (window.location.hostname.includes('github.io')) {
      return '';
    }
    if (origin.startsWith('http')) {
      return origin;
    }
  }
  return '';
}

// 智能无损双向合并算法
function smartMergeRecords(targetRecords, incomingRecords) {
  const merged = { ...targetRecords };
  for (const [k, inVal] of Object.entries(incomingRecords || {})) {
    if (!k.startsWith('policy_')) continue;
    const curVal = merged[k];

    if (k.startsWith('policy_ans_')) {
      if (curVal === undefined) {
        merged[k] = inVal;
      } else {
        const qid = k.split('_')[3];
        const curCor = merged[`policy_cor_${qid}`];
        const inCor = incomingRecords[`policy_cor_${qid}`];
        if (inCor === '1' && curCor !== '1') {
          merged[k] = inVal;
          merged[`policy_cor_${qid}`] = '1';
        }
      }
    } else if (k.startsWith('policy_cor_')) {
      if (curVal === undefined || (inVal === '1' && curVal !== '1')) {
        merged[k] = inVal;
      }
    } else if (k.startsWith('policy_wrong_cnt_')) {
      const curNum = Number(curVal || 0);
      const inNum = Number(inVal || 0);
      merged[k] = String(Math.max(curNum, inNum));
    } else if (k.startsWith('policy_wrong_master_')) {
      if (curVal === undefined || inVal === '1') {
        merged[k] = inVal;
      }
    } else if (k.startsWith('policy_killed_') && !k.startsWith('policy_killed_at_')) {
      if (curVal === undefined || inVal === '1') {
        merged[k] = inVal;
      }
    } else if (k.startsWith('policy_killed_at_')) {
      if (curVal === undefined) {
        merged[k] = inVal;
      } else if (inVal) {
        const tCur = new Date(curVal).getTime();
        const tIn = new Date(inVal).getTime();
        if (tIn > tCur) merged[k] = inVal;
      }
    } else if (k.startsWith('policy_star_')) {
      if (curVal === undefined || inVal === '1') {
        merged[k] = inVal;
      }
    } else if (k.startsWith('policy_note_')) {
      const cStr = String(curVal || '').trim();
      const inStr = String(inVal || '').trim();
      if (!cStr) {
        if (inStr) merged[k] = inStr;
      } else if (inStr && cStr !== inStr) {
        if (!cStr.includes(inStr)) {
          merged[k] = `${cStr}\n\n[云端合并笔记]:\n${inStr}`;
        }
      }
    } else if (k.startsWith('policy_wb_reset_at_') || k.startsWith('policy_wb_ans_at_')) {
      merged[k] = String(Math.max(Number(curVal || 0), Number(inVal || 0)));
    } else {
      if (curVal === undefined) {
        merged[k] = inVal;
      }
    }
  }
  return merged;
}

function smartMergeStats(targetStats, incomingStats) {
  const merged = { ...targetStats };
  for (const [dateKey, inStat] of Object.entries(incomingStats || {})) {
    if (!merged[dateKey]) {
      merged[dateKey] = inStat;
    } else {
      const curSec = merged[dateKey].duration_seconds || 0;
      const inSec = inStat.duration_seconds || 0;
      merged[dateKey].duration_seconds = Math.max(curSec, inSec);

      const curCnt = merged[dateKey].question_count || 0;
      const inCnt = inStat.question_count || 0;
      merged[dateKey].question_count = Math.max(curCnt, inCnt);
    }
  }
  return merged;
}

async function reconcileWorkbookResets(localRecords, remoteRecords) {
  const wbIds = new Set();
  for (const k of Object.keys(localRecords || {})) {
    if (k.startsWith('policy_wb_reset_at_')) wbIds.add(k.slice('policy_wb_reset_at_'.length));
  }
  for (const k of Object.keys(remoteRecords || {})) {
    if (k.startsWith('policy_wb_reset_at_')) wbIds.add(k.slice('policy_wb_reset_at_'.length));
  }
  if (wbIds.size === 0) return;

  let wbMap = {};
  try {
    wbMap = await localStore.getWorkbookQuestionMap();
  } catch (e) {}

  for (const wbStr of wbIds) {
    const lReset = Number(localRecords?.[`policy_wb_reset_at_${wbStr}`] || 0);
    const rReset = Number(remoteRecords?.[`policy_wb_reset_at_${wbStr}`] || 0);
    const lAnsAt = Number(localRecords?.[`policy_wb_ans_at_${wbStr}`] || 0);
    const rAnsAt = Number(remoteRecords?.[`policy_wb_ans_at_${wbStr}`] || 0);
    const qids = wbMap[wbStr] ? Array.from(wbMap[wbStr]) : [];

    if (lReset > rReset && rAnsAt <= lReset) {
      purgeWorkbookKeysFromMap(remoteRecords, wbStr, qids, lReset);
    } else if (rReset > lReset && lAnsAt <= rReset) {
      purgeWorkbookKeysFromMap(localRecords, wbStr, qids, rReset);
      await localStore.resetWorkbook(wbStr, rReset);
    }
  }
}

let autoSyncTimer = null;

export const auth = {
  currentUser,
  authToken,
  customServerUrl,
  syncStatus,
  lastSyncTime,
  syncError,

  getEffectiveApiBase() {
    return getBackendBaseUrl();
  },

  // 设置云端独立服务器地址（选填，留空即默认使用当前服务器或内置云端）
  setCustomServerUrl(url) {
    const clean = (url || '').trim();
    customServerUrl.value = clean;
    if (clean) {
      localStorage.setItem('policy_custom_server_url', clean);
    } else {
      localStorage.removeItem('policy_custom_server_url');
    }
  },

  // 注册新账号（支持11位手机号或普通账号，免开机、免Wi-Fi、手机电脑全网通用）
  async register(username, password, nickname = '', inviteCode = '', phone = '', rememberMe = true) {
    const cleanUser = username.trim();
    const cleanPwd = password.trim();
    const cleanCode = (inviteCode || '').trim();
    let cleanPhone = (phone || '').trim();
    if (!cleanPhone && /^1[3-9]\d{9}$/.test(cleanUser)) {
      cleanPhone = cleanUser;
    }
    const cleanNick = (nickname || '').trim() || cleanUser;

    if (cleanUser.length < 2) throw new Error('账号或手机号不能少于2个字符');
    if (cleanPwd.length < 4) throw new Error('密码长度不能少于4位');

    syncError.value = '';

    // 新账号注册：彻底清空前一个账号留在本机的题目缓存，绝不污染新账号（新账号 0 题起步）
    localStore.clearAllUserData(true);
    localStorage.removeItem('policy_study_logs');

    // 1. 有后端服务器时仅向已鉴权后端注册，绝不泄露数据到公网 KVDB 或绕过邀请口令
    const backendBase = getBackendBaseUrl();
    if (backendBase) {
      let bRes;
      try {
        bRes = await fetch(`${backendBase}/api/auth/register`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            username: cleanUser,
            phone: cleanPhone,
            password: cleanPwd,
            nickname: cleanNick,
            invite_code: cleanCode
          })
        });
      } catch (e) {
        throw new Error('连接服务器失败，请检查网络连接后再试');
      }

      const bData = await bRes.json().catch(() => ({}));
      if (!bRes.ok) {
        throw new Error(bData.detail || `注册失败 (HTTP ${bRes.status})`);
      }
      if (!bData.token || !bData.user) {
        throw new Error('服务器返回登录凭据异常，请稍后再试');
      }

      const userData = {
        id: bData.user.id,
        username: bData.user.username,
        phone: bData.user.phone || cleanPhone,
        nickname: bData.user.nickname || cleanNick,
        role: bData.user.role || 'user',
        records: (bData.cloud_data && bData.cloud_data.records) || {},
        stats: (bData.cloud_data && bData.cloud_data.stats) || {}
      };
      this.saveSession(userData, '', '', bData.token, rememberMe);
      return currentUser.value;
    }

    // 2. 纯静态 GitHub Pages 无后端模式：检查并写入公网 KVDB
    const userKey = await getUserCloudKey(cleanUser);
    const cloudUrl = `${CLOUD_BASE_URL}/${userKey}`;
    const salt = Math.random().toString(36).slice(2) + Date.now().toString(36);
    const pwdHash = await sha256Hex(cleanPwd + ':' + salt);

    try {
      const checkRes = await fetch(cloudUrl, { method: 'GET', cache: 'no-cache' });
      if (checkRes.ok) {
        throw new Error('该账号已被注册，请直接登录或换一个用户名/手机号');
      }
    } catch (e) {
      if (e.message && e.message.includes('已被注册')) throw e;
    }

    const userData = {
      username: cleanUser,
      phone: cleanPhone,
      nickname: cleanNick,
      role: 'user',
      salt,
      pwdHash,
      created_at: new Date().toISOString(),
      last_sync: new Date().toISOString(),
      records: {},
      stats: {}
    };

    try {
      const putRes = await fetch(cloudUrl, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(userData)
      });
      if (!putRes.ok) {
        throw new Error(`HTTP ${putRes.status}`);
      }
    } catch (e) {
      console.warn('KVDB 云备份失败:', e);
      throw new Error('连接云端失败，请检查网络连接');
    }

    // 保存纯静态模式会话（绝不将 pwdHash 赋值给 authToken）
    this.saveSession(userData, pwdHash, salt, '', rememberMe);
    return currentUser.value;
  },

  // 账号登录（支持11位手机号或用户名密码登录，跨设备恢复）
  async login(username, password, rememberMe = true) {
    const cleanUser = username.trim();
    const cleanPwd = password.trim();

    if (!cleanUser) throw new Error('请输入手机号或账号');
    if (!cleanPwd) throw new Error('请输入密码');

    syncError.value = '';

    let userData = null;
    let serverToken = '';

    // 1. 有后端服务器时严格经后端校验账号密码，密码错误绝不回退公网 KVDB
    const backendBase = getBackendBaseUrl();
    if (backendBase) {
      let bRes;
      try {
        bRes = await fetch(`${backendBase}/api/auth/login`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            username: cleanUser,
            password: cleanPwd
          })
        });
      } catch (e) {
        throw new Error('连接服务器失败，请检查网络连接');
      }

      const bData = await bRes.json().catch(() => ({}));
      if (!bRes.ok) {
        throw new Error(bData.detail || '手机号/账号或密码不正确');
      }
      if (!bData.token || !bData.user) {
        throw new Error('服务器登录响应异常，请稍后再试');
      }

      serverToken = bData.token;
      userData = {
        id: bData.user.id,
        username: bData.user.username,
        phone: bData.user.phone || '',
        nickname: bData.user.nickname || bData.user.username,
        role: bData.user.role || 'user',
        records: (bData.cloud_data && bData.cloud_data.records) || {},
        stats: (bData.cloud_data && bData.cloud_data.stats) || {}
      };
    } else {
      // 2. 纯静态 GitHub Pages 无后端模式：从公网 KVDB 校验加盐哈希
      const userKey = await getUserCloudKey(cleanUser);
      const cloudUrl = `${CLOUD_BASE_URL}/${userKey}?t=${Date.now()}`;
      const res = await fetch(cloudUrl, { method: 'GET', cache: 'no-cache' });
      if (res.status === 404) {
        throw new Error('账号不存在，请先切换到「注册新账号」进行创建');
      }
      if (!res.ok) {
        throw new Error(`连接云端失败 (HTTP ${res.status})，请检查网络`);
      }

      userData = await res.json();
      const calcHash = await sha256Hex(cleanPwd + ':' + (userData.salt || ''));
      if (calcHash !== userData.pwdHash) {
        throw new Error('手机号/账号或密码不正确，请重新输入');
      }
    }

    // 3. 登录成功：先清空本设备前一个账号残留的答题缓存，再纯净恢复当前登录用户的云端记录
    localStore.clearAllUserData(true);
    localStorage.removeItem('policy_study_logs');

    if (userData.records && Object.keys(userData.records).length > 0) {
      try {
        localStore.importData({
          records: userData.records,
          stats: userData.stats || {}
        }, 'overwrite');
      } catch (e) {
        console.warn('本地加载云端记录提示:', e);
      }
    }

    // 4. 保存本地会话（支持记住此电脑 vs 仅当前标签页会话）
    this.saveSession(userData, userData.pwdHash || '', userData.salt || '', serverToken, rememberMe);

    // 5. 双向对齐：静默把合并后的最全数据与云端对齐
    try {
      await this.syncNow();
    } catch (e) {
      console.warn('同步对齐暂缓:', e);
    }
    return currentUser.value;
  },

  saveSession(userData, pwdHash, salt, serverToken = '', rememberMe = true) {
    clearAuthStorage();
    currentUser.value = {
      id: userData.id,
      username: userData.username,
      phone: userData.phone || '',
      nickname: userData.nickname || userData.username,
      role: userData.role || 'user'
    };
    try {
      localStorage.setItem(REMEMBER_KEY, rememberMe ? '1' : '0');
    } catch (e) {}
    if (serverToken) {
      authToken.value = serverToken;
      writeAuthStorage(TOKEN_KEY, serverToken, rememberMe);
    } else {
      authToken.value = '';
    }
    if (pwdHash) {
      writeAuthStorage(PWD_KEY, pwdHash, rememberMe);
    }
    if (salt) {
      writeAuthStorage(SALT_KEY, salt, rememberMe);
    }
    writeAuthStorage(USER_KEY, JSON.stringify(currentUser.value), rememberMe);
    syncStatus.value = 'synced';
    const timeStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    lastSyncTime.value = timeStr;
    localStorage.setItem('policy_last_sync_time', timeStr);
  },

  // 修改当前登录账号密码（后端模式）
  async changePassword(oldPassword, newPassword) {
    const cleanOld = (oldPassword || '').trim();
    const cleanNew = (newPassword || '').trim();
    if (!cleanOld) throw new Error('请输入原密码');
    if (cleanNew.length < 4) throw new Error('新密码长度不能少于4位');

    const backendBase = getBackendBaseUrl();
    if (!backendBase || !authToken.value) {
      throw new Error('修改密码需要连接后台服务器并在已登录状态下操作');
    }

    const res = await fetch(`${backendBase}/api/auth/change-password`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${authToken.value}`
      },
      body: JSON.stringify({
        old_password: cleanOld,
        new_password: cleanNew
      })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || '修改密码失败，请检查原密码');
    }
    if (data.token) {
      authToken.value = data.token;
      writeAuthStorage(TOKEN_KEY, data.token, isAuthPersisted());
    }
    return data;
  },

  // 退出登录（吊销后端 Token 并清空本机全部会话及答题缓存）
  async logout() {
    const tokenToRevoke = authToken.value;
    const backendBase = getBackendBaseUrl();
    if (backendBase && tokenToRevoke) {
      try {
        await fetch(`${backendBase}/api/auth/logout`, {
          method: 'POST',
          headers: { 'Authorization': `Bearer ${tokenToRevoke}` }
        });
      } catch (e) {}
    }

    currentUser.value = null;
    authToken.value = '';
    clearAuthStorage();
    syncStatus.value = 'idle';
    syncError.value = '';
    // 彻底清空本设备所有答题记录与会话，严防下一次登录或注册受到串号污染
    localStore.clearAllUserData(false);
    localStorage.removeItem('policy_study_logs');
  },

  // 立即执行一次云端双向同步（后端鉴权优先，静态站模式才使用 KVDB）
  async syncNow() {
    if (!currentUser.value) return;

    syncStatus.value = 'syncing';
    syncError.value = '';

    try {
      const localExport = localStore.exportData();
      const localLogs = JSON.parse(localStorage.getItem('policy_study_logs') || '{}');

      const backendBase = getBackendBaseUrl();
      if (backendBase) {
        if (!authToken.value) {
          await this.logout();
          throw new Error('登录凭据无效，请重新输入账号密码登录');
        }

        const sRes = await fetch(`${backendBase}/api/auth/sync`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${authToken.value}`
          },
          body: JSON.stringify({
            client_records: localExport.records || {},
            client_stats: localLogs || {}
          })
        });

        if (sRes.status === 401 || sRes.status === 403) {
          await this.logout();
          throw new Error('登录凭据已失效或账号受限，请重新登录');
        }
        if (!sRes.ok) {
          const errData = await sRes.json().catch(() => ({}));
          throw new Error(errData.detail || `服务器同步失败 (HTTP ${sRes.status})`);
        }

        const sData = await sRes.json();
        const serverRecs = sData.server_records || sData.merged_records;
        const serverStats = sData.server_stats || sData.merged_stats || {};
        if (serverRecs && Object.keys(serverRecs).length > 0) {
          await reconcileWorkbookResets(localExport.records || {}, serverRecs);
          localStore.importData({
            records: serverRecs,
            stats: serverStats
          }, 'merge');
        }
      } else {
        // 仅在纯静态页面无后端时使用 KVDB 同步
        const userKey = await getUserCloudKey(currentUser.value.username);
        const cloudUrl = `${CLOUD_BASE_URL}/${userKey}`;
        const timeoutSignal = typeof AbortSignal !== 'undefined' && AbortSignal.timeout ? AbortSignal.timeout(3500) : undefined;
        const res = await fetch(`${cloudUrl}?t=${Date.now()}`, {
          method: 'GET',
          cache: 'no-cache',
          signal: timeoutSignal
        });
        let cloudData = {};
        if (res.ok) {
          cloudData = await res.json();
        }
        if (!cloudData.records) cloudData.records = {};

        const currentLocal = localStore.exportData();
        const currentLogs = JSON.parse(localStorage.getItem('policy_study_logs') || '{}');

        await reconcileWorkbookResets(currentLocal.records || {}, cloudData.records);

        const mergedRecords = smartMergeRecords(cloudData.records || {}, currentLocal.records || {});
        const mergedStats = smartMergeStats(cloudData.stats || {}, currentLogs || {});

        cloudData.username = currentUser.value.username;
        cloudData.nickname = currentUser.value.nickname || currentUser.value.username;
        cloudData.records = mergedRecords;
        cloudData.stats = mergedStats;
        cloudData.last_sync = new Date().toISOString();

        await fetch(cloudUrl, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(cloudData),
          signal: timeoutSignal
        });

        localStore.importData({
          records: mergedRecords,
          stats: mergedStats
        }, 'merge');
      }

      syncStatus.value = 'synced';
      const timeStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
      lastSyncTime.value = timeStr;
      localStorage.setItem('policy_last_sync_time', timeStr);
      try {
        window.dispatchEvent(new CustomEvent('policy-data-synced', { detail: { timestamp: Date.now() } }));
      } catch (e) {}
      return true;
    } catch (e) {
      syncStatus.value = 'error';
      syncError.value = e.message || '网络连接超时';
      throw e;
    }
  },

  // 重刷重置后立即同步清除云端对应试卷旧记录，防止 3 秒后自动同步将其复活
  async purgeWorkbookFromCloud(wbId, qids = [], resetAt = Date.now()) {
    if (autoSyncTimer) {
      clearTimeout(autoSyncTimer);
      autoSyncTimer = null;
    }
    if (!currentUser.value) return;

    syncStatus.value = 'syncing';
    try {
      const backendBase = getBackendBaseUrl();
      if (!backendBase) {
        const userKey = await getUserCloudKey(currentUser.value.username);
        const cloudUrl = `${CLOUD_BASE_URL}/${userKey}`;
        const timeoutSignal = typeof AbortSignal !== 'undefined' && AbortSignal.timeout ? AbortSignal.timeout(3500) : undefined;
        const res = await fetch(`${cloudUrl}?t=${Date.now()}`, {
          method: 'GET',
          cache: 'no-cache',
          signal: timeoutSignal
        });
        if (res.ok) {
          const cloudData = await res.json();
          if (!cloudData.records) cloudData.records = {};
          if (String(wbId) === 'all' || String(wbId) === 'random') {
            const map = await localStore.getWorkbookQuestionMap();
            for (const [k, s] of Object.entries(map)) {
              purgeWorkbookKeysFromMap(cloudData.records, k, Array.from(s), resetAt);
            }
          } else {
            purgeWorkbookKeysFromMap(cloudData.records, wbId, qids, resetAt);
          }
          cloudData.last_sync = new Date().toISOString();
          await fetch(cloudUrl, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(cloudData),
            signal: timeoutSignal
          });
        }
      }
      await this.syncNow();
    } catch (e) {
      console.warn('云端清除重置进度暂缓（本地已记录重置时间戳，联网后将自动对齐）:', e);
    }
  },

  // 防抖静默触发自动云同步（每当答题、斩题、收藏、写笔记后自动调用）
  triggerAutoSync(delay = 3000) {
    if (!currentUser.value) return;

    if (autoSyncTimer) {
      clearTimeout(autoSyncTimer);
    }

    autoSyncTimer = setTimeout(async () => {
      try {
        await this.syncNow();
      } catch (e) {
        console.warn('后台自动云同步暂缓（网络离线或稍后重试）:', e);
      }
    }, delay);
  },

  // 页面加载时向后端校验 Token 真实性与最新角色权限，401/403 立即清空本地无效会话
  async initAuth() {
    const backendBase = getBackendBaseUrl();
    if (backendBase) {
      if (!authToken.value) {
        if (currentUser.value) {
          await this.logout();
        }
        return;
      }
      try {
        const meRes = await fetch(`${backendBase}/api/auth/me`, {
          headers: { 'Authorization': `Bearer ${authToken.value}` }
        });
        if (meRes.ok) {
          const meData = await meRes.json();
          if (meData.user) {
            currentUser.value = {
              id: meData.user.id,
              username: meData.user.username,
              phone: meData.user.phone || '',
              nickname: meData.user.nickname || meData.user.username,
              role: meData.user.role || 'user'
            };
            writeAuthStorage(USER_KEY, JSON.stringify(currentUser.value), isAuthPersisted());
          }
        } else if (meRes.status === 401 || meRes.status === 403) {
          await this.logout();
          return;
        }
      } catch (e) {
        console.warn('后端连通性检查跳过:', e);
      }
    }

    if (!currentUser.value) return;
    try {
      await this.syncNow();
    } catch (e) {
      console.warn('离线初始化，继续以本地缓存账号运行');
    }
  }
};
