import json
import tempfile
import uuid
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import transaction
from django.test import TestCase

from . import service
from .models import PointLedger


class PointTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='point_test')
        service.grant_points(self.user, 100, reason_code='TEST_GRANT', request_uuid=uuid.uuid4())

    def spend(self, amount, request_uuid=None, reason_code='TEST_SHOP'):
        return service.spend_points(self.user, amount, reason_code=reason_code, request_uuid=request_uuid or uuid.uuid4())

    def assertCode(self, code, call, *args, **kwargs):
        with self.assertRaises(service.PointError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_spend_records_balance(self):
        self.assertEqual(self.spend(30)[0].balance_after, 70)
        self.assertEqual(service.wallet_balance(self.user), 70)

    def test_insufficient_changes_nothing(self):
        self.assertCode('insufficient_points', self.spend, 101)
        self.assertEqual(service.wallet_balance(self.user), 100)
        self.assertEqual(PointLedger.objects.count(), 1)

    def test_replay_spends_once_and_conflict_is_rejected(self):
        key = uuid.uuid4()
        first, created = self.spend(30, key)
        self.assertTrue(created)
        self.assertEqual(self.spend(30, key), (first, False))
        self.assertCode('request_conflict', self.spend, 40, key)
        self.assertCode('request_conflict', self.spend, 30, key, 'OTHER_SHOP')
        self.assertEqual(service.wallet_balance(self.user), 70)

    def test_invalid_amounts(self):
        for amount in (0, -5, True, 1.5, '10', None, 2**63):
            self.assertCode('invalid_amount', self.spend, amount)

    def test_failed_delivery_rolls_back_spend(self):
        with self.assertRaises(RuntimeError), transaction.atomic():
            self.spend(30)
            raise RuntimeError
        self.assertEqual(service.wallet_balance(self.user), 100)

    def test_api_spends_and_confirms_only_own_points(self):
        self.client.force_login(self.user)
        key = str(uuid.uuid4())
        body = {'amount': 30, 'reason_code': 'TEST_SHOP', 'request_uuid': key, 'description': '테스트 상품'}
        spent = self.client.post('/api/points/spends/', json.dumps(body), content_type='application/json')
        self.assertEqual((spent.status_code, spent.json()['balance_after']), (201, 70))
        repeated = self.client.post('/api/points/spends/', json.dumps(body), content_type='application/json')
        self.assertEqual((repeated.status_code, repeated.json()), (200, spent.json()))
        self.assertEqual(self.client.get(f'/api/points/spends/{key}/').json(), spent.json())
        self.assertEqual(self.client.get('/api/points/').json(), {'balance': 70})
        self.assertEqual(self.client.get('/api/points/check/?amount=71').json(),
                         {'available': False, 'balance': 70, 'shortage': 1})
        self.assertEqual([(row['amount'], row['description']) for row in self.client.get('/api/points/history/').json()['items']],
                         [(-30, '테스트 상품'), (100, '포인트 적립')])
        self.client.force_login(get_user_model().objects.create_user(username='point_other'))
        self.assertEqual(self.client.get(f'/api/points/spends/{key}/').status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get('/api/points/').status_code, 401)


class LegacyImportTests(TestCase):
    def test_old_dump_grants_get_reason_and_description(self):
        user, attempt, granted_at = str(uuid.uuid4()), str(uuid.uuid4()), '2026-10-01T00:00:00+00:00'
        kind = {'subject': 'cs', 'question_type': 'fill_blank', 'difficulty': 'advanced'}
        tables = {
            'auth_user': [{'id': user, 'username': 'legacy', 'password': '!'}],
            'accounts_profile': [{'user_id': user, 'nickname': 'legacy', 'cohort': ''}],
            'learning_question': [{'question_id': 1, 'category': 'c', 'question_text': 'q', 'correct_answer': 'a',
                                   'created_at': granted_at, **kind}],
            'learning_learningsession': [{'session_id': 1, 'user_id': user, 'started_at': granted_at, **kind}],
            'learning_sessionquestion': [{'session_question_id': 1, 'session_id': 1, 'question_id': 1, 'question_order': 3}],
            'learning_useranswer': [{'answer_id': 1, 'attempt_uuid': attempt, 'user_id': user, 'session_question_id': 1,
                                     'submitted_answer': 'a', 'is_correct': True, 'answered_at': granted_at}],
            'learning_pointwallet': [{'user_uuid': user, 'balance': 80, 'updated_at': granted_at}],
            'learning_pointledger': [{'ledger_uuid': str(uuid.uuid4()), 'user_uuid': user, 'attempt_uuid': attempt,
                                      'delta': 80, 'balance_after': 80, 'granted_at': granted_at}],
        }
        with tempfile.TemporaryDirectory() as folder:
            dump = Path(folder) / 'dump.json'
            dump.write_text(json.dumps({'format': 'platform-database-v1', 'tables': tables}))
            call_command('import_platform_data', file=dump, apply=True, stdout=StringIO())
        row = PointLedger.objects.get()
        self.assertEqual((row.reason_code, row.description), ('LEARNING_ANSWER', 'CS 고급 · 코드 빈칸 3번 정답'))
        self.assertEqual((row.delta, row.created_at.isoformat()), (80, granted_at))
