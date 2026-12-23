from datetime import timedelta
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .arcade_rules import InvalidRound, available, fresh, random_index, replay
from .models import EventDefinition, GamePlay, OpenWindow


class ArcadeTest(TestCase):
    url = '/api/christmas/arcade/'

    def setUp(self):
        self.user = get_user_model().objects.create_user(username='round-check')
        self.client.force_login(self.user)
        event = EventDefinition.objects.create(event_uuid=uuid4(), event_type='CAMPAIGN', event_name='QA')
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
        self.assertEqual(result.json(), {'status':'FINISHED','value':0,'achieved':True})
        self.assertEqual(self.finish(0, moves).json(), result.json())
        self.assertEqual(self.finish(1, moves).status_code, 409)
        self.assertEqual(GamePlay.objects.get(user=self.user).reward_status, 'NONE')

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
        self.assertTrue(self.finish(value, moves).json()['achieved'])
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
