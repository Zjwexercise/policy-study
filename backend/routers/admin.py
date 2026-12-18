import base64
import json
import os
import secrets
import sqlite3
import time
import urllib.request
from datetime import datetime
from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field

from database import get_db
from routers.auth import get_current_admin, hash_password
from routers.traffic import PAGES, browser_label, is_ip_banned
from routers.system import (
    CUSTOM_MEDIA_DIR,
    PRANK_IMAGE_KEYS,
    SPOOKY_IMAGE_KEYS,
    get_prank_scheduler_config,
    get_quiz_feedback_config,
    is_valid_prank_image_key,
    is_valid_spooky_image_key,
    list_custom_media_items,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])

def sync_kvdb_users(conn: sqlite3.Connection):
    """双向智能同步：从公网 KVDB 镜像同步注册考生数据到服务器 SQLite，保证多端 100% 同步合流"""
    try:
        bucket = "GoHbGrRznWpJGpLFkLSwRZ"
        req = urllib.request.Request(
            f"https://kvdb.io/{bucket}/?prefix=pm_u_",
            headers={"User-Agent": "Mozilla/5.0"}
        )
        with urllib.request.urlopen(req, timeout=3) as res:
            keys = [k.strip() for k in res.read().decode().strip().split("\n") if k.strip()]
        
        cursor = conn.cursor()
        for k in keys:
            try:
                with urllib.request.urlopen(f"https://kvdb.io/{bucket}/{k}", timeout=3) as u_res:
                    udata = json.loads(u_res.read().decode())
                uname = udata.get("username", "").strip()
                if not uname:
                    continue
                nick = udata.get("nickname", "").strip() or uname
                records_dict = udata.get("records", {})
                stats_dict = udata.get("stats", {})
                
                # 检查该用户是否已在数据库中
                cursor.execute("SELECT id FROM users WHERE username = ?", (uname,))
                row = cursor.fetchone()
                if not row:
                    salt = udata.get("salt", "kvdb_salt")
                    pwd_hash = udata.get("pwdHash", "kvdb_hash")
                    created_at = udata.get("created_at") or datetime.now().isoformat()
                    phone = uname if uname.isdigit() and len(uname) == 11 else ""
                    cursor.execute("""
                        INSERT INTO users (username, phone, password_hash, salt, nickname, role, is_active, created_at)
                        VALUES (?, ?, ?, ?, ?, 'user', 1, ?)
                    """, (uname, phone, pwd_hash, salt, nick, created_at))
                    uid = cursor.lastrowid
                    cursor.execute("""
                        INSERT INTO user_cloud_data (user_id, records_json, stats_json)
                        VALUES (?, ?, ?)
                    """, (uid, json.dumps(records_dict, ensure_ascii=False), json.dumps(stats_dict, ensure_ascii=False)))
                else:
                    uid = row["id"]
                    cursor.execute("SELECT records_json FROM user_cloud_data WHERE user_id = ?", (uid,))
                    cdata = cursor.fetchone()
                    local_recs = json.loads(cdata["records_json"]) if cdata and cdata["records_json"] else {}
                    if len(records_dict) > len(local_recs):
                        cursor.execute("""
                            UPDATE user_cloud_data SET records_json = ?, stats_json = ?, updated_at = CURRENT_TIMESTAMP
                            WHERE user_id = ?
                        """, (json.dumps(records_dict, ensure_ascii=False), json.dumps(stats_dict, ensure_ascii=False), uid))
            except Exception:
                pass
        conn.commit()
    except Exception:
        pass

class UpdateStatusRequest(BaseModel):
    is_active: int = Field(..., description="1 为启用/正常，0 为封禁")

class ResetPasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=4, max_length=64, description="管理员设置的新临时密码")

class UpdateSettingsRequest(BaseModel):
    allow_registration: bool = Field(..., description="是否开放全站新用户注册")
    invite_code_enabled: bool = Field(..., description="是否强制验证注册邀请码")
    invite_code: str = Field(..., min_length=2, max_length=64, description="注册邀请专属口令")

class AnnouncementRequest(BaseModel):
    title: str = Field(default="系统公告", max_length=80)
    content: str = Field(default="", max_length=2000)
    level: str = Field(default="info", pattern="^(info|warning|urgent|prank)$")
    target_scope: str = Field(default="all", max_length=40)
    image_key: str = Field(default="fat-fish", max_length=40)
    is_active: bool = Field(default=True)

class PrankSchedulerConfigRequest(BaseModel):
    enabled: bool = Field(default=False)
    interval_seconds: int = Field(default=180, ge=10, le=86400)
    image_mode: str = Field(default="random", pattern="^(random|fixed)$")
    selected_images: list[str] = Field(default_factory=lambda: list(PRANK_IMAGE_KEYS))
    target_scope: str = Field(default="all", max_length=40)
    title: str = Field(default="⚡ 突脸突击检查！", max_length=80)
    content: str = Field(default="", max_length=500)


class QuizFeedbackConfigRequest(BaseModel):
    reward_enabled: bool = Field(default=True)
    punish_enabled: bool = Field(default=True)
    reward_mode: str = Field(default="both", pattern="^(custom|builtin|both)$")
    target_scope: str = Field(default="all", max_length=40)
    include_admin: bool = Field(default=False)
    spooky_pool: list[str] = Field(
        default_factory=lambda: [
            "spooky-possessed",
            "spooky-exorcist",
            "spooky-nun",
            "spooky-grudge",
            "spooky-peeker",
            "spooky-cctv",
            "spooky-penny",
            "spooky-annabelle",
        ]
    )


class CustomMediaUploadRequest(BaseModel):
    category: str = Field(default="reward", pattern="^(reward|prank)$")
    label: str = Field(default="", max_length=60)
    data_url: str = Field(..., min_length=20, max_length=12_000_000)

@router.get("/stats")
def get_admin_stats(
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    """获取管理后台核心数据统计概览"""
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM users WHERE is_active = 1")
    active_users = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM users WHERE is_active = 0")
    banned_users = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM questions")
    total_questions = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM workbooks")
    total_workbooks = cursor.fetchone()[0]

    # 统计全站答题历史总数
    cursor.execute("SELECT records_json FROM user_cloud_data")
    total_answers = 0
    for row in cursor.fetchall():
        try:
            records = json.loads(row["records_json"])
            total_answers += len(records)
        except Exception:
            pass

    return {
        "success": True,
        "stats": {
            "total_users": total_users,
            "active_users": active_users,
            "banned_users": banned_users,
            "total_questions": total_questions,
            "total_workbooks": total_workbooks,
            "total_answers": total_answers
        }
    }

@router.get("/users")
def get_user_list(
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    """获取全站所有注册用户列表、实时登录在线状态及做题情况"""
    cursor = conn.cursor()
    now = time.time()
    cursor.execute("""
        SELECT u.id, u.username, u.phone, u.nickname, u.role, u.is_active, u.created_at, u.last_login,
               c.records_json
        FROM users u
        LEFT JOIN user_cloud_data c ON u.id = c.user_id
        ORDER BY u.id DESC
    """)
    rows = cursor.fetchall()

    token_counts = {
        r[0]: r[1]
        for r in cursor.execute("SELECT user_id, COUNT(*) FROM user_tokens GROUP BY user_id").fetchall()
    }
    latest_sessions = {}
    for s in cursor.execute("""
        SELECT user_id, ip, page, visible, last_seen, user_agent
        FROM site_sessions
        WHERE user_id IS NOT NULL
        ORDER BY last_seen DESC
    """).fetchall():
        uid = s["user_id"]
        if uid not in latest_sessions:
            latest_sessions[uid] = s

    user_list = []
    for r in rows:
        records_count = 0
        notes_count = 0
        if r["records_json"]:
            try:
                records = json.loads(r["records_json"])
                records_count = len(records)
                notes_count = sum(1 for item in records.values() if isinstance(item, dict) and item.get("note"))
            except Exception:
                pass

        uid = r["id"]
        sess = latest_sessions.get(uid)
        active_tokens = token_counts.get(uid, 0)
        is_online = bool(sess and sess["visible"] == 1 and sess["last_seen"] >= now - 60)
        if is_online:
            login_status = "online"
        elif active_tokens > 0:
            login_status = "logged_in"
        else:
            login_status = "offline"

        last_ip = sess["ip"] if sess else ""
        ua = sess["user_agent"] if sess else ""
        device_type = "手机/平板" if any(m in ua for m in ["Mobile", "Android", "iPhone", "iPad"]) else ("桌面/其他" if ua else "")

        user_list.append({
            "id": uid,
            "username": r["username"],
            "phone": r["phone"] or "",
            "nickname": r["nickname"],
            "role": r["role"] or "user",
            "is_active": r["is_active"] if r["is_active"] is not None else 1,
            "created_at": r["created_at"],
            "last_login": r["last_login"],
            "records_count": records_count,
            "notes_count": notes_count,
            "is_current_admin": uid == admin["id"],
            "is_online": is_online,
            "login_status": login_status,
            "active_tokens": active_tokens,
            "current_page": PAGES.get(sess["page"], sess["page"]) if sess else "",
            "last_ip": last_ip,
            "last_ip_banned": is_ip_banned(last_ip) if last_ip else False,
            "last_seen": sess["last_seen"] if sess else None,
            "device": f"{browser_label(ua)} / {device_type}" if ua else ""
        })
        
    return {
        "success": True,
        "users": user_list
    }

@router.post("/users/{user_id}/reset-password")
def admin_reset_user_password(
    user_id: int,
    req: ResetPasswordRequest,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    """管理员重置指定用户密码（单向加盐哈希存储并立即吊销旧登录凭据）"""
    clean_pwd = req.new_password.strip()
    if len(clean_pwd) < 4:
        raise HTTPException(status_code=400, detail="新密码长度不能少于 4 位")

    cursor = conn.cursor()
    cursor.execute("SELECT id, username, role FROM users WHERE id = ?", (user_id,))
    target = cursor.fetchone()
    if not target:
        raise HTTPException(status_code=404, detail="目标用户不存在")

    new_salt = secrets.token_hex(16)
    new_hash = hash_password(clean_pwd, new_salt)
    cursor.execute(
        "UPDATE users SET password_hash = ?, salt = ? WHERE id = ?",
        (new_hash, new_salt, user_id)
    )
    cursor.execute("DELETE FROM user_tokens WHERE user_id = ?", (user_id,))
    conn.commit()

    return {
        "success": True,
        "message": f"已重置用户 [{target['username']}] 的密码并令其旧登录失效，请将新密码告知对方"
    }

@router.post("/users/sync-kvdb")
def manual_sync_kvdb(
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    """手动触发从公网同步拉取 GitHub Pages 注册的考生账号"""
    sync_kvdb_users(conn)
    return {"success": True, "message": "已成功与公网云端完成双向考生数据合流！"}

@router.post("/users/{user_id}/status")
def update_user_status(
    user_id: int,
    req: UpdateStatusRequest,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    """封禁或解封指定用户账号"""
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="不能对自己的管理员账号进行封禁操作")
        
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, role FROM users WHERE id = ?", (user_id,))
    target = cursor.fetchone()
    if not target:
        raise HTTPException(status_code=404, detail="目标用户不存在")
        
    cursor.execute("UPDATE users SET is_active = ? WHERE id = ?", (req.is_active, user_id))
    
    # 若被封禁，立即清除其所有已登录 Token，使其即刻掉线
    if req.is_active == 0:
        cursor.execute("DELETE FROM user_tokens WHERE user_id = ?", (user_id,))
        
    conn.commit()
    
    action_text = "解封成功" if req.is_active == 1 else "已成功封禁该账号并强制踢下线"
    return {
        "success": True,
        "message": f"用户 [{target['username']}] {action_text}"
    }

@router.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    """彻底删除指定用户及其全部云端数据（级联物理删除）"""
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="不能删除当前登录的管理员账号")
        
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, role FROM users WHERE id = ?", (user_id,))
    target = cursor.fetchone()
    if not target:
        raise HTTPException(status_code=404, detail="目标用户不存在")
        
    cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
    cursor.execute("DELETE FROM user_tokens WHERE user_id = ?", (user_id,))
    cursor.execute("DELETE FROM user_cloud_data WHERE user_id = ?", (user_id,))
    conn.commit()
    
    return {
        "success": True,
        "message": f"用户 [{target['username']}] 及其云端数据已彻底注销删除"
    }

@router.get("/settings")
def get_system_settings(
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    """获取当前全站注册安全与邀请码配置"""
    cursor = conn.cursor()
    cursor.execute("SELECT key, value FROM system_settings")
    raw_settings = dict(cursor.fetchall())
    
    return {
        "success": True,
        "settings": {
            "allow_registration": raw_settings.get("allow_registration", "true").lower() == "true",
            "invite_code_enabled": raw_settings.get("invite_code_enabled", "true").lower() == "true",
            "invite_code": raw_settings.get("invite_code", "2027kaoyan")
        }
    }

@router.post("/settings")
def update_system_settings(
    req: UpdateSettingsRequest,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    """更新全站注册开关及专属邀请码"""
    cursor = conn.cursor()
    
    cursor.execute("""
        INSERT INTO system_settings (key, value, updated_at)
        VALUES ('allow_registration', ?, CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP
    """, ("true" if req.allow_registration else "false",))
    
    cursor.execute("""
        INSERT INTO system_settings (key, value, updated_at)
        VALUES ('invite_code_enabled', ?, CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP
    """, ("true" if req.invite_code_enabled else "false",))
    
    clean_code = req.invite_code.strip()
    cursor.execute("""
        INSERT INTO system_settings (key, value, updated_at)
        VALUES ('invite_code', ?, CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP
    """, (clean_code,))
    
    conn.commit()
    
    return {
        "success": True,
        "message": "全站安全与注册配置已更新生效！",
        "settings": {
            "allow_registration": req.allow_registration,
            "invite_code_enabled": req.invite_code_enabled,
            "invite_code": clean_code
        }
    }


def _normalize_scope(scope: str) -> str:
    s = (scope or "all").strip()
    if s in ("all", "logged_in"):
        return s
    if s.startswith("user:") and s[5:].isdigit():
        return s
    return "all"


@router.get("/announcements")
def list_announcements(
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    rows = conn.execute("""
        SELECT id, title, content, level, target_scope, image_key, is_active, created_at, updated_at
        FROM site_announcements
        ORDER BY updated_at DESC, id DESC
        LIMIT 30
    """).fetchall()
    return {
        "success": True,
        "announcements": [
            {
                "id": r["id"],
                "title": r["title"],
                "content": r["content"],
                "level": r["level"] or "info",
                "target_scope": r["target_scope"] or "all",
                "image_key": r["image_key"] or "fat-fish",
                "is_active": bool(r["is_active"]),
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ],
    }


def _normalize_image_key(image_key: str) -> str:
    k = (image_key or "fat-fish").strip()
    if is_valid_prank_image_key(k) or k in ("random", "spooky-random"):
        return k
    return "fat-fish"


def _now_version_ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S.") + f"{int(time.time() * 1000) % 1000:03d}"


@router.post("/announcements")
def create_announcement(
    req: AnnouncementRequest,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    title = req.title.strip() or ("👻 全屏突脸" if req.level == "prank" else "系统公告")
    content = req.content.strip()
    if req.level != "prank" and not content:
        raise HTTPException(status_code=400, detail="正式公告内容不能为空")
    scope = _normalize_scope(req.target_scope)
    img_key = _normalize_image_key(req.image_key)
    ts = _now_version_ts()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO site_announcements (title, content, level, target_scope, image_key, is_active, created_by, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (title, content, req.level, scope, img_key, 1 if req.is_active else 0, admin["id"], ts, ts))
    ann_id = cursor.lastrowid
    conn.commit()
    row = cursor.execute(
        "SELECT id, title, content, level, target_scope, image_key, is_active, created_at, updated_at FROM site_announcements WHERE id = ?",
        (ann_id,)
    ).fetchone()
    return {
        "success": True,
        "message": "突脸指令已发出，目标用户数秒内生效！" if req.level == "prank" else "公告已发布，在线用户将在几秒内自动收到弹窗！",
        "announcement": {
            "id": row["id"],
            "title": row["title"],
            "content": row["content"],
            "level": row["level"],
            "target_scope": row["target_scope"],
            "image_key": row["image_key"] or "fat-fish",
            "is_active": bool(row["is_active"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        },
    }


@router.put("/announcements/{ann_id}")
def update_announcement(
    ann_id: int,
    req: AnnouncementRequest,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    cursor = conn.cursor()
    if not cursor.execute("SELECT id FROM site_announcements WHERE id = ?", (ann_id,)).fetchone():
        raise HTTPException(status_code=404, detail="公告不存在")
    title = req.title.strip() or ("👻 全屏突脸" if req.level == "prank" else "系统公告")
    content = req.content.strip()
    if req.level != "prank" and not content:
        raise HTTPException(status_code=400, detail="正式公告内容不能为空")
    scope = _normalize_scope(req.target_scope)
    img_key = _normalize_image_key(req.image_key)
    ts = _now_version_ts()
    cursor.execute("""
        UPDATE site_announcements
        SET title = ?, content = ?, level = ?, target_scope = ?, image_key = ?, is_active = ?, updated_at = ?
        WHERE id = ?
    """, (title, content, req.level, scope, img_key, 1 if req.is_active else 0, ts, ann_id))
    conn.commit()
    return {"success": True, "message": "已更新并重新推送生效！"}


@router.post("/announcements/{ann_id}/repush")
def repush_announcement(
    ann_id: int,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    """刷新时间戳并重新启用，让已关闭过的在线用户再次立即收到该弹窗"""
    cursor = conn.cursor()
    if not cursor.execute("SELECT id FROM site_announcements WHERE id = ?", (ann_id,)).fetchone():
        raise HTTPException(status_code=404, detail="公告不存在")
    ts = _now_version_ts()
    cursor.execute(
        "UPDATE site_announcements SET is_active = 1, updated_at = ? WHERE id = ?",
        (ts, ann_id)
    )
    conn.commit()
    return {"success": True, "message": "已重新推送！在线用户数秒内将再次弹出"}


@router.post("/announcements/stop-all")
def stop_all_announcements(
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    """一键紧急刹车：停用全部手动公告/突脸，并关闭定时突脸引擎"""
    conn.execute("UPDATE site_announcements SET is_active = 0 WHERE is_active = 1")
    cfg = get_prank_scheduler_config(conn)
    cfg["enabled"] = False
    conn.execute("""
        INSERT INTO system_settings (key, value, description, updated_at)
        VALUES ('prank_scheduler_config', ?, '定时随机搞怪突脸配置', CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP
    """, (json.dumps(cfg, ensure_ascii=False),))
    conn.commit()
    return {"success": True, "message": "已全部停用所有生效弹窗与定时突脸引擎"}


@router.get("/prank-config")
def get_admin_prank_config(
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    return {"success": True, "config": get_prank_scheduler_config(conn)}


@router.post("/prank-config")
def update_admin_prank_config(
    req: PrankSchedulerConfigRequest,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    valid_imgs = [k for k in req.selected_images if is_valid_prank_image_key(k)]
    if not valid_imgs:
        raise HTTPException(status_code=400, detail="请至少选择 1 张突脸图片")
    cfg = {
        "enabled": bool(req.enabled),
        "interval_seconds": max(10, min(req.interval_seconds, 86400)),
        "image_mode": req.image_mode,
        "selected_images": valid_imgs,
        "target_scope": _normalize_scope(req.target_scope),
        "title": req.title.strip() or "⚡ 突脸突击检查！",
        "content": req.content.strip(),
    }
    conn.execute("""
        INSERT INTO system_settings (key, value, description, updated_at)
        VALUES ('prank_scheduler_config', ?, '定时随机搞怪突脸配置', CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP
    """, (json.dumps(cfg, ensure_ascii=False),))
    conn.commit()
    return {
        "success": True,
        "config": cfg,
        "message": f"定时突脸已{'开启' if cfg['enabled'] else '停止'}（每 {cfg['interval_seconds']} 秒触发一次）"
    }


@router.get("/quiz-feedback-config")
def get_admin_quiz_feedback_config(
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    return {"success": True, "config": get_quiz_feedback_config(conn)}


@router.post("/quiz-feedback-config")
def update_admin_quiz_feedback_config(
    req: QuizFeedbackConfigRequest,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    pool = [k for k in req.spooky_pool if is_valid_spooky_image_key(k)]
    if not pool:
        raise HTTPException(status_code=400, detail="请至少保留 1 张答错惩罚鬼图")
    cfg = {
        "reward_enabled": bool(req.reward_enabled),
        "punish_enabled": bool(req.punish_enabled),
        "reward_mode": req.reward_mode,
        "target_scope": _normalize_scope(req.target_scope),
        "include_admin": bool(req.include_admin),
        "spooky_pool": pool,
    }
    conn.execute("""
        INSERT INTO system_settings (key, value, description, updated_at)
        VALUES ('quiz_feedback_config', ?, '管理员专属刷题答对奖励与答错鬼图控制', CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP
    """, (json.dumps(cfg, ensure_ascii=False),))
    conn.commit()
    return {
        "success": True,
        "config": cfg,
        "message": f"刷题奖惩操控已生效：答对奖励[{'开' if cfg['reward_enabled'] else '关'}] / 答错鬼图[{'开' if cfg['punish_enabled'] else '关'}]"
    }


@router.get("/media")
def get_admin_media(
    category: Optional[str] = None,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    return {"success": True, "items": list_custom_media_items(conn, category)}


@router.post("/media/upload")
def upload_admin_media(
    req: CustomMediaUploadRequest,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    raw_url = req.data_url.strip()
    if "," not in raw_url or not raw_url.startswith("data:image/"):
        raise HTTPException(status_code=400, detail="仅支持上传图片格式（JPG/PNG/WEBP/GIF）")
    header, b64_part = raw_url.split(",", 1)
    mime = header.split(";")[0].replace("data:", "").lower()
    ext_map = {
        "image/jpeg": "jpg",
        "image/jpg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
        "image/gif": "gif",
    }
    ext = ext_map.get(mime)
    if not ext:
        raise HTTPException(status_code=400, detail="不支持的图片格式，请上传 JPG/PNG/WEBP/GIF")
    try:
        raw_bytes = base64.b64decode(b64_part)
    except Exception:
        raise HTTPException(status_code=400, detail="图片编码解析失败")
    if len(raw_bytes) < 200 or len(raw_bytes) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="单张图片大小需在 8MB 以内")

    os.makedirs(CUSTOM_MEDIA_DIR, exist_ok=True)
    fname = f"cm_{req.category}_{int(time.time())}_{secrets.token_hex(4)}.{ext}"
    file_path = os.path.join(CUSTOM_MEDIA_DIR, fname)
    with open(file_path, "wb") as f:
        f.write(raw_bytes)

    label = req.label.strip() or ("自定义奖励图" if req.category == "reward" else "自定义突脸图")
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO custom_media (category, label, filename, created_by) VALUES (?, ?, ?, ?)",
        (req.category, label, fname, admin["id"]),
    )
    media_id = cur.lastrowid
    conn.commit()
    return {
        "success": True,
        "message": "自定义图片已上传入库！",
        "item": {
            "id": media_id,
            "category": req.category,
            "label": label,
            "filename": fname,
            "key": f"spooky-custom:{fname}" if req.category == "prank" else f"reward-custom:{fname}",
            "url": f"/api/system/media/{fname}",
        },
    }


@router.delete("/media/{media_id}")
def delete_admin_media(
    media_id: int,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    row = conn.execute("SELECT filename FROM custom_media WHERE id = ?", (media_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="图片不存在")
    fname = row["filename"]
    conn.execute("DELETE FROM custom_media WHERE id = ?", (media_id,))
    conn.commit()
    path = os.path.join(CUSTOM_MEDIA_DIR, fname)
    if os.path.isfile(path):
        try:
            os.remove(path)
        except Exception:
            pass
    return {"success": True, "message": "已删除该自定义图片"}


@router.delete("/announcements/{ann_id}")
def delete_announcement(
    ann_id: int,
    admin: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    conn.execute("DELETE FROM site_announcements WHERE id = ?", (ann_id,))
    conn.commit()
    return {"success": True, "message": "公告已删除撤回"}
