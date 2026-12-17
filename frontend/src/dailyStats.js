// 按北京时间归档；ISO 时间仍可保留在原始事件中。
export function studyDate(value = new Date()) {
  const time = new Date(value).getTime();
  return Number.isFinite(time) ? new Date(time + 8 * 3600000).toISOString().slice(0, 10) : '';
}

export function recordDailyAnswer(storage, question, correct, now = new Date()) {
  const timestamp = new Date(now).toISOString();
  // 不可变事件键让现有跨端合并保留两端记录；展示时同一天同题去重。
  const suffix = globalThis.crypto?.randomUUID?.() || Math.random().toString(36).slice(2);
  const key = `policy_daily_answer_${timestamp}_${suffix}`;
  storage.setItem(key, JSON.stringify({ date: studyDate(now), timestamp, questionId: String(question.id), correct: !!correct }));
}

export function readDailyAnswers(storage) {
  const latest = new Map();
  for (let i = 0; i < storage.length; i++) {
    const key = storage.key(i);
    if (!key?.startsWith('policy_daily_answer_')) continue;
    try {
      const event = JSON.parse(storage.getItem(key));
      if (!/^\d{4}-\d{2}-\d{2}$/.test(event.date) || !event.questionId || !event.timestamp) continue;
      const id = `${event.date}:${event.questionId}`;
      if (!latest.has(id) || event.timestamp > latest.get(id).timestamp) latest.set(id, event);
    } catch { /* 忽略损坏的单条记录，保留其他日期 */ }
  }
  const days = {};
  for (const event of latest.values()) {
    const day = days[event.date] ||= { answered: 0, correct: 0, wrong: 0 };
    day.answered++;
    day[event.correct ? 'correct' : 'wrong']++;
  }
  return days;
}

export function mergeDailyTrends(local = [], server = []) {
  const days = new Map(local.map(day => [day.date, { ...day }]));
  for (const remote of server) {
    const current = days.get(remote.date);
    if (!current) { days.set(remote.date, { ...remote }); continue; }
    // 两边可能记录同一次作答，不相加；正误数始终采用同一个来源。
    const counts = Number(remote.answered) > Number(current.answered) ? remote : current;
    const seconds = Math.max(Number(current.study_seconds) || 0, Number(remote.study_seconds) || 0);
    days.set(remote.date, { ...current, answered: counts.answered, correct: counts.correct, wrong: counts.wrong,
      history_missing: counts.answered == null, count_source: counts.count_source || 'dated-record',
      accuracy: counts.correct == null ? null : counts.answered ? Math.round(counts.correct / counts.answered * 1000) / 10 : 0,
      study_seconds: seconds, study_minutes: Math.round(seconds / 6) / 10 });
  }
  return [...days.values()].sort((a, b) => a.date.localeCompare(b.date));
}

export function legacyDailyCounts(storage, logs = {}) {
  const counts = {};
  for (const [date, value] of Object.entries(logs)) {
    if (/^\d{4}-\d{2}-\d{2}$/.test(date) && value && typeof value === 'object' && Number.isInteger(value.question_count) && value.question_count >= 0) counts[date] = value.question_count;
  }
  for (let i=0;i<storage.length;i++) {
    const key=storage.key(i);if(!key?.startsWith('policy_daily_summary_'))continue;
    try {const e=JSON.parse(storage.getItem(key));if(/^\d{4}-\d{2}-\d{2}$/.test(e.date)&&Number.isInteger(e.answered)&&e.answered>=0)counts[e.date]=Math.max(counts[e.date] || 0,e.answered);}catch{}
  }
  return counts;
}

// 旧汇总只有题数，不伪造题号、作答时间、正误或正确率。
export function preserveLegacyDailyCounts(storage, logs) {
  for (const [date, answered] of Object.entries(legacyDailyCounts(storage, logs))) {
    const key=`policy_daily_summary_${date}_${answered}`;
    if(storage.getItem(key)==null)storage.setItem(key,JSON.stringify({date,answered,source:'legacy-summary'}));
  }
}

export function buildDailyHistory(storage, logs = {}, {now=new Date(), hasLegacyProgress=false}={}) {
  const today=studyDate(now), events=readDailyAnswers(storage), legacy=legacyDailyCounts(storage,logs);
  const firstEvent=Object.keys(events).sort()[0] || today;
  const end=Date.parse(today+'T00:00:00Z'), min=end-365*86400000;
  const dates=[...Object.keys(logs),...Object.keys(events),...Object.keys(legacy)].filter(d=>/^\d{4}-\d{2}-\d{2}$/.test(d)&&Date.parse(d+'T00:00:00Z')>=min&&d<=today).sort();
  const start=Math.min(end-29*86400000,dates.length?Date.parse(dates[0]+'T00:00:00Z'):end);
  const legacyActivity=hasLegacyProgress || Object.keys(logs).length>0 || Object.keys(legacy).length>0;
  const result=[];
  for(let time=start;time<=end;time+=86400000) {
    const date=new Date(time).toISOString().slice(0,10), event=events[date];
    const summary=legacy[date];
    const useSummary=summary!==undefined && (!event || summary>event.answered);
    const missing=!event && summary===undefined && legacyActivity && date<firstEvent;
    const answered=missing?null:useSummary?summary:event?.answered || 0;
    const correct=missing || useSummary?null:event?.correct || 0, wrong=missing || useSummary?null:event?.wrong || 0;
    const seconds=Number(logs[date]?.duration_seconds ?? logs[date]) || 0;
    result.push({date,display_date:date.slice(5),day_name:['周日','周一','周二','周三','周四','周五','周六'][new Date(time).getUTCDay()],answered,correct,wrong,accuracy:correct==null?null:answered?Math.round(correct/answered*100):0,study_seconds:seconds,study_minutes:Math.round(seconds/6)/10,history_missing:missing,count_source:missing?'missing':useSummary?'legacy-summary':event?'daily-events':'no-answers'});
  }
  return result;
}

export function mergeStudyLogs(target = {}, incoming = {}) {
  const merged = { ...target };
  for (const [day, value] of Object.entries(incoming)) {
    const current = merged[day];
    const seconds = Math.max(Number(current?.duration_seconds ?? current) || 0, Number(value?.duration_seconds ?? value) || 0);
    if ((current && typeof current === 'object') || (value && typeof value === 'object')) {
      merged[day] = { duration_seconds: seconds };
      if (current?.question_count !== undefined || value?.question_count !== undefined) merged[day].question_count = Math.max(Number(current?.question_count) || 0, Number(value?.question_count) || 0);
    } else merged[day] = seconds;
  }
  return merged;
}
