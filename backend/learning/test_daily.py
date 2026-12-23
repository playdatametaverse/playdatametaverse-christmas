import json
from io import StringIO
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.session_policy import start_login
from eventing.models import PlatformSession
from points.service import wallet_balance
from . import services
from .models import Question, LearningSession


class DailyStudyTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='daily-student')
        now = timezone.now()
        PlatformSession.objects.create(user=self.user, started_at=now, last_seen_at=now)
        self.client.force_login(self.user)

    def add(self, count, level='beginner'):
        for _ in range(count):
            Question.objects.create(subject='python', question_type='fill_blank', difficulty=level,
                                    category='test', question_text=str(uuid4()), correct_answer='x')

    def start(self, level='beginner'):
        return services.start_learning_session(self.user, 'fill_blank', level, 'python')

    def answer(self, lesson, order, right=True, **kwargs):
        services.get_current_question(self.user, lesson.pk, order)
        return services.submit_answer(self.user, lesson.pk, order, 'x' if right else 'bad', **kwargs)

    def finish(self, lesson):
        response = self.client.post(f'/api/learning/sessions/{lesson.pk}/complete/')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_fresh_before_failed(self):
        self.add(10)
        lesson = self.start()
        for n in range(1, 11):
            for _ in range(1 if n <= 5 else 3):
                self.answer(lesson, n, n <= 5)
        old = set(lesson.session_questions.values_list('question_id', flat=True))
        self.finish(lesson)
        self.add(7)
        ids = list(self.start().session_questions.order_by('question_order').values_list('question_id', flat=True))
        self.assertEqual(len(ids), 10)
        self.assertFalse(old.intersection(ids[:7]))
        self.assertEqual(len(old.intersection(ids[7:])), 3)

    def test_short_set_resume_and_exhaustion(self):
        self.add(4, 'advanced')
        lesson = self.start('advanced')
        self.answer(lesson, 1)
        self.assertEqual(self.start('advanced').pk, lesson.pk)
        with self.assertRaises(services.LearningError):
            services.complete_session(self.user, lesson.pk)
        self.assertEqual(wallet_balance(self.user), 0)
        for n in (2, 3, 4):
            self.answer(lesson, n, False)
            self.answer(lesson, n, False)
            self.answer(lesson, n, n != 4)
        data = self.finish(lesson)
        self.assertEqual((data['total_questions'], data['retry_correct_count'], data['final_accuracy']), (4, 2, 75))
        self.assertEqual(self.finish(lesson)['points_summary']['granted_total'], 90)
        self.assertEqual(wallet_balance(self.user), 90)
        last = self.start('advanced')
        self.assertEqual(last.total_questions, 1)
        self.answer(last, 1)
        self.finish(last)
        with self.assertRaises(services.LearningError):
            self.start('advanced')
        data = self.client.get('/api/learning/availability/?subject=python').json()
        self.assertEqual(data['remaining']['fill_blank']['advanced'], 0)
        self.assertFalse(data['resume'])
        self.assertEqual(wallet_balance(self.user), 120)

    def test_next_day_and_overlap(self):
        self.add(1)
        first = self.start()
        self.answer(first, 1)
        with patch('learning.services.daily.history', return_value=(set(), set())):
            # Simulate an old duplicate set created before server resume.
            self.finish(first)
            second = self.start()
        self.answer(second, 1)
        self.finish(second)
        self.assertEqual(wallet_balance(self.user), 10)
        # Age the fixture, not Django's session-signing and cookie clocks.
        yesterday = timezone.now() - timedelta(days=1)
        LearningSession.objects.filter(user=self.user).update(started_at=yesterday, completed_at=yesterday)
        self.user.learning_answers.update(answered_at=yesterday)
        self.client.logout()
        self.client.force_login(self.user)
        start_login(self.client.session, self.user)
        next_day = self.start()
        self.answer(next_day, 1)
        self.finish(next_day)
        self.assertEqual(wallet_balance(self.user), 20)

    def test_test_group_only(self):
        self.add(1,'intermediate')
        self.user.is_staff = True
        self.user.save()
        lesson = self.start('intermediate')
        self.answer(lesson, 1)
        self.finish(lesson)
        self.assertEqual(wallet_balance(self.user), 20)
        self.user.groups.add(Group.objects.create(name='learning-test'))
        self.add(1)
        lesson = self.start()
        self.assertEqual(self.answer(lesson, 1).response_snapshot['points']['quoted_points'], 0)
        self.finish(lesson)
        self.assertEqual(wallet_balance(self.user), 20)

    def test_deadline_uses_receipt_time(self):
        self.add(2)
        lesson = self.start()
        cutoff = timezone.now()+timedelta(seconds=2)
        with override_settings(LEARNING_CLOSE_AT=cutoff.isoformat()):
            with patch('django.utils.timezone.now', return_value=cutoff):
                with self.assertRaises(services.LearningError):
                    self.answer(lesson, 1)
                self.answer(lesson, 1, received_at=cutoff-timedelta(seconds=1))
                self.answer(lesson, 2, received_at=cutoff-timedelta(seconds=1))
                self.assertEqual(self.finish(lesson)['points_summary']['granted_total'], 20)
                with self.assertRaises(services.LearningError):
                    self.start()

    def test_availability_and_api_resume(self):
        self.add(2)
        self.add(4, 'advanced')
        path = '/api/learning/sessions/'
        payload = dict(subject='python', question_type='fill_blank', difficulty='beginner')
        first = self.client.post(path, payload, content_type='application/json').json()
        self.assertEqual(first['total_questions'], 2)
        lesson = self.start()
        self.answer(lesson, 1)
        again = self.client.post(path, payload, content_type='application/json').json()
        self.assertEqual(again['session_id'], first['session_id'])
        self.assertEqual(again['points_summary']['pending_total'], 10)
        self.answer(lesson, 2)
        status = self.finish(lesson)['availability']
        self.assertEqual(status['remaining']['fill_blank']['beginner'], 0)
        self.assertEqual(status['remaining']['fill_blank']['advanced'], 4)
        self.assertFalse(status['resume'])
        self.assertEqual(self.client.post(path, payload, content_type='application/json').status_code, 409)

    def test_partial_set_expires_without_payment(self):
        self.add(3)
        old = self.start()
        self.answer(old, 1)
        with patch('django.utils.timezone.now', return_value=timezone.now()+timedelta(days=1)):
            with self.assertRaises(services.LearningError):
                self.answer(old, 2)
            new = self.start()
            self.assertNotEqual(old.pk, new.pk)
            self.assertEqual(new.total_questions, 3)
            self.assertEqual(wallet_balance(self.user), 0)

    def test_operator_lookup_does_not_settle(self):
        self.add(1)
        lesson = self.start()
        self.answer(lesson, 1)
        result = StringIO()
        call_command('learning_set_status', str(lesson.pk), stdout=result)
        self.assertEqual(json.loads(result.getvalue())['status'], 'awaiting_settlement')
        self.assertEqual(wallet_balance(self.user), 0)
        self.finish(lesson)
        result = StringIO()
        call_command('learning_set_status', str(lesson.pk), stdout=result)
        self.assertEqual(json.loads(result.getvalue())['paid'], 10)
