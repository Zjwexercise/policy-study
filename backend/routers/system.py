import hashlib
import json
import socket
import io
import base64
import sqlite3
import time
from typing import Optional
try:
    import qrcode
except ImportError:
    qrcode = None

from fastapi import APIRouter, Depends, Request
from database import get_db
from routers.auth import get_optional_user_from_header, get_client_ip

router = APIRouter(prefix="/api/system", tags=["system"])

SPOOKY_IMAGE_KEYS = [
    "spooky-possessed",
    "spooky-exorcist",
    "spooky-nun",
    "spooky-grudge",
    "spooky-peeker",
    "spooky-cctv",
    "spooky-penny",
    "spooky-annabelle",
    "spooky-ghost",
    "spooky-eyes",
    "spooky-shadow",
    "spooky-smile",
]

PRANK_IMAGE_KEYS = [
    "fat-fish",
    "anime-ninja",
    *SPOOKY_IMAGE_KEYS,
]

DEFAULT_PRANK_CONFIG = {
    "enabled": False,
    "interval_seconds": 180,
    "image_mode": "random",  # 'random' | 'fixed'
    "selected_images": list(PRANK_IMAGE_KEYS),
    "target_scope": "all",
    "title": "⚡ 突脸突击检查！",
    "content": "抓到你了！别摸鱼，快回去认真刷政治选择题！",
}

DEFAULT_QUIZ_FEEDBACK_CONFIG = {
    "reward_enabled": True,
    "punish_enabled": True,
    "target_scope": "all",
    "include_admin": False,
    "spooky_pool": [
        "spooky-possessed",
        "spooky-exorcist",
        "spooky-nun",
        "spooky-grudge",
        "spooky-peeker",
        "spooky-cctv",
        "spooky-penny",
        "spooky-annabelle",
    ],
}


def _scope_matches(scope: str, current_user: Optional[dict]) -> bool:
    uid = current_user["id"] if current_user else None
    is_admin = bool(current_user and current_user.get("role") == "admin")
    scope = (scope or "all").strip()
    if scope.startswith("user:"):
        try:
            target_uid = int(scope.split(":", 1)[1])
        except ValueError:
            return False
        return uid == target_uid
    if scope == "logged_in":
        return bool(uid) and not is_admin
    return not is_admin


def _pick_image(image_key: str, pool: list[str], seed: str) -> str:
    if image_key == "spooky-random":
        digest = int(hashlib.md5(seed.encode("utf-8")).hexdigest()[:8], 16)
        return SPOOKY_IMAGE_KEYS[digest % len(SPOOKY_IMAGE_KEYS)]
    valid_pool = [k for k in (pool or PRANK_IMAGE_KEYS) if k in PRANK_IMAGE_KEYS] or PRANK_IMAGE_KEYS
    if image_key and image_key != "random" and image_key in PRANK_IMAGE_KEYS:
        return image_key
    digest = int(hashlib.md5(seed.encode("utf-8")).hexdigest()[:8], 16)
    return valid_pool[digest % len(valid_pool)]


def get_prank_scheduler_config(conn: sqlite3.Connection) -> dict:
    cfg = dict(DEFAULT_PRANK_CONFIG)
    row = conn.execute("SELECT value FROM system_settings WHERE key = 'prank_scheduler_config'").fetchone()
    if row and row[0]:
        try:
            parsed = json.loads(row[0])
            if isinstance(parsed, dict):
                cfg.update(parsed)
        except Exception:
            pass
    imgs = [k for k in (cfg.get("selected_images") or []) if k in PRANK_IMAGE_KEYS]
    cfg["selected_images"] = imgs or list(PRANK_IMAGE_KEYS)
    cfg["interval_seconds"] = max(10, min(int(cfg.get("interval_seconds") or 180), 86400))
    cfg["enabled"] = bool(cfg.get("enabled", False))
    cfg["image_mode"] = "fixed" if cfg.get("image_mode") == "fixed" else "random"
    return cfg


def get_latest_active_announcement(
    conn: sqlite3.Connection,
    current_user: Optional[dict],
    visitor_seed: str = ""
) -> Optional[dict]:
    """获取当前访问者匹配的最近一条手动发布生效公告"""
    cursor = conn.cursor()
    rows = cursor.execute("""
        SELECT id, title, content, level, target_scope, image_key, created_at, updated_at
        FROM site_announcements
        WHERE is_active = 1
        ORDER BY updated_at DESC, id DESC
        LIMIT 20
    """).fetchall()

    for r in rows:
        scope = (r["target_scope"] or "all").strip()
        if not _scope_matches(scope, current_user):
            continue
        lvl = r["level"] or "info"
        raw_img = (r["image_key"] or "").strip()
        resolved_img = ""
        if lvl == "prank":
            resolved_img = _pick_image(raw_img or "fat-fish", PRANK_IMAGE_KEYS, f"ann:{r['id']}:{r['updated_at']}:{visitor_seed}")
        return {
            "id": r["id"],
            "title": r["title"],
            "content": r["content"],
            "level": lvl,
            "target_scope": scope,
            "image_key": resolved_img,
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }
    return None


def get_scheduled_prank(
    conn: sqlite3.Connection,
    current_user: Optional[dict],
    visitor_seed: str = ""
) -> Optional[dict]:
    """若开启定时随机突脸，按设定频率周期生成当前时间槽的突脸弹窗"""
    cfg = get_prank_scheduler_config(conn)
    if not cfg["enabled"]:
        return None
    if not _scope_matches(cfg.get("target_scope", "all"), current_user):
        return None
    interval = cfg["interval_seconds"]
    slot = int(time.time() // interval)
    pool = cfg["selected_images"]
    if cfg["image_mode"] == "fixed":
        img_key = pool[0]
    else:
        img_key = _pick_image("random", pool, f"slot:{slot}:{visitor_seed}")
    return {
        "id": f"auto-{slot}",
        "title": cfg.get("title") or DEFAULT_PRANK_CONFIG["title"],
        "content": cfg.get("content") or DEFAULT_PRANK_CONFIG["content"],
        "level": "prank",
        "target_scope": cfg.get("target_scope", "all"),
        "image_key": img_key,
        "updated_at": f"slot-{slot}",
        "is_auto": True,
    }


def get_quiz_feedback_config(conn: sqlite3.Connection) -> dict:
    cfg = dict(DEFAULT_QUIZ_FEEDBACK_CONFIG)
    row = conn.execute("SELECT value FROM system_settings WHERE key = 'quiz_feedback_config'").fetchone()
    if row and row[0]:
        try:
            parsed = json.loads(row[0])
            if isinstance(parsed, dict):
                cfg.update(parsed)
        except Exception:
            pass
    pool = [k for k in (cfg.get("spooky_pool") or []) if k in SPOOKY_IMAGE_KEYS]
    cfg["spooky_pool"] = pool or list(DEFAULT_QUIZ_FEEDBACK_CONFIG["spooky_pool"])
    cfg["reward_enabled"] = bool(cfg.get("reward_enabled", True))
    cfg["punish_enabled"] = bool(cfg.get("punish_enabled", True))
    cfg["include_admin"] = bool(cfg.get("include_admin", False))
    cfg["target_scope"] = (cfg.get("target_scope") or "all").strip()
    return cfg


def get_effective_quiz_feedback(conn: sqlite3.Connection, current_user: Optional[dict]) -> dict:
    """计算当前访问者是否受管理员开启的「答对奖励/答错鬼图」控制"""
    cfg = get_quiz_feedback_config(conn)
    is_admin = bool(current_user and current_user.get("role") == "admin")
    matched = cfg["include_admin"] if is_admin else _scope_matches(cfg["target_scope"], current_user)
    return {
        "reward_enabled": bool(matched and cfg["reward_enabled"]),
        "punish_enabled": bool(matched and cfg["punish_enabled"]),
        "spooky_pool": cfg["spooky_pool"],
    }


@router.get("/announcement")
def get_active_announcement(
    request: Request,
    current_user: Optional[dict] = Depends(get_optional_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    seed = str(current_user["id"]) if current_user else get_client_ip(request)
    return {
        "announcement": get_latest_active_announcement(conn, current_user, seed),
        "auto_prank": get_scheduled_prank(conn, current_user, seed),
        "quiz_feedback": get_effective_quiz_feedback(conn, current_user),
    }

def get_lan_ip():
    """获取本机真实物理局域网 IPv4 地址（排除 TUN、VMware、VirtualBox 等虚拟网卡）"""
    try:
        addrs = [a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
        valid = []
        for ip in addrs:
            if ip.startswith('127.') or ip.startswith('169.254.') or ip.startswith('198.18.'):
                continue
            # 排除常见虚拟机网段
            if ip.startswith('192.168.56.') or ip.startswith('192.168.88.') or ip.startswith('192.168.119.'):
                continue
            if ip.startswith('192.168.') or ip.startswith('10.') or ip.startswith('172.'):
                valid.append(ip)
        if valid:
            return valid[0]
        # 回退逻辑
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('114.114.114.114', 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return '127.0.0.1'

@router.get("/network-info")
def get_network_info(port: int = 8000):
    lan_ip = get_lan_ip()
    local_url = f"http://localhost:{port}"
    mobile_url = f"http://{lan_ip}:{port}"

    # 生成二维码（若环境缺少 pillow 则安全降级，前端会自行用 JS 渲染）
    qr_base64 = ""
    if qrcode is not None:
        try:
            qr = qrcode.QRCode(
                version=1,
                box_size=8,
                border=2,
            )
            qr.add_data(mobile_url)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            buffered = io.BytesIO()
            img.save(buffered, format="PNG")
            qr_base64 = "data:image/png;base64," + base64.b64encode(buffered.getvalue()).decode()
        except Exception:
            qr_base64 = ""

    return {
        "lan_ip": lan_ip,
        "port": port,
        "local_url": local_url,
        "mobile_url": mobile_url,
        "qr_code": qr_base64
    }
