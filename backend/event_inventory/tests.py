import threading
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from christmas.models import EventDefinition, Inventory, InventoryLedger, MarketOrder, WishNote, WishTree
from eventing.models import MapFloor, MapZone
from points.service import grant_points, lock_wallet, spend_points, wallet_balance

from . import service

EVENT = uuid.uuid4()


@override_settings(SNOW_ARENA_EVENT_UUID=EVENT)
class InventoryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='inventory_test')
        EventDefinition.objects.create(event_uuid=EVENT, event_type='CAMPAIGN', event_name='시즌')

    def order(self):
        now = timezone.now()
        return MarketOrder.objects.create(user=self.user, inventory=service.ensure_inventory(self.user), request_uuid=uuid.uuid4(),
                                          product_code='NOTE', unit_qty=1, price=100, status='SUCCEEDED',
                                          received_at=now, decided_at=now).pk

    def change(self, reason_code='PURCHASE', source_uuid=None, **changes):
        return service.change_inventory(self.user, reason_code=reason_code, source_uuid=source_uuid or self.order(), **changes)

    def hold(self, **counts):
        service.ensure_inventory(self.user)
        Inventory.objects.update(**counts)

    def counts(self):
        row = service.ensure_inventory(self.user)
        return row.note_count, row.big_snowball_count

    def assertCode(self, code, **kwargs):
        with self.assertRaises(service.InventoryError) as caught:
            self.change(**kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_new_account_starts_empty_and_change_is_recorded(self):
        self.assertEqual(self.counts(), (0, 0))
        order = self.order()
        ledger, created = self.change(source_uuid=order, big_snowball=5)
        self.assertEqual((created, ledger.order_id, ledger.big_snowball_delta, ledger.big_snowball_after), (True, order, 5, 5))
        self.assertEqual(self.counts(), (0, 5))

    def test_limits_block_the_whole_change(self):
        self.hold(note_count=99, big_snowball_count=95)
        self.change(note=1)
        self.change(big_snowball=5)
        self.assertEqual(self.counts(), (100, 100))
        self.assertCode('limit_exceeded', note=1)
        self.hold(big_snowball_count=96)
        self.assertCode('limit_exceeded', big_snowball=5)
        self.assertEqual(self.counts(), (100, 96))

    def test_lower_limit_only_blocks_increases_to_that_item(self):
        self.hold(snowball_count=2, big_snowball_count=75)
        # Simulate a movement server still using the previous 25-item limit.
        with patch.dict(service.ITEMS, big_snowball=('big_snowball_count', '큰 눈덩이', 25)):
            small, _ = self.change('SNOWBALL_FIRE', uuid.uuid4(), snowball=-1)
            big, _ = self.change('BIG_SNOWBALL_FIRE', uuid.uuid4(), big_snowball=-1)
            self.assertEqual((small.snowball_after, small.big_snowball_after), (1, 75))
            self.assertEqual((big.snowball_after, big.big_snowball_after), (1, 74))
            self.change(note=1)
            self.assertCode('limit_exceeded', big_snowball=1)
            self.assertEqual(self.counts(), (1, 74))

    def test_cannot_use_more_than_held(self):
        self.assertCode('insufficient_inventory', reason_code='NOTE_USE', note=-1)
        self.assertCode('insufficient_inventory', reason_code='BIG_SNOWBALL_FIRE', big_snowball=-1)
        self.assertFalse(InventoryLedger.objects.exists())

    def test_replay_changes_once_and_conflict_is_rejected(self):
        order, request = self.order(), uuid.uuid4()
        first, _ = self.change(source_uuid=order, request_uuid=request, note=1)
        self.assertEqual(self.change(source_uuid=order, request_uuid=request, note=1), (first, False))
        self.assertEqual(self.change(source_uuid=str(order), note=1), (first, False))
        self.assertCode('request_conflict', source_uuid=order, note=2)
        self.assertCode('request_conflict', request_uuid=request, note=1)
        self.assertCode('request_conflict', reason_code='NOTE_USE', request_uuid=request, note=-1)
        self.assertEqual(self.counts(), (1, 0))

    def test_invalid_input(self):
        self.assertCode('invalid_reason_code', reason_code='UNKNOWN', note=1)
        for note in (0, True, 1.5, '1', None):
            self.assertCode('invalid_change', note=note)
        for bad in ({'source_uuid': 'abc'}, {'request_uuid': 'abc'}):
            self.assertCode('invalid_source', note=1, **bad)
        for reason_code, changes in (('SNOWBALL_FIRE', {'snowball': 1}), ('SNOWBALL_FIRE', {'note': -1}),
                                     ('NOTE_USE', {'note': 1}), ('PURCHASE', {'note': -1}), ('PURCHASE', {'snowball': -1})):
            self.assertCode('invalid_change', reason_code=reason_code, source_uuid=uuid.uuid4(), **changes)

    def test_craft_records_only_small_snowballs_once_per_action(self):
        self.hold(snowball_count=850, big_snowball_count=5)
        action = uuid.uuid4()
        craft = dict(reason_code='SNOWBALL_CRAFT', source_uuid=action)
        entry, created = self.change(**craft, snowball=100)
        self.assertTrue(created)
        self.assertEqual((entry.action_uuid, entry.snowball_delta, entry.snowball_after), (action, 100, 950))
        self.assertEqual(self.change(**craft, snowball=100), (entry, False))
        self.assertCode('request_conflict', **craft, snowball=50)
        self.assertCode('request_conflict', reason_code='SNOWBALL_FIRE', source_uuid=action, snowball=-1)
        self.change(reason_code='SNOWBALL_CRAFT', source_uuid=uuid.uuid4(), snowball=50)
        self.assertCode('limit_exceeded', reason_code='SNOWBALL_CRAFT', source_uuid=uuid.uuid4(), snowball=1)
        row = service.ensure_inventory(self.user)
        self.assertEqual((row.snowball_count, row.big_snowball_count), (1000, 5))
        self.assertEqual(row.ledger.count(), 2)

    def test_craft_rejects_invalid_amounts_and_other_items(self):
        for changes in (dict(snowball=-1), dict(snowball=0), dict(snowball=101),
                        dict(big_snowball=1), dict(note=1)):
            self.assertCode('invalid_change', reason_code='SNOWBALL_CRAFT', source_uuid=uuid.uuid4(), **changes)
        self.assertFalse(InventoryLedger.objects.exists())

    def test_snowball_limit_and_fire(self):
        self.hold(snowball_count=990)
        self.change(snowball=10)
        self.assertCode('limit_exceeded', snowball=1)
        shot = uuid.uuid4()
        fire = dict(reason_code='SNOWBALL_FIRE', source_uuid=shot)
        first, _ = self.change(**fire, snowball=-1)
        self.assertEqual((first.action_uuid, first.snowball_after), (shot, 999))
        self.assertEqual(self.change(**fire, snowball=-1), (first, False))
        self.assertEqual(self.change(reason_code='SNOWBALL_FIRE', source_uuid=str(shot).upper(), snowball=-1), (first, False))
        self.hold(snowball_count=0)
        self.assertCode('insufficient_inventory', reason_code='SNOWBALL_FIRE', source_uuid=uuid.uuid4(), snowball=-1)

    def test_tutorial_reward_fills_only_the_room_left_and_counts_once(self):
        zone = MapZone.objects.create(floor=MapFloor.objects.first(), code='reward-test', zone_type='CONTENT', name='홀')
        tree = WishTree.objects.create(tree_uuid=uuid.uuid4(), event_id=EVENT, zone=zone, tree_code='t', tree_name='트리')
        reward = lambda note, amount: self.change('TUTORIAL_NOTE_REWARD', note, snowball=amount)
        for held, granted in ((0, 50), (980, 20), (1000, 0)):
            with self.subTest(held=held):
                self.user = get_user_model().objects.create_user(username=f'reward_{held}')
                service.ensure_inventory(self.user)
                Inventory.objects.filter(user=self.user).update(snowball_count=held)
                note = WishNote.objects.create(tree=tree, topic_code='WISH', author_user=self.user, body='소원', page_no=1,
                                               slot_no=1 + held // 50, request_uuid=uuid.uuid4(), received_at=timezone.now()).pk
                entry, created = reward(note, granted)
                self.assertEqual((created, entry.snowball_delta, entry.snowball_after), (True, granted, held + granted))
                # There is less room on a retry, so the caller asks for less; the first reward stands.
                self.assertEqual(reward(note, 0), (entry, False))
                self.assertEqual(service.ensure_inventory(self.user).snowball_count, held + granted)
        for amount in (-1, 51):
            self.assertCode('invalid_change', reason_code='TUTORIAL_NOTE_REWARD', source_uuid=uuid.uuid4(), snowball=amount)

    def test_failed_change_also_restores_points(self):
        grant_points(self.user, 100, reason_code='TEST_GRANT', request_uuid=uuid.uuid4())
        self.hold(note_count=100)
        order = self.order()
        with self.assertRaises(service.InventoryError), transaction.atomic():
            spend_points(self.user, 100, reason_code='PURCHASE', request_uuid=order)
            self.change(source_uuid=order, note=1)
        self.assertEqual((wallet_balance(self.user), self.counts()), (100, (100, 0)))

    def test_missing_event_is_rejected(self):
        for event in (None, uuid.uuid4()):
            with override_settings(SNOW_ARENA_EVENT_UUID=event):
                self.assertCode('event_not_configured', source_uuid=uuid.uuid4(), note=1)


@override_settings(SNOW_ARENA_EVENT_UUID=EVENT)
class ConcurrentInventoryTests(TransactionTestCase):
    def test_simultaneous_shots_never_use_more_than_held(self):
        user = get_user_model().objects.create_user(username='inventory_race')
        EventDefinition.objects.create(event_uuid=EVENT, event_type='CAMPAIGN', event_name='시즌')
        service.ensure_inventory(user)
        Inventory.objects.update(big_snowball_count=5)
        results, start = [], threading.Barrier(12)

        def fire():
            try:
                start.wait()
                service.change_inventory(user, reason_code='BIG_SNOWBALL_FIRE', source_uuid=uuid.uuid4(), big_snowball=-1)
                results.append('fired')
            except service.InventoryError as error:
                results.append(error.code)
            finally:
                connection.close()

        threads = [threading.Thread(target=fire) for _ in range(12)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual((results.count('fired'), results.count('insufficient_inventory')), (5, 7))
        self.assertEqual((Inventory.objects.get().big_snowball_count, InventoryLedger.objects.count()), (0, 5))

    def test_first_inventory_row_does_not_deadlock_with_learning(self):
        user = get_user_model().objects.create_user(username='inventory_deadlock')
        EventDefinition.objects.create(event_uuid=EVENT, event_type='CAMPAIGN', event_name='시즌')
        wallet_locked, account_locked, errors = threading.Event(), threading.Event(), []

        def purchase():
            with transaction.atomic():
                lock_wallet(user)
                wallet_locked.set()
                account_locked.wait(1)
                service.lock_inventory(user)

        def learning():
            wallet_locked.wait(5)
            with transaction.atomic():
                get_user_model().objects.select_for_update().get(pk=user.pk)
                account_locked.set()
                grant_points(user, 10, reason_code='LEARNING_REWARD', request_uuid=uuid.uuid4())

        def run(work):
            try:
                work()
            except Exception as error:
                errors.append(repr(error))
            finally:
                connection.close()

        threads = [threading.Thread(target=run, args=(work,)) for work in (purchase, learning)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual((wallet_balance(user), Inventory.objects.count()), (10, 1))
