import sys, tempfile, os
from datetime import datetime
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(SAKI_DATA_ROOT=tmp, SAKI_LOCAL_TEST="true", KUNIGAMI_ENV="test")
    sys.path.insert(0, "/var/www/sakiglobal")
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
    test_sleep_boundaries_recovery_and_manual_override()
    test_daytime_sleep_and_disabled_schedules()
    print("SLEEP_PROBE_OK")
