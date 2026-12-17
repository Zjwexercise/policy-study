// 关键词核对只提供记忆线索，不替代对论证正确性的判断。
export function normalizeRecall(value) {
  return String(value || '').normalize('NFKC').toLowerCase().replace(/[\s\p{P}\p{S}]/gu, '');
}
export function checkRecallPoints(card, text) {
  const input = normalizeRecall(text);
  return card.points.map(point => ({ ...point, found: point.aliases.filter(term => input.includes(normalizeRecall(term))) }));
}
export function checkRecallBlanks(card, answers) {
  return card.blanks.map(blank => ({ ...blank, value: answers[blank.id] || '', correct: [blank.answer, ...blank.aliases].some(term => normalizeRecall(term) === normalizeRecall(answers[blank.id])) }));
}
export function recallSegments(template) {
  return template.split(/(\{\{\d+\}\})/g).filter(Boolean).map(text => {
    const match = text.match(/^\{\{(\d+)\}\}$/);
    return match ? { blank: match[1] } : { text };
  });
}
export function readRecallEvents(storage, owner) {
  const prefix = owner === 'guest' ? 'recall_guest_event_' : 'policy_recall_event_';
  const events = [];
  for (let i = 0; i < storage.length; i++) {
    const key = storage.key(i);
    if (!key?.startsWith(prefix)) continue;
    try {
      const event = JSON.parse(storage.getItem(key));
      if (event.owner === owner && event.cardId && Number.isFinite(event.createdAt)) events.push(event);
    } catch { /* 保留其他有效事件 */ }
  }
  return events.sort((a, b) => a.createdAt - b.createdAt || String(a.id).localeCompare(String(b.id)));
}
export function appendRecallEvent(storage, owner, payload, now = Date.now()) {
  const id = globalThis.crypto?.randomUUID?.() || `${now}-${Math.random().toString(36).slice(2)}`;
  const event = { ...payload, owner, id, createdAt: now };
  storage.setItem(`${owner === 'guest' ? 'recall_guest_event_' : 'policy_recall_event_'}${id}`, JSON.stringify(event));
  return event;
}
export function reviewSchedule(rating, assisted, now = Date.now()) {
  const actual = rating === 'independent' && assisted ? 'assisted' : rating;
  const delay = actual === 'again' ? 10 * 60000 : actual === 'assisted' ? 86400000 : 3 * 86400000;
  return { rating: actual, dueAt: now + delay };
}
export function latestRecallByCard(events, kind = 'review') {
  return Object.fromEntries(events.filter(event => event.kind === kind).map(event => [event.cardId, event]));
}
// 原文选词挖空：只接受本节确实存在的短语，重叠短语只保留较长的一项。
export function literalCloze(text, terms) {
  const selected = [];
  for (const term of [...new Set(terms)].sort((a,b) => b.length-a.length)) {
    const at = text.indexOf(term);
    if (at < 0 || !term.trim()) continue;
    if (!selected.some(v => at < v.at + v.term.length && v.at < at + term.length)) selected.push({at,term});
  }
  selected.sort((a,b)=>a.at-b.at);
  let cursor=0;let template='';const blanks=[];
  for (const [index,item] of selected.entries()) {
    const id=String(index+1);template+=text.slice(cursor,item.at)+`{{${id}}}`;cursor=item.at+item.term.length;
    blanks.push({id,answer:item.term,aliases:[]});
  }
  template+=text.slice(cursor);
  return {template,blanks,deepTemplate:blanks.map(b=>`关键词${b.id}：{{${b.id}}}`).join('\n')};
}
