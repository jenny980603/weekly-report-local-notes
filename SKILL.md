---
name: weekly-report-local-notes
description: Generate a Chinese weekly report draft from a local folder of exported notes when the user asks to read local notes, scan a notes directory, summarize this week's work, or draft a weekly report based on local files. Use this for note folders on the user's machine, especially Markdown, TXT, or JSON note exports.
allowed-tools:
  - Bash
  - Read
  - Write
---

# Weekly Report from Local Notes

Use this skill when the user wants a weekly report generated from local note files on their own machine.

## What this skill does

This skill runs a local Python script that:

- recursively scans a local notes folder;
- reads `.md`, `.txt`, and `.json` note files;
- filters notes by week range using file modified time and any dates found in filenames or note text;
- extracts completed work, meetings/collaboration, next-step items, and risks/blockers;
- outputs a Chinese weekly report draft in Markdown.

## When to use it

Use this skill when the user asks for any of the following:

- 根据本地笔记生成周报
- 读取某个本地目录里的笔记后写周报
- 扫描本周会议记录 / 需求文档 / 验收记录并整理周报
- 先在本地文件夹里验证周报能力是否可用

## Input expectations

The user should provide:

- a local notes directory path;
- optionally a start date and end date in `YYYY-MM-DD` format;
- optionally an output file path.

If the dates are not given, the script defaults to the current week (Monday to Sunday).

## Command

Run:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/generate_weekly_report.py" \
  --notes-dir "C:\\Users\\YourName\\Documents\\work-notes" \
  --start 2026-04-20 \
  --end 2026-04-26 \
  --output "C:\\Users\\YourName\\Documents\\work-notes\\周报-2026-04-26.md"
```

If the user does not provide an output path, run without `--output` and read the Markdown from stdout.

## Response behavior

After running the script:

1. Read the generated Markdown.
2. Return the weekly report directly to the user.
3. State clearly that it is a draft based only on the notes found in the specified folder.
4. Do not invent work items that do not appear in the note sources.

## Notes on file format

The script is designed for local exported notes in these formats:

- Markdown (`.md`)
- plain text (`.txt`)
- JSON (`.json`)

For first-pass validation in QClaw, it is best to place the week's exported notes into one folder and point the skill at that folder.
