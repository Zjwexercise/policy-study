"""Parse, verify, clean, and import 2027 Xiao Xiurong Final 4 Sets (肖4) objective questions into SQLite."""

import json
import os
import re
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "scratch" / "ocr_cache_xiao4"
DB_PATH = BASE_DIR / "backend" / "policy_study.db"

CN_NUMS = {1: "一", 2: "二", 3: "三", 4: "四"}

SETS = [
    (1, range(1, 7), range(1, 8)),
    (2, range(11, 17), range(10, 18)),
    (3, range(21, 27), range(21, 28)),
    (4, range(32, 39), range(31, 38)),
]

# Ground truth answers cross-checked against detailed solutions and visual quick-answer table crops
GROUND_TRUTH_ANS = {
    1: {
        1: "B", 2: "C", 3: "D", 4: "B", 5: "D", 6: "A", 7: "B", 8: "A",
        9: "B", 10: "D", 11: "C", 12: "A", 13: "C", 14: "D", 15: "C", 16: "A",
        17: "BD", 18: "BC", 19: "CD", 20: "ABC", 21: "ABD", 22: "ABC", 23: "ACD", 24: "ABCD",
        25: "BCD", 26: "ABCD", 27: "BCD", 28: "ABC", 29: "ABD", 30: "ABC", 31: "BCD", 32: "ABC", 33: "ABCD",
    },
    2: {
        1: "A", 2: "B", 3: "C", 4: "C", 5: "D", 6: "B", 7: "D", 8: "B",
        9: "A", 10: "C", 11: "D", 12: "C", 13: "A", 14: "B", 15: "D", 16: "A",
        17: "ABD", 18: "ABC", 19: "ABD", 20: "ABC", 21: "BD", 22: "AB", 23: "ABCD", 24: "ACD",
        25: "ABC", 26: "ABD", 27: "ABCD", 28: "AD", 29: "BCD", 30: "BD", 31: "BCD", 32: "ABD", 33: "ABCD",
    },
    3: {
        1: "A", 2: "B", 3: "C", 4: "A", 5: "B", 6: "D", 7: "B", 8: "C",
        9: "C", 10: "A", 11: "D", 12: "A", 13: "D", 14: "C", 15: "A", 16: "D",
        17: "ABC", 18: "BC", 19: "AD", 20: "ABD", 21: "ACD", 22: "ABD", 23: "ABC", 24: "BCD",
        25: "ACD", 26: "ABCD", 27: "BCD", 28: "ABCD", 29: "BD", 30: "ABD", 31: "ACD", 32: "ABD", 33: "ACD",
    },
    4: {
        1: "B", 2: "A", 3: "C", 4: "B", 5: "D", 6: "D", 7: "B", 8: "D",
        9: "C", 10: "A", 11: "A", 12: "C", 13: "A", 14: "C", 15: "B", 16: "D",
        17: "ABD", 18: "AB", 19: "ABD", 20: "BCD", 21: "ABCD", 22: "ACD", 23: "ACD", 24: "ABC",
        25: "ABD", 26: "ABD", 27: "AC", 28: "ACD", 29: "BCD", 30: "ABC", 31: "ABD", 32: "ABCD", 33: "ACD",
    },
}


def get_category(q_num: int) -> str:
    """Map standard politics exam question numbers 1-33 to subject category."""
    if 1 <= q_num <= 4 or 17 <= q_num <= 21:
        return "马原"
    if 5 <= q_num <= 8 or 22 <= q_num <= 26:
        return "毛中特"
    if 9 <= q_num <= 12 or 27 <= q_num <= 29:
        return "史纲"
    if 13 <= q_num <= 14 or 30 <= q_num <= 31:
        return "思修"
    if 15 <= q_num <= 16 or 32 <= q_num <= 33:
        return "时政"
    return "综合"


def smart_join_cjk(prev: str, nxt: str) -> str:
    """Join wrapped OCR lines without breaking Chinese words while preserving ASCII token separation."""
    if not prev:
        return nxt
    if not nxt:
        return prev
    if re.match(r"[A-Za-z0-9]$", prev[-1]) and re.match(r"^[A-Za-z0-9]", nxt[0]):
        return prev + " " + nxt
    return prev + nxt


def clean_ocr_text(text: str) -> str:
    """Apply pixel-verified OCR character and punctuation corrections."""
    replacements = [
        ("壁垒消弹", "壁垒消弭"),
        ("熟谱书信", "熟谙书信"),
        ("给阿的情书", "给阿嬷的情书"),
        ("Admpact", "AdImpact"),
        ("振聋发地", "振聋发聩"),
        ("如何执择", "如何抉择"),
        ("镁娥石", "镁嫦娥石"),
        ("铈娥石", "铈嫦娥石"),
        ("会唔", "会晤"),
        ("系统擎画", "系统擘画"),
        ("函待了解并函须解决", "亟待了解并亟须解决"),
        ("刘伯承血为盟", "刘伯承歃血为盟"),
        ("廊清", "廓清"),
        ("增进人民福社", "增进人民福祉"),
        ("自已", "自己"),
        ("加人", "加入"),
        ("纳人", "纳入"),
        ("深人", "深入"),
        ("投人", "投入"),
        ("收人", "收入"),
        ("写人", "写入"),
        ("介人", "介入"),
        ("融人", "融入"),
        ("进人文学", "进入文学"),
        ("进人前所未有", "进入前所未有"),
        ("进人了一个", "进入了一个"),
        ("进人改革开放", "进入改革开放"),
        ("（共产党人>", "〈共产党人〉"),
        ("<共产党人>", "〈共产党人〉"),
        ("“‘为官一任，造福一方”", "“‘为官一任，造福一方’"),
        ("1红军长征", "①红军长征"),
        ("2红军长征", "②红军长征"),
        ("4红军长征", "④红军长征"),
        ("1实现领导权", "①实现领导权"),
        ("2实现领导权", "②实现领导权"),
        ("4保证领导权", "④保证领导权"),
        ("5实现领导权", "⑤实现领导权"),
    ]
    for src, dst in replacements:
        text = text.replace(src, dst)

    # Dropped 晤 in S3 Q33 / S4 Q33
    text = re.sub(r"(中俄美元首会|历史性会)(?=[。，是])", r"\1晤", text)
    # Ellipsis OCR'd as double period
    text = text.replace("..", "……")
    # Halfwidth commas/parens/quotes in Chinese context
    text = re.sub(r"(?<=[\u4e00-\u9fff0-9”’）《》]),(?=[\u4e00-\u9fff“‘（《])", "，", text)
    text = re.sub(r"（([^（）()\n]+?)\)", r"（\1）", text)
    text = re.sub(r"“([^“”\"\n]{1,60}?)\"", r"“\1”", text)
    return text.strip()


def cluster_items_to_lines(items: list[dict], scale: float = 1.0) -> list[tuple[str, list[dict]]]:
    """Group OCR boxes into visual lines using adaptive y clustering and x sorting."""
    if not items:
        return []
    filtered = []
    for it in items:
        text = it["text"].strip()
        if not text:
            continue
        y = it["y"] / scale
        if y < 130 and re.search(r"(考研|终极预测|套卷|答案及解析|政扣|叫以后|亏研|^202[0-9/]+$|^[A-Za-z]{1,4}$)", text):
            continue
        if y > 1050 and re.match(r"^\d{1,3}$", text):
            continue
        filtered.append(it)

    filtered.sort(key=lambda it: it["y"])
    rows: list[list[dict]] = []
    for it in filtered:
        if not rows or abs(it["y"] - sum(x["y"] for x in rows[-1]) / len(rows[-1])) > 13.5 * scale:
            rows.append([it])
        else:
            rows[-1].append(it)

    lines = []
    for row in rows:
        row.sort(key=lambda it: it["x_left"])
        joined = " ".join(it["text"].strip() for it in row)
        lines.append((joined, row))
    return lines


def clean_q_lines(lines: list[tuple[str, list[dict]]]) -> list[str]:
    """Strip section instructions and running noise before parsing questions 1-33."""
    out = []
    started = False
    for text, _ in lines:
        s = text.strip()
        if not s:
            continue
        if not started:
            if re.match(r"^1\s*[\.．、]", s):
                started = True
            else:
                continue
        if re.search(r"三、\s*材料分析题", s):
            break
        if re.search(r"^二、\s*多项选择题", s):
            continue
        if re.match(r"^(少有两个选项|个选项是符合题目要求的|多选、少选或错选)", s):
            continue
        if re.match(r"^202[0-9/]\s*考研政治终极预测", s):
            continue
        out.append(s)
    return out


def parse_questions(lines: list[str]) -> list[dict]:
    """Parse cleaned OCR lines into structured question dicts (1..33)."""
    questions = []
    cur = None
    in_opts = False
    last_opt = None
    opt_split_re = re.compile(r"(?:^|\s+|(?<=[^\x00-\x7F]))([A-D])\s*[\.．、]\s*")

    def save_cur():
        nonlocal cur
        if cur:
            opts_list = [
                {"key": k, "value": clean_ocr_text(cur["opts"].get(k, ""))}
                for k in ["A", "B", "C", "D"]
            ]
            cur["options"] = opts_list
            cur["stem"] = clean_ocr_text(cur["stem"])
            questions.append(cur)
            cur = None

    for line in lines:
        m_q = re.match(r"^(\d{1,2})\s*[\.．、]\s*(.*)$", line)
        if m_q:
            q_num = int(m_q.group(1))
            rest = m_q.group(2).strip()
            expected = 1 if not questions and cur is None else (cur["question_num"] + 1 if cur else questions[-1]["question_num"] + 1)
            if 1 <= q_num <= 33 and (q_num == expected or abs(q_num - expected) <= 2):
                save_cur()
                cur = {
                    "question_num": q_num,
                    "question_type": "single" if q_num <= 16 else "multiple",
                    "category": get_category(q_num),
                    "stem": rest,
                    "opts": {},
                }
                in_opts = False
                last_opt = None
                continue

        if cur is None:
            continue

        parts = opt_split_re.split(line)
        if len(parts) >= 3:
            in_opts = True
            prefix = parts[0].strip()
            if prefix:
                if last_opt and last_opt in cur["opts"]:
                    cur["opts"][last_opt] = smart_join_cjk(cur["opts"][last_opt], prefix)
                else:
                    cur["stem"] = smart_join_cjk(cur["stem"], prefix)
            for i in range(1, len(parts), 2):
                k = parts[i]
                v = parts[i + 1].strip() if i + 1 < len(parts) else ""
                if k in cur["opts"] and cur["opts"][k]:
                    cur["opts"][k] = smart_join_cjk(cur["opts"][k], v)
                else:
                    cur["opts"][k] = v
                last_opt = k
        else:
            if not in_opts:
                if re.match(r"^[①②③④]", line):
                    cur["stem"] = (cur["stem"] + "\n" + line).strip()
                else:
                    cur["stem"] = smart_join_cjk(cur["stem"], line)
            elif last_opt:
                cur["opts"][last_opt] = smart_join_cjk(cur["opts"][last_opt], line)

    save_cur()
    return questions


def parse_answers(ans_pages: list[int]) -> tuple[dict[int, str], dict[int, str]]:
    """Parse detailed answers and explanations across answer OCR pages."""
    detailed: dict[int, str] = {}
    explanations: dict[int, str] = {}

    all_lines = []
    for p in ans_pages:
        items = json.load(open(CACHE_DIR / f"a_p{p:03d}.json", encoding="utf-8"))["items"]
        for txt, _ in cluster_items_to_lines(items, scale=1.0):
            if re.search(r"三、\s*材料分析题", txt):
                break
            if re.match(r"^1\s*[\.．、]?\s*[\[【]?答案", txt) or all_lines:
                all_lines.append(txt)
        else:
            continue
        break

    prefix_re = re.compile(r"^(?:\[|【)?\s*(?:简析|解析|简折|简|析)\s*(?:\]|】|:|\s)*[环]?\s*")

    def finalize_exp(raw_exp: str) -> str:
        body = prefix_re.sub("", raw_exp).strip()
        return "【简析】" + clean_ocr_text(body)

    cur_q = None
    cur_exp = ""
    for line in all_lines:
        if re.match(r"^[（(]?二、\s*多项选择题", line):
            continue
        m = re.match(r"^(\d{1,2})\s*[\.．、]?\s*[\[【]?\s*答\s*案[\]】:\s]*([A-Da-d]{1,4})(.*)$", line)
        if m:
            qn = int(m.group(1))
            if 1 <= qn <= 33:
                if cur_q is not None:
                    explanations[cur_q] = finalize_exp(cur_exp)
                cur_q = qn
                detailed[cur_q] = "".join(sorted(m.group(2).upper()))
                tail = m.group(3).strip()
                cur_exp = prefix_re.sub("", tail) if tail else ""
                continue
        if cur_q is not None:
            s = prefix_re.sub("", line).strip() if not cur_exp else line.strip()
            if s:
                cur_exp = smart_join_cjk(cur_exp, s)
    if cur_q is not None:
        explanations[cur_q] = finalize_exp(cur_exp)

    return detailed, explanations


def load_and_verify_all_sets() -> dict[int, list[dict]]:
    """Parse and strictly validate all 4 sets (132 questions total)."""
    parsed_sets: dict[int, list[dict]] = {}
    for sn, q_pages, a_pages in SETS:
        q_lines = []
        for p in q_pages:
            scale = 1.1 if p <= 13 else 1.0
            items = json.load(open(CACHE_DIR / f"q_p{p:03d}.json", encoding="utf-8"))["items"]
            q_lines.extend(cluster_items_to_lines(items, scale=scale))

        qs = parse_questions(clean_q_lines(q_lines))
        detailed, exps = parse_answers(list(a_pages))

        assert len(qs) == 33, f"Set {sn}: expected 33 Qs, got {len(qs)}"
        assert [q["question_num"] for q in qs] == list(range(1, 34)), f"Set {sn}: non-sequential numbers"

        gt = GROUND_TRUTH_ANS[sn]
        for q in qs:
            qn = q["question_num"]
            ans = detailed.get(qn, "")
            exp = exps.get(qn, "")
            assert ans == gt[qn], f"Set {sn} Q{qn}: parsed ans={ans!r} != gt={gt[qn]!r}"
            assert len(q["stem"]) >= 15, f"Set {sn} Q{qn}: short stem {q['stem']!r}"
            assert len(q["options"]) == 4, f"Set {sn} Q{qn}: option count != 4"
            vals = [o["value"] for o in q["options"]]
            assert all(vals) and len(set(vals)) == 4, f"Set {sn} Q{qn}: invalid options {vals}"
            assert exp.startswith("【简析】") and len(exp) >= 25, f"Set {sn} Q{qn}: bad exp {exp!r}"
            q["answer"] = ans
            q["explanation"] = exp

        parsed_sets[sn] = qs
    return parsed_sets


def upsert_xiao4_workbooks(parsed_sets: dict[int, list[dict]]) -> tuple[list[int], int]:
    """Idempotently replace Xiao 4 workbooks in SQLite without affecting existing workbooks or user data."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = OFF")
    cur = conn.cursor()

    existing_ids = [
        r[0] for r in cur.execute("SELECT id FROM workbooks WHERE filename LIKE 'xiao4_%'").fetchall()
    ]
    if existing_ids:
        placeholders = ",".join("?" for _ in existing_ids)
        cur.execute(f"DELETE FROM questions WHERE workbook_id IN ({placeholders})", existing_ids)
        cur.execute(f"DELETE FROM workbooks WHERE id IN ({placeholders})", existing_ids)

    individual_ids = []
    for sn in range(1, 5):
        cn = CN_NUMS[sn]
        wb_name = f"2027 考研政治肖秀荣终极预测4套卷·套卷（{cn}）"
        wb_desc = f"2027版考研政治肖秀荣终极预测4套卷·套卷（{cn}），含16道单选题与17道多选题（共50分），配完整官方答案与考点精析"
        cur.execute(
            """
            INSERT INTO workbooks (name, filename, file_path, total_questions, description, created_at, updated_at)
            VALUES (?, ?, '', ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """,
            (wb_name, f"xiao4_{sn}.pdf", 33, wb_desc),
        )
        wb_id = cur.lastrowid
        individual_ids.append(wb_id)

        for q in parsed_sets[sn]:
            cur.execute(
                """
                INSERT INTO questions (workbook_id, question_num, question_type, category, stem, options_json, answer, explanation, order_num)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    wb_id,
                    q["question_num"],
                    q["question_type"],
                    q["category"],
                    q["stem"],
                    json.dumps(q["options"], ensure_ascii=False),
                    q["answer"],
                    q["explanation"],
                    q["question_num"],
                ),
            )

    master_name = "【肖4】2027 肖秀荣终极预测4套卷选择题全真合集 (132题)"
    master_desc = "汇集2027考研政治肖秀荣终极预测4套卷全套选择题（含64道单选题与68道多选题，共132题），支持全套模拟实战与跨卷随机抽题练习"
    cur.execute(
        """
        INSERT INTO workbooks (name, filename, file_path, total_questions, description, created_at, updated_at)
        VALUES (?, 'xiao4_master.pdf', '', 132, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """,
        (master_name, master_desc),
    )
    master_id = cur.lastrowid

    seq = 1
    for sn in range(1, 5):
        cn = CN_NUMS[sn]
        for q in parsed_sets[sn]:
            prefixed_stem = f"【卷{cn}·第{q['question_num']}题】{q['stem']}"
            cur.execute(
                """
                INSERT INTO questions (workbook_id, question_num, question_type, category, stem, options_json, answer, explanation, order_num)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    master_id,
                    seq,
                    q["question_type"],
                    q["category"],
                    prefixed_stem,
                    json.dumps(q["options"], ensure_ascii=False),
                    q["answer"],
                    q["explanation"],
                    seq,
                ),
            )
            seq += 1

    conn.commit()
    conn.close()
    return individual_ids, master_id


def main():
    parsed_sets = load_and_verify_all_sets()
    print(f"Verified 4 sets ({sum(len(v) for v in parsed_sets.values())} questions) with 100% assertion pass.")
    indiv_ids, master_id = upsert_xiao4_workbooks(parsed_sets)
    print(f"Inserted Xiao 4 workbooks: individual={indiv_ids}, master={master_id}")


if __name__ == "__main__":
    main()
