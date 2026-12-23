import json
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from christmas.models import EventDefinition, Inventory, InventoryLedger, MarketOrder, Participant
from event_inventory.service import InventoryError, ensure_inventory
from eventing.models import ClassGroup
from points.models import PointLedger
from points.service import grant_points, wallet_balance

from . import service

EVENT = uuid.uuid4()
URL = '/api/christmas/market/'


@override_settings(SNOW_ARENA_EVENT_UUID=EVENT)
class MarketTests(TestCase):
    def setUp(self):
        EventDefinition.objects.create(event_uuid=EVENT, event_type='CAMPAIGN', event_name='시즌')
        self.user = get_user_model().objects.create_user(username='market_test')
        self.client.force_login(self.user)

    def fund(self, amount):
        grant_points(self.user, amount, reason_code='TEST_GRANT', request_uuid=uuid.uuid4())

    def hold(self, **counts):
        ensure_inventory(self.user)
        Inventory.objects.update(**counts)

    def buy(self, product_code='NOTE', request_uuid=None, unit_qty=1):
        return self.client.post(URL + 'orders/', json.dumps({
            'product_code': product_code, 'unit_qty': unit_qty, 'request_uuid': str(request_uuid or uuid.uuid4())}), content_type='application/json')

    def state(self):
        data = self.client.get(URL).json()
        return data['balance'], *(product['held'] for product in data['products'])

    def test_purchase_pays_and_delivers_once(self):
        self.fund(150)
        key = uuid.uuid4()
        bought = self.buy(request_uuid=key)
        self.assertEqual((bought.status_code, bought.json()['order']['status'], bought.json()['balance']), (201, 'SUCCEEDED', 50))
        repeated = self.buy(request_uuid=key)
        self.assertEqual((repeated.status_code, repeated.json()), (200, bought.json()))
        self.assertEqual(self.client.get(f'{URL}orders/{key}/').json(), bought.json())
        self.assertEqual(self.buy('BIG_SNOWBALL', unit_qty=5).status_code, 201)
        self.assertEqual(self.state(), (0, 1, 5))
        self.assertEqual([row['description'] for row in self.client.get('/api/points/history/').json()['items'][:2]],
                         ['기프트 마켓 · 큰 눈덩이 5개', '기프트 마켓 · 소원 쪽지 1장'])

    def test_limits_never_sell_part_of_a_unit(self):
        self.fund(1000)
        self.hold(note_count=99, big_snowball_count=20)
        self.assertEqual((self.buy().status_code, self.buy('BIG_SNOWBALL', unit_qty=5).status_code), (201, 201))
        self.assertEqual(self.state(), (850, 100, 25))
        self.assertEqual(self.buy().json()['error'], 'limit_exceeded')
        for held in (25, 21):
            self.hold(big_snowball_count=held)
            refused = self.buy('BIG_SNOWBALL', unit_qty=5)
            self.assertEqual((refused.status_code, refused.json()['error']), (409, 'limit_exceeded'))
            self.assertEqual(refused.json()['order']['status'], 'REJECTED')
        self.assertEqual(self.state(), (850, 100, 21))

    def test_big_snowballs_sell_singly_or_in_fives(self):
        self.assertEqual(self.client.get(URL).json()['products'][1]['options'],
                         [{'unit_qty': 1, 'price': 12}, {'unit_qty': 5, 'price': 50}])
        self.fund(11)
        self.assertEqual(self.buy('BIG_SNOWBALL').json()['error'], 'insufficient_points')
        self.fund(38)
        self.assertEqual(self.buy('BIG_SNOWBALL', unit_qty=5).json()['error'], 'insufficient_points')
        self.hold(big_snowball_count=24)
        key = uuid.uuid4()
        self.assertEqual(self.buy('BIG_SNOWBALL', key).status_code, 201)
        self.assertEqual(self.buy('BIG_SNOWBALL', key).status_code, 200)
        changed = self.buy('BIG_SNOWBALL', key, unit_qty=5)
        self.assertEqual((changed.status_code, changed.json()['error']), (409, 'request_conflict'))
        self.assertEqual(self.buy('BIG_SNOWBALL').json()['error'], 'limit_exceeded')
        self.assertEqual(self.state(), (37, 0, 25))
        order = MarketOrder.objects.get(status='SUCCEEDED')
        self.assertEqual((order.unit_qty, order.price), (1, 12))

    def test_refusal_is_repeated_even_after_points_arrive(self):
        self.fund(99)
        key = uuid.uuid4()
        self.assertEqual(self.buy(request_uuid=key).json()['error'], 'insufficient_points')
        self.fund(1)
        self.assertEqual(self.buy(request_uuid=key).status_code, 409)
        self.assertEqual(self.client.get(f'{URL}orders/{key}/').json()['order']['status'], 'REJECTED')
        self.assertEqual(self.state(), (100, 0, 0))

    def test_campus_pause_stops_sales(self):
        self.fund(100)
        with patch('campus_control.middleware.read_state', return_value={'paused': True, 'message': '강의 중입니다.'}):
            self.assertEqual((self.client.get(URL).status_code, self.buy().status_code), (423, 423))
        self.assertEqual(self.state(), (100, 0, 0))
        self.assertEqual(self.buy().status_code, 201)

    def test_bad_requests(self):
        self.fund(1000)
        for product_code in ('SNOWBALL', '', None, ['NOTE']):
            self.assertEqual(self.buy(product_code).json()['error'], 'invalid_product')
        for unit_qty in (0, 2, -1, 25, None, '1', 1.0, True, [1]):
            self.assertEqual(self.buy('BIG_SNOWBALL', unit_qty=unit_qty).json()['error'], 'invalid_product')
        self.assertEqual(self.buy(unit_qty=5).json()['error'], 'invalid_product')
        self.assertEqual(self.buy(request_uuid='abc').json()['error'], 'invalid_request_uuid')
        key = uuid.uuid4()
        self.buy(request_uuid=key)
        self.assertEqual(self.buy('BIG_SNOWBALL', key).json()['error'], 'request_conflict')
        self.assertEqual(self.state(), (900, 1, 0))

    def test_first_note_moves_the_tutorial_on(self):
        player = Participant.objects.create(event_id=EVENT, user=self.user, class_group=ClassGroup.objects.first(),
                                            participant_role='STUDENT', role_source='COHORT', tutorial_step='GAME01_DONE')
        step = lambda: Participant.objects.get(pk=player.pk).tutorial_step
        self.buy()
        self.assertEqual(step(), 'GAME01_DONE')
        self.fund(300)
        self.buy('BIG_SNOWBALL')
        self.assertEqual(step(), 'GAME01_DONE')
        self.buy()
        self.assertEqual(step(), 'NOTE_BOUGHT')
        self.buy()
        self.assertEqual(list(MarketOrder.objects.filter(is_tutorial=True).values_list('product_code', 'status')),
                         [('NOTE', 'SUCCEEDED')])

    def test_failed_delivery_cancels_payment_and_order(self):
        self.fund(100)
        with patch.object(service, 'change_inventory', side_effect=InventoryError('실패', 'limit_exceeded', 409)):
            self.assertEqual(self.buy().status_code, 409)
        self.assertEqual((wallet_balance(self.user), MarketOrder.objects.count(), InventoryLedger.objects.count()), (100, 0, 0))
        self.assertFalse(PointLedger.objects.filter(reason_code='PURCHASE').exists())

    def test_orders_are_private_and_missing_event_is_reported(self):
        self.fund(100)
        key = uuid.uuid4()
        self.buy(request_uuid=key)
        self.client.force_login(get_user_model().objects.create_user(username='market_other'))
        self.assertEqual(self.client.get(f'{URL}orders/{key}/').status_code, 404)
        self.assertEqual(self.state(), (0, 0, 0))
        self.assertEqual(Inventory.objects.count(), 1)
        with override_settings(SNOW_ARENA_EVENT_UUID=uuid.uuid4()):
            self.assertEqual(self.buy().status_code, 503)
        self.client.logout()
        self.assertEqual(self.client.get(URL).status_code, 401)
