import os
import json
import time
import sqlite3
import shutil
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends
from typing import Optional, List
from database import get_db, UPLOAD_DIR
from pdf_parser import parse_politics_pdf
from routers.auth import get_optional_user_from_header, is_admin_user, get_current_admin

router = APIRouter(prefix="/api/workbooks", tags=["workbooks"])

@router.get("")
def list_workbooks(
    current_user: Optional[dict] = Depends(get_optional_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    cursor = conn.cursor()
    if is_admin_user(current_user):
        cursor.execute("""
        SELECT 
            w.id, w.name, w.filename, w.total_questions, w.description, w.created_at,
            COUNT(DISTINCT CASE WHEN up.user_answer IS NOT NULL AND up.user_answer != '' THEN up.question_id END) as answered_count,
            COUNT(DISTINCT CASE WHEN up.user_answer IS NOT NULL AND up.user_answer != '' AND up.is_correct = 1 THEN up.question_id END) as correct_count,
            COUNT(DISTINCT wb.question_id) as wrong_count
        FROM workbooks w
        LEFT JOIN user_progress up ON w.id = up.workbook_id
        LEFT JOIN wrong_book wb ON w.id = wb.workbook_id AND wb.is_mastered = 0
        GROUP BY w.id
        ORDER BY w.id DESC
        """)
    else:
        cursor.execute("""
        SELECT 
            w.id, w.name, w.filename, w.total_questions, w.description, w.created_at,
            0 as answered_count, 0 as correct_count, 0 as wrong_count
        FROM workbooks w
        ORDER BY w.id DESC
        """)
    rows = cursor.fetchall()
    
    result = []
    for r in rows:
        total = r["total_questions"] or 0
        answered = r["answered_count"] or 0
        correct = r["correct_count"] or 0
        wrong = r["wrong_count"] or 0
        accuracy = round((correct / answered * 100), 1) if answered > 0 else 0
        
        result.append({
            "id": r["id"],
            "name": r["name"],
            "filename": r["filename"],
            "total_questions": total,
            "answered_count": answered,
            "correct_count": correct,
            "wrong_count": wrong,
            "accuracy": accuracy,
            "description": r["description"],
            "created_at": r["created_at"]
        })
    return result

@router.get("/{workbook_id}")
def get_workbook(workbook_id: int, conn: sqlite3.Connection = Depends(get_db)):
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM workbooks WHERE id = ?", (workbook_id,))
    row = cursor.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="练习册不存在")
    
    # 统计分类与题型分布
    cursor.execute("""
        SELECT category, question_type, COUNT(*) as count 
        FROM questions 
        WHERE workbook_id = ? 
        GROUP BY category, question_type
    """, (workbook_id,))
    cats = cursor.fetchall()

    return {
        "id": row["id"],
        "name": row["name"],
        "filename": row["filename"],
        "total_questions": row["total_questions"],
        "description": row["description"],
        "created_at": row["created_at"],
        "breakdown": [dict(c) for c in cats]
    }

@router.post("/upload")
def upload_pdf(
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
    conn: sqlite3.Connection = Depends(get_db)
):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="请上传 PDF 格式文件")

    wb_name = name or os.path.splitext(file.filename)[0]
    safe_filename = f"{int(os.path.getmtime(UPLOAD_DIR) if os.path.exists(UPLOAD_DIR) else 0)}_{file.filename}"
    save_path = os.path.join(UPLOAD_DIR, safe_filename)

    with open(save_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # 调用 PDF 智能解析引擎
    try:
        parse_result = parse_politics_pdf(save_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF解析失败: {str(e)}")

    questions = parse_result.get("questions", [])
    if not questions:
        raise HTTPException(
            status_code=422, 
            detail="未能从该PDF中识别出题目。请检查该PDF是否为可编辑文本（扫描件需先OCR），或排版格式是否规范。"
        )

    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO workbooks (name, filename, file_path, total_questions, description)
    VALUES (?, ?, ?, ?, ?)
    """, (
        wb_name,
        file.filename,
        save_path,
        len(questions),
        f"由文件 {file.filename} 解析导入，共识别 {len(questions)} 道题目"
    ))
    workbook_id = cursor.lastrowid

    for idx, q in enumerate(questions):
        cursor.execute("""
        INSERT INTO questions (workbook_id, question_num, question_type, category, stem, options_json, answer, explanation, order_num)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            workbook_id,
            q.get("question_num", idx + 1),
            q.get("question_type", "single"),
            q.get("category", "综合"),
            q.get("stem", ""),
            json.dumps(q.get("options", []), ensure_ascii=False),
            q.get("answer", ""),
            q.get("explanation", ""),
            idx + 1
        ))

    conn.commit()

    return {
        "success": True,
        "workbook_id": workbook_id,
        "name": wb_name,
        "total_parsed": len(questions),
        "message": f"成功解析并导入 {len(questions)} 道考研政治题目！"
    }

def purge_workbook_from_records_dict(rec: dict, workbook_id: int, qids: list, reset_ts: int):
    """从云端同步 JSON 字典中彻底清除某套试卷的所有答题、错题、重做与游标记录，并写入重置时间戳防复活"""
    wb_str = str(workbook_id)
    qid_strs = {str(q) for q in qids}
    keys_to_del = []
    for k in list(rec.keys()):
        if (
            k.startswith(f"policy_ans_{wb_str}_")
            or k.startswith(f"policy_wrong_cnt_{wb_str}_")
            or k == f"policy_practice_idx_{wb_str}"
            or k == f"policy_wb_ans_at_{wb_str}"
        ):
            keys_to_del.append(k)
        elif k.startswith("policy_ans_all_") and k[len("policy_ans_all_"):] in qid_strs:
            keys_to_del.append(k)
        elif k.startswith("policy_cor_") and k[len("policy_cor_"):] in qid_strs:
            keys_to_del.append(k)
        elif k.startswith("policy_wb_redo_") and k[len("policy_wb_redo_"):] in qid_strs:
            keys_to_del.append(k)
        elif k.startswith("policy_wrong_master_") and k[len("policy_wrong_master_"):] in qid_strs:
            keys_to_del.append(k)

    for k in keys_to_del:
        rec.pop(k, None)
    rec[f"policy_wb_reset_at_{wb_str}"] = str(reset_ts)


def reset_workbook_sqlite_data(cursor: sqlite3.Cursor, workbook_id: int):
    """重置指定试卷在 SQLite user_progress / wrong_book 中的作答与错题，安全保留收藏与斩杀状态"""
    cursor.execute("""
        UPDATE user_progress
        SET user_answer = NULL, is_correct = NULL, answered_at = NULL
        WHERE workbook_id = ?
    """, (workbook_id,))
    cursor.execute("""
        DELETE FROM user_progress
        WHERE workbook_id = ? AND COALESCE(is_starred, 0) = 0 AND COALESCE(is_killed, 0) = 0
    """, (workbook_id,))
    cursor.execute("DELETE FROM wrong_book WHERE workbook_id = ?", (workbook_id,))


@router.post("/{workbook_id}/reset")
def reset_workbook_progress(
    workbook_id: int,
    current_user: Optional[dict] = Depends(get_optional_user_from_header),
    conn: sqlite3.Connection = Depends(get_db)
):
    """重置练习进度（严格按当前登录账号隔离，绝不影响其他用户的云端与本地记录）"""
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM workbooks WHERE id = ?", (workbook_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="练习册不存在")

    cursor.execute("SELECT id FROM questions WHERE workbook_id = ?", (workbook_id,))
    qids = [r[0] for r in cursor.fetchall()]

    reset_ts = int(time.time() * 1000)

    if is_admin_user(current_user):
        reset_workbook_sqlite_data(cursor, workbook_id)

    if current_user:
        try:
            u_id = current_user["id"]
            cursor.execute("SELECT records_json FROM user_cloud_data WHERE user_id = ?", (u_id,))
            row = cursor.fetchone()
            if row:
                rec = json.loads(row[0]) if row[0] else {}
                purge_workbook_from_records_dict(rec, workbook_id, qids, reset_ts)
                cursor.execute(
                    "UPDATE user_cloud_data SET records_json = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
                    (json.dumps(rec, ensure_ascii=False), u_id)
                )
        except Exception as e:
            print(f"清理云端备份记录异常: {e}")

    conn.commit()

    return {"success": True, "reset_at": reset_ts, "message": "练习进度已重置，可以开始全新一轮刷题！"}

@router.delete("/{workbook_id}")
def delete_workbook(
    workbook_id: int,
    admin_user: dict = Depends(get_current_admin),
    conn: sqlite3.Connection = Depends(get_db)
):
    cursor = conn.cursor()
    cursor.execute("SELECT file_path FROM workbooks WHERE id = ?", (workbook_id,))
    row = cursor.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="练习册不存在")
    
    file_path = row["file_path"]
    if file_path and os.path.exists(file_path):
        try:
            os.remove(file_path)
        except Exception:
            pass

    cursor.execute("DELETE FROM workbooks WHERE id = ?", (workbook_id,))
    cursor.execute("DELETE FROM questions WHERE workbook_id = ?", (workbook_id,))
    cursor.execute("DELETE FROM user_progress WHERE workbook_id = ?", (workbook_id,))
    cursor.execute("DELETE FROM wrong_book WHERE workbook_id = ?", (workbook_id,))
    conn.commit()

    return {"success": True, "message": "练习册已删除"}
