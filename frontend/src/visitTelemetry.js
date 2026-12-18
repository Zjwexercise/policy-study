// 只上报站点内页面标识；不读取笔记、答题内容、完整URL或外站浏览历史。
export function startVisitorTracking({ getPage, getToken, getBase }) {
  const makeId = () => globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
  let session;
  try { session = sessionStorage.getItem('site_visit_session'); if (!session) { session = makeId(); sessionStorage.setItem('site_visit_session', session); } }
  catch { session = makeId(); }
  let viewId = makeId();
  let knownAppVersion = '';
  function pulse(forceHidden = false) {
    const base = getBase();
    if (!base) return;
    const token = getToken();
    const headers = { 'Content-Type': 'application/json' };
    if (token) headers.Authorization = `Bearer ${token}`;
    fetch(`${base}/api/visit/pulse`, {
      method: 'POST', headers, keepalive: true,
      body: JSON.stringify({ session_id: session, view_id: viewId, page: getPage()==='xiao4-essays'?'materials':getPage(), visible: !forceHidden && document.visibilityState === 'visible' })
    }).then(async res => {
      if (!res) return;
      if (res.status === 503) {
        window.dispatchEvent(new CustomEvent('policy-server-error'));
        return;
      }
      if (res.ok) {
        const data = await res.json().catch(() => null);
        if (data?.app_version) {
          if (!knownAppVersion) {
            knownAppVersion = data.app_version;
          } else if (knownAppVersion !== data.app_version) {
            // 检测到服务端发布了新版前端，自动刷新页面以同步最新图片与功能，防止旧缓存回退到大肥鱼
            window.location.reload();
            return;
          }
        }
        if (data && (data.announcement || data.auto_prank || data.quiz_feedback)) {
          window.dispatchEvent(new CustomEvent('policy-announcement', { detail: data }));
        }
      }
    }).catch(() => {});
  }
  function pageChanged() { viewId = makeId(); pulse(); }
  function visibilityChanged() { pulse(); }
  function leave() { pulse(true); }
  function returnPage() { pulse(); }
  pulse();
  const timer = setInterval(() => { if (document.visibilityState === 'visible') pulse(); }, 8000);
  document.addEventListener('visibilitychange', visibilityChanged);
  window.addEventListener('pagehide', leave);
  window.addEventListener('pageshow', returnPage);
  return { pageChanged, stop() { clearInterval(timer); document.removeEventListener('visibilitychange', visibilityChanged); window.removeEventListener('pagehide', leave); window.removeEventListener('pageshow', returnPage); } };
}
