import { studyDate, mergeDailyTrends } from './dailyStats.js';
import { localStore } from './localStore';
import { auth } from './auth';

const API_BASE = '/api';

function getAuthHeaders(extra = {}) {
  const token = auth.authToken.value || sessionStorage.getItem('policy_auth_token') || localStorage.getItem('policy_auth_token') || '';
  return token ? { ...extra, 'Authorization': `Bearer ${token}` } : { ...extra };
}

function isBackendAdminSession() {
  return auth.currentUser.value?.role === 'admin';
}

// 状态：后端 API 是否可用
let isOfflineMode = null;

function notifyUserAction() {
  try {
    auth.triggerAutoSync(3000);
  } catch (e) {
    // 忽略静默同步调度错误
  }
}

function checkServerUnavailable(res) {
  if (res && res.status === 503) {
    try {
      window.dispatchEvent(new CustomEvent('policy-server-error'));
    } catch (e) {}
    return true;
  }
  return false;
}

async function detectMode() {
  if (isOfflineMode !== null) return isOfflineMode;
  try {
    const res = await fetch(`${API_BASE}/workbooks`, { 
      method: 'GET',
      headers: getAuthHeaders(),
      signal: AbortSignal.timeout ? AbortSignal.timeout(1200) : undefined 
    });
    if (checkServerUnavailable(res)) {
      isOfflineMode = false;
      return false;
    }
    isOfflineMode = !res.ok;
  } catch (e) {
    isOfflineMode = true;
  }
  return isOfflineMode;
}

export function normalizeQuestion(q) {
  if (!q) return q;
  let opts = q.options;
  if (!Array.isArray(opts) && opts && typeof opts === 'object') {
    opts = Object.entries(opts).map(([key, value]) => ({ key, value }));
  } else if (typeof opts === 'string') {
    try {
      const parsed = JSON.parse(opts);
      if (Array.isArray(parsed)) opts = parsed;
      else if (parsed && typeof parsed === 'object') {
        opts = Object.entries(parsed).map(([key, value]) => ({ key, value }));
      }
    } catch (e) {
      opts = [];
    }
  } else if (!Array.isArray(opts)) {
    opts = [];
  }

  // 防御性转换：若 opts 是普通字符串数组（如 ["A. ...", "B. ..."] 或 ["选项1", ...]），转换为标准结构
  if (Array.isArray(opts) && opts.length > 0 && typeof opts[0] === 'string') {
    const keys = ['A', 'B', 'C', 'D', 'E', 'F'];
    opts = opts.map((item, idx) => {
      const m = String(item).match(/^([A-F])[.、\s]\s*(.*)$/);
      if (m) {
        return { key: m[1], value: m[2] };
      }
      return { key: keys[idx] || String(idx + 1), value: String(item) };
    });
  }

  let qType = q.question_type;
  if (qType === '单选题' || qType === '单选') qType = 'single';
  else if (qType === '多选题' || qType === '多选') qType = 'multiple';
  else if (!qType) qType = (q.answer && q.answer.length > 1) ? 'multiple' : 'single';

  const qid = q.id || q.question_id;

  return {
    ...q,
    id: qid,
    question_id: qid,
    options: opts,
    question_type: qType
  };
}

export const api = {
  // 练习册列表
  async getWorkbooks() {
    let list = [];
    if (await detectMode()) {
      list = await localStore.getWorkbooks();
    } else {
      try {
        const res = await fetch(`${API_BASE}/workbooks`, {
          headers: getAuthHeaders()
        });
        if (!res.ok) throw new Error();
        list = await res.json();
      } catch {
        isOfflineMode = true;
        list = await localStore.getWorkbooks();
      }
    }

    // 智能双向融合：无论在线或离线，取服务端与本地 localStorage 中最大的已答题数与错题数，绝不归零！
    try {
      const localList = await localStore.getWorkbooks();
      const localMap = {};
      localList.forEach(w => { localMap[w.id] = w; });
      return list.map(w => {
        const lw = localMap[w.id];
        if (!lw) return w;
        const answered = Math.max(w.answered_count || 0, lw.answered_count || 0);
        const correct = Math.max(w.correct_count || 0, lw.correct_count || 0);
        const wrong = Math.max(w.wrong_count || 0, lw.wrong_count || 0);
        const accuracy = answered > 0 ? Math.round((correct / answered) * 1000) / 10 : 0;
        return {
          ...w,
          answered_count: answered,
          correct_count: correct,
          wrong_count: wrong,
          accuracy
        };
      });
    } catch (e) {
      return list;
    }
  },

  async getWorkbook(id) {
    if (await detectMode()) return localStore.getWorkbook(id);
    try {
      const res = await fetch(`${API_BASE}/workbooks/${id}`, {
        headers: getAuthHeaders()
      });
      if (!res.ok) throw new Error();
      return await res.json();
    } catch {
      isOfflineMode = true;
      return localStore.getWorkbook(id);
    }
  },

  async uploadPdf(file, name) {
    if (await detectMode()) {
      throw new Error('离线/静态托管模式下暂不支持上传解析新PDF，题目已全部内嵌 1521 题！');
    }
    const formData = new FormData();
    formData.append('file', file);
    if (name) formData.append('name', name);

    const res = await fetch(`${API_BASE}/workbooks/upload`, {
      method: 'POST',
      headers: getAuthHeaders(),
      body: formData
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || '上传解析PDF失败');
    return data;
  },

  async resetWorkbook(id) {
    // 1. 无论在线或离线，首先彻底清空前端本地 localStorage 对应答卷（含全局兜底键）与题号记忆，并记录重置时间戳
    let localResult = null;
    try {
      localResult = await localStore.resetWorkbook(id);
    } catch (e) {
      console.warn('本地重置记录异常:', e);
    }

    // 2. 在线模式：向后端发送重置请求，物理清空 SQLite 作答/错题并写入云端重置时间戳
    let serverResult = null;
    if (String(id) !== 'all' && String(id) !== 'random' && !await detectMode()) {
      try {
        const res = await fetch(`${API_BASE}/workbooks/${id}/reset`, {
          method: 'POST',
          headers: getAuthHeaders()
        });
        if (res.ok) {
          serverResult = await res.json();
        }
      } catch (e) {
        console.warn('后端重置请求异常:', e);
      }
    }

    // 3. 立即将本次重置同步清除到云端 KVDB 与服务端，绝不让 3 秒后的自动同步把旧记录复活回来
    try {
      await auth.purgeWorkbookFromCloud(
        id,
        localResult?.qids || [],
        localResult?.resetAt || Date.now()
      );
    } catch (e) {
      notifyUserAction();
    }

    return serverResult || localResult || { success: true, message: '练习进度已重置' };
  },

  async deleteWorkbook(id) {
    if (await detectMode()) {
      throw new Error('默认真题集不可删除');
    }
    const res = await fetch(`${API_BASE}/workbooks/${id}`, {
      method: 'DELETE',
      headers: getAuthHeaders()
    });
    if (!res.ok) throw new Error('删除练习册失败');
    return res.json();
  },

  // 题目与刷题
  async getQuestions(workbookId, params = {}) {
    let questions = [];
    if (await detectMode() || (!isBackendAdminSession() && params.status && params.status !== 'all')) {
      questions = await localStore.getQuestions(workbookId, params);
    } else {
      try {
        const query = new URLSearchParams(params).toString();
        const res = await fetch(`${API_BASE}/workbooks/${workbookId}/questions?${query}`, {
          headers: getAuthHeaders()
        });
        if (res.ok) {
          questions = await res.json();
        } else {
          questions = await localStore.getQuestions(workbookId, params);
        }
      } catch {
        isOfflineMode = true;
        questions = await localStore.getQuestions(workbookId, params);
      }
    }

    // 关键双向融合保障：将 localStorage 和服务端进行智能合并，绝不因为模式切换丢失任何一题的作答！
    return questions.map(q => {
      const qid = q.id;
      const wId = q.workbook_id || workbookId;
      const localAns = localStorage.getItem(`policy_ans_${wId}_${qid}`) || 
                       localStorage.getItem(`policy_ans_all_${qid}`);
      const localCor = localStorage.getItem(`policy_cor_${qid}`);
      const localStar = localStorage.getItem(`policy_star_${qid}`);
      const localKilled = localStorage.getItem(`policy_killed_${qid}`);
      const localWrongCnt = localStorage.getItem(`policy_wrong_cnt_${wId}_${qid}`);
      const localWrongMaster = localStorage.getItem(`policy_wrong_master_${qid}`);
      const localNote = localStorage.getItem(`policy_note_${qid}`);

      // 当显式开启 redo 时，不读取历史作答，保证全新重练
      const user_answer = params.redo ? null : (q.user_answer || localAns || null);
      let is_correct = params.redo ? null : q.is_correct;
      if (!params.redo && (is_correct === null || is_correct === undefined)) {
        if (localCor === '1') is_correct = true;
        else if (localCor === '0') is_correct = false;
      }

      return normalizeQuestion({
        ...q,
        user_answer,
        is_correct,
        is_starred: q.is_starred || localStar === '1',
        is_killed: q.is_killed || localKilled === '1' ? 1 : 0,
        wrong_count: Math.max(q.wrong_count || 0, Number(localWrongCnt || 0)),
        is_mastered: q.is_mastered || localWrongMaster === '1',
        has_note: q.has_note || !!localNote,
        note_content: q.note_content || localNote || ''
      });
    });
  },

  async submitAnswer(workbookId, questionId, userAnswer) {
    // 无论在线还是离线，始终在本地 localStorage 存一份无缝底稿，绝对不丢题！
    let localResult = null;
    try {
      localResult = await localStore.submitAnswer(workbookId, questionId, userAnswer);
    } catch (e) {
      // ignore
    }

    let result = localResult;
    if (!await detectMode()) {
      try {
        const res = await fetch(`${API_BASE}/practice/submit`, {
          method: 'POST',
          headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({
            workbook_id: Number(workbookId) || workbookId,
            question_id: questionId,
            user_answer: userAnswer
          })
        });
        checkServerUnavailable(res);
        if (res.ok) {
          result = await res.json();
        }
      } catch (e) {
        // 后端失败时使用 localResult
      }
    }
    notifyUserAction();
    return result || localResult || { is_correct: false };
  },

  async toggleStar(workbookId, questionId, isStarred) {
    let result;
    if (await detectMode()) {
      result = await localStore.toggleStar(workbookId, questionId, isStarred);
    } else {
      try {
        const res = await fetch(`${API_BASE}/practice/star`, {
          method: 'POST',
          headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({
            workbook_id: workbookId,
            question_id: questionId,
            is_starred: isStarred
          })
        });
        if (!res.ok) throw new Error();
        result = await res.json();
      } catch {
        result = await localStore.toggleStar(workbookId, questionId, isStarred);
      }
    }
    notifyUserAction();
    return result;
  },

  // 斩杀熟题
  async toggleKillQuestion(workbookId, questionId, isKilled) {
    let result;
    if (await detectMode()) {
      result = await localStore.toggleKillQuestion(workbookId, questionId, isKilled);
    } else {
      try {
        const res = await fetch(`${API_BASE}/practice/kill`, {
          method: 'POST',
          headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({
            workbook_id: workbookId,
            question_id: questionId,
            is_killed: isKilled
          })
        });
        if (!res.ok) throw new Error();
        result = await res.json();
      } catch {
        result = await localStore.toggleKillQuestion(workbookId, questionId, isKilled);
      }
    }
    notifyUserAction();
    return result;
  },

  async getKilledQuestions(params = {}) {
    if (await detectMode() || !isBackendAdminSession()) return localStore.getKilledQuestions(params);
    try {
      const query = new URLSearchParams(params).toString();
      const res = await fetch(`${API_BASE}/practice/killed-questions?${query}`, {
        headers: getAuthHeaders()
      });
      if (!res.ok) throw new Error();
      return await res.json();
    } catch {
      return localStore.getKilledQuestions(params);
    }
  },

  async clearKilledQuestions(workbookId) {
    let result;
    if (await detectMode()) {
      result = await localStore.clearKilledQuestions(workbookId);
    } else {
      try {
        const url = workbookId ? `${API_BASE}/practice/killed-questions/clear?workbook_id=${workbookId}` : `${API_BASE}/practice/killed-questions/clear`;
        const res = await fetch(url, {
          method: 'DELETE',
          headers: getAuthHeaders()
        });
        if (!res.ok) throw new Error();
        result = await res.json();
      } catch {
        result = await localStore.clearKilledQuestions(workbookId);
      }
    }
    notifyUserAction();
    return result;
  },

  async updateQuestion(questionId, data) {
    if (await detectMode()) {
      return { success: true, message: '题目已保存在本地' };
    }
    const res = await fetch(`${API_BASE}/questions/${questionId}`, {
      method: 'PUT',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(data)
    });
    if (!res.ok) throw new Error('保存修改题目失败');
    return res.json();
  },

  // 错题本
  async getWrongQuestions(params = {}) {
    let list = [];
    if (await detectMode() || !isBackendAdminSession()) {
      list = await localStore.getWrongQuestions(params);
    } else {
      try {
        const query = new URLSearchParams(params).toString();
        const res = await fetch(`${API_BASE}/wrong-book?${query}`, {
          headers: getAuthHeaders()
        });
        if (!res.ok) throw new Error();
        list = await res.json();
      } catch {
        list = await localStore.getWrongQuestions(params);
      }
    }

    // 双轨数据合并：自动补充本地作答、已攻克状态
    return list.map(q => {
      const qid = q.question_id || q.id;
      const wId = q.workbook_id;
      const localAns = localStorage.getItem(`policy_ans_${wId}_${qid}`) || localStorage.getItem(`policy_ans_all_${qid}`);
      const localCor = localStorage.getItem(`policy_cor_${qid}`);
      const localMaster = localStorage.getItem(`policy_wrong_master_${qid}`);

      let userAns = (q.user_answer !== undefined && q.user_answer !== null) ? q.user_answer : (localAns || null);
      let isCor = (q.is_correct !== undefined && q.is_correct !== null) ? q.is_correct : (localCor !== null ? localCor === '1' : null);
      let isMastered = (q.is_mastered !== undefined && q.is_mastered !== null) ? q.is_mastered : (localMaster === '1');

      return {
        ...q,
        user_answer: userAns,
        is_correct: isCor,
        is_mastered: isMastered
      };
    });
  },

  async toggleMasterWrong(questionId, isMastered) {
    let result;
    if (await detectMode()) {
      result = await localStore.toggleMasterWrong(questionId, isMastered);
    } else {
      try {
        const res = await fetch(`${API_BASE}/wrong-book/${questionId}/master`, {
          method: 'POST',
          headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ is_mastered: isMastered })
        });
        if (!res.ok) throw new Error();
        result = await res.json();
      } catch {
        result = await localStore.toggleMasterWrong(questionId, isMastered);
      }
    }
    // 同步写入本地持久化
    localStorage.setItem(`policy_wrong_master_${questionId}`, isMastered ? '1' : '0');
    notifyUserAction();
    return result;
  },

  async resetWrongAnswers(workbookId) {
    let result;
    try {
      result = await localStore.resetWrongAnswers(workbookId);
    } catch (e) {}
    if (!await detectMode()) {
      try {
        const res = await fetch(`${API_BASE}/wrong-book/reset-answers`, {
          method: 'POST',
          headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ workbook_id: (workbookId && workbookId !== 'all') ? Number(workbookId) : null })
        });
        if (res.ok) {
          result = await res.json();
        }
      } catch {}
    }
    notifyUserAction();
    return result || { success: true };
  },

  async resetQuestionAnswer(workbookId, questionId) {
    let result;
    if (await detectMode()) {
      result = await localStore.resetQuestionAnswer(workbookId, questionId);
    } else {
      try {
        const res = await fetch(`${API_BASE}/wrong-book/${questionId}/reset-answer`, {
          method: 'POST',
          headers: getAuthHeaders()
        });
        if (!res.ok) throw new Error();
        result = await res.json();
      } catch {
        result = await localStore.resetQuestionAnswer(workbookId, questionId);
      }
    }
    notifyUserAction();
    return result;
  },

  async clearWrongBook(workbookId) {
    let result;
    if (await detectMode()) {
      result = await localStore.clearWrongBook(workbookId);
    } else {
      try {
        const url = workbookId ? `${API_BASE}/wrong-book/clear?workbook_id=${workbookId}` : `${API_BASE}/wrong-book/clear`;
        const res = await fetch(url, {
          method: 'DELETE',
          headers: getAuthHeaders()
        });
        if (!res.ok) throw new Error();
        result = await res.json();
      } catch {
        result = await localStore.clearWrongBook(workbookId);
      }
    }
    notifyUserAction();
    return result;
  },

  // 考点笔记
  async getNotes(workbookId) {
    if (await detectMode() || !isBackendAdminSession()) return localStore.getNotes(workbookId);
    try {
      const url = workbookId ? `${API_BASE}/notes?workbook_id=${workbookId}` : `${API_BASE}/notes`;
      const res = await fetch(url, {
        headers: getAuthHeaders()
      });
      if (!res.ok) throw new Error();
      return await res.json();
    } catch {
      return localStore.getNotes(workbookId);
    }
  },

  async saveNote(questionId, content) {
    let result;
    if (await detectMode()) {
      result = await localStore.saveNote(questionId, content);
    } else {
      try {
        const res = await fetch(`${API_BASE}/notes/${questionId}`, {
          method: 'POST',
          headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ content })
        });
        if (!res.ok) throw new Error();
        result = await res.json();
      } catch {
        result = await localStore.saveNote(questionId, content);
      }
    }
    notifyUserAction();
    return result;
  },

  // 统计与系统
  async reportStudyTime(seconds) {
    let result = await localStore.reportStudyTime(seconds);
    if (!await detectMode()) {
      try {
        const res = await fetch(`${API_BASE}/practice/study-time`, {
          method: 'POST', headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ seconds, study_date: studyDate() })
        });
        if (res.ok) result = await res.json();
      } catch (e) {}
    }
    return result;
  },

  async getLeaderboard(sortBy = 'answered') {
    if (await detectMode()) {
      return { offline: true, sort_by: sortBy, total_participants: 0, my_rank: null, items: [] };
    }
    try {
      const res = await fetch(`${API_BASE}/practice/leaderboard?sort_by=${encodeURIComponent(sortBy)}`, {
        headers: getAuthHeaders()
      });
      if (!res.ok) throw new Error();
      return await res.json();
    } catch {
      return { offline: true, sort_by: sortBy, total_participants: 0, my_rank: null, items: [] };
    }
  },

  async getStats() {
    let localStats = null;
    try {
      localStats = await localStore.getStats();
    } catch (e) {}

    let serverStats = null;
    if (isBackendAdminSession() && !await detectMode()) {
      try {
        const res = await fetch(`${API_BASE}/practice/stats`, {
          headers: getAuthHeaders()
        });
        if (res.ok) {
          serverStats = await res.json();
        }
      } catch (e) {}
    }

    if (!isBackendAdminSession() && localStats) {
      return {
        total_questions: localStats.overview?.total_questions || 0,
        answered_count: localStats.overview?.total_answered || 0,
        correct_count: localStats.overview?.total_correct || 0,
        wrong_count: localStats.overview?.total_wrong || 0,
        killed_count: localStats.overview?.total_killed || 0,
        study_time_minutes: Math.round((localStats.overview?.total_study_seconds || 0) / 60),
        accuracy: localStats.overview?.total_answered > 0
          ? Math.round((localStats.overview.total_correct / localStats.overview.total_answered) * 1000) / 10
          : 0,
        overview: localStats.overview,
        categories: localStats.categories || [],
        daily_trends: localStats.daily_trends || []
      };
    }

    const localAns = (localStats && localStats.overview?.total_answered) || 0;
    const serverAns = (serverStats && serverStats.overview && serverStats.overview.total_answered) || 0;
    const answered = Math.max(localAns, serverAns);

    const localCor = (localStats && localStats.overview?.total_correct) || 0;
    const serverCor = (serverStats && serverStats.overview && serverStats.overview.total_correct) || 0;
    const correct = Math.max(localCor, serverCor);

    const localWrong = (localStats && localStats.overview?.total_wrong) || 0;
    const serverWrong = (serverStats && serverStats.overview && serverStats.overview.total_wrong) || 0;
    const wrong = Math.max(localWrong, serverWrong);

    const localKilled = (localStats && localStats.overview?.total_killed) || 0;
    const serverKilled = (serverStats && serverStats.overview && serverStats.overview.total_killed) || 0;
    const killed = Math.max(localKilled, serverKilled);

    const localMin = (localStats && (localStats.overview?.total_study_seconds / 60)) || 0;
    const serverSec = (serverStats && serverStats.overview && serverStats.overview.total_study_seconds) || 0;
    const studyMin = Math.max(localMin, Math.round(serverSec / 60));

    const accuracy = answered > 0 ? Math.round((correct / answered) * 1000) / 10 : 0;
    const dailyTrends = mergeDailyTrends(localStats?.daily_trends || [], serverStats?.daily_trends || []);
    const today = dailyTrends.find(day => day.date === studyDate()) || {};

    return {
      total_questions: Math.max(localStats?.overview?.total_questions || 0, serverStats?.overview?.total_questions || 0),
      answered_count: answered,
      correct_count: correct,
      wrong_count: wrong,
      killed_count: killed,
      study_time_minutes: studyMin,
      accuracy,
      overview: {
        total_questions: Math.max(localStats?.overview?.total_questions || 0, serverStats?.overview?.total_questions || 0),
        total_answered: answered,
        total_correct: correct,
        total_wrong: wrong,
        total_killed: killed,
        total_notes: localStats?.overview?.total_notes ?? serverStats?.overview?.total_notes ?? 0,
        total_study_seconds: studyMin * 60,
        today_study_seconds: today.study_seconds || 0,
        today_answered: today.answered || 0
      },
      categories: (serverStats && serverStats.categories) || (localStats && localStats.categories) || [],
      daily_trends: dailyTrends
    };
  },

  async getNetworkInfo() {
    if (await detectMode()) {
      return { local_ip: '127.0.0.1', is_cloud: true };
    }
    try {
      const res = await fetch(`${API_BASE}/system/network-info`);
      if (!res.ok) throw new Error();
      return await res.json();
    } catch {
      return { local_ip: '127.0.0.1', is_cloud: true };
    }
  },

  // 跨端数据同步与备份
  exportData() {
    return localStore.exportData();
  },

  exportDataAsCode() {
    return localStore.exportDataAsCode();
  },

  parseSyncInput(input) {
    return localStore.parseSyncInput(input);
  },

  importData(input, mode = 'merge') {
    return localStore.importData(input, mode);
  },

  clearAllUserData() {
    return localStore.clearAllUserData();
  },

  // ==========================================
  // 管理后台与防火墙控制面板 API
  // ==========================================
  async getRegisterConfig() {
    try {
      const res = await fetch(`${API_BASE}/auth/register-config`);
      if (!res.ok) throw new Error();
      return await res.json();
    } catch {
      return { allow_registration: true, invite_code_required: true };
    }
  },

  async getTraffic(ip = '', signal, visitorType = 'all') {
    const token = auth.authToken.value || sessionStorage.getItem('policy_auth_token') || localStorage.getItem('policy_auth_token') || '';
    const res = await fetch(`${API_BASE}/admin/traffic?visitor_type=${encodeURIComponent(visitorType)}${ip ? '&ip=' + encodeURIComponent(ip) : ''}`, {
      headers: { Authorization: `Bearer ${token}` }, signal
    });
    if (!res.ok) {
      const error = await res.json().catch(() => ({}));
      const failure = new Error(error.detail || '访问统计加载失败');
      failure.status = res.status;
      throw failure;
    }
    return res.json();
  },

  async kickIp(ip, durationSeconds = 300) {
    const res = await fetch(`${API_BASE}/admin/traffic/kick-ip`, {
      method: 'POST',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ ip, duration_seconds: durationSeconds })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || '强制下线失败');
    }
    return data;
  },

  async unbanIp(ip) {
    const res = await fetch(`${API_BASE}/admin/traffic/kick-ip?ip=${encodeURIComponent(ip)}`, {
      method: 'DELETE',
      headers: getAuthHeaders()
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || '解除限制失败');
    }
    return data;
  },

  async resetUserPassword(userId, newPassword) {
    const res = await fetch(`${API_BASE}/admin/users/${userId}/reset-password`, {
      method: 'POST',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ new_password: newPassword })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || '重置密码失败');
    }
    return data;
  },

  async getActiveAnnouncement() {
    if (await detectMode()) return { announcement: null, auto_prank: null, quiz_feedback: null };
    try {
      const res = await fetch(`${API_BASE}/system/announcement`, {
        headers: getAuthHeaders()
      });
      if (!res.ok) return { announcement: null, auto_prank: null, quiz_feedback: null };
      const data = await res.json();
      return {
        announcement: data.announcement || null,
        auto_prank: data.auto_prank || null,
        quiz_feedback: data.quiz_feedback || null
      };
    } catch {
      return { announcement: null, auto_prank: null, quiz_feedback: null };
    }
  },

  async getQuizFeedbackConfig() {
    const res = await fetch(`${API_BASE}/admin/quiz-feedback-config`, {
      headers: getAuthHeaders({ 'Accept': 'application/json' })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '获取刷题奖惩配置失败');
    return data;
  },

  async updateQuizFeedbackConfig(payload) {
    const res = await fetch(`${API_BASE}/admin/quiz-feedback-config`, {
      method: 'POST',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload)
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '更新刷题奖惩配置失败');
    return data;
  },

  async getAdminMedia(category = '') {
    const q = category ? `?category=${encodeURIComponent(category)}` : '';
    const res = await fetch(`${API_BASE}/admin/media${q}`, {
      headers: getAuthHeaders({ 'Accept': 'application/json' })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '获取自定义图库失败');
    return data;
  },

  async uploadAdminMedia(payload) {
    const res = await fetch(`${API_BASE}/admin/media/upload`, {
      method: 'POST',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload)
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '上传图片失败');
    return data;
  },

  async deleteAdminMedia(mediaId) {
    const res = await fetch(`${API_BASE}/admin/media/${mediaId}`, {
      method: 'DELETE',
      headers: getAuthHeaders()
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '删除图片失败');
    return data;
  },

  async getPrankConfig() {
    const res = await fetch(`${API_BASE}/admin/prank-config`, {
      headers: getAuthHeaders({ 'Accept': 'application/json' })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '获取定时突脸配置失败');
    return data;
  },

  async updatePrankConfig(payload) {
    const res = await fetch(`${API_BASE}/admin/prank-config`, {
      method: 'POST',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload)
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '保存定时突脸配置失败');
    return data;
  },

  async getAdminAnnouncements() {
    const res = await fetch(`${API_BASE}/admin/announcements`, {
      headers: getAuthHeaders({ 'Accept': 'application/json' })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '获取公告列表失败');
    return data;
  },

  async createAdminAnnouncement(payload) {
    const res = await fetch(`${API_BASE}/admin/announcements`, {
      method: 'POST',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload)
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '发布公告失败');
    return data;
  },

  async updateAdminAnnouncement(annId, payload) {
    const res = await fetch(`${API_BASE}/admin/announcements/${annId}`, {
      method: 'PUT',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload)
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '更新公告失败');
    return data;
  },

  async deleteAdminAnnouncement(annId) {
    const res = await fetch(`${API_BASE}/admin/announcements/${annId}`, {
      method: 'DELETE',
      headers: getAuthHeaders()
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '删除公告失败');
    return data;
  },

  async repushAdminAnnouncement(annId) {
    const res = await fetch(`${API_BASE}/admin/announcements/${annId}/repush`, {
      method: 'POST',
      headers: getAuthHeaders()
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '重新推送失败');
    return data;
  },

  async stopAllAnnouncements() {
    const res = await fetch(`${API_BASE}/admin/announcements/stop-all`, {
      method: 'POST',
      headers: getAuthHeaders()
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || '一键停用失败');
    return data;
  },

  async getAdminStats() {
    const token = sessionStorage.getItem('policy_auth_token') || localStorage.getItem('policy_auth_token') || '';
    const res = await fetch(`${API_BASE}/admin/stats`, {
      headers: {
        'Accept': 'application/json',
        'Authorization': `Bearer ${token}`
      }
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || '获取管理后台数据失败');
    }
    return await res.json();
  },

  async getAdminUsers() {
    const token = sessionStorage.getItem('policy_auth_token') || localStorage.getItem('policy_auth_token') || '';
    const res = await fetch(`${API_BASE}/admin/users`, {
      headers: {
        'Accept': 'application/json',
        'Authorization': `Bearer ${token}`
      }
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || '获取用户列表失败');
    }
    return await res.json();
  },

  async syncKvdbUsers() {
    const token = sessionStorage.getItem('policy_auth_token') || localStorage.getItem('policy_auth_token') || '';
    const res = await fetch(`${API_BASE}/admin/users/sync-kvdb`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`
      }
    });
    if (!res.ok) throw new Error('同步公网用户失败');
    return await res.json();
  },

  async updateUserStatus(userId, isActive) {
    const token = sessionStorage.getItem('policy_auth_token') || localStorage.getItem('policy_auth_token') || '';
    const res = await fetch(`${API_BASE}/admin/users/${userId}/status`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      },
      body: JSON.stringify({ is_active: isActive })
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || '更新用户状态失败');
    }
    return await res.json();
  },

  async deleteUser(userId) {
    const token = sessionStorage.getItem('policy_auth_token') || localStorage.getItem('policy_auth_token') || '';
    const res = await fetch(`${API_BASE}/admin/users/${userId}`, {
      method: 'DELETE',
      headers: {
        'Authorization': `Bearer ${token}`
      }
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || '删除用户失败');
    }
    return await res.json();
  },

  async getAdminSettings() {
    const token = sessionStorage.getItem('policy_auth_token') || localStorage.getItem('policy_auth_token') || '';
    const res = await fetch(`${API_BASE}/admin/settings`, {
      headers: {
        'Authorization': `Bearer ${token}`
      }
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || '获取系统安全设置失败');
    }
    return await res.json();
  },

  async updateAdminSettings(settings) {
    const token = sessionStorage.getItem('policy_auth_token') || localStorage.getItem('policy_auth_token') || '';
    const res = await fetch(`${API_BASE}/admin/settings`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      },
      body: JSON.stringify(settings)
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || '更新系统安全设置失败');
    }
    return await res.json();
  }
};
