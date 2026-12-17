import socket
import io
import base64
import sqlite3
from typing import Optional
try:
    import qrcode
except ImportError:
    qrcode = None

from fastapi import APIRouter, Depends
from database import get_db
from routers.auth import get_optional_user_from_header

router = APIRouter(prefix="/api/system", tags=["system"])


def get_latest_active_announcement(conn: sqlite3.Connection, current_user: Optional[dict]) -> Optional[dict]:
    """获取当前访问者匹配的最近一条生效公告（管理员默认不自弹，除非定向发给自己）"""
    uid = current_user["id"] if current_user else None
    is_admin = bool(current_user and current_user.get("role") == "admin")
    cursor = conn.cursor()
    rows = cursor.execute("""
        SELECT id, title, content, level, target_scope, created_at, updated_at
        FROM site_announcements
        WHERE is_active = 1
        ORDER BY updated_at DESC, id DESC
        LIMIT 20
    """).fetchall()

    for r in rows:
        scope = (r["target_scope"] or "all").strip()
        if scope.startswith("user:"):
            try:
                target_uid = int(scope.split(":", 1)[1])
            except ValueError:
                continue
            if uid != target_uid:
                continue
        elif scope == "logged_in":
            if not uid or is_admin:
                continue
        else:
            # scope == 'all' -> 所有其他用户（含游客），管理员在后台自带预览按钮不重复弹窗打扰
            if is_admin:
                continue

        return {
            "id": r["id"],
            "title": r["title"],
            "content": r["content"],
            "level": r["level"] or "info",
            "target_scope": scope,
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }
    return None


@router.get("/announcement")
def get_active_announcement(
    current_user: Optional[dict] = Depends(get_optional_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    return {"announcement": get_latest_active_announcement(conn, current_user)}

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
