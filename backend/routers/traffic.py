"""第一方站点运行统计；IP、账号关联和访问明细只由管理员接口返回。"""
from contextlib import closing
import hashlib
import ipaddress
import logging
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from typing import Optional, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

import database
from database import get_db
from routers.auth import get_current_admin, get_current_user_from_header, get_client_ip
from routers.system import get_latest_active_announcement, get_scheduled_prank, get_effective_quiz_feedback

router = APIRouter(tags=['traffic'])
PAGES = {'welcome': '首页', 'practice': '答题练习', 'wrong': '错题本', 'killed': '已斩题目',
         'notes': '考点笔记', 'workbooks': '题库中心', 'stats': '学习统计', 'admin': '管理后台', 'recall': '分析题助背', 'materials': '完整资料背诵', 'xiao8-essays': '肖八大题助背'}
_last_cleanup = 0.0
_ban_cache: dict[str, float] = {}
_ban_cache_loaded = False


def _ensure_ban_cache():
    global _ban_cache_loaded
    if _ban_cache_loaded:
        return
    try:
        with closing(sqlite3.connect(database.DB_PATH, timeout=0.5)) as conn:
            now = time.time()
            rows = conn.execute('SELECT ip, banned_until FROM ip_temp_bans WHERE banned_until > ?', (now,)).fetchall()
            _ban_cache.clear()
            for r_ip, until in rows:
                _ban_cache[r_ip] = float(until)
            _ban_cache_loaded = True
    except sqlite3.Error:
        pass


def is_ip_banned(ip: str) -> bool:
    if not ip or ip == 'unknown':
        return False
    _ensure_ban_cache()
    until = _ban_cache.get(ip)
    if not until:
        return False
    if until <= time.time():
        _ban_cache.pop(ip, None)
        try:
            with closing(sqlite3.connect(database.DB_PATH, timeout=0.25)) as conn, conn:
                conn.execute('DELETE FROM ip_temp_bans WHERE ip = ?', (ip,))
        except sqlite3.Error:
            pass
        return False
    return True


def is_admin_request(request: Request) -> bool:
    auth_header = request.headers.get('authorization')
    if not auth_header:
        return False
    parts = auth_header.split()
    if len(parts) != 2 or parts[0].lower() != 'bearer':
        return False
    try:
        with closing(sqlite3.connect(database.DB_PATH, timeout=0.25)) as conn:
            row = conn.execute(
                'SELECT u.role, u.is_active FROM user_tokens t JOIN users u ON t.user_id = u.id WHERE t.token = ?',
                (parts[1],)
            ).fetchone()
            return bool(row and row[0] == 'admin' and row[1] == 1)
    except sqlite3.Error:
        return False


def client_ip(request: Request) -> str:
    try:
        return str(ipaddress.ip_address(get_client_ip(request)))
    except ValueError:
        return 'unknown'


def clean_path(path: str) -> str:
    # 不记录查询参数；参数中可能包含同步口令或其他私人数据。
    return ''.join(c for c in path.split('?', 1)[0] if c.isprintable())[:240]


def cleanup(conn, now):
    global _last_cleanup
    if now - _last_cleanup < 60:
        return
    conn.execute('DELETE FROM site_requests WHERE created_at < ?', (now - 7 * 86400,))
    conn.execute('DELETE FROM site_page_views WHERE created_at < ?', (now - 30 * 86400,))
    conn.execute('DELETE FROM site_sessions WHERE last_seen < ?', (now - 30 * 86400,))
    conn.execute('DELETE FROM site_requests WHERE id < COALESCE((SELECT id FROM site_requests ORDER BY id DESC LIMIT 1 OFFSET 49999), 0)')
    conn.execute('DELETE FROM ip_temp_bans WHERE banned_until <= ?', (now,))
    _last_cleanup = now


def log_request(ip, method, path, status, duration_ms):
    if path in ('/api/visit/pulse', '/api/admin/traffic'):
        return
    try:
        with closing(sqlite3.connect(database.DB_PATH, timeout=0.25)) as conn, conn:
            now = time.time()
            conn.execute('INSERT INTO site_requests (ip, method, path, status, duration_ms, created_at) VALUES (?, ?, ?, ?, ?, ?)',
                         (ip, method[:10], clean_path(path), status, round(duration_ms, 1), now))
            cleanup(conn, now)
    except sqlite3.Error:
        # 统计写入失败不阻断原站点请求，也不记录请求正文或认证凭据。
        logging.getLogger(__name__).debug('Site statistics write skipped')


class VisitPulse(BaseModel):
    session_id: str = Field(min_length=16, max_length=80, pattern=r'^[a-zA-Z0-9_-]+$')
    view_id: str = Field(min_length=16, max_length=80, pattern=r'^[a-zA-Z0-9_-]+$')
    page: str = Field(max_length=20)
    visible: bool = True


_app_version_cache = {"val": "", "ts": 0.0}


def get_app_version() -> str:
    now = time.time()
    if _app_version_cache["val"] and now - _app_version_cache["ts"] < 10:
        return _app_version_cache["val"]
    try:
        idx_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "..", "frontend", "dist", "index.html"
        )
        with open(idx_path, "r", encoding="utf-8") as f:
            m = re.search(r"index-([A-Za-z0-9_-]+)\.js", f.read())
            if m:
                _app_version_cache["val"] = m.group(1)
                _app_version_cache["ts"] = now
                return m.group(1)
    except Exception:
        pass
    return _app_version_cache["val"] or ""


@router.post('/api/visit/pulse')
def visit_pulse(payload: VisitPulse, request: Request, conn: sqlite3.Connection = Depends(get_db)):
    if payload.page not in PAGES:
        raise HTTPException(status_code=422, detail='未知的页面标识')
    uid = None
    cur_user = None
    if request.headers.get('authorization'):
        try:
            cur_user = get_current_user_from_header(request.headers.get('authorization'), conn)
            uid = cur_user['id']
        except HTTPException:
            pass  # 无效凭据不授予账号归属；访问仍按访客统计。
    now = time.time()
    ip = client_ip(request)
    # 心跳仅更新最近状态，不把15秒一次的心跳当作新访问。
    conn.execute('''INSERT INTO site_sessions
        (session_id, ip, user_id, user_agent, page, visible, first_seen, last_seen)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(session_id) DO UPDATE SET ip=excluded.ip, user_id=excluded.user_id,
        user_agent=excluded.user_agent, page=excluded.page, visible=excluded.visible, last_seen=excluded.last_seen''',
        (payload.session_id, ip, uid, request.headers.get('user-agent', '')[:240], payload.page, int(payload.visible), now, now))
    if payload.visible:
        conn.execute('''INSERT OR IGNORE INTO site_page_views
            (view_id, session_id, ip, page, user_id, created_at) VALUES (?, ?, ?, ?, ?, ?)''',
            (payload.view_id, payload.session_id, ip, payload.page, uid, now))
    cleanup(conn, now)
    conn.commit()
    seed = str(uid) if uid else ip
    ann = get_latest_active_announcement(conn, cur_user, seed)
    auto_prank = get_scheduled_prank(conn, cur_user, seed)
    quiz_feedback = get_effective_quiz_feedback(conn, cur_user)
    return {
        'success': True,
        'app_version': get_app_version(),
        'announcement': ann,
        'auto_prank': auto_prank,
        'quiz_feedback': quiz_feedback,
    }


def browser_label(ua):
    for marker, label in [('Edg/', 'Edge'), ('Firefox/', 'Firefox'), ('Chrome/', 'Chrome'), ('Safari/', 'Safari')]:
        if marker in ua:
            return label
    return '其他/未知'


@router.get('/api/admin/traffic')
def traffic_dashboard(request: Request,
                      ip: Optional[str] = Query(None, max_length=64),
                      visitor_type: Literal['all', 'guest', 'account'] = 'all',
                      admin: dict = Depends(get_current_admin),
                      conn: sqlite3.Connection = Depends(get_db)):
    if ip:
        try:
            ip = str(ipaddress.ip_address(ip.strip()))
        except ValueError:
            raise HTTPException(status_code=422, detail='请输入完整的IPv4或IPv6地址')
    now = time.time()
    midnight = datetime.now(timezone(timedelta(hours=8))).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    where = ' AND ip = ?' if ip else ''
    args = [ip] if ip else []
    def scalar(sql, params=()):
        return conn.execute(sql, params).fetchone()[0] or 0
    overview = {
        'online_sessions': scalar('SELECT COUNT(*) FROM site_sessions WHERE visible=1 AND last_seen>=?' + where, [now-60] + args),
        'today_sessions': scalar('SELECT COUNT(*) FROM site_sessions WHERE last_seen>=?' + where, [midnight] + args),
        'today_ips': scalar('SELECT COUNT(DISTINCT ip) FROM site_sessions WHERE last_seen>=?' + where, [midnight] + args),
        'online_guest_sessions': scalar('SELECT COUNT(*) FROM site_sessions WHERE user_id IS NULL AND visible=1 AND last_seen>=?' + where, [now-60] + args),
        'today_guest_sessions': scalar('SELECT COUNT(*) FROM site_sessions WHERE user_id IS NULL AND last_seen>=?' + where, [midnight] + args),
        'today_request_ips': scalar('SELECT COUNT(DISTINCT ip) FROM site_requests WHERE created_at>=?' + where, [midnight] + args),
        'today_page_views': scalar('SELECT COUNT(*) FROM site_page_views WHERE created_at>=?' + where, [midnight] + args),
        'today_requests': scalar('SELECT COUNT(*) FROM site_requests WHERE created_at>=?' + where, [midnight] + args),
        'today_errors': scalar('SELECT COUNT(*) FROM site_requests WHERE created_at>=? AND status>=400' + where, [midnight] + args)
    }
    sql = '''SELECT s.*, u.username, u.nickname FROM site_sessions s
             LEFT JOIN users u ON u.id=s.user_id WHERE s.last_seen>=?'''
    if ip:
        sql += ' AND s.ip=?'
    if visitor_type == 'guest':
        sql += ' AND s.user_id IS NULL'
    elif visitor_type == 'account':
        sql += ' AND s.user_id IS NOT NULL'
    rows = conn.execute(sql + ' ORDER BY (s.visible=1 AND s.last_seen>=' + str(now-60) + ') DESC, s.last_seen DESC LIMIT 100', [now-30*86400] + args).fetchall()
    sessions = []
    for r in rows:
        sessions.append({
            'visitor': hashlib.sha256(r['session_id'].encode()).hexdigest()[:10],
            'ip': r['ip'], 'authenticated': r['user_id'] is not None, 'username': r['username'], 'nickname': r['nickname'],
            'page': r['page'], 'page_name': PAGES.get(r['page'], r['page']),
            'visible': bool(r['visible']), 'online': bool(r['visible'] and r['last_seen'] >= now-60),
            'first_seen': r['first_seen'], 'last_seen': r['last_seen'],
            'browser': browser_label(r['user_agent']),
            'device': '手机/平板' if any(m in r['user_agent'] for m in ['Mobile', 'Android', 'iPhone', 'iPad']) else '桌面/其他'
        })
    requests = [dict(r) for r in conn.execute('''SELECT ip, method, path, status, duration_ms, created_at
        FROM site_requests WHERE created_at>=?''' + where + ' ORDER BY id DESC LIMIT 100', [now-7*86400] + args)]
    top_pages = [dict(r) for r in conn.execute('''SELECT page, COUNT(*) AS views FROM site_page_views
        WHERE created_at>=?''' + where + ' GROUP BY page ORDER BY views DESC', [midnight] + args)]
    for page in top_pages:
        page['name'] = PAGES.get(page['page'], page['page'])
    # 汇总所有来源IP，包括未执行前端脚本的访问；不把这些请求冒认为游客。
    ip_activity = [dict(r) for r in conn.execute("""
        WITH activity AS (
            SELECT ip, created_at AS first_at, created_at AS last_at, 1 AS requests,
                   0 AS page_views, 0 AS guest_sessions, 0 AS account_sessions
            FROM site_requests WHERE created_at>=?
            UNION ALL
            SELECT ip, created_at, created_at, 0, 1, 0, 0
            FROM site_page_views WHERE created_at>=?
            UNION ALL
            SELECT ip, first_seen, last_seen, 0, 0,
                   CASE WHEN user_id IS NULL THEN 1 ELSE 0 END,
                   CASE WHEN user_id IS NOT NULL THEN 1 ELSE 0 END
            FROM site_sessions WHERE last_seen>=?
        )
        SELECT ip, MIN(first_at) AS first_seen, MAX(last_at) AS last_seen,
               SUM(requests) AS requests, SUM(page_views) AS page_views,
               SUM(guest_sessions) AS guest_sessions, SUM(account_sessions) AS account_sessions
        FROM activity WHERE 1=1
    """ + where + ' GROUP BY ip ORDER BY last_seen DESC LIMIT 100', [now-7*86400]*3 + args)]
    for item in ip_activity:
        if item['guest_sessions'] and item['account_sessions']:
            item['source_type'] = '含游客和已登录会话'
        elif item['guest_sessions']:
            item['source_type'] = '有游客会话'
        elif item['account_sessions']:
            item['source_type'] = '有已登录会话'
        else:
            item['source_type'] = '仅请求记录，身份未知'
    # 清理过期封禁并汇总当前生效的临时限制 IP
    conn.execute('DELETE FROM ip_temp_bans WHERE banned_until <= ?', (now,))
    ban_rows = conn.execute('SELECT ip, banned_until FROM ip_temp_bans WHERE banned_until > ? ORDER BY banned_until DESC', (now,)).fetchall()
    ban_map = {r['ip']: float(r['banned_until']) for r in ban_rows}
    _ban_cache.clear()
    _ban_cache.update(ban_map)
    active_bans = [
        {'ip': b_ip, 'banned_until': until, 'remaining_seconds': max(1, int(until - now))}
        for b_ip, until in ban_map.items()
    ]
    for s in sessions:
        s['is_banned'] = s['ip'] in ban_map
        s['banned_until'] = ban_map.get(s['ip'])
    for item in ip_activity:
        item['is_banned'] = item['ip'] in ban_map
        item['banned_until'] = ban_map.get(item['ip'])
    return {'overview': overview, 'sessions': sessions, 'requests': requests, 'top_pages': top_pages,
            'ip_activity': ip_activity, 'active_bans': active_bans, 'current_admin_ip': client_ip(request),
            'visitor_type': visitor_type,
            'generated_at': now, 'online_window_seconds': 60, 'retention_days': {'requests': 7, 'sessions': 30}}


class KickIpRequest(BaseModel):
    ip: str = Field(..., min_length=3, max_length=64)
    duration_seconds: int = Field(default=300, ge=30, le=86400)


@router.post('/api/admin/traffic/kick-ip')
def kick_ip_temporarily(
    payload: KickIpRequest,
    request: Request,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    """强制指定 IP 下线并临时屏蔽指定时长（默认5分钟），对端仅显示服务器异常"""
    try:
        norm_ip = str(ipaddress.ip_address(payload.ip.strip()))
    except ValueError:
        raise HTTPException(status_code=422, detail='请输入有效的 IPv4 或 IPv6 地址')

    if norm_ip == client_ip(request):
        raise HTTPException(status_code=400, detail='不能对当前管理员自己的 IP 执行强制下线')

    now = time.time()
    banned_until = now + payload.duration_seconds
    cursor = conn.cursor()
    cursor.execute(
        'INSERT OR REPLACE INTO ip_temp_bans (ip, banned_until, created_by, created_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP)',
        (norm_ip, banned_until, admin['id'])
    )
    # 同步吊销该 IP 关联的非管理员账号登录 Token，并将在线会话置为离线
    cursor.execute("""
        DELETE FROM user_tokens
        WHERE user_id IN (
            SELECT DISTINCT s.user_id
            FROM site_sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.ip = ? AND s.user_id IS NOT NULL AND COALESCE(u.role, 'user') != 'admin'
        )
    """, (norm_ip,))
    cursor.execute('UPDATE site_sessions SET visible = 0 WHERE ip = ?', (norm_ip,))
    conn.commit()

    _ensure_ban_cache()
    _ban_cache[norm_ip] = banned_until
    return {
        'success': True,
        'ip': norm_ip,
        'banned_until': banned_until,
        'duration_seconds': payload.duration_seconds,
        'message': f'已强制下线 {norm_ip}（限制 {payload.duration_seconds // 60} 分钟）'
    }


@router.delete('/api/admin/traffic/kick-ip')
def unban_ip(
    ip: str = Query(..., min_length=3, max_length=64),
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    """提前解除对指定 IP 的临时下线限制"""
    try:
        norm_ip = str(ipaddress.ip_address(ip.strip()))
    except ValueError:
        raise HTTPException(status_code=422, detail='请输入有效的 IPv4 或 IPv6 地址')

    conn.execute('DELETE FROM ip_temp_bans WHERE ip = ?', (norm_ip,))
    conn.commit()
    _ban_cache.pop(norm_ip, None)
    return {'success': True, 'ip': norm_ip, 'message': f'已解除 {norm_ip} 的限制'}
