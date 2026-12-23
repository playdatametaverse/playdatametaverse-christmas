from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import OperationalError
from django.test import TestCase
from django.utils import timezone

from accounts.models import Profile
from eventing.models import ClassGroup
from points.models import PointLedger
from points.service import wallet_balance
from .arcade_rewards import amount
from .arcade_rules import InvalidRound, available, fresh, random_index, replay
from .models import EventDefinition, GamePlay, OpenWindow, Participant, PendingResult


class ArcadeTest(TestCase):
    url = '/api/christmas/arcade/'

    def setUp(self):
        self.user = get_user_model().objects.create_user(username='round-check')
        self.client.force_login(self.user)
        event = EventDefinition.objects.create(event_uuid=uuid4(), event_type='CAMPAIGN', event_name='QA')
        group, _ = ClassGroup.objects.get_or_create(code="mlo-1", defaults={"name":"QA"})
        Profile.objects.get_or_create(user=self.user, defaults={"cohort":group, "nickname":"QA"})
        self.member = Participant.objects.create(event=event, user=self.user, class_group=group,
            participant_role="STUDENT", tutorial_step="MARKET_INTRO")
        now = timezone.now()
        self.window = OpenWindow.objects.create(event=event, window_no=1, phase='MAIN',
            starts_at=now-timedelta(hours=1), ends_at=now+timedelta(hours=1), is_final=True)
        override = self.settings(SNOW_ARENA_EVENT_UUID=event.pk)
        override.enable()
        self.addCleanup(override.disable)

    def post(self, path, data):
        return self.client.post(self.url + path + '/', data, content_type='application/json')

    def start(self, game, tutorial=False):
        self.payload = {'game': game, 'tutorial': tutorial, 'request_uuid': str(uuid4())}
        response = self.post('start', self.payload)
        self.assertEqual(response.status_code, 200, response.content)
        self.info = response.json()
        self.pk = self.info['play']
        return self.info

    def elapsed(self, ms):
        at = timezone.now()-timedelta(milliseconds=ms)
        GamePlay.objects.filter(pk=self.pk).update(started_at=at, measure_started_at=at)

    def finish(self, value, inputs):
        return self.post(self.pk+'/finish', {'value': value, 'inputs': inputs})

    def test_start_and_finish_idempotence(self):
        info = self.start(2)
        self.assertEqual(self.post('start', self.payload).json(), info)
        self.assertEqual(self.post('start', dict(self.payload, request_uuid=str(uuid4()))).status_code, 409)
        self.elapsed(20000)
        draw = random_index(info['seed'])
        moves = [[500, draw(3)], [1000, (draw(3)+1)%3]]
        result = self.finish(0, moves)
        self.assertEqual(result.json(), {'status':'FINISHED','value':0,'achieved':True,
            'reward_base':70, 'reward_bonus':0, 'reward_status':'PAID', 'wallet_balance':70})
        self.assertEqual(self.finish(0, moves).json(), result.json())
        self.assertEqual(self.finish(1, moves).status_code, 409)
        self.assertEqual(wallet_balance(self.user), 70)
        self.assertEqual(str(PointLedger.objects.get(reason_code='GAME_REWARD').request_uuid), self.pk)

    def test_time_and_score(self):
        for number, duration in enumerate((30000, 20000, 30000, 10000), 1):
            for ms, score in [(0, None if number == 4 else 0),
                              (duration, 9999999), (duration+6000, None if number == 4 else 0)]:
                self.start(number)
                self.elapsed(ms)
                self.assertEqual(self.finish(score, []).status_code, 422)
                self.assertEqual(GamePlay.objects.get(pk=self.pk).status, 'INTERRUPTED')
                self.assertEqual(self.finish(score, []).status_code, 409)
            self.start(number)
            self.elapsed(duration)
            self.assertFalse(self.finish(None if number == 4 else 0, []).json()['achieved'])

    def test_tutorial_and_close(self):
        info = self.start(1, True)
        self.assertEqual(self.finish(0, []).status_code, 409)
        self.assertTrue(self.post(self.pk+'/measure', {}).json()['ok'])
        self.elapsed(30000)
        self.window.ends_at = timezone.now()-timedelta(seconds=1)
        self.window.save()
        moves = [[0, *available(fresh(random_index(info['seed'])))]]
        value = replay(1, info, moves)[0]
        self.assertGreaterEqual(value, 300)
        self.assertEqual(self.finish(value, moves).json()['reward_base'], 100)
        self.member.refresh_from_db()
        self.assertEqual(self.member.tutorial_step, 'GAME01_DONE')
        self.assertEqual(PointLedger.objects.get().reason_code, 'TUTORIAL_GAME_REWARD')
        self.assertEqual(wallet_balance(self.user), 100)
        self.assertEqual(self.post('start', self.payload).status_code, 409)

    def test_abort_and_owner(self):
        self.start(3)
        self.assertEqual(self.post(self.pk+'/abort', {}).json()['status'], 'INTERRUPTED')
        self.assertEqual(self.finish(0, []).status_code, 409)
        self.start(2)
        self.client.force_login(get_user_model().objects.create_user(username='other-player'))
        self.assertEqual(self.finish(0, []).status_code, 409)

    def test_invalid_actions(self):
        for number, moves in [(1, [[50,0,48]]), (2, [[200,1],[240,0]]),
                              (3, [[200,-8]]), (3, [[250,True]]), (4, [[0,1.5]]*50),
                              (4, [[20,3]]), (2, [[1,[]]])]:
            with self.assertRaises(InvalidRound):
                replay(number, dict(seed=123,layout=0,tutorial=False), moves)

    def test_delivery_and_thaw(self):
        # R at (3,4), move behind gift 1, push it to B.
        self.assertEqual(replay(3, dict(seed=12,layout=0), [[100*i,d] for i,d in enumerate(
            [-1,-8,-8,-8,-1,8,8,1,8,-1],1)])[0], 100)
        turns = [[40*i, 1.5] for i in range(1,43)]
        self.assertEqual(replay(4, dict(seed=2), turns), (168,1680,1680))
        turns[-1][0] += 1000
        self.assertIsNone(replay(4, dict(seed=2), turns)[0])

    def test_thresholds(self):
        for number, targets in enumerate(((5000,7000,9000,11000,13000), (12,16,20,24,28),
                                          (600,900,1200,1500,1800)), 1):
            row = GamePlay(status='FINISHED', evidence={'game':number}, first_success_at=timezone.now())
            for i, score in enumerate(targets):
                row.score = score - 1
                self.assertEqual(amount(row), (70, i*10))
                row.score = score
                self.assertEqual(amount(row), (70, i*10+10))
        for time, bonus in ((500,10), (501,0), (1000,0)):
            row = GamePlay(status='SUCCESS', evidence={'game':4}, clear_time_cs=time)
            self.assertEqual(amount(row), (10, bonus))

    def test_thaw_and_timeout(self):
        self.start(4)
        self.elapsed(1680)
        self.assertEqual(self.finish(168, [[40*i,1.5] for i in range(1,43)]).json()['reward_bonus'],10)
        self.start(4)
        self.elapsed(10000)
        self.assertEqual(self.finish(None, []).json()['reward_status'],'NONE')
        self.assertEqual(wallet_balance(self.user),20)

    def test_delivery(self):
        with patch('christmas.arcade.secrets.choice',return_value=0):
            self.start(3)
        self.elapsed(30000)
        moves = [[100*i,d] for i,d in enumerate([-1,-8,-8,-8,-1,8,8,1,8,-1],1)]
        self.assertEqual(self.finish(100,moves).json()['reward_status'],'PAID')
        self.assertEqual(wallet_balance(self.user),70)

    def test_window_and_ranking(self):
        for phase in ('PRE_OPEN', 'MAIN'):
            OpenWindow.objects.filter(pk=self.window.pk).update(phase=phase)
            info = self.start(2)
            self.elapsed(20000)
            paid = self.finish(1, [[500, random_index(info['seed'])(3)]]).json()
            self.assertEqual(paid['reward_status'], 'PAID')
        self.assertEqual(wallet_balance(self.user), 140)
        url = '/api/christmas/rankings/?game=2&play=' + self.pk
        data = self.client.get(url).json()
        self.assertEqual([r['rank'] for r in data['top']], [1, 1])
        self.assertEqual(data['current']['value'], 1)
        Participant.objects.filter(pk=self.member.pk).update(is_test=True)
        self.assertEqual(self.client.get(url).json()['top'], [])

    def test_roles_and_all_games_in_integration(self):
        self.member.tutorial_step = 'COMPLETED'
        with self.settings(CHRISTMAS_TUTORIAL_MODE='integration'):
            for staff, test in [(False, False), (True, False), (True, True)]:
                self.user.is_staff = staff
                self.user.save(update_fields=['is_staff'])
                self.member.participant_role = 'OPERATOR' if staff else 'STUDENT'
                self.member.is_test = test
                self.member.save()
                for number in range(1, 5):
                    with self.subTest(game=number, staff=staff, test=test):
                        with patch('christmas.arcade.secrets.choice',return_value=0):
                            info = self.start(number)
                        if number == 1:
                            moves = [[300, *available(fresh(random_index(info['seed'])))]]
                        elif number == 2:
                            moves = [[500, random_index(info['seed'])(3)]]
                        elif number == 3:
                            moves = [[100*i,d] for i,d in enumerate([-1,-8,-8,-8,-1,8,8,1,8,-1],1)]
                        else:
                            moves = [[40*i,1.5] for i in range(1,43)]
                        score, _, elapsed = replay(number, info, moves)
                        self.elapsed(elapsed)
                        before = wallet_balance(self.user)
                        data = self.finish(score, moves).json()
                        self.assertEqual(data['reward_status'], 'EXCLUDED' if test else 'PAID')
                        self.assertEqual(self.finish(score, moves).json(), data)
                        self.assertEqual(wallet_balance(self.user)-before, 0 if test else (20 if number==4 else 70))
                        table = self.client.get('/api/christmas/rankings/', {'game':number, 'play':self.pk}).json()
                        if test:
                            self.assertEqual(table['top'], [])
                            self.assertIsNone(table['current'])
                        else:
                            self.assertEqual(table['current']['value'], score)
                            self.assertEqual(table['best']['rank'], 1)

    def test_excluded(self):
        self.member.is_test = True
        self.member.save()
        info = self.start(2)
        self.elapsed(20000)
        self.assertEqual(self.finish(1, [[500,random_index(info['seed'])(3)]]).json()['reward_status'],'EXCLUDED')
        self.assertFalse(PointLedger.objects.exists())

    def test_deferred_reward_retries_once(self):
        from django.core.management import call_command
        info = self.start(2)
        self.elapsed(20000)
        moves = [[500,random_index(info['seed'])(3)]]
        with self.assertLogs('christmas.arcade',level='ERROR'), patch(
                'christmas.arcade_rewards.grant_points', side_effect=OperationalError('offline')):
            self.assertEqual(self.finish(1,moves).json()['reward_status'],'PENDING')
        self.assertEqual(wallet_balance(self.user),0)
        self.assertEqual(PendingResult.objects.get().status,'PENDING')
        call_command('reconcile_event')
        call_command('reconcile_event')
        self.assertEqual(self.finish(1,moves).json()['reward_status'],'PAID')
        self.assertEqual(wallet_balance(self.user),70)
        self.assertEqual(PointLedger.objects.count(),1)
        self.assertEqual(PendingResult.objects.get().status,'DONE')

    def test_tree_free_play(self):
        info = self.start(1)
        moves = [[300, *available(fresh(random_index(info['seed'])))]]
        score, _, elapsed = replay(1, info, moves)
        self.elapsed(elapsed)
        result = self.finish(score, moves).json()
        self.assertEqual(result['reward_status'], 'PAID')
        self.assertEqual(result['reward_base'], 70)
        self.assertEqual(wallet_balance(self.user), 70 + result['reward_bonus'])

    def test_missing_participant_stays_pending(self):
        self.member.delete()
        info = self.start(2)
        self.elapsed(20000)
        response = self.finish(1, [[500, random_index(info['seed'])(3)]])
        self.assertEqual(response.json()['reward_status'], 'PENDING')
        self.assertFalse(PointLedger.objects.exists())

    def test_earlier_unfinished_round_blocks_payment(self):
        from django.core.management import call_command
        info = self.start(2)
        self.elapsed(20000)
        current = GamePlay.objects.get(pk=self.pk)
        earlier = GamePlay.objects.create(user=self.user, session=current.session,
            event=current.event, game=current.game, start_request_uuid=uuid4(),
            started_at=current.started_at-timedelta(seconds=1))
        response = self.finish(1, [[500, random_index(info['seed'])(3)]])
        self.assertEqual(response.json()['reward_status'], 'PENDING')
        self.assertFalse(PointLedger.objects.exists())
        earlier.status = 'INTERRUPTED'
        earlier.save()
        call_command('reconcile_event')
        self.assertEqual(wallet_balance(self.user), 70)
