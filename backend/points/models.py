"""One wallet per profile and one append-only ledger for every grant and spend."""
import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.signals import pre_delete
from django.dispatch import receiver


class PointWallet(models.Model):
    profile = models.OneToOneField('accounts.Profile', db_column='user_uuid',
                                  on_delete=models.PROTECT, primary_key=True, related_name='point_wallet')
    balance = models.PositiveBigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'learning_pointwallet'
        constraints = [models.CheckConstraint(condition=Q(balance__gte=0), name='learning_wallet_nonnegative')]


class PointLedger(models.Model):
    ledger_uuid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    profile = models.ForeignKey('accounts.Profile', db_column='user_uuid',
                                on_delete=models.PROTECT, related_name='point_ledger')
    # Physical names predate this app; account import and DB readers still use them.
    request_uuid = models.UUIDField(db_column='attempt_uuid', editable=False)
    reason_code = models.CharField(max_length=32)
    description = models.CharField(max_length=120, blank=True)
    delta = models.BigIntegerField()
    balance_after = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(db_column='granted_at', auto_now_add=True)

    class Meta:
        db_table = 'learning_pointledger'
        ordering = ['created_at', 'ledger_uuid']
        constraints = [models.CheckConstraint(condition=~Q(delta=0), name='point_ledger_nonzero'),
                       models.CheckConstraint(condition=Q(balance_after__gte=0), name='learning_ledger_nonnegative'),
                       models.UniqueConstraint(fields=['profile', 'request_uuid'], name='point_ledger_request_unique')]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError('포인트 내역은 수정할 수 없습니다.')
        self.full_clean()
        return super().save(*args, **kwargs)


@receiver(pre_delete, sender=PointLedger)
def protect_point_ledger(sender, instance, **kwargs):
    raise ValidationError('포인트 내역은 삭제할 수 없습니다.')
