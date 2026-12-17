import json
import sqlite3
import re
import time
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, Union
from database import get_db
from routers.auth import get_optional_user_from_header, is_admin_user

router = APIRouter(prefix="/api/practice", tags=["practice"])

class SubmitAnswerModel(BaseModel):
    workbook_id: Union[int, str]
    question_id: Union[int, str]
    user_answer: str # e.g. "A" or "ABC"

class StarModel(BaseModel):
    workbook_id: Union[int, str]
    question_id: Union[int, str]
    is_starred: bool

class KillModel(BaseModel):
    workbook_id: Union[int, str]
    question_id: Union[int, str]
    is_killed: bool

class StudyTimeModel(BaseModel):
    seconds: int
    study_date: Optional[str] = None

def normalize_answer(ans: str) -> str:
    """去除空格并按字母顺序排序，例如 'BCA' -> 'ABC'"""
    if not ans:
        return ""
    clean = "".join([c.upper() for c in ans if c.isalpha()])
    return "".join(sorted(clean))

def resolve_question(cursor, workbook_id, question_id):
    """多层容错查找真实题目对象与 ID"""
    real_wb_id = None
    try:
        real_wb_id = int(workbook_id)
    except:
        pass

    q = None
    try:
        qid_int = int(question_id)
        if real_wb_id is not None:
            cursor.execute("""
                SELECT q.id, q.workbook_id, q.answer, q.explanation, q.question_type 
                FROM questions q 
                WHERE q.id = ? AND q.workbook_id = ?
            """, (qid_int, real_wb_id))
            q = cursor.fetchone()
        if not q:
            cursor.execute("""
                SELECT q.id, q.workbook_id, q.answer, q.explanation, q.question_type 
                FROM questions q 
                WHERE q.id = ?
            """, (qid_int,))
            q = cursor.fetchone()
    except (ValueError, TypeError):
        pass

    if not q:
        m = re.search(r"(\d+)$", str(question_id))
        if m:
            qnum = int(m.group(1))
            if real_wb_id is not None:
                cursor.execute("""
                    SELECT q.id, q.workbook_id, q.answer, q.explanation, q.question_type 
                    FROM questions q 
                    WHERE q.workbook_id = ? AND q.question_num = ?
                """, (real_wb_id, qnum))
                q = cursor.fetchone()
    return q

@router.post("/submit")
def submit_answer(
    payload: SubmitAnswerModel,
    current_user: Optional[dict] = Depends(get_optional_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    cursor = conn.cursor()
    q = resolve_question(cursor, payload.workbook_id, payload.question_id)
    if not q:
        raise HTTPException(status_code=404, detail="题目不存在")

    real_qid = q["id"]
    real_wbid = q["workbook_id"]

    correct_answer = normalize_answer(q["answer"])
    user_ans_norm = normalize_answer(payload.user_answer)
    is_correct = 1 if user_ans_norm == correct_answer else 0

    if is_admin_user(current_user):
        # 1. 保存/更新 user_progress
        cursor.execute("""
            INSERT INTO user_progress (workbook_id, question_id, user_answer, is_correct)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(workbook_id, question_id) DO UPDATE SET
                user_answer = excluded.user_answer,
                is_correct = excluded.is_correct,
                answered_at = CURRENT_TIMESTAMP
        """, (real_wbid, real_qid, user_ans_norm, is_correct))

        # 每日历史独立于最新进度，同日同题采用最后一次作答，跨日与重置均保留。
        study_day = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
        cursor.execute("""
            INSERT INTO daily_answers (study_date, question_id, is_correct) VALUES (?, ?, ?)
            ON CONFLICT(study_date, question_id) DO UPDATE SET is_correct = excluded.is_correct
        """, (study_day, real_qid, is_correct))

        # 2. 如果答错，自动加入或更新错题本
        if not is_correct:
            cursor.execute("""
                INSERT INTO wrong_book (workbook_id, question_id, wrong_count, last_wrong_answer, is_mastered)
                VALUES (?, ?, 1, ?, 0)
                ON CONFLICT(workbook_id, question_id) DO UPDATE SET
                    wrong_count = wrong_book.wrong_count + 1,
                    last_wrong_answer = excluded.last_wrong_answer,
                    is_mastered = 0,
                    updated_at = CURRENT_TIMESTAMP
            """, (real_wbid, real_qid, user_ans_norm))

        conn.commit()

    return {
        "success": True,
        "is_correct": bool(is_correct),
        "user_answer": user_ans_norm,
        "correct_answer": correct_answer,
        "explanation": q["explanation"]
    }

@router.post("/star")
def toggle_star(
    payload: StarModel,
    current_user: Optional[dict] = Depends(get_optional_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    if not is_admin_user(current_user):
        return {"success": True, "is_starred": payload.is_starred}
    cursor = conn.cursor()
    q = resolve_question(cursor, payload.workbook_id, payload.question_id)
    if not q:
        raise HTTPException(status_code=404, detail="题目不存在")

    real_qid = q["id"]
    real_wbid = q["workbook_id"]

    cursor.execute("""
        INSERT INTO user_progress (workbook_id, question_id, is_starred)
        VALUES (?, ?, ?)
        ON CONFLICT(workbook_id, question_id) DO UPDATE SET
            is_starred = excluded.is_starred
    """, (real_wbid, real_qid, 1 if payload.is_starred else 0))
    conn.commit()

    return {"success": True, "is_starred": payload.is_starred}

@router.post("/kill")
def toggle_kill(
    payload: KillModel,
    current_user: Optional[dict] = Depends(get_optional_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    if not is_admin_user(current_user):
        return {"success": True, "is_killed": payload.is_killed}
    cursor = conn.cursor()
    q = resolve_question(cursor, payload.workbook_id, payload.question_id)
    if not q:
        raise HTTPException(status_code=404, detail="题目不存在")

    real_qid = q["id"]
    real_wbid = q["workbook_id"]

    cursor.execute("""
        INSERT INTO user_progress (workbook_id, question_id, is_killed)
        VALUES (?, ?, ?)
        ON CONFLICT(workbook_id, question_id) DO UPDATE SET
            is_killed = excluded.is_killed
    """, (real_wbid, real_qid, 1 if payload.is_killed else 0))
    conn.commit()
    return {"success": True, "is_killed": payload.is_killed}

@router.post("/study-time")
def report_study_time(
    payload: StudyTimeModel,
    current_user: Optional[dict] = Depends(get_optional_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    date_str = payload.study_date or datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    sec = max(1, min(payload.seconds, 7200)) # 限制单次合理步进
    if not is_admin_user(current_user):
        return {"success": True, "date": date_str, "logged_seconds": sec}
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO study_logs (study_date, duration_seconds)
        VALUES (?, ?)
        ON CONFLICT(study_date) DO UPDATE SET
            duration_seconds = study_logs.duration_seconds + excluded.duration_seconds,
            updated_at = CURRENT_TIMESTAMP
    """, (date_str, sec))
    conn.commit()
    return {"success": True, "date": date_str, "logged_seconds": sec}

@router.get("/stats")
def get_global_stats(
    current_user: Optional[dict] = Depends(get_optional_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    cursor = conn.cursor()
    if not is_admin_user(current_user):
        cursor.execute("SELECT COUNT(DISTINCT id) FROM questions")
        total_q = cursor.fetchone()[0] or 0
        cursor.execute("SELECT category, COUNT(id) as total FROM questions GROUP BY category")
        cats = [
            {"category": r["category"], "total": r["total"] or 0, "answered": 0, "correct": 0, "accuracy": 0}
            for r in cursor.fetchall()
        ]
        return {
            "overview": {
                "total_questions": total_q,
                "total_answered": 0,
                "total_correct": 0,
                "total_wrong": 0,
                "total_notes": 0,
                "total_starred": 0,
                "total_killed": 0,
                "total_study_seconds": 0,
                "today_study_seconds": 0,
                "today_answered": 0,
            },
            "categories": cats,
            "daily_trends": [],
        }
    
    # 总体统计
    cursor.execute("""
    SELECT 
        COUNT(DISTINCT q.id) as total_questions,
        COUNT(DISTINCT up.question_id) as total_answered,
        SUM(CASE WHEN up.is_correct = 1 THEN 1 ELSE 0 END) as total_correct,
        COUNT(DISTINCT wb.question_id) as total_wrong,
        COUNT(DISTINCT n.question_id) as total_notes,
        COUNT(DISTINCT CASE WHEN up.is_starred = 1 THEN up.question_id END) as total_starred,
        COUNT(DISTINCT CASE WHEN up.is_killed = 1 THEN up.question_id END) as total_killed
    FROM questions q
    LEFT JOIN user_progress up ON q.id = up.question_id
    LEFT JOIN wrong_book wb ON q.id = wb.question_id AND wb.is_mastered = 0
    LEFT JOIN notes n ON q.id = n.question_id
    """)
    overview = dict(cursor.fetchone())

    # 按政治学科分类统计
    cursor.execute("""
    SELECT 
        q.category,
        COUNT(q.id) as total,
        COUNT(up.question_id) as answered,
        SUM(CASE WHEN up.is_correct = 1 THEN 1 ELSE 0 END) as correct
    FROM questions q
    LEFT JOIN user_progress up ON q.id = up.question_id
    GROUP BY q.category
    """)
    category_rows = cursor.fetchall()
    categories = []
    for r in category_rows:
        total = r["total"] or 0
        answered = r["answered"] or 0
        correct = r["correct"] or 0
        acc = round((correct / answered * 100), 1) if answered > 0 else 0
        categories.append({
            "category": r["category"],
            "total": total,
            "answered": answered,
            "correct": correct,
            "accuracy": acc
        })

    # 每日刷题量与学习时长趋势（过去 30 天）
    today = datetime.now(timezone(timedelta(hours=8))).date()
    dates = [(today - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(29, -1, -1)]

    # 获取每日刷题答对答错数据
    cursor.execute("""
        SELECT 
            study_date as day,
            COUNT(*) as total,
            SUM(CASE WHEN is_correct = 1 THEN 1 ELSE 0 END) as correct,
            SUM(CASE WHEN is_correct = 0 THEN 1 ELSE 0 END) as wrong
        FROM daily_answers
        GROUP BY study_date
    """)
    q_by_day = {r["day"]: dict(r) for r in cursor.fetchall()}

    # 获取每日记录的学习时长
    cursor.execute("SELECT study_date, duration_seconds FROM study_logs")
    s_by_day = {r["study_date"]: r["duration_seconds"] for r in cursor.fetchall()}

    weekday_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    daily_trends = []
    today_str = today.strftime("%Y-%m-%d")

    for d_str in dates:
        d_obj = datetime.strptime(d_str, "%Y-%m-%d").date()
        q_data = q_by_day.get(d_str, {})
        answered = q_data.get("total", 0)
        correct = q_data.get("correct", 0)
        wrong = q_data.get("wrong", 0)
        acc = round((correct / answered * 100), 1) if answered > 0 else 0
        
        duration = s_by_day.get(d_str, 0)
        # 若之前做过题但未记时长，按单题 50 秒补充合理基准
        if duration == 0 and answered > 0:
            duration = answered * 50
        
        daily_trends.append({
            "date": d_str,
            "display_date": d_str[5:], # "11-09"
            "day_name": weekday_names[d_obj.weekday()],
            "answered": answered,
            "correct": correct,
            "wrong": wrong,
            "accuracy": acc,
            "study_seconds": duration,
            "study_minutes": round(duration / 60, 1)
        })

    # 计算总学习时长与今日学习时长
    cursor.execute("SELECT SUM(duration_seconds) FROM study_logs")
    db_total_sec = cursor.fetchone()[0] or 0
    total_study_seconds = max(db_total_sec, sum(d["study_seconds"] for d in daily_trends))
    today_study_seconds = next((d["study_seconds"] for d in daily_trends if d["date"] == today_str), 0)
    today_answered = next((d["answered"] for d in daily_trends if d["date"] == today_str), 0)

    overview["total_study_seconds"] = total_study_seconds
    overview["today_study_seconds"] = today_study_seconds
    overview["today_answered"] = today_answered

    return {
        "overview": overview,
        "categories": categories,
        "daily_trends": daily_trends
    }


def _mask_display_name(nickname: str, username: str) -> str:
    name = (nickname or "").strip()
    if name and not re.match(r"^1[3-9]\d{9}$", name):
        return name
    raw = (username or "").strip()
    if re.match(r"^1[3-9]\d{9}$", raw):
        return f"{raw[:3]}****{raw[-4:]}"
    return raw or "考研同学"


def _extract_user_metrics(records_json: str, stats_json: str, today_str: str) -> tuple[int, int, float, int, int]:
    """从单用户云端同步 JSON 中提取去重答题数、答对数、正确率、累计/今日专注时长"""
    answered_qids = set()
    correct_qids = set()
    study_by_day: dict[str, int] = {}

    if records_json:
        try:
            rec = json.loads(records_json)
            if isinstance(rec, dict):
                for k, v in rec.items():
                    if not v:
                        continue
                    if k.startswith("policy_ans_"):
                        parts = k.split("_")
                        if len(parts) >= 4:
                            answered_qids.add(parts[-1])
                    elif k.startswith("policy_cor_") and str(v) == "1":
                        correct_qids.add(k[len("policy_cor_"):])
                    elif k == "policy_study_logs":
                        try:
                            logs = json.loads(v) if isinstance(v, str) else v
                            if isinstance(logs, dict):
                                for d_k, sec in logs.items():
                                    study_by_day[d_k] = max(study_by_day.get(d_k, 0), int(sec or 0))
                        except Exception:
                            pass
        except Exception:
            pass

    if stats_json:
        try:
            st = json.loads(stats_json)
            if isinstance(st, dict):
                for d_k, sec in st.items():
                    if isinstance(sec, (int, float)):
                        study_by_day[d_k] = max(study_by_day.get(d_k, 0), int(sec))
        except Exception:
            pass

    answered = len(answered_qids)
    correct = len(correct_qids & answered_qids) if answered_qids else 0
    accuracy = round((correct / answered) * 100, 1) if answered > 0 else 0.0
    total_sec = sum(v for v in study_by_day.values() if v > 0)
    today_sec = study_by_day.get(today_str, 0)
    return answered, correct, accuracy, total_sec, today_sec


@router.get("/leaderboard")
def get_leaderboard(
    sort_by: str = "answered",
    current_user: Optional[dict] = Depends(get_optional_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    """全站刷题排行榜（按刷题量/正确率/专注时长排序，隐藏手机号与隐私凭据）"""
    cursor = conn.cursor()
    now = time.time()
    today_str = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")

    online_uids = {
        r[0]
        for r in cursor.execute(
            "SELECT DISTINCT user_id FROM site_sessions WHERE user_id IS NOT NULL AND visible = 1 AND last_seen >= ?",
            (now - 60,)
        ).fetchall()
    }

    rows = cursor.execute("""
        SELECT u.id, u.username, u.nickname, c.records_json, c.stats_json
        FROM users u
        LEFT JOIN user_cloud_data c ON u.id = c.user_id
        WHERE COALESCE(u.is_active, 1) = 1
    """).fetchall()

    cur_uid = current_user["id"] if current_user else None
    items = []
    for r in rows:
        uid = r["id"]
        answered, correct, accuracy, total_sec, today_sec = _extract_user_metrics(
            r["records_json"] or "", r["stats_json"] or "", today_str
        )
        display_name = _mask_display_name(r["nickname"] or "", r["username"] or "")
        items.append({
            "user_id": uid,
            "display_name": display_name,
            "avatar_char": display_name[:1] or "研",
            "is_me": uid == cur_uid,
            "is_online": uid in online_uids,
            "answered_count": answered,
            "correct_count": correct,
            "accuracy": accuracy,
            "study_seconds": total_sec,
            "today_study_seconds": today_sec,
        })

    mode = sort_by if sort_by in ("answered", "accuracy", "study_time") else "answered"
    if mode == "accuracy":
        items.sort(key=lambda x: (1 if x["answered_count"] >= 20 else 0, x["accuracy"], x["answered_count"], x["study_seconds"]), reverse=True)
    elif mode == "study_time":
        items.sort(key=lambda x: (x["study_seconds"], x["answered_count"], x["accuracy"]), reverse=True)
    else:
        items.sort(key=lambda x: (x["answered_count"], x["accuracy"], x["study_seconds"]), reverse=True)

    my_rank = None
    ranked = []
    for idx, item in enumerate(items, start=1):
        item["rank"] = idx
        if item["is_me"]:
            my_rank = item
        if idx <= 50:
            ranked.append(item)

    return {
        "sort_by": mode,
        "total_participants": len(items),
        "my_rank": my_rank,
        "items": ranked,
    }
