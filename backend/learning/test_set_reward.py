from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from eventing.models import PlatformSession
from . import services
from points.models import PointLedger
from .models import Question
from points.service import wallet_balance, grant_points, PointError
from .views import session_data


@override_settings(LEARNING_POINTS_BY_DIFFICULTY={'beginner': 20})
class SetRewardTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='set'+uuid4().hex[:10])
        now = timezone.now()
        PlatformSession.objects.create(user=self.user, started_at=now, last_seen_at=now)
        for i in range(10):
            Question.objects.create(subject='python', question_type='fill_blank', difficulty='beginner',
                                    category='test', question_text=f'{uuid4()} {i}', correct_answer='x')
        self.lesson = services.start_learning_session(self.user, 'fill_blank', 'beginner', 'python')

    def answer(self, order, correct=True):
        item = services.get_current_question(self.user, self.lesson.pk, order)
        for _ in range(1 if correct else 3):
            result = services.submit_answer(self.user, self.lesson.pk, order,
                item.question.correct_answer if correct else 'wrong-'+uuid4().hex)
        return result

    def finish(self):
        return services.complete_session(self.user, self.lesson.pk)

    def test_only_completed_set_grants_once(self):
        for i in range(1, 10):
            self.answer(i, i <= 7)
        with self.assertRaises(services.LearningError):
            self.finish()
        self.assertEqual(session_data(self.lesson)['points_summary']['pending_total'], 140)
        self.answer(10, False)
        self.assertEqual(wallet_balance(self.user), 0)
        self.assertFalse(PointLedger.objects.filter(profile__user=self.user).exists())
        with patch.object(PointLedger.objects, 'create', side_effect=RuntimeError('ledger error')):
            with self.assertRaises(RuntimeError):
                self.finish()
        self.lesson.refresh_from_db()
        self.assertIsNone(self.lesson.completed_at)
        self.assertEqual(wallet_balance(self.user), 0)
        self.finish()
        summary = session_data(self.finish())['points_summary']
        self.assertEqual((summary['granted_total'], summary['pending_total']), (140, 0))
        self.assertEqual(wallet_balance(self.user), 140)
        row = PointLedger.objects.get(profile__user=self.user)
        self.assertEqual((row.delta, row.reason_code), (140, 'LEARNING_REWARD'))
        self.assertEqual(row.request_uuid, self.lesson.settlement_uuid)
        self.assertEqual(row.request_uuid.version, 4)
        self.assertEqual(summary['granted_count'], 1)
        self.client.force_login(self.user)
        response = self.client.post(f'/api/learning/sessions/{self.lesson.pk}/complete/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['points_summary']['granted_total'], 140)
        self.assertEqual(self.client.get('/api/points/').json()['balance'], 140)
        entries = self.client.get('/api/points/history/').json()['items']
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['reason_code'], 'LEARNING_REWARD')
        self.assertIn('10문제', entries[0]['description'])

    def test_event_last_answer_pays_without_result_click(self):
        self.check_event_set(False, False)

    def test_operator_event_set(self):
        self.check_event_set(True, False)

    def test_test_cohort_operator_event_set(self):
        self.check_event_set(True, True)

    def check_event_set(self, staff, test):
        self.user.is_staff = staff
        self.user.save(update_fields=['is_staff'])
        from datetime import timedelta
        from christmas.models import EventDefinition, OpenWindow, Participant
        from eventing.models import ClassGroup
        event = EventDefinition.objects.create(event_uuid=uuid4(), event_type='CAMPAIGN', event_name='study')
        group, _ = ClassGroup.objects.get_or_create(code='mlo-1', defaults={'name': 'QA'})
        Participant.objects.create(user=self.user, event=event, class_group=group, is_test=test,
                                   participant_role='OPERATOR' if staff else 'STUDENT')
        now = timezone.now()
        OpenWindow.objects.create(event=event, window_no=1, phase='MAIN',
                                  starts_at=now-timedelta(hours=1), ends_at=now+timedelta(hours=1), is_final=True)
        self.client.force_login(self.user)
        with self.settings(SNOW_ARENA_EVENT_UUID=event.pk):
            for i in range(1, 10):
                self.answer(i)
            self.assertEqual(wallet_balance(self.user), 0)
            url = f'/api/learning/sessions/{self.lesson.pk}/questions/10/answers/'
            answer = services.get_current_question(self.user, self.lesson.pk, 10).question.correct_answer
            data = {'answer': answer, 'submission_request_uuid': str(uuid4())}
            for _ in range(2):
                response = self.client.post(url, data, content_type='application/json')
                self.assertEqual(response.status_code, 201, response.content)
                self.assertEqual(response.json()['settlement']['granted_total'], 0 if test else 200)
            self.finish()
            self.assertEqual(wallet_balance(self.user), 0 if test else 200)
            ranking = self.client.get('/api/christmas/rankings/?subject=python&level=beginner').json()
            self.assertEqual(ranking['mine']['value'], 0 if test else 10)

    def test_zero_correct(self):
        for i in range(1, 11):
            self.answer(i, False)
        self.finish()
        self.assertEqual(wallet_balance(self.user), 0)
        self.assertFalse(PointLedger.objects.filter(profile__user=self.user).exists())

    def test_old_immediate_grant_is_not_repeated(self):
        old = self.answer(1)
        snapshot = old.response_snapshot
        snapshot['points'].update(status='granted', granted_points=20)
        type(old).objects.filter(pk=old.pk).update(response_snapshot=snapshot)
        grant_points(self.user, 20, request_uuid=old.attempt_uuid, reason_code='LEARNING_ANSWER')
        for i in range(2, 11):
            self.answer(i)
        self.finish()
        self.assertEqual(wallet_balance(self.user), 200)
        self.assertEqual(list(PointLedger.objects.filter(profile__user=self.user)
                              .order_by('delta').values_list('delta', flat=True)), [20, 180])

    def test_conflict_does_not_complete_or_count_an_unrelated_grant(self):
        for i in range(1, 11):
            self.answer(i)
        grant_points(self.user, 1, request_uuid=self.lesson.settlement_uuid, reason_code='OTHER')
        with self.assertRaises(PointError) as error:
            self.finish()
        self.assertEqual(error.exception.code, 'request_conflict')
        self.client.force_login(self.user)
        response = self.client.post(f'/api/learning/sessions/{self.lesson.pk}/complete/')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['error'], 'request_conflict')
        self.lesson.refresh_from_db()
        self.assertIsNone(self.lesson.completed_at)
        self.assertEqual(session_data(self.lesson)['points_summary']['granted_total'], 0)
        self.assertEqual(wallet_balance(self.user), 1)
