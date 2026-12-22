import uuid

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings

from points.service import grant_points, spend_points, wallet_balance

from . import service
from .models import Inventory, InventoryLedger


@override_settings(SNOW_ARENA_EVENT_UUID=uuid.uuid4())
class InventoryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='inventory_test')

    def change(self, reason_code='PURCHASE', source_uuid=None, **changes):
        return service.change_inventory(self.user, reason_code=reason_code, source_uuid=source_uuid or uuid.uuid4(), **changes)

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
        order = uuid.uuid4()
        ledger, created = self.change(source_uuid=order, big_snowball=5)
        self.assertEqual((created, ledger.order_uuid, ledger.big_snowball_delta, ledger.big_snowball_after), (True, order, 5, 5))
        self.assertEqual(self.counts(), (0, 5))

    def test_limits_block_the_whole_change(self):
        self.hold(note_count=99, big_snowball_count=20)
        self.change(note=1)
        self.change(big_snowball=5)
        self.assertEqual(self.counts(), (100, 25))
        self.assertCode('limit_exceeded', note=1)
        self.hold(big_snowball_count=21)
        self.assertCode('limit_exceeded', big_snowball=5)
        self.assertEqual(self.counts(), (100, 21))

    def test_cannot_use_more_than_held(self):
        self.assertCode('insufficient_inventory', reason_code='NOTE_USE', note=-1)
        self.assertCode('insufficient_inventory', reason_code='BIG_SNOWBALL_FIRE', big_snowball=-1)
        self.assertFalse(InventoryLedger.objects.exists())

    def test_replay_changes_once_and_conflict_is_rejected(self):
        order, request = uuid.uuid4(), uuid.uuid4()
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
        with self.assertRaises(service.InventoryError):
            service.change_inventory(self.user, reason_code='PURCHASE', source_uuid=None, note=1)

    def test_failed_change_also_restores_points(self):
        grant_points(self.user, 100, reason_code='TEST_GRANT', request_uuid=uuid.uuid4())
        self.hold(note_count=100)
        order = uuid.uuid4()
        with self.assertRaises(service.InventoryError), transaction.atomic():
            spend_points(self.user, 100, reason_code='PURCHASE', request_uuid=order)
            self.change(source_uuid=order, note=1)
        self.assertEqual((wallet_balance(self.user), self.counts()), (100, (100, 0)))

    def test_ledger_is_append_only_and_adjustment_needs_a_reason(self):
        ledger, _ = self.change(note=1)
        with self.assertRaises(ValidationError):
            ledger.save()
        with self.assertRaises(ValidationError), transaction.atomic():
            ledger.delete()
        row = dict(inventory=ledger.inventory, reason_code='ADJUSTMENT', note_delta=1, note_after=2,
                   snowball_after=0, reserve_after=0, big_snowball_after=0)
        for reason in (None, ' '):
            with self.assertRaises(IntegrityError), transaction.atomic():
                InventoryLedger.objects.bulk_create([InventoryLedger(adjust_reason=reason, **row)])
        InventoryLedger.objects.create(adjust_reason='장애 보정', **row)

    @override_settings(SNOW_ARENA_EVENT_UUID=None)
    def test_unconfigured_event_is_rejected(self):
        self.assertCode('event_not_configured', note=1)
