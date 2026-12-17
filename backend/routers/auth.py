import hashlib
import secrets
import json
import sqlite3
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from fastapi import APIRouter, HTTPException, Depends, Header, Request
from pydantic import BaseModel, Field

from database import get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])

# 内存级 IP 限流字典：ip -> [timestamp, ...]
_ip_register_records: Dict[str, List[datetime]] = {}
_ip_login_failures: Dict[str, List[datetime]] = {}

def get_client_ip(request: Request) -> str:
    """获取真实客户端 IP（仅当直连来源为本机反向代理时信任 X-Real-IP）"""
    host = request.client.host if request.client else "127.0.0.1"
    if host in ("127.0.0.1", "::1", "localhost"):
        forwarded = request.headers.get("x-real-ip") or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if forwarded:
            return forwarded
    return host

def check_ip_rate_limit(client_ip: str, max_requests: int = 3, window_seconds: int = 60):
    """防脚本爆破与批量恶意注册：限制同 IP 在指定时间内最多注册次数"""
    now = datetime.now()
    cutoff = now - timedelta(seconds=window_seconds)
    
    # 清理过期记录
    timestamps = [t for t in _ip_register_records.get(client_ip, []) if t > cutoff]
    if len(timestamps) >= max_requests:
        raise HTTPException(
            status_code=429,
            detail=f"注册请求过于频繁，为防止机器人恶意灌水，请 {window_seconds} 秒后再试。"
        )
    timestamps.append(now)
    _ip_register_records[client_ip] = timestamps

def check_ip_login_limit(client_ip: str, max_failures: int = 8, window_seconds: int = 300):
    """防密码暴力破解：同一 IP 在窗口期内连续登录失败达到上限则暂时锁定"""
    now = datetime.now()
    cutoff = now - timedelta(seconds=window_seconds)
    failures = [t for t in _ip_login_failures.get(client_ip, []) if t > cutoff]
    if failures:
        _ip_login_failures[client_ip] = failures
    else:
        _ip_login_failures.pop(client_ip, None)
    if len(failures) >= max_failures:
        raise HTTPException(
            status_code=429,
            detail="登录失败次数过多，为保障账号安全，请 5 分钟后再试。"
        )

def record_ip_login_failure(client_ip: str):
    _ip_login_failures.setdefault(client_ip, []).append(datetime.now())

def clear_ip_login_failures(client_ip: str):
    _ip_login_failures.pop(client_ip, None)

def hash_password(password: str, salt: str) -> str:
    """使用 PBKDF2-HMAC-SHA256 进行密码哈希，具备高强度防暴力破解"""
    return hashlib.pbkdf2_hmac(
        'sha256', 
        password.encode('utf-8'), 
        salt.encode('utf-8'), 
        100000
    ).hex()

def verify_password(password: str, salt: str, expected_hash: str) -> bool:
    return secrets.compare_digest(hash_password(password, salt), expected_hash)

class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=32, description="登录账号（支持11位手机号或英文数字账号）")
    phone: Optional[str] = Field(None, max_length=20, description="手机号码（选填）")
    password: str = Field(..., min_length=4, max_length=64, description="登录密码")
    nickname: Optional[str] = Field(None, max_length=32, description="用户昵称")
    invite_code: Optional[str] = Field(None, max_length=64, description="注册专属邀请口令")

class LoginRequest(BaseModel):
    username: str = Field(..., description="登录账号（支持用户名或11位手机号）")
    password: str = Field(..., description="登录密码")

class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1, max_length=64, description="原登录密码")
    new_password: str = Field(..., min_length=4, max_length=64, description="新登录密码")

class SyncRequest(BaseModel):
    client_records: Dict[str, Any] = Field(default_factory=dict, description="客户端新增或更新的做题记录")
    client_stats: Dict[str, Any] = Field(default_factory=dict, description="客户端学习时长与做题统计")

def get_current_user_from_header(
    authorization: Optional[str] = Header(None),
    conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    if not authorization:
        raise HTTPException(status_code=401, detail="未提供身份认证凭据，请先登录")
    
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != 'bearer':
        raise HTTPException(status_code=401, detail="认证凭据格式不正确")
    
    token = parts[1]
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.id, u.username, u.phone, u.nickname, u.avatar, u.role, u.is_active, u.created_at
        FROM user_tokens t
        JOIN users u ON t.user_id = u.id
        WHERE t.token = ?
    """, (token,))
    row = cursor.fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="登录凭据已过期或无效，请重新登录")
    
    if row["is_active"] == 0:
        raise HTTPException(status_code=403, detail="该账号已被管理员封禁，无法使用系统服务")
    
    return {
        "id": row["id"],
        "username": row["username"],
        "phone": row["phone"] or "",
        "nickname": row["nickname"],
        "avatar": row["avatar"],
        "role": row["role"] or "user",
        "is_active": row["is_active"],
        "created_at": row["created_at"]
    }

def get_current_admin(
    current_user: dict = Depends(get_current_user_from_header)
) -> dict:
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权访问管理员后台，需要超级管理员权限")
    return current_user

def get_optional_user_from_header(
    authorization: Optional[str] = Header(None),
    conn: sqlite3.Connection = Depends(get_db)
) -> Optional[dict]:
    """解析可选 Bearer Token：未登录或无效返回 None（游客模式），有效返回当前用户"""
    if not authorization:
        return None
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1]
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.id, u.username, u.phone, u.nickname, u.avatar, u.role, u.is_active, u.created_at
        FROM user_tokens t
        JOIN users u ON t.user_id = u.id
        WHERE t.token = ?
    """, (token,))
    row = cursor.fetchone()
    if not row or row["is_active"] == 0:
        return None
    return {
        "id": row["id"],
        "username": row["username"],
        "phone": row["phone"] or "",
        "nickname": row["nickname"],
        "avatar": row["avatar"],
        "role": row["role"] or "user",
        "is_active": row["is_active"],
        "created_at": row["created_at"],
    }

def is_admin_user(user: Optional[dict]) -> bool:
    return bool(user and user.get("role") == "admin")

@router.get("/register-config")
def get_register_config(conn: sqlite3.Connection = Depends(get_db)):
    """获取公开的注册安全策略配置"""
    cursor = conn.cursor()
    cursor.execute("SELECT key, value FROM system_settings WHERE key IN ('allow_registration', 'invite_code_enabled')")
    settings = dict(cursor.fetchall())
    return {
        "allow_registration": settings.get("allow_registration", "true").lower() == "true",
        "invite_code_required": settings.get("invite_code_enabled", "true").lower() == "true"
    }

@router.post("/register")
def register(
    req: RegisterRequest, 
    request: Request,
    conn: sqlite3.Connection = Depends(get_db)
):
    # 1. 检查 IP 注册频率（防脚本刷爆）
    client_ip = get_client_ip(request)
    check_ip_rate_limit(client_ip)

    cursor = conn.cursor()

    # 2. 检查系统注册开关与邀请码
    cursor.execute("SELECT key, value FROM system_settings")
    settings = dict(cursor.fetchall())

    if settings.get("allow_registration", "true").lower() != "true":
        raise HTTPException(status_code=403, detail="系统当前已暂停新用户公开注册，请联系管理员")

    if settings.get("invite_code_enabled", "true").lower() == "true":
        expected_code = settings.get("invite_code", "2027kaoyan").strip()
        user_code = (req.invite_code or "").strip()
        if not user_code or user_code != expected_code:
            raise HTTPException(status_code=400, detail="注册邀请口令不正确，防恶意灌水保护已拦截")

    username = req.username.strip()
    if len(username) < 2:
        raise HTTPException(status_code=400, detail="用户名或手机号不能少于2个字符")
    if len(req.password) < 4:
        raise HTTPException(status_code=400, detail="密码长度不能少于4位")
    
    phone = (req.phone or "").strip()
    # 自动识别 11 位手机号码（以 1 开头的 11 位纯数字）
    import re
    if re.match(r"^1[3-9]\d{9}$", username):
        if not phone:
            phone = username

    nickname = (req.nickname or "").strip() or username

    # 检查用户名或手机号是否已存在
    if phone:
        cursor.execute("SELECT id FROM users WHERE username = ? OR (phone != '' AND phone = ?)", (username, phone))
    else:
        cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
    if cursor.fetchone():
        raise HTTPException(status_code=400, detail="该账号或手机号已被注册，请直接登录或换一个号码")

    salt = secrets.token_hex(16)
    pwd_hash = hash_password(req.password, salt)

    cursor.execute("""
        INSERT INTO users (username, phone, password_hash, salt, nickname, role, is_active)
        VALUES (?, ?, ?, ?, ?, 'user', 1)
    """, (username, phone, pwd_hash, salt, nickname))
    user_id = cursor.lastrowid

    # 初始化该用户的云端存档
    cursor.execute("""
        INSERT INTO user_cloud_data (user_id, records_json, stats_json)
        VALUES (?, '{}', '{}')
    """, (user_id,))

    # 生成长期有效 Token
    token = secrets.token_urlsafe(32)
    cursor.execute("""
        INSERT INTO user_tokens (token, user_id)
        VALUES (?, ?)
    """, (token, user_id))

    conn.commit()

    return {
        "success": True,
        "message": "注册成功",
        "token": token,
        "user": {
            "id": user_id,
            "username": username,
            "phone": phone,
            "nickname": nickname,
            "role": "user"
        },
        "cloud_data": {
            "records": {},
            "stats": {}
        }
    }

@router.post("/login")
def login(
    req: LoginRequest,
    request: Request,
    conn: sqlite3.Connection = Depends(get_db)
):
    client_ip = get_client_ip(request)
    check_ip_login_limit(client_ip)

    account = req.username.strip()
    cursor = conn.cursor()
    # 支持用户名或手机号双重免切换直接登录
    cursor.execute("""
        SELECT id, username, phone, password_hash, salt, nickname, avatar, role, is_active
        FROM users 
        WHERE username = ? OR (phone != '' AND phone = ?)
    """, (account, account))
    row = cursor.fetchone()
    if not row:
        record_ip_login_failure(client_ip)
        raise HTTPException(status_code=400, detail="账号或密码不正确")

    if not verify_password(req.password, row["salt"], row["password_hash"]):
        record_ip_login_failure(client_ip)
        raise HTTPException(status_code=400, detail="账号或密码不正确")

    if row["is_active"] == 0:
        record_ip_login_failure(client_ip)
        raise HTTPException(status_code=403, detail="该账号已被管理员封禁，无法登录系统")

    clear_ip_login_failures(client_ip)

    user_id = row["id"]
    # 更新最后登录时间
    cursor.execute("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = ?", (user_id,))

    # 获取或生成 Token
    token = secrets.token_urlsafe(32)
    cursor.execute("INSERT INTO user_tokens (token, user_id) VALUES (?, ?)", (token, user_id))

    # 获取该用户的全部云端数据
    cursor.execute("SELECT records_json, stats_json FROM user_cloud_data WHERE user_id = ?", (user_id,))
    cdata = cursor.fetchone()
    records = {}
    stats = {}
    if cdata:
        try:
            records = json.loads(cdata["records_json"])
        except Exception:
            records = {}
        try:
            stats = json.loads(cdata["stats_json"])
        except Exception:
            stats = {}

    conn.commit()

    return {
        "success": True,
        "message": "登录成功",
        "token": token,
        "user": {
            "id": user_id,
            "username": row["username"],
            "phone": row["phone"] or "",
            "nickname": row["nickname"],
            "avatar": row["avatar"],
            "role": row["role"] or "user"
        },
        "cloud_data": {
            "records": records,
            "stats": stats
        }
    }

@router.get("/me")
def get_current_user_profile(
    current_user: dict = Depends(get_current_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    cursor = conn.cursor()
    cursor.execute("SELECT updated_at FROM user_cloud_data WHERE user_id = ?", (current_user["id"],))
    row = cursor.fetchone()
    last_sync = row["updated_at"] if row else None

    return {
        "success": True,
        "user": current_user,
        "last_sync": last_sync
    }

@router.post("/sync")
def sync_records(
    req: SyncRequest,
    current_user: dict = Depends(get_current_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    """
    智能云端双向同步：
    将客户端本次上传的记录与云端记录合并（增量智能合并），
    并返回最新合并后的全量数据给客户端。
    """
    user_id = current_user["id"]
    cursor = conn.cursor()

    # 智能读取：首先获取 user_cloud_data 中的全量 JSON
    cursor.execute("SELECT records_json, stats_json FROM user_cloud_data WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()

    server_records = {}
    server_stats = {}
    if row:
        try:
            server_records = json.loads(row["records_json"])
        except Exception:
            server_records = {}
        try:
            server_stats = json.loads(row["stats_json"])
        except Exception:
            server_stats = {}

    # 智能补充：仅管理员账号合并本地原生 user_progress/wrong_book/notes 表，严防普通注册用户读取或污染管理员作答进度
    if current_user.get("role") == "admin":
        try:
            cursor.execute("SELECT workbook_id, question_id, user_answer, is_correct, is_starred, is_killed FROM user_progress")
            for wb_id, q_id, u_ans, is_cor, is_star, is_kill in cursor.fetchall():
                ans_k = f"policy_ans_{wb_id}_{q_id}"
                if ans_k not in server_records and u_ans:
                    server_records[ans_k] = u_ans
                cor_k = f"policy_cor_{q_id}"
                if cor_k not in server_records and is_cor is not None:
                    server_records[cor_k] = "1" if is_cor else "0"
                if is_star and f"policy_star_{q_id}" not in server_records:
                    server_records[f"policy_star_{q_id}"] = "1"
                if is_kill and f"policy_killed_{q_id}" not in server_records:
                    server_records[f"policy_killed_{q_id}"] = "1"

            cursor.execute("SELECT workbook_id, question_id, wrong_count, is_mastered FROM wrong_book")
            for wb_id, q_id, w_cnt, is_mast in cursor.fetchall():
                w_k = f"policy_wrong_cnt_{wb_id}_{q_id}"
                if w_k not in server_records:
                    server_records[w_k] = str(w_cnt or 1)
                if is_mast and f"policy_wrong_master_{q_id}" not in server_records:
                    server_records[f"policy_wrong_master_{q_id}"] = "1"

            cursor.execute("SELECT question_id, content FROM notes WHERE content IS NOT NULL AND content != ''")
            for q_id, content in cursor.fetchall():
                n_k = f"policy_note_{q_id}"
                if n_k not in server_records and content:
                    server_records[n_k] = content
        except Exception:
            pass

    # 清理并对齐各试卷的「二刷重置时间戳墓碑」，防止离线旧缓存覆盖重置操作
    client_rec = dict(req.client_records or {})
    reset_wb_ids = set()
    for key in list(server_records.keys()) + list(client_rec.keys()):
        if key.startswith("policy_wb_reset_at_"):
            wb_part = key[len("policy_wb_reset_at_"):]
            if wb_part.isdigit():
                reset_wb_ids.add(wb_part)

    for wb_str in reset_wb_ids:
        wb_id_int = int(wb_str)
        try:
            s_reset = int(float(server_records.get(f"policy_wb_reset_at_{wb_str}", 0) or 0))
        except (ValueError, TypeError):
            s_reset = 0
        try:
            c_reset = int(float(client_rec.get(f"policy_wb_reset_at_{wb_str}", 0) or 0))
        except (ValueError, TypeError):
            c_reset = 0
        try:
            s_ans_at = int(float(server_records.get(f"policy_wb_ans_at_{wb_str}", 0) or 0))
        except (ValueError, TypeError):
            s_ans_at = 0
        try:
            c_ans_at = int(float(client_rec.get(f"policy_wb_ans_at_{wb_str}", 0) or 0))
        except (ValueError, TypeError):
            c_ans_at = 0

        if c_reset > s_reset and s_ans_at <= c_reset:
            from routers.workbooks import purge_workbook_from_records_dict, reset_workbook_sqlite_data
            cursor.execute("SELECT id FROM questions WHERE workbook_id = ?", (wb_id_int,))
            qids = [r[0] for r in cursor.fetchall()]
            if current_user.get("role") == "admin":
                reset_workbook_sqlite_data(cursor, wb_id_int)
            purge_workbook_from_records_dict(server_records, wb_id_int, qids, c_reset)
        elif s_reset > c_reset and c_ans_at <= s_reset:
            from routers.workbooks import purge_workbook_from_records_dict
            cursor.execute("SELECT id FROM questions WHERE workbook_id = ?", (wb_id_int,))
            qids = [r[0] for r in cursor.fetchall()]
            purge_workbook_from_records_dict(client_rec, wb_id_int, qids, s_reset)

    # 智能合并算法：增量无损合并客户端本次上传的答题、错题、斩题与笔记
    for k, in_val in client_rec.items():
        if not k.startswith("policy_"):
            continue
        s_val = server_records.get(k)

        if k.startswith("policy_wb_reset_at_") or k.startswith("policy_wb_ans_at_"):
            try:
                s_num = int(float(s_val or 0))
            except (ValueError, TypeError):
                s_num = 0
            try:
                in_num = int(float(in_val or 0))
            except (ValueError, TypeError):
                in_num = 0
            server_records[k] = str(max(s_num, in_num))
        elif k.startswith("policy_ans_"):
            if s_val is None:
                server_records[k] = in_val
            else:
                parts = k.split("_")
                qid = parts[3] if len(parts) >= 4 else None
                if qid:
                    s_cor = server_records.get(f"policy_cor_{qid}")
                    in_cor = client_rec.get(f"policy_cor_{qid}")
                    if in_cor == "1" and s_cor != "1":
                        server_records[k] = in_val
                        server_records[f"policy_cor_{qid}"] = "1"
        elif k.startswith("policy_cor_"):
            if s_val is None or (in_val == "1" and s_val != "1"):
                server_records[k] = in_val
        elif k.startswith("policy_wrong_cnt_"):
            s_num = int(s_val or 0)
            in_num = int(in_val or 0)
            server_records[k] = str(max(s_num, in_num))
        elif k.startswith("policy_wrong_master_"):
            if s_val is None or in_val == "1":
                server_records[k] = in_val
        elif k.startswith("policy_killed_") and not k.startswith("policy_killed_at_"):
            if s_val is None or in_val == "1":
                server_records[k] = in_val
        elif k.startswith("policy_killed_at_"):
            if s_val is None:
                server_records[k] = in_val
            elif in_val:
                try:
                    t_s = datetime.fromisoformat(str(s_val))
                    t_in = datetime.fromisoformat(str(in_val))
                    if t_in > t_s:
                        server_records[k] = in_val
                except Exception:
                    server_records[k] = in_val
        elif k.startswith("policy_star_"):
            if s_val is None or in_val == "1":
                server_records[k] = in_val
        elif k.startswith("policy_note_"):
            s_str = str(s_val or "").strip()
            in_str = str(in_val or "").strip()
            if not s_str:
                if in_str:
                    server_records[k] = in_str
            elif in_str and s_str != in_str:
                if in_str not in s_str:
                    server_records[k] = f"{s_str}\n\n[云端合并笔记]:\n{in_str}"
        else:
            if s_val is None:
                server_records[k] = in_val

    # 合并学习时长与每日刷题数统计（兼容时长秒数字值与复杂字典）
    client_stats = req.client_stats or {}
    for date_key, in_stat in client_stats.items():
        if date_key not in server_stats:
            server_stats[date_key] = in_stat
        else:
            if isinstance(server_stats[date_key], dict) and isinstance(in_stat, dict):
                s_sec = server_stats[date_key].get("duration_seconds", 0)
                in_sec = in_stat.get("duration_seconds", 0)
                server_stats[date_key]["duration_seconds"] = max(s_sec, in_sec)
                s_cnt = server_stats[date_key].get("question_count", 0)
                in_cnt = in_stat.get("question_count", 0)
                server_stats[date_key]["question_count"] = max(s_cnt, in_cnt)
            else:
                try:
                    s_num = int(server_stats[date_key] or 0)
                except Exception:
                    s_num = 0
                try:
                    in_num = int(in_stat or 0)
                except Exception:
                    in_num = 0
                server_stats[date_key] = max(s_num, in_num)

    # 保存最新合并数据至 user_cloud_data
    now_str = datetime.now().isoformat()
    cursor.execute("""
        INSERT INTO user_cloud_data (user_id, records_json, stats_json, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            records_json = excluded.records_json,
            stats_json = excluded.stats_json,
            updated_at = excluded.updated_at
    """, (user_id, json.dumps(server_records, ensure_ascii=False), json.dumps(server_stats, ensure_ascii=False), now_str))

    # 同步不是作答：导入的旧进度不创建作答日期，也不覆盖已知日期。
    # 双向核心回写：仅管理员将合并后的进度写回原生 SQLite 表，避免其他用户覆盖公共原生表
    if current_user.get("role") == "admin":
        try:
            for k, val in server_records.items():
                if k.startswith("policy_ans_"):
                    parts = k.split("_")
                    if len(parts) >= 4 and parts[2].isdigit() and parts[3].isdigit():
                        wb_id = int(parts[2])
                        q_id = int(parts[3])
                        cor_val = server_records.get(f"policy_cor_{q_id}")
                        is_cor = 1 if cor_val == "1" else 0
                        is_star = 1 if server_records.get(f"policy_star_{q_id}") == "1" else 0
                        is_kill = 1 if server_records.get(f"policy_killed_{q_id}") == "1" else 0
                        cursor.execute("""
                            INSERT INTO user_progress (workbook_id, question_id, user_answer, is_correct, is_starred, is_killed, answered_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(workbook_id, question_id) DO UPDATE SET
                                user_answer = excluded.user_answer,
                                is_correct = excluded.is_correct,
                                is_starred = excluded.is_starred,
                                is_killed = excluded.is_killed
                        """, (wb_id, q_id, str(val), is_cor, is_star, is_kill, None))
                elif k.startswith("policy_wrong_cnt_"):
                    parts = k.split("_")
                    if len(parts) >= 5 and parts[3].isdigit() and parts[4].isdigit():
                        wb_id = int(parts[3])
                        q_id = int(parts[4])
                        w_cnt = int(val or 1)
                        is_mast = 1 if server_records.get(f"policy_wrong_master_{q_id}") == "1" else 0
                        last_ans = server_records.get(f"policy_ans_{wb_id}_{q_id}", "")
                        cursor.execute("""
                            INSERT INTO wrong_book (workbook_id, question_id, wrong_count, last_wrong_answer, is_mastered, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?)
                            ON CONFLICT(workbook_id, question_id) DO UPDATE SET
                                wrong_count = max(wrong_book.wrong_count, excluded.wrong_count),
                                last_wrong_answer = CASE WHEN excluded.last_wrong_answer != '' THEN excluded.last_wrong_answer ELSE wrong_book.last_wrong_answer END,
                                is_mastered = excluded.is_mastered,
                                updated_at = excluded.updated_at
                        """, (wb_id, q_id, w_cnt, str(last_ans), is_mast, now_str))
                elif k.startswith("policy_note_"):
                    parts = k.split("_")
                    if len(parts) >= 3 and parts[2].isdigit() and val:
                        q_id = int(parts[2])
                        cursor.execute("""
                            INSERT INTO notes (question_id, content, updated_at)
                            VALUES (?, ?, ?)
                            ON CONFLICT(question_id) DO UPDATE SET
                                content = excluded.content,
                                updated_at = excluded.updated_at
                        """, (q_id, str(val), now_str))
        except Exception as e:
            print(f"[Sync] 双向回写原生表异常（安全跳过）: {e}")

    conn.commit()

    return {
        "success": True,
        "message": "云端同步完成",
        "updated_at": now_str,
        "merged_records": server_records,
        "server_records": server_records,
        "merged_stats": server_stats,
        "server_stats": server_stats
    }

@router.post("/change-password")
def change_password(
    req: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    """修改当前用户登录密码，并立即吊销此前签发的全部旧 Token"""
    user_id = current_user["id"]
    cursor = conn.cursor()
    cursor.execute("SELECT password_hash, salt FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="用户不存在")

    if not verify_password(req.old_password, row["salt"], row["password_hash"]):
        raise HTTPException(status_code=400, detail="原密码不正确")

    new_salt = secrets.token_hex(16)
    new_hash = hash_password(req.new_password, new_salt)
    cursor.execute(
        "UPDATE users SET password_hash = ?, salt = ? WHERE id = ?",
        (new_hash, new_salt, user_id)
    )
    cursor.execute("DELETE FROM user_tokens WHERE user_id = ?", (user_id,))
    new_token = secrets.token_urlsafe(32)
    cursor.execute(
        "INSERT INTO user_tokens (token, user_id) VALUES (?, ?)",
        (new_token, user_id)
    )
    conn.commit()

    return {
        "success": True,
        "message": "密码修改成功，旧设备登录凭据已全部失效",
        "token": new_token
    }

@router.post("/logout")
def logout(
    authorization: Optional[str] = Header(None),
    conn: sqlite3.Connection = Depends(get_db)
):
    if authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == 'bearer':
            token = parts[1]
            cursor = conn.cursor()
            cursor.execute("DELETE FROM user_tokens WHERE token = ?", (token,))
            conn.commit()
    return {"success": True, "message": "已成功退出登录"}
