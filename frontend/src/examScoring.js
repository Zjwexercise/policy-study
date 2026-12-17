export function normalizeAnswer(value) {
  return [...new Set(String(value || '').toUpperCase().replace(/[\s,，、;；]/g, '').split(''))].sort().join('');
}

export function gradePaper(questions, answers) {
  if (!questions.length) throw new Error('试卷没有题目');
  const rows = questions.map(q => {
    const keys = (q.options || []).map(o => o.key);
    const expected = normalizeAnswer(q.answer);
    if (!['single', 'multiple'].includes(q.question_type) || !expected ||
        [...expected].some(k => !keys.includes(k)) ||
        (q.question_type === 'single' && expected.length !== 1)) {
      throw new Error(`第 ${q.question_num} 题答案或题型不完整，请先校对题库`);
    }
    const answer = normalizeAnswer(answers[q.id]);
    const points = q.question_type === 'multiple' ? 2 : 1;
    return { ...q, userAnswer: answer, correct: answer === expected, points, earned: answer === expected ? points : 0 };
  });
  return {
    rows,
    score: rows.reduce((s, q) => s + q.earned, 0),
    maxScore: rows.reduce((s, q) => s + q.points, 0),
    singleScore: rows.filter(q => q.question_type === 'single').reduce((s, q) => s + q.earned, 0),
    multipleScore: rows.filter(q => q.question_type === 'multiple').reduce((s, q) => s + q.earned, 0),
    unanswered: rows.filter(q => !q.userAnswer).length,
    correctCount: rows.filter(q => q.correct).length
  };
}

// 普通刷题答题卡：只统计已提交答案，保持与题号颜色一致。
export function summarizePracticeScore(questions) {
  const totals = { score: 0, maxScore: 0, singleScore: 0, singleMax: 0, multipleScore: 0, multipleMax: 0, answered: 0 };
  for (const q of questions) {
    const multiple = ['multiple', '多选', '多选题'].includes(q.question_type);
    const single = ['single', '单选', '单选题'].includes(q.question_type);
    if (!multiple && !single) continue;
    const points = multiple ? 2 : 1;
    const submitted = q.user_answer !== null && q.user_answer !== undefined && q.user_answer !== '';
    const correct = submitted && (q.is_correct === true || q.is_correct === 1);
    totals.maxScore += points;
    totals[multiple ? 'multipleMax' : 'singleMax'] += points;
    if (submitted) totals.answered++;
    if (correct) {
      totals.score += points;
      totals[multiple ? 'multipleScore' : 'singleScore'] += points;
    }
  }
  return totals;
}
