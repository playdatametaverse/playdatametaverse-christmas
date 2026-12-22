"""One inventory per event account and one append-only ledger for every change (DB-05 3.3)."""
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.signals import pre_delete
from django.dispatch import receiver

NOTE_LIMIT = 100
SNOWBALL_LIMIT = 1000
BIG_SNOWBALL_LIMIT = 25


def only_source(name=None):
    return Q(**{field + '__isnull': field != name for field in ('order_uuid', 'note_uuid', 'action_uuid')})


class Inventory(models.Model):
    inventory_uuid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # shortcut: no foreign key, add it once event_definition exists.
    event_uuid = models.UUIDField(editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, db_column='user_uuid',
                             on_delete=models.PROTECT, related_name='event_inventories')
    note_count = models.IntegerField(default=0)
    snowball_count = models.IntegerField(default=0)
    snowball_reserve = models.IntegerField(default=0)
    big_snowball_count = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'event_inventory'
        constraints = [
            models.UniqueConstraint(fields=['event_uuid', 'user'], name='event_inventory_event_user_unique'),
            models.CheckConstraint(condition=Q(note_count__range=(0, NOTE_LIMIT)), name='event_inventory_note_range'),
            models.CheckConstraint(condition=Q(snowball_count__range=(0, SNOWBALL_LIMIT)),
                                   name='event_inventory_snowball_range'),
            models.CheckConstraint(condition=Q(snowball_reserve__gte=0), name='event_inventory_reserve_nonnegative'),
            models.CheckConstraint(condition=Q(big_snowball_count__range=(0, BIG_SNOWBALL_LIMIT)),
                                   name='event_inventory_big_snowball_range')]


class InventoryLedger(models.Model):
    ledger_uuid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    inventory = models.ForeignKey(Inventory, db_column='inventory_uuid', on_delete=models.PROTECT, related_name='ledger')
    reason_code = models.CharField(max_length=32)
    request_uuid = models.UUIDField(null=True, blank=True, editable=False)
    # shortcut: no foreign keys, add them once event_market_order and event_wish_note exist.
    order_uuid = models.UUIDField(null=True, blank=True, editable=False)
    note_uuid = models.UUIDField(null=True, blank=True, editable=False)
    action_uuid = models.UUIDField(null=True, blank=True, editable=False)
    adjust_reason = models.CharField(max_length=200, null=True, blank=True)
    note_delta = models.IntegerField(default=0)
    snowball_delta = models.IntegerField(default=0)
    reserve_delta = models.IntegerField(default=0)
    big_snowball_delta = models.IntegerField(default=0)
    note_after = models.IntegerField()
    snowball_after = models.IntegerField()
    reserve_after = models.IntegerField()
    big_snowball_after = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'event_inventory_ledger'
        ordering = ['created_at', 'ledger_uuid']
        constraints = [
            models.UniqueConstraint(fields=['inventory', 'request_uuid'], condition=Q(request_uuid__isnull=False),
                                    name='event_inventory_ledger_request_unique'),
            models.UniqueConstraint(fields=['order_uuid'], condition=Q(reason_code='PURCHASE'),
                                    name='event_inventory_ledger_order_unique'),
            models.UniqueConstraint(fields=['reason_code', 'note_uuid'],
                                    condition=Q(reason_code__in=['NOTE_USE', 'TUTORIAL_NOTE_REWARD']),
                                    name='event_inventory_ledger_note_unique'),
            models.UniqueConstraint(fields=['inventory', 'reason_code'], condition=Q(reason_code='TUTORIAL_NOTE_REWARD'),
                                    name='event_inventory_ledger_tutorial_once'),
            models.UniqueConstraint(fields=['inventory', 'action_uuid'], condition=Q(action_uuid__isnull=False),
                                    name='event_inventory_ledger_action_unique'),
            models.CheckConstraint(
                condition=(Q(reason_code='ADJUSTMENT', adjust_reason__isnull=False, adjust_reason__regex=r'\S') & only_source())
                | (~Q(reason_code='ADJUSTMENT') & Q(adjust_reason__isnull=True)
                   & (only_source('order_uuid') | only_source('note_uuid') | only_source('action_uuid'))),
                name='event_inventory_ledger_source'),
            models.CheckConstraint(
                condition=Q(note_after__range=(0, NOTE_LIMIT), snowball_after__range=(0, SNOWBALL_LIMIT),
                            reserve_after__gte=0, big_snowball_after__range=(0, BIG_SNOWBALL_LIMIT)),
                name='event_inventory_ledger_after_range')]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError('보유품 이력은 수정할 수 없습니다.')
        self.full_clean()
        return super().save(*args, **kwargs)


@receiver(pre_delete, sender=InventoryLedger)
def protect_inventory_ledger(sender, instance, **kwargs):
    raise ValidationError('보유품 이력은 삭제할 수 없습니다.')
