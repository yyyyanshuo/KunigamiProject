from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from run_scheduler import build_scheduler


def test_schedule_construction_does_not_execute_jobs():
    calls = []
    def job():
        calls.append(True)
    jobs = SimpleNamespace(**{name: job for name in (
        'run_yearly_age_increment', 'check_and_update_sleep_status',
        'run_active_messaging_check', 'run_active_moments_check', 'run_pending_call_memory_jobs',
        'run_annual_report_refresh', 'run_pending_bedtime_diary_jobs')})
    scheduler = build_scheduler(job, jobs)
    assert not scheduler.running
    assert len(scheduler.get_jobs()) == 8
    assert scheduler.get_job('sleep_status').executor == 'sleep'
    assert scheduler.get_job('bedtime_diary').executor == 'default'
    assert not calls
    assert scheduler._job_defaults == {'misfire_grace_time': 300, 'coalesce': True, 'max_instances': 1}


def test_next_runs_preserve_maintenance_clock():
    def job():
        raise AssertionError('Jobs must not run in configuration tests')
    jobs = SimpleNamespace(**{name: job for name in (
        'run_yearly_age_increment', 'check_and_update_sleep_status',
        'run_active_messaging_check', 'run_active_moments_check', 'run_pending_call_memory_jobs',
        'run_annual_report_refresh', 'run_pending_bedtime_diary_jobs')})
    scheduler = build_scheduler(job, jobs)
    now = datetime(2026, 9, 23, 19, 14, 35, tzinfo=ZoneInfo('Asia/Shanghai'))
    actual = {j.id: j.trigger.get_next_fire_time(None, now).isoformat() for j in scheduler.get_jobs()}
    assert actual == {
        'daily_maintenance': '2026-09-23T20:00:00+08:00',
        'yearly_age': '2027-01-01T00:05:00+08:00',
        'bedtime_diary': '2026-09-23T19:15:10+08:00',
        'sleep_status': '2026-09-23T19:15:00+08:00',
        'active_messages': '2026-09-23T19:20:00+08:00',
        'active_moments': '2026-09-23T19:30:00+08:00',
        'call_memory': '2026-09-23T19:15:00+08:00',
        'annual_report': '2026-09-24T04:30:00+08:00',
    }


def test_sleep_boundaries_recovery_and_manual_override():
    from memory_jobs import reconcile_sleep, queue_sleep_diary, sleep_interval

    def at(clock):
        return datetime.fromisoformat('2026-12-' + clock + '+09:00')

    info = dict(ds_start='23:00', ds_end='07:00', timezone='Asia/Tokyo',
                ds_time_basis='character', deep_sleep=False)

    def check(clock):
        return reconcile_sleep(info, {}, at(clock), True)

    assert not check('22T22:59:59')
    assert check('22T23:00') and info['deep_sleep']
    assert info['bedtime_diary_status'] == 'pending'
    info.update(bedtime_diary_status='success', deep_sleep=False, sleep_manual_override=True)
    assert not check('23T01:30') and not info['deep_sleep']
    assert check('23T07:00') and not info['sleep_manual_override']
    assert not check('23T09:00')
    info.update(deep_sleep=True, sleep_manual_override=True)
    assert not check('23T15:00')
    assert check('23T23:00') and info['deep_sleep']
    assert info['bedtime_diary_status'] == 'success'
    assert not check('24T06:59:59')
    assert check('24T09:30') and not info['deep_sleep']
    assert check('25T02:00') and info['deep_sleep']
    assert info['bedtime_diary_cycle'] == '2026-12-24'
    info['bedtime_diary_status'] = 'success'
    queue_sleep_diary(info, sleep_interval(info, {}, at('25T04:00'))[1],
                      at('25T04:00'), 'manual_sleep')
    assert info['bedtime_diary_status'] == 'success'
    info.update(deep_sleep=False, sleep_manual_override=True)
    assert not check('26T01:00') and info['sleep_manual_override']


def test_daytime_sleep_and_disabled_schedules():
    from memory_jobs import reconcile_sleep
    info = dict(ds_start='09:00', ds_end='17:00', ds_time_basis='user')
    now = datetime.fromisoformat('2026-12-23T00:00:00+00:00')
    assert reconcile_sleep(info, {'timezone': 'Asia/Tokyo'}, now, False)
    assert info['deep_sleep'] and 'bedtime_diary_status' not in info
    for start in ('17:00', None, 'invalid'):
        info['ds_start'] = start
        assert not reconcile_sleep(info, {}, now, True)
        assert info['deep_sleep']
