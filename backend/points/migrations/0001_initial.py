"""Adopt the existing learning_point* tables; no SQL runs."""
import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [('accounts', '0012_alter_profile_user'), ('learning', '0007_generalize_point_ledger')]
    operations = [migrations.SeparateDatabaseAndState(state_operations=[
        migrations.CreateModel('PointWallet', fields=[
            ('profile', models.OneToOneField(db_column='user_uuid', on_delete=django.db.models.deletion.PROTECT,
                primary_key=True, related_name='point_wallet', serialize=False, to='accounts.profile')),
            ('balance', models.PositiveBigIntegerField(default=0)),
            ('updated_at', models.DateTimeField(auto_now=True)),
        ], options={'db_table': 'learning_pointwallet', 'constraints': [
            models.CheckConstraint(condition=models.Q(balance__gte=0), name='learning_wallet_nonnegative')]}),
        migrations.CreateModel('PointLedger', fields=[
            ('ledger_uuid', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ('request_uuid', models.UUIDField(db_column='attempt_uuid', editable=False)),
            ('reason_code', models.CharField(max_length=32)),
            ('description', models.CharField(blank=True, max_length=120)),
            ('delta', models.BigIntegerField()),
            ('balance_after', models.PositiveBigIntegerField()),
            ('created_at', models.DateTimeField(auto_now_add=True, db_column='granted_at')),
            ('profile', models.ForeignKey(db_column='user_uuid', on_delete=django.db.models.deletion.PROTECT,
                related_name='point_ledger', to='accounts.profile')),
        ], options={'db_table': 'learning_pointledger', 'ordering': ['created_at', 'ledger_uuid'], 'constraints': [
            models.CheckConstraint(condition=~models.Q(delta=0), name='point_ledger_nonzero'),
            models.CheckConstraint(condition=models.Q(balance_after__gte=0), name='learning_ledger_nonnegative'),
            models.UniqueConstraint(fields=('profile', 'request_uuid'), name='point_ledger_request_unique')]}),
    ])]
