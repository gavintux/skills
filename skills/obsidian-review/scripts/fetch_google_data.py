#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Google Calendar & Tasks 資料擷取腳本 (Obsidian Review Skill)
- 支援 --date YYYY-MM-DD 指定目標日期（預設今日），同步抓取當日與明日行程
- 同時擷取「當日已完成 Tasks」（支援收穫心態）與「未完成 Tasks」
- 支援 --reauth 重新授權與 --non-interactive（排程／背景模式不卡住瀏覽器）
"""

import argparse
import datetime
import json
import os
import sys
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = [
    'https://www.googleapis.com/auth/calendar.readonly',
    'https://www.googleapis.com/auth/tasks.readonly',
]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOKEN_PATH = os.path.expanduser(os.getenv('GOOGLE_TOKEN_PATH', os.path.join(BASE_DIR, 'token.json')))
CREDENTIALS_PATH = os.path.expanduser(os.getenv('GOOGLE_CREDENTIALS_PATH', os.path.join(BASE_DIR, 'credentials.json')))


def parse_rfc3339(ts_str, local_tz):
    """解析 Google API RFC 3339 時間字串並轉為本地時區 datetime。"""
    if not ts_str:
        return None
    normalized = ts_str.replace('Z', '+00:00')
    try:
        dt = datetime.datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=local_tz)
        return dt.astimezone(local_tz)
    except ValueError:
        return None


def get_google_services(force_reauth=False, non_interactive=False):
    creds = None
    if not force_reauth and os.path.exists(TOKEN_PATH):
        try:
            creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
        except (ValueError, KeyError, json.JSONDecodeError) as e:
            print(f"⚠️ token.json 格式異常 ({e})，需重新授權。", file=sys.stderr, flush=True)
            creds = None

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError as e:
                print(f"⚠️ Google OAuth 憑證已過期或失效 ({e})。", file=sys.stderr, flush=True)
                creds = None

        if not creds or not creds.valid:
            if non_interactive or not sys.stdin.isatty():
                print(
                    "❌ 目前為非互動環境且 Google OAuth 憑證無效，請於本機終端機執行 `fetch_google_data.py --reauth` 完成授權。",
                    file=sys.stderr,
                    flush=True,
                )
                return None, None

            if not os.path.exists(CREDENTIALS_PATH):
                print(
                    f"❌ 錯誤：找不到 credentials.json ({CREDENTIALS_PATH})，請先放入 OAuth 憑證。",
                    file=sys.stderr,
                    flush=True,
                )
                return None, None

            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPES)
            creds = flow.run_local_server(
                port=0,
                access_type='offline',
                prompt='consent',
                authorization_prompt_message='🌐 請在瀏覽器中完成 Google OAuth 授權（若未自動開啟請點擊下方連結）：\n{url}\n',
                success_message='✅ Google OAuth 授權已完成！您現在可以關閉此分頁並回到終端機。',
                open_browser=True,
            )

        with open(TOKEN_PATH, 'w', encoding='utf-8') as token:
            token.write(creds.to_json())
        try:
            os.chmod(TOKEN_PATH, 0o600)
        except OSError:
            pass

    calendar_service = build('calendar', 'v3', credentials=creds)
    tasks_service = build('tasks', 'v1', credentials=creds)
    return calendar_service, tasks_service


def fetch_all_tasks(tasks_service, tasklist_id):
    """分頁抓取單一清單的所有任務（含已完成與隱藏項目，以利篩選當日已完成）。"""
    items = []
    page_token = None
    while True:
        result = tasks_service.tasks().list(
            tasklist=tasklist_id,
            showCompleted=True,
            showHidden=True,
            maxResults=100,
            pageToken=page_token,
        ).execute()
        items.extend(result.get('items', []))
        page_token = result.get('nextPageToken')
        if not page_token:
            break
    return items


def format_event_line(event, local_tz):
    start_raw = event.get('start', {}).get('dateTime') or event.get('start', {}).get('date', '')
    end_raw = event.get('end', {}).get('dateTime') or event.get('end', {}).get('date', '')
    summary = event.get('summary', '(無標題行程)')
    location = event.get('location', '').strip()
    loc_suffix = f" @{location}" if location else ""

    if 'T' in start_raw:
        s_dt = parse_rfc3339(start_raw, local_tz)
        e_dt = parse_rfc3339(end_raw, local_tz)
        if s_dt and e_dt:
            return s_dt.strftime('%Y-%m-%d'), f"- [{s_dt.strftime('%H:%M')}–{e_dt.strftime('%H:%M')}] {summary}{loc_suffix}"
        date_str = start_raw.split('T')[0]
        time_str = start_raw.split('T')[1][:5]
        return date_str, f"- [{time_str}] {summary}{loc_suffix}"

    return start_raw, f"- [整天] {summary}{loc_suffix}"


def fetch_data(target_date_str=None, force_reauth=False, non_interactive=False):
    calendar_service, tasks_service = get_google_services(
        force_reauth=force_reauth,
        non_interactive=non_interactive,
    )
    if not calendar_service:
        sys.exit(1)

    now = datetime.datetime.now().astimezone()
    local_tz = now.tzinfo

    if target_date_str:
        try:
            base_date = datetime.date.fromisoformat(target_date_str)
        except ValueError:
            print(f"❌ 日期格式錯誤：{target_date_str}（請使用 YYYY-MM-DD）", file=sys.stderr)
            sys.exit(1)
    else:
        base_date = now.date()

    next_date = base_date + datetime.timedelta(days=1)
    target_str = base_date.isoformat()
    next_str = next_date.isoformat()

    range_start = datetime.datetime.combine(base_date, datetime.time.min, tzinfo=local_tz)
    range_end = datetime.datetime.combine(next_date, datetime.time.max.replace(microsecond=0), tzinfo=local_tz)

    # === 1. Google Calendar 行程（分當日／明日） ===
    print("========================================")
    print(f"📅 Google Calendar 行程 ({target_str} 至 {next_str})")
    print("========================================")

    events_result = calendar_service.events().list(
        calendarId='primary',
        timeMin=range_start.isoformat(),
        timeMax=range_end.isoformat(),
        singleEvents=True,
        orderBy='startTime',
    ).execute()
    events = events_result.get('items', [])

    today_events = []
    tomorrow_events = []
    for event in events:
        ev_date, line = format_event_line(event, local_tz)
        if ev_date == target_str:
            today_events.append(line)
        elif ev_date == next_str:
            tomorrow_events.append(line)
        else:
            # 跨日全天事件可能以更早日期開始，歸入當日提示
            today_events.append(f"{line} (起日 {ev_date})")

    print(f"\n【當日行程：{target_str}】")
    if today_events:
        print("\n".join(today_events))
    else:
        print("- （無排定行程）")

    print(f"\n【明日行程：{next_str}】")
    if tomorrow_events:
        print("\n".join(tomorrow_events))
    else:
        print("- （無排定行程）")

    # === 2. Google Tasks（當日已完成 + 未完成） ===
    print("\n========================================")
    print(f"📝 Google Tasks 待辦事項 ({target_str})")
    print("========================================")

    tasklists_result = tasks_service.tasklists().list().execute()
    tasklists = tasklists_result.get('items', [])

    if not tasklists:
        print("找不到任何待辦事項清單。")
        return

    completed_today_by_list = []
    pending_by_list = []

    for tasklist in tasklists:
        list_title = tasklist.get('title', '(未命名清單)')
        tasks = fetch_all_tasks(tasks_service, tasklist['id'])
        done_lines = []
        todo_lines = []

        for task in tasks:
            if task.get('deleted'):
                continue
            title = task.get('title', '').strip()
            if not title:
                continue
            status = task.get('status', 'needsAction')
            notes = (task.get('notes') or '').strip()

            if status == 'completed':
                comp_dt = parse_rfc3339(task.get('completed'), local_tz)
                if comp_dt and comp_dt.date() == base_date:
                    done_lines.append(f"- [x] {title} (完成於 {comp_dt.strftime('%H:%M')})")
            else:
                due_info = f" (到期日: {task['due'].split('T')[0]})" if task.get('due') else ""
                line = f"- [ ] {title}{due_info}"
                if notes:
                    first_line_note = notes.splitlines()[0][:80]
                    line += f"\n  └ 備註: {first_line_note}"
                todo_lines.append(line)

        if done_lines:
            completed_today_by_list.append((list_title, done_lines))
        if todo_lines:
            pending_by_list.append((list_title, todo_lines))

    print(f"\n✅ 當日已完成事項 ({target_str})")
    if completed_today_by_list:
        for list_title, lines in completed_today_by_list:
            print(f"\n【清單：{list_title}】")
            print("\n".join(lines))
    else:
        print("- （當日無標記完成之 Google Tasks）")

    print("\n⏳ 未完成待辦事項")
    if pending_by_list:
        for list_title, lines in pending_by_list:
            print(f"\n【清單：{list_title}】")
            print("\n".join(lines))
    else:
        print("- （目前沒有未完成的待辦事項！）")


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except AttributeError:
        pass

    parser = argparse.ArgumentParser(description='抓取 Google Calendar 行程與 Google Tasks（含當日已完成與未完成）')
    parser.add_argument('--date', default=None, help='目標日期 YYYY-MM-DD（預設今日）')
    parser.add_argument('--reauth', action='store_true', help='強制重新進行 Google OAuth 瀏覽器授權')
    parser.add_argument('--non-interactive', action='store_true', help='非互動模式：憑證過期時直接退出而不開啟瀏覽器')
    args = parser.parse_args()
    fetch_data(target_date_str=args.date, force_reauth=args.reauth, non_interactive=args.non_interactive)
