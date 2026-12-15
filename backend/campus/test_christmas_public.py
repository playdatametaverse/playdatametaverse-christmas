import base64
import hashlib
import hmac
import json
import os
import time
from types import SimpleNamespace
from unittest.mock import patch
from django.test import SimpleTestCase, RequestFactory
from .hideout import ticket

class HideoutTicketTests(SimpleTestCase):
    def request(self, authenticated=True, method='get'):
        request = getattr(RequestFactory(), method)('/api/campus/hideout-ticket/')
        request.user = SimpleNamespace(is_authenticated=authenticated,
            pk='00000000-0000-0000-0000-000000000001',
            campus_profile=SimpleNamespace(nickname='테스트 참가자'))
        return request

    def test_anonymous_cannot_obtain_ticket(self):
        self.assertEqual(ticket(self.request(False)).status_code, 401)

    @patch.dict(os.environ, {'HIDEOUT_SHARED_SECRET': 'isolated-test-key'})
    def test_ticket_binds_account_and_expiry_with_signature(self):
        response = ticket(self.request())
        self.assertEqual(response.status_code, 200)
        payload, signature = json.loads(response.content)['ticket'].split('.')
        expected = base64.urlsafe_b64encode(hmac.new(b'isolated-test-key', payload.encode(), hashlib.sha256).digest()).rstrip(b'=').decode()
        self.assertTrue(hmac.compare_digest(signature, expected))
        data = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
        self.assertEqual(data['sub'], str(self.request().user.pk))
        self.assertEqual(data['name'], '테스트 참가자')
        self.assertEqual(data['kind'], 'ticket')
        self.assertGreater(data['exp'], time.time() + 115)
        self.assertLessEqual(data['exp'], time.time() + 120)
        self.assertEqual(response['Cache-Control'], 'max-age=0, no-cache, no-store, must-revalidate, private')

    def test_missing_configuration_fails_closed(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(ticket(self.request()).status_code, 503)

    def test_non_get_method_is_rejected(self):
        self.assertEqual(ticket(self.request(method='post')).status_code, 405)


from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from learning.models import Question, UserAnswer
from learning import services as learning_services

class IndependentLearningTests(TestCase):
    def test_learning_can_start_and_complete_without_seasonal_story(self):
        user = get_user_model().objects.create_user(username='christmas_learning_test')
        for number in range(10):
            Question.objects.create(subject='python', question_type='fill_blank',
                difficulty='beginner', category='public-regression',
                question_text=f'Calculate {number} + 1.', correct_answer=str(number + 1))
        session = learning_services.start_learning_session(user, 'fill_blank', 'beginner', 'python')
        self.assertEqual(session.total_questions, 10)
        for item in session.session_questions.select_related('question'):
            item.started_at = timezone.now()
            item.save(update_fields=['started_at'])
            UserAnswer.objects.create(user=user, session_question=item,
                submitted_answer=item.question.correct_answer, is_correct=True)
        completed = learning_services.complete_session(user, session.pk)
        self.assertEqual(completed.correct_count, 10)
        self.assertIsNotNone(completed.completed_at)
        self.assertFalse(hasattr(completed, 'achievement_update'))
