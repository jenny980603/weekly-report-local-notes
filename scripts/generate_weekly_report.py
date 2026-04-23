#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable, List, Optional

SUPPORTED_EXTS = {".md", ".txt", ".json"}
DATE_PATTERNS = [
    re.compile(r"(20\d{2})-(\d{1,2})-(\d{1,2})"),
    re.compile(r"(20\d{2})/(\d{1,2})/(\d{1,2})"),
    re.compile(r"(20\d{2})年(\d{1,2})月(\d{1,2})日"),
]

DONE_KEYWORDS = [
    "完成", "已完成", "推进", "跟进", "修复", "上线", "发布", "验收", "评审", "宣贯",
    "答疑", "设计", "修改", "优化", "同步", "整理", "输出", "交付", "review", "fixed",
    "delivered", "launched", "closed"
]
TODO_KEYWORDS = [
    "待办", "待处理", "计划", "下周", "明天", "下一步", "跟进", "继续", "to do", "todo",
    "will", "next", "需要"
]
RISK_KEYWORDS = [
    "风险", "问题", "阻塞", "依赖", "延期", "异常", "bug", "缺陷", "待确认", "无法", "失败",
    "卡点", "争议", "不明确"
]
MEETING_KEYWORDS = [
    "会议", "评审", "review", "讨论", "宣贯", "同步会", "沟通", "对齐", "访谈", "复盘"
]
IGNORE_LINE_PREFIXES = ("#", "---", "***", ">", "```")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a weekly report draft from local notes.")
    parser.add_argument("--notes-dir", required=True, help="Local notes directory to scan recursively.")
    parser.add_argument("--start", help="Start date in YYYY-MM-DD. Defaults to current Monday.")
    parser.add_argument("--end", help="End date in YYYY-MM-DD. Defaults to current Sunday.")
    parser.add_argument("--output", help="Optional Markdown output path.")
    parser.add_argument("--max-files", type=int, default=300, help="Maximum number of files to scan.")
    return parser.parse_args()


def current_week_range(today: Optional[dt.date] = None) -> tuple[dt.date, dt.date]:
    today = today or dt.date.today()
    start = today - dt.timedelta(days=today.weekday())
    end = start + dt.timedelta(days=6)
    return start, end


def parse_date(value: Optional[str], default: dt.date) -> dt.date:
    if not value:
        return default
    try:
        return dt.datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise SystemExit(f"日期格式错误: {value}，应为 YYYY-MM-DD") from exc


def safe_read_text(path: Path) -> str:
    if path.suffix.lower() == ".json":
        return read_json_as_text(path)

    encodings = ["utf-8", "utf-8-sig", "gbk", "gb18030", "latin1"]
    for enc in encodings:
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
        except OSError:
            return ""
    return ""


def read_json_as_text(path: Path) -> str:
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        try:
            raw = path.read_text(encoding="utf-8-sig")
        except Exception:
            return ""
    except OSError:
        return ""

    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return raw

    chunks: List[str] = []

    def walk(value: object) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                if isinstance(k, str) and k.lower() in {"title", "content", "text", "body", "note", "summary", "description"}:
                    if isinstance(v, (str, int, float)):
                        chunks.append(str(v))
                walk(v)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, (str, int, float)):
            if isinstance(value, str) and len(value.strip()) >= 4:
                chunks.append(value)

    walk(obj)
    if chunks:
        return "\n".join(chunks)
    return raw


def extract_dates(text: str, filename: str) -> list[dt.date]:
    pool = f"{filename}\n{text[:2000]}"
    dates: list[dt.date] = []
    for pattern in DATE_PATTERNS:
        for y, m, d in pattern.findall(pool):
            try:
                dates.append(dt.date(int(y), int(m), int(d)))
            except ValueError:
                continue
    return dates


def in_range(value: dt.date, start: dt.date, end: dt.date) -> bool:
    return start <= value <= end


def should_include(path: Path, text: str, start: dt.date, end: dt.date) -> bool:
    try:
        mtime = dt.datetime.fromtimestamp(path.stat().st_mtime).date()
    except OSError:
        mtime = None

    if mtime and in_range(mtime, start, end):
        return True

    for found in extract_dates(text, path.name):
        if in_range(found, start, end):
            return True

    return False


def normalize_line(line: str) -> str:
    line = line.strip().replace("\u3000", " ")
    line = re.sub(r"\s+", " ", line)
    line = re.sub(r"^[\-•*]\s*", "", line)
    line = re.sub(r"^\d+[\.、]\s*", "", line)
    return line.strip()


def is_ignorable(line: str) -> bool:
    if not line:
        return True
    if len(line) < 3:
        return True
    if line.startswith(IGNORE_LINE_PREFIXES):
        return True
    if re.fullmatch(r"[\W_]+", line):
        return True
    return False


def truncate(line: str, limit: int = 80) -> str:
    if len(line) <= limit:
        return line
    return line[: limit - 1].rstrip() + "…"


def dedupe(items: Iterable[str], limit: int = 12) -> list[str]:
    seen = set()
    result = []
    for item in items:
        key = re.sub(r"\s+", "", item)
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
        if len(result) >= limit:
            break
    return result


def classify_line(line: str) -> tuple[Optional[str], Optional[str]]:
    raw = line.strip()
    if is_ignorable(raw):
        return None, None

    checked = re.match(r"^[-*]?\s*\[(x|X|√)\]\s*(.+)$", raw)
    if checked:
        return "done", normalize_line(checked.group(2))

    unchecked = re.match(r"^[-*]?\s*\[\s*\]\s*(.+)$", raw)
    if unchecked:
        return "todo", normalize_line(unchecked.group(1))

    line_n = normalize_line(raw)
    lower = line_n.lower()

    if re.fullmatch(r"20\d{2}[-/]\d{1,2}[-/]\d{1,2}(.*)?", line_n):
        return None, None

    if any(k in line_n for k in MEETING_KEYWORDS) or any(k in lower for k in ["meeting", "review", "sync"]):
        return "meeting", line_n
    if line_n.startswith(("风险", "问题", "阻塞", "依赖", "待确认", "异常")) or any(k in lower for k in ["block", "risk", "issue"]):
        return "risk", line_n
    if any(k in line_n for k in TODO_KEYWORDS) or any(k in lower for k in ["todo", "next", "plan"]):
        return "todo", line_n
    if any(k in line_n for k in DONE_KEYWORDS) or any(k in lower for k in ["done", "finish", "completed", "fixed", "launched"]):
        return "done", line_n
    if any(k in line_n for k in RISK_KEYWORDS):
        return "risk", line_n

    # fallback: useful medium-length lines become evidence notes
    if 6 <= len(line_n) <= 80:
        return "evidence", line_n
    return None, None


def collect_files(notes_dir: Path, max_files: int) -> list[Path]:
    files = [
        p for p in notes_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS
    ]
    files.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    return files[:max_files]


def infer_title(text: str, path: Path) -> str:
    for line in text.splitlines()[:20]:
        cleaned = normalize_line(line.lstrip("# "))
        if 3 <= len(cleaned) <= 40:
            return cleaned
    return path.stem


def summarize_sources(paths: list[Path], text_by_path: dict[Path, str]) -> list[str]:
    items = []
    for path in paths[:15]:
        title = infer_title(text_by_path.get(path, ""), path)
        try:
            mtime = dt.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d")
        except OSError:
            mtime = "未知日期"
        items.append(f"- [{mtime}] {title} ({path.name})")
    return items


def score_evidence(evidence: Iterable[str]) -> list[str]:
    counter = Counter()
    kept = []
    for item in evidence:
        key = re.sub(r"\s+", "", item)
        counter[key] += 1
        if 8 <= len(item) <= 80:
            kept.append(item)
    kept.sort(key=lambda x: (-counter[re.sub(r"\s+", "", x)], len(x)))
    return dedupe(kept, limit=10)


def make_report(start: dt.date, end: dt.date, matched_files: list[Path], text_by_path: dict[Path, str]) -> str:
    done_items: list[str] = []
    todo_items: list[str] = []
    risk_items: list[str] = []
    meeting_items: list[str] = []
    evidence_items: list[str] = []

    for path in matched_files:
        text = text_by_path.get(path, "")
        for raw_line in text.splitlines():
            kind, content = classify_line(raw_line)
            if not content:
                continue
            content = truncate(content)
            if kind == "done":
                done_items.append(content)
            elif kind == "todo":
                todo_items.append(content)
            elif kind == "risk":
                risk_items.append(content)
            elif kind == "meeting":
                meeting_items.append(content)
            elif kind == "evidence":
                evidence_items.append(content)

    done_items = dedupe(done_items, limit=10)
    todo_items = dedupe(todo_items, limit=10)
    risk_items = dedupe(risk_items, limit=8)
    meeting_items = dedupe(meeting_items, limit=8)
    evidence_items = score_evidence(evidence_items)

    if not done_items and evidence_items:
        done_items = evidence_items[:5]
    if not todo_items:
        inferred_todo = [item for item in evidence_items if any(k in item for k in ["待", "继续", "推进", "确认", "优化", "补充"])]
        todo_items = dedupe(inferred_todo, limit=5)

    report: list[str] = []
    report.append(f"# 周报（{start.isoformat()} ~ {end.isoformat()}）")
    report.append("")
    report.append("> 说明：以下内容基于本地笔记自动整理生成，只覆盖脚本在指定目录中实际读到的文件。")
    report.append("")
    report.append("## 一、本周工作 - 核心内容")
    report.append("")
    report.append("### 1. 工作推进")
    if done_items:
        report.extend(f"- {item}" for item in done_items)
    else:
        report.append("- 本周笔记中未识别到明确的已完成事项，请人工补充。")
    report.append("")
    report.append("### 2. 会议与协同")
    if meeting_items:
        report.extend(f"- {item}" for item in meeting_items)
    else:
        report.append("- 本周笔记中未识别到明确的会议或协同记录。")
    report.append("")
    report.append("### 3. 资料沉淀")
    report.append(f"- 本次共读取 {len(matched_files)} 份本地笔记。")
    if evidence_items:
        report.extend(f"- {item}" for item in evidence_items[:4])
    report.append("")
    report.append("## 二、下周工作 - 计划安排")
    if todo_items:
        report.extend(f"- {item}" for item in todo_items)
    else:
        report.append("- 本周笔记中未识别到明确的下周计划，请人工补充。")
    report.append("")
    report.append("## 三、风险 / 待协调")
    if risk_items:
        report.extend(f"- {item}" for item in risk_items)
    else:
        report.append("- 本周笔记中未识别到明确的风险或待协调项。")
    report.append("")
    report.append("## 四、本周来源笔记")
    report.extend(summarize_sources(matched_files, text_by_path) or ["- 未找到匹配范围内的笔记文件。"])
    report.append("")
    return "\n".join(report)


def main() -> int:
    args = parse_args()
    notes_dir = Path(args.notes_dir).expanduser()
    if not notes_dir.exists() or not notes_dir.is_dir():
        print(f"错误：notes-dir 不存在或不是文件夹：{notes_dir}", file=sys.stderr)
        return 1

    default_start, default_end = current_week_range()
    start = parse_date(args.start, default_start)
    end = parse_date(args.end, default_end)
    if start > end:
        print("错误：start 不能晚于 end", file=sys.stderr)
        return 1

    files = collect_files(notes_dir, args.max_files)
    text_by_path: dict[Path, str] = {}
    matched_files: list[Path] = []

    for path in files:
        text = safe_read_text(path)
        if not text.strip():
            continue
        text_by_path[path] = text
        if should_include(path, text, start, end):
            matched_files.append(path)

    matched_files.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    report = make_report(start, end, matched_files, text_by_path)

    if args.output:
        output_path = Path(args.output).expanduser()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report, encoding="utf-8")
        print(str(output_path))
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
