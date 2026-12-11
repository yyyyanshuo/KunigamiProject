from pathlib import Path
from services.character_state import character_state_lock, finish_diary_attempt
from services.memory_store import memory_now, load_json_object
import os
import json
import datetime
from datetime import timedelta
import time
from concurrent.futures import ThreadPoolExecutor

# 这里的引用非常关键
# 我们从 app 导入 AI 总结功能 和 增量更新功能
# --- 【修改】导入 update_group_short_memory ---
#from app import call_ai_to_summarize, update_short_memory_for_date, update_group_short_memory, trigger_active_chat, get_char_db_path

import random
import sqlite3

from core.json_storage import StorageWriteError, atomic_write_json as safe_save_json
from core.time_utils import (
    BEIJING_TZ,
    ensure_character_time_defaults,
    get_zone,
    sleep_event_datetime,
    sleep_event_key,
    sleep_source_timezone,
    utc_now,
)
from core.memory_periods import completed_week_before, week_key_for_end_date


# --- 辅助函数：角色 Prompt 路径改为从 app.get_paths 获取（支持 per-user） ---
# get_all_char_ids 等由 app 的 get_all_char_ids_for_current_user 替代，此处不再定义

# ================= 日结逻辑 (Daily) =================

def run_pending_call_memory_jobs():
    """Retry interrupted/failed hangup summaries, including historical calls."""
    from app import list_all_user_ids, get_all_char_ids_for_current_user
    from core.context import set_background_user, clear_background_user
    from services.call_memory import sync_pending_call_memories
    from services.voice_calls import expire_stale_active_calls

    for user_id in list_all_user_ids():
        try:
            set_background_user(user_id)
            # Browser closure has no hangup request, so finish stale calls too.
            for call in expire_stale_active_calls(user_id):
                from blueprints.calls import _set_call_chat_mode
                _set_call_chat_mode(user_id, call["char_id"], "online")
            for char_id in get_all_char_ids_for_current_user():
                try:
                    sync_pending_call_memories(user_id, char_id)
                except Exception as exc:
                    print(f"[Call Memory] retry failed for {char_id}: {type(exc).__name__}")
        except Exception as exc:
            print(f"[Call Memory] retry failed for user {user_id}: {type(exc).__name__}")
        finally:
            clear_background_user()


def run_annual_report_refresh():
    """Nightly annual report recomputation; the web page only reads the result."""
    from services.annual_report import run_nightly_refresh
    run_nightly_refresh()


def run_annual_report_preview():
    """Once, when the task process starts: the preview accounts' reports, so their
    entry appears right after a release instead of the next night."""
    from services.annual_report import run_preview_refresh
    run_preview_refresh()


def _process_single_char_daily(char_id, target_date_str, user_id=None):
    """处理单个角色的日结（调用时需已 set_background_user）"""
    from services.memory import generate_medium_memory_for_date, update_short_memory_for_date
    print(f"   > 正在处理角色: [{char_id}]")

    # 1. 先完整补录私聊。429、截断、解析或存储失败时绝不能拿
    # 残缺的短期记忆继续覆盖中期记忆。
    short_result = update_short_memory_for_date(
        char_id, target_date_str, user_id=user_id
    )
    if not short_result.ok:
        print(f"     ❌ [补录] {short_result.status}: {short_result.message}；跳过中期记忆")
        return
    if short_result.count:
        print(f"     ✅ [补录] 私聊补录 {short_result.count} 条")

    # 2. 中期记忆也按批次完成后一次性提交，不再硬截前 8 条。
    medium_result = generate_medium_memory_for_date(
        char_id, target_date_str, user_id=user_id
    )
    if not medium_result.ok or medium_result.status != "success":
        print(f"     ❌ [中期] {medium_result.status}: {medium_result.message}")
        return
    print(f"     📝 日记写入完成（{medium_result.count} 段）")

def _process_single_user_group_daily_rollovers(user_id, target_date_str):
    """处理单个用户的所有群聊日结（供线程池调用）"""
    from app import update_group_short_memory, set_background_user, clear_background_user, get_all_group_ids_for_current_user

    try:
        set_background_user(user_id)
        target_date_str = target_date_str or (memory_now(user_id) - timedelta(days=1)).strftime("%Y-%m-%d")
        group_ids = get_all_group_ids_for_current_user()
        for group_id in group_ids:
            print(f"   > 用户 {user_id} 群聊: [{group_id}]")
            try:
                count, _ = update_group_short_memory(group_id, target_date_str)
                if count > 0:
                    print(f"     ✅ 总结并分发了 {count} 条群消息")
                else:
                    print(f"     - 无新消息")
                time.sleep(1)
            except Exception as e:
                print(f"     ❌ 群聊 {group_id} 处理失败: {e}")
    except Exception as e:
        print(f"   ❌ 用户 {user_id} 群聊日结失败: {e}")
    finally:
        clear_background_user()


# --- 【新增】全员群聊日结 (Group Daily)，按 user_id 拆分（并行） ---
def run_all_group_daily_rollovers(target_date_str=None):
    """遍历所有用户及其群聊，执行总结并分发给成员（多用户并行）"""
    from app import list_all_user_ids


    print(f"⏰ [定时任务] 开始群聊日结: {target_date_str}")

    user_ids = list_all_user_ids()
    if not user_ids:
        print("   - 无用户，跳过")
        return

    def _worker(uid):
        _process_single_user_group_daily_rollovers(uid, target_date_str)

    max_workers = min(8, len(user_ids), 4)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        list(executor.map(_worker, user_ids))

    print("✅ 群聊日结结束 (已同步至个人)。")

def _process_single_user_daily_rollovers(user_id, target_date_str):
    """处理单个用户的所有角色日结（供线程池调用）"""
    from app import set_background_user, clear_background_user, get_all_char_ids_for_current_user

    try:
        set_background_user(user_id)
        target_date_str = target_date_str or (memory_now(user_id) - timedelta(days=1)).strftime("%Y-%m-%d")
        char_ids = get_all_char_ids_for_current_user()
        for char_id in char_ids:
            try:
                _process_single_char_daily(char_id, target_date_str, user_id=user_id)
                time.sleep(2)
            except Exception as e:
                print(f"     ❌ 处理角色 {char_id} 时崩溃: {e}")
    except Exception as e:
        print(f"   ❌ 用户 {user_id} 日结失败: {e}")
    finally:
        clear_background_user()


def run_all_daily_rollovers(target_date_str=None):
    """【入口】按 user_id 遍历，为每个用户的每个角色执行日结（多用户并行）"""
    from app import list_all_user_ids


    print(f"⏰ [定时任务] 开始全员日结: {target_date_str}")

    user_ids = list_all_user_ids()
    if not user_ids:
        print("   - 无用户，跳过")
        return

    def _worker(uid):
        _process_single_user_daily_rollovers(uid, target_date_str)

    max_workers = min(8, len(user_ids), 4)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        list(executor.map(_worker, user_ids))

    print("✅ 全员日结结束。")

# ================= 周结逻辑 (Weekly) =================

def _process_single_char_weekly(char_id, user_id=None):
    """处理单个角色的周结（调用时需已 set_background_user）"""
    from services.memory import generate_long_memory_for_week

    print(f"   > 正在处理角色: [{char_id}] (周结)")

    today = memory_now(user_id).date()
    _, end_date = completed_week_before(today)
    week_key = week_key_for_end_date(end_date)
    result = generate_long_memory_for_week(
        char_id, week_key, user_id=user_id
    )
    if result.status == "no_messages":
        print("     - 近7天无中期记忆，跳过")
        return
    if not result.ok or result.status != "success":
        print(f"     ❌ [长期] {result.status}: {result.message}")
        return
    print(f"     📜 周报写入完成: {week_key}（{result.count} 段）")


def _process_single_user_weekly_rollovers(user_id):
    """处理单个用户的所有角色周结（供线程池调用）"""
    from app import set_background_user, clear_background_user, get_all_char_ids_for_current_user

    try:
        set_background_user(user_id)
        char_ids = get_all_char_ids_for_current_user()
        for char_id in char_ids:
            try:
                _process_single_char_weekly(char_id, user_id=user_id)
                time.sleep(2)
            except Exception as e:
                print(f"     ❌ 处理角色 {char_id} 时崩溃: {e}")
    except Exception as e:
        print(f"   ❌ 用户 {user_id} 周结失败: {e}")
    finally:
        clear_background_user()


def run_all_weekly_rollovers(*, local_calendar_only=False):
    """【入口】按 user_id 遍历，为每个用户的每个角色执行周结（多用户并行）"""
    from app import list_all_user_ids
    from services.legacy_memory import long_memory_frozen_since

    if long_memory_frozen_since():
        return

    print("⏰ [定时任务] 开始全员周结...")

    user_ids = list_all_user_ids()
    if local_calendar_only:
        user_ids = [uid for uid in user_ids if memory_now(uid).weekday() == 0]
    if not user_ids:
        print("   - 无用户，跳过")
        return

    max_workers = min(8, len(user_ids), 4)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        list(executor.map(_process_single_user_weekly_rollovers, user_ids))

    print("✅ 全员周结结束。")

# ================= 每年年龄 +1 =================

def _process_single_user_yearly_age_increment(user_id, current_year: str) -> int:
    """处理单个用户的年度年龄递增，返回更新数量（供线程池调用）"""
    from app import set_background_user, clear_background_user, _get_characters_config_file, _get_user_settings_file

    updated_count = 0
    try:
        set_background_user(user_id)
        cfg_file = _get_characters_config_file()
        user_settings_file = _get_user_settings_file()

        updated_chars = []
        if os.path.exists(cfg_file):
            with character_state_lock(cfg_file):
                all_config = load_json_object(cfg_file, missing_ok=False)
                for char_id, info in all_config.items():
                    age = info.get("age")
                    if age is None:
                        continue
                    last_inc = info.get("age_last_incremented")
                    if last_inc == current_year:
                        continue
                    try:
                        info["age"] = int(age) + 1
                        info["age_last_incremented"] = current_year
                        updated_chars.append(char_id)
                        print(f"   > 用户 {user_id} {char_id}: {age} → {age + 1} 歳")
                    except (ValueError, TypeError):
                        pass
                if updated_chars:
                    safe_save_json(cfg_file, all_config)
                    updated_count += len(updated_chars)

        with character_state_lock(Path(user_settings_file).with_name('credentials.json')):
            if os.path.exists(user_settings_file):
                with open(user_settings_file, "r", encoding="utf-8") as f:
                    user_data = json.load(f)
                age = user_data.get("user_age")
                last_inc = user_data.get("user_age_last_incremented")
                if age is not None and last_inc != current_year:
                    try:
                        user_data["user_age"] = int(age) + 1
                        user_data["user_age_last_incremented"] = current_year
                        safe_save_json(user_settings_file, user_data)
                        updated_count += 1
                        print(f"   > 用户 {user_id}: {age} → {age + 1} 歳")
                    except (ValueError, TypeError):
                        pass
    except StorageWriteError:
        raise
    except Exception as e:
        print(f"   ❌ 用户 {user_id} 年龄递增出错: {e}")
    finally:
        clear_background_user()

    return updated_count


def run_yearly_age_increment():
    """每年 1 月 1 日执行。按 user_id 为每个用户的角色和用户年龄 +1（多用户并行）。"""
    from app import list_all_user_ids

    print("⏰ [定时任务] 开始年度年龄递增...")

    user_ids = list_all_user_ids()
    if not user_ids:
        print("   - 无用户，跳过")
        return

    current_year = datetime.datetime.now().strftime("%Y")

    def _worker(uid):
        return _process_single_user_yearly_age_increment(uid, current_year)

    max_workers = min(8, len(user_ids), 4)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        counts = list(executor.map(_worker, user_ids))

    total_updated = sum(counts)
    print(f"✅ 年度年龄递增结束，共更新 {total_updated} 人")

# --- 【新增】自动睡眠/唤醒检查，按 user_id 拆分 ---
# 容错策略：
# - 将原来的“精确等于 HH:MM”改为“在目标时间点附近的容错窗口内触发”
# - 每个角色每天最多自动入睡一次、自动起床一次（用 *_last_applied_date 记录）
DEEP_SLEEP_TIME_TOLERANCE_MINUTES = 2
# 从未在群里发过言的成员按已沉默 30 天处理，而不是永久跳过。
GROUP_NEVER_SPOKEN_MINUTES = 24 * 60 * 30
BEDTIME_DIARY_MAX_USER_WORKERS = 2
BEDTIME_DIARY_MAX_PER_USER_PER_CHECK = 1
BEDTIME_DIARY_RETRY_DELAY_MINUTES = 10
BEDTIME_DIARY_CHAR_DELAY_SECONDS = 2


def _now_timestamp() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _mark_bedtime_diary_pending(info: dict, target_date_str: str, reason: str) -> bool:
    """Mark a character for bedtime diary generation without looking at chat DB."""
    if info.get("bedtime_diary_date") != target_date_str:
        info["bedtime_diary_attempts"] = 0
        info["bedtime_diary_last_error"] = None

    if (
        info.get("bedtime_diary_date") == target_date_str
        and info.get("bedtime_diary_status") in ("success", "running", "pending")
    ):
        return False

    info["bedtime_diary_date"] = target_date_str
    info["bedtime_diary_status"] = "pending"
    info["bedtime_diary_pending_reason"] = reason
    info["bedtime_diary_updated_at"] = _now_timestamp()
    return True


def _parse_timestamp(ts: str | None) -> datetime.datetime | None:
    if not ts:
        return None
    try:
        return datetime.datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def _should_run_bedtime_diary(info: dict, target_date_str: str, now_dt: datetime.datetime) -> bool:
    """Retry a diary job that was explicitly queued by scheduled sleep.

    Merely finding a character in deep sleep is intentionally insufficient:
    user-triggered deep sleep must never create a diary job.
    """
    if info.get("bedtime_diary_enabled", True) is False:
        return False
    if not info.get("deep_sleep", False):
        return False
    if info.get("deep_sleep_source") != "schedule":
        return False

    diary_date = info.get("bedtime_diary_date")
    status = info.get("bedtime_diary_status")
    if diary_date != target_date_str:
        return False
    if status in ("success", "skipped"):
        return False
    if status == "pending":
        return True

    if status in ("running", "failed"):
        updated_at = _parse_timestamp(info.get("bedtime_diary_updated_at"))
        if updated_at is None:
            return True
        retry_after = datetime.timedelta(minutes=BEDTIME_DIARY_RETRY_DELAY_MINUTES)
        return now_dt - updated_at >= retry_after

    return True


def _has_short_memory_events_for_date(char_id: str, target_date_str: str, user_id=None) -> bool:
    try:
        from app import get_paths

        _, prompts_dir = get_paths(char_id, user_id=user_id)
        short_mem_path = os.path.join(prompts_dir, "6_memory_short.json")
        if not os.path.exists(short_mem_path):
            return False
        with open(short_mem_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        day_data = data.get(target_date_str)
        if isinstance(day_data, list):
            return len(day_data) > 0
        if isinstance(day_data, dict):
            events = day_data.get("events", [])
            return isinstance(events, list) and len(events) > 0
    except Exception as e:
        print(f"🌙 [Diary] 检查短期记忆失败 {char_id}: {e}")
    return False


def _parse_hhmm_to_seconds(hhmm: str) -> int | None:
    """将 'HH:MM' 转成从当天 00:00 起算的秒数，格式错误返回 None。"""
    try:
        parts = hhmm.split(":")
        if len(parts) != 2:
            return None
        hour = int(parts[0])
        minute = int(parts[1])
        if not (0 <= hour < 24 and 0 <= minute < 60):
            return None
        return hour * 3600 + minute * 60
    except Exception:
        return None


def _within_tolerance(now_seconds: int, target_seconds: int, tolerance_seconds: int) -> bool:
    """判断当前时间（秒）是否在目标时间点的容错范围内。"""
    return abs(now_seconds - target_seconds) <= tolerance_seconds


def _process_single_user_sleep_status(user_id, now_time: str = None):
    """处理单个用户的自动睡眠/唤醒检查（供线程池调用）

    设计要点：
    - 不按“区间内就强制睡/醒”，只在时间点附近的一小段时间内尝试一次
    - 每个角色每天对 start/end 各自动触发一次，避免多次覆盖用户手动设置
    """
    from app import (
        set_background_user, clear_background_user, _get_characters_config_file,
        is_bedtime_diary_global_enabled, _load_user_settings,
    )

    try:
        set_background_user(user_id)
        bedtime_diary_global_enabled = is_bedtime_diary_global_enabled()
        cfg_file = _get_characters_config_file()
        if not os.path.exists(cfg_file):
            return
        with character_state_lock(cfg_file):
            all_config = load_json_object(cfg_file, missing_ok=False)

            updated = False
            current_utc = utc_now()
            current_beijing = current_utc.astimezone(BEIJING_TZ)
            today_str = current_beijing.strftime("%Y-%m-%d")
            now_time = current_beijing.strftime("%H:%M")
            tolerance = timedelta(minutes=DEEP_SLEEP_TIME_TOLERANCE_MINUTES)
            user_settings = _load_user_settings()

            for char_id, info in all_config.items():
                if not isinstance(info, dict):
                    continue
                if ensure_character_time_defaults(info, existing_character=True):
                    updated = True

                source_tz = sleep_source_timezone(info, user_settings)
                local_today = current_utc.astimezone(get_zone(source_tz)).date()
                due_events = []
                for local_date in (local_today - timedelta(days=1), local_today):
                    for event_type in ("sleep", "wake"):
                        event_dt = sleep_event_datetime(
                            info,
                            user_settings,
                            local_date,
                            event_type,
                        )
                        if event_dt is None:
                            continue
                        if abs(current_utc - event_dt.astimezone(datetime.timezone.utc)) <= tolerance:
                            due_events.append((event_dt, local_date, event_type))

                for event_dt, local_date, event_type in sorted(
                    due_events, key=lambda item: item[0]
                ):
                    event_key = sleep_event_key(
                        info,
                        user_settings,
                        local_date,
                        event_type,
                    )
                    if info.get("sleep_last_event_key") == event_key:
                        continue

                    old_status = bool(info.get("deep_sleep", False))
                    new_status = event_type == "sleep"
                    info["deep_sleep"] = new_status
                    info["deep_sleep_source"] = "schedule"
                    info["sleep_manual_override"] = False
                    info["sleep_last_event_key"] = event_key
                    legacy_date_field = (
                        "ds_start_last_applied_date"
                        if event_type == "sleep"
                        else "ds_end_last_applied_date"
                    )
                    info[legacy_date_field] = local_date.isoformat()
                    updated = True

                    beijing_event = event_dt.astimezone(BEIJING_TZ).strftime(
                        "%Y-%m-%d %H:%M"
                    )
                    if event_type == "sleep":
                        print(
                            f"💤 [自动睡眠] 用户 {user_id} {char_id} 到点睡觉了 "
                            f"(来源:{source_tz} {local_date} {info.get('ds_start')}, "
                            f"北京:{beijing_event}, 当前:{now_time})"
                        )
                        if (
                            not old_status
                            and bedtime_diary_global_enabled
                            and info.get("bedtime_diary_enabled", True) is not False
                            and _mark_bedtime_diary_pending(
                                info,
                                today_str,
                                "auto_sleep",
                            )
                        ):
                            print(
                                f"🌙 [Diary] 用户 {user_id} {char_id} "
                                "已加入睡前日记待生成队列"
                            )
                    else:
                        print(
                            f"☀️ [自动唤醒] 用户 {user_id} {char_id} 到点起床了 "
                            f"(来源:{source_tz} {local_date} {info.get('ds_end')}, "
                            f"北京:{beijing_event}, 当前:{now_time})"
                        )

            if updated:
                safe_save_json(cfg_file, all_config)
    except Exception as e:
        print(f"❌ 用户 {user_id} 睡眠检查出错: {e}")
    finally:
        clear_background_user()


def _process_single_user_bedtime_diaries(user_id, target_date_str: str):
    """Process pending bedtime diary jobs for one user, using characters.json as the source of truth."""
    from app import (
        set_background_user, clear_background_user, _get_characters_config_file,
        trigger_bedtime_diary, update_short_memory_for_date, is_bedtime_diary_global_enabled
    )

    processed_count = 0
    try:
        set_background_user(user_id)
        if not is_bedtime_diary_global_enabled():
            return 0
        cfg_file = _get_characters_config_file()
        if not os.path.exists(cfg_file):
            return 0

        with open(cfg_file, "r", encoding="utf-8") as f:
            all_config = json.load(f)

        now_dt = datetime.datetime.now()
        pending_char_ids = []
        for char_id, info in all_config.items():
            if _should_run_bedtime_diary(info, target_date_str, now_dt):
                pending_char_ids.append(char_id)

        for char_id in pending_char_ids[:BEDTIME_DIARY_MAX_PER_USER_PER_CHECK]:
            with character_state_lock(cfg_file):
                latest_config = load_json_object(cfg_file, missing_ok=False)
                info = latest_config.get(char_id)
                if not info or not _should_run_bedtime_diary(info, target_date_str, datetime.datetime.now()):
                    continue

                info["bedtime_diary_date"] = target_date_str
                info["bedtime_diary_status"] = "running"
                info["bedtime_diary_attempts"] = int(info.get("bedtime_diary_attempts") or 0) + 1
                info["bedtime_diary_updated_at"] = _now_timestamp()
                safe_save_json(cfg_file, latest_config)

            attempt = info["bedtime_diary_attempts"]

            def finish(status, error=None):
                return finish_diary_attempt(cfg_file, char_id, target_date_str, status,
                                            _now_timestamp(), error=error, attempt=attempt)

            try:
                try:
                    short_result = update_short_memory_for_date(
                        char_id,
                        memory_now(user_id).strftime("%Y-%m-%d"),
                        user_id=user_id,
                    )
                    if not short_result.ok:
                        finish(
                            "failed",
                            f"short_memory_{short_result.status}",
                        )
                        print(
                            f"🌙 [Diary] 用户 {user_id} {char_id} 短期记忆不完整，"
                            "本次不生成睡前日记"
                        )
                        processed_count += 1
                        continue
                except Exception as e:
                    finish( "failed", e
                    )
                    print(f"🌙 [Diary] 用户 {user_id} {char_id} 睡前短期记忆补录异常: {e}")
                    processed_count += 1
                    continue

                if not _has_short_memory_events_for_date(char_id, target_date_str, user_id=user_id):
                    finish("skipped", "no_short_memory_today")
                    print(f"🌙 [Diary] 用户 {user_id} {char_id} 今天没有短期记忆，跳过睡前日记")
                    processed_count += 1
                    continue

                ok = trigger_bedtime_diary(
                    char_id,
                    user_id=user_id,
                    diary_date=target_date_str,
                    attempt=attempt,
                )
                if not ok:
                    finish("failed", "trigger_returned_false")
                processed_count += 1
            except Exception as e:
                finish("failed", e)
                print(f"🌙 [Diary] 用户 {user_id} {char_id} 生成睡前日记出错: {e}")

            time.sleep(BEDTIME_DIARY_CHAR_DELAY_SECONDS)

    except Exception as e:
        print(f"❌ 用户 {user_id} 睡前日记队列处理失败: {e}")
    finally:
        clear_background_user()

    return processed_count


def run_pending_bedtime_diary_jobs(target_date_str=None):
    """Process bedtime diary backlog with bounded concurrency, like the stable daily rollover jobs."""
    from app import list_all_user_ids

    if not target_date_str:
        target_date_str = datetime.datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")

    user_ids = list_all_user_ids()
    if not user_ids:
        return

    def _worker(uid):
        return _process_single_user_bedtime_diaries(uid, target_date_str)

    max_workers = min(BEDTIME_DIARY_MAX_USER_WORKERS, len(user_ids))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        counts = list(executor.map(_worker, user_ids))

    total = sum(counts)
    if total:
        print(f"🌙 [Diary] 本轮处理睡前日记 {total} 条")


def check_and_update_sleep_status():
    """每分钟运行一次。按 user 并行检查每个用户角色的入睡/起床时间。"""
    from app import list_all_user_ids

    now_time = datetime.datetime.now().strftime("%H:%M")
    user_ids = list_all_user_ids()

    if not user_ids:
        return

    def _worker(uid):
        _process_single_user_sleep_status(uid, now_time)

    max_workers = min(8, len(user_ids), 4)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        list(executor.map(_worker, user_ids))

    run_pending_bedtime_diary_jobs()


def _call_end_as_beijing_naive(call):
    """Convert a voice-call UTC ISO timestamp to the chat DB's Beijing-naive clock."""
    value = (call or {}).get("ended_at")
    if not value:
        return None
    try:
        ended_at = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if ended_at.tzinfo is None:
            ended_at = ended_at.replace(tzinfo=datetime.timezone.utc)
        return ended_at.astimezone(BEIJING_TZ).replace(tzinfo=None)
    except (TypeError, ValueError):
        return None


def _latest_activity_datetime(message_datetime, ended_call):
    call_datetime = _call_end_as_beijing_naive(ended_call)
    if call_datetime and call_datetime > message_datetime:
        return call_datetime
    return message_datetime


def _beijing_now_naive(value=None):
    """Return a naive Beijing clock matching timestamps stored in chat databases."""
    current = value or datetime.datetime.now(BEIJING_TZ)
    return current.astimezone(BEIJING_TZ).replace(tzinfo=None)


def _query_last_message(
    db_path, user_id, conversation_id, *, group=False, member_id=None
):
    """Return (query_ok, row); query_ok is False for missing/broken databases.

    A valid messages table with no matching row returns (True, None), which lets
    callers treat a never-spoken member as long-silent instead of skipping them.
    """
    if not os.path.isfile(db_path):
        return False, None

    label = f"用户 {user_id} {'群聊' if group else '角色'} {conversation_id}"
    if member_id is not None:
        label += f" 成员 {member_id}"
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'messages'"
        ).fetchone():
            print(f"   ⚠️ {label} 缺少 messages 表，跳过本次心跳检测: {db_path}")
            return False, None

        # 群聊主动消息按成员自己的最后发言计算，其他成员发言不重置其计时。
        if group and member_id is not None:
            row = conn.execute(
                "SELECT timestamp FROM messages WHERE role = ? ORDER BY id DESC LIMIT 1",
                (member_id,),
            ).fetchone()
            return True, row

        role_filter = "role NOT IN ('user', 'system')" if group else "role = 'assistant'"
        row = conn.execute(
            f"SELECT timestamp FROM messages WHERE {role_filter} ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return True, row
    except sqlite3.Error as exc:
        print(f"   ⚠️ {label} 聊天数据库读取失败，跳过本次心跳检测: {db_path}: {exc}")
        return False, None
    finally:
        if conn is not None:
            conn.close()


def _heartbeat_last_message(
    db_path, user_id, conversation_id, *, group=False, member_id=None
):
    """Skip uninitialized/broken chat databases without aborting the user's scan."""
    return _query_last_message(
        db_path, user_id, conversation_id, group=group, member_id=member_id
    )[1]


def _process_single_user_active_messaging(user_id):
    """处理单个用户的主动消息检测（供线程池调用）"""
    from app import (
        trigger_active_chat, trigger_group_active_chat,
        set_background_user, clear_background_user,
        get_characters_config_for_current_user, get_groups_config_for_current_user,
        get_paths, get_group_dir, is_character_available_for_group_chat,
    )
    from core.circuit_breaker import is_user_frozen
    from services.voice_calls import get_latest_ended_call, get_live_call

    try:
        set_background_user(user_id)
        chars_config = get_characters_config_for_current_user()

        if is_user_frozen(user_id):
            print(f"   ⚠️ 用户 {user_id} 已被冻结，跳过主动消息")
            return

        live_call = get_live_call(user_id)
        if live_call:
            print(
                f"   ☎️ 用户 {user_id} 正在响铃或通话中，跳过全部主动聊天消息"
            )
            return

        for char_id, info in chars_config.items():
            if info.get("light_sleep", False) or info.get("deep_sleep", False):
                continue

            if info.get("chat_mode", "online") == "offline":
                continue

            db_path, _ = get_paths(char_id)
            row = _heartbeat_last_message(db_path, user_id, char_id)

            if not row:
                continue

            last_ts_str = row[0]
            last_dt = datetime.datetime.strptime(last_ts_str, '%Y-%m-%d %H:%M:%S')
            latest_char_call = get_latest_ended_call(user_id, char_id=char_id)
            activity_dt = _latest_activity_datetime(last_dt, latest_char_call)
            minutes_diff = max(
                0, (_beijing_now_naive() - activity_dt).total_seconds() / 60
            )

            if minutes_diff < 10:
                continue

            p_time = 0.005 * minutes_diff
            emotion = info.get("emotion", 0.5)
            p_final = p_time * emotion
            dice = random.random()
            print(f"   > 用户 {user_id} [{char_id}] 距上次角色消息或通话结束 {int(minutes_diff)}分, 情绪 {emotion}, 概率 {p_final:.2f}, 骰子 {dice:.2f}")

            if dice < p_final:
                trigger_active_chat(char_id, user_id=user_id)

        groups_config = get_groups_config_for_current_user()
        for group_id, info in groups_config.items():
            if not info.get("active_mode", False):
                continue

            try:
                frequency = float(info.get("active_frequency", 1))
                if not 0 <= frequency <= 20:
                    raise ValueError("active_frequency out of range")
            except (TypeError, ValueError):
                frequency = 1

            group_dir_path = get_group_dir(group_id)
            db_path = os.path.join(group_dir_path, "chat.db")
            eligible_initiators = []
            for member_id in info.get("members", []):
                if member_id in ("user", "system"):
                    continue
                member_info = chars_config.get(member_id)
                if member_info is None or not is_character_available_for_group_chat(
                    member_info, info.get("group_chat_mode", "online")
                ):
                    continue

                query_ok, row = _query_last_message(
                    db_path, user_id, group_id, group=True, member_id=member_id
                )
                if not query_ok:
                    continue
                if row:
                    try:
                        last_dt = datetime.datetime.strptime(row[0], '%Y-%m-%d %H:%M:%S')
                    except (TypeError, ValueError):
                        print(f"   ⚠️ [群:{group_id}] 成员 {member_id} 的发言时间无效，跳过")
                        continue
                    minutes_diff = max(
                        0, (_beijing_now_naive() - last_dt).total_seconds() / 60
                    )
                    silence_desc = f"{int(minutes_diff)}分"
                else:
                    # 没有发言记录不是“永远不触发”，而是“已经很久没有发言”。
                    minutes_diff = GROUP_NEVER_SPOKEN_MINUTES
                    silence_desc = "从未发言（按长期沉默处理）"

                if minutes_diff < 10:
                    continue

                p_final = min(1.0, 0.005 * minutes_diff * frequency)
                dice = random.random()
                print(
                    f"   > [群:{group_id}] 成员 {member_id} 距本人上次群内发言 "
                    f"{silence_desc}, 频率 {frequency}, 概率 {p_final:.2f}, 骰子 {dice:.2f}"
                )
                if dice < p_final:
                    eligible_initiators.append(member_id)

            if not eligible_initiators:
                continue

            # 每个群每轮最多开启一个话题，避免多位成员同时通过判断后连续刷屏。
            initiator_id = random.choice(eligible_initiators)
            triggered = trigger_group_active_chat(
                group_id, user_id=user_id, initiator_id=initiator_id
            )
            print(
                f"   > [群:{group_id}] 成员 {initiator_id} 主动消息执行结果: "
                f"{'已写入' if triggered else '未写入'}"
            )

    except Exception as e:
        print(f"❌ 用户 {user_id} 心跳检测出错: {e}")
    finally:
        clear_background_user()


def run_active_messaging_check():
    """心跳任务：每10分钟运行一次。按 user_id 并行检测每个用户的单聊与群聊主动消息机会。"""
    from app import list_all_user_ids

    print("\n💓 [Heartbeat] 开始检测主动消息机会（并行）...")

    user_ids = list_all_user_ids()
    if not user_ids:
        return

    max_workers = min(8, len(user_ids), 4)  # 最多 4 个用户并行，避免 API 限流
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        list(executor.map(_process_single_user_active_messaging, user_ids))


def _process_single_user_active_moments(user_id):
    """处理单个用户的主动发朋友圈检测（供线程池调用）"""
    from app import (
        set_background_user, clear_background_user,
        get_characters_config_for_current_user, get_moments_paths, _get_active_moments_enabled,
    )
    from blueprints.moments import trigger_active_moments

    try:
        set_background_user(user_id)

        if not _get_active_moments_enabled():
            print(f"   - 用户 {user_id} 主动朋友圈已关闭，跳过")
            return

        chars_config = get_characters_config_for_current_user()
        if not chars_config:
            return

        moments_path, last_post_path = get_moments_paths()
        last_post = {}
        if os.path.exists(last_post_path):
            try:
                with open(last_post_path, "r", encoding="utf-8-sig") as f:
                    last_post = json.load(f)
            except Exception:
                pass

        now = datetime.datetime.now()

        for char_id, info in chars_config.items():
            if info.get("deep_sleep", False):
                continue

            last_ts_str = last_post.get(char_id)
            if last_ts_str:
                try:
                    last_dt = datetime.datetime.strptime(last_ts_str, "%Y-%m-%d %H:%M:%S")
                    hours_since = (now - last_dt).total_seconds() / 3600
                except Exception:
                    hours_since = 100.0
            else:
                hours_since = 100.0

            time_prob = min(1.0, hours_since / 100.0)
            moments_index = float(info.get("moments_index", 1))
            p_final = min(1.0, time_prob * moments_index)
            dice = random.random()

            print(f"   > 用户 {user_id} [{char_id}] 距上次发圈 {hours_since:.1f}h, 性格指数 {moments_index}, 概率 {p_final:.2f}, 骰子 {dice:.2f}")

            if dice < p_final:
                trigger_active_moments(char_id, user_id=user_id)
                # 若因 API 致命错误自动关闭了主动朋友圈，则立即停止本轮后续角色
                if not _get_active_moments_enabled():
                    print(f"   - 用户 {user_id} 主动朋友圈已被自动停止，结束本轮检测")
                    break

    except Exception as e:
        print(f"❌ 用户 {user_id} 朋友圈检测出错: {e}")
    finally:
        clear_background_user()


def run_active_moments_check():
    """每 30 分钟执行：按 user_id 并行对每个用户的每个角色判定是否主动发朋友圈。"""
    from app import list_all_user_ids

    print("\n📷 [Moments] 开始检测主动发朋友圈机会（并行）...")

    user_ids = list_all_user_ids()
    if not user_ids:
        return

    max_workers = min(8, len(user_ids), 4)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        list(executor.map(_process_single_user_active_moments, user_ids))
