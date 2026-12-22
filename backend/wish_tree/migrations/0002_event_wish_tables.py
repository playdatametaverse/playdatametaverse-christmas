"""DBA 소유의 이벤트 테이블은 Django 모델 상태만 등록한다."""

import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('eventing', '0013_cs_learning_catalog'),
        ('wish_tree', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    model_state = [
        migrations.CreateModel(
            name='EventDefinition',
            fields=[
                ('event_uuid', models.UUIDField(primary_key=True, serialize=False)),
            ],
            options={
                'db_table': 'event_definition',
                'managed': False,
            },
        ),
        migrations.CreateModel(
            name='Receipt',
            fields=[
                ('pending_uuid', models.UUIDField(default=uuid.uuid4, primary_key=True, serialize=False)),
                ('event_uuid', models.UUIDField()),
                ('user_uuid', models.UUIDField()),
                ('request_kind', models.CharField(max_length=24)),
                ('request_uuid', models.UUIDField(null=True)),
                ('status', models.CharField(max_length=16)),
                ('wait_started_at', models.DateTimeField()),
                ('resolved_at', models.DateTimeField(null=True)),
                ('result_code', models.CharField(max_length=32, null=True)),
                ('request_hash', models.CharField(max_length=64, null=True)),
                ('notified_at', models.DateTimeField(null=True)),
            ],
            options={
                'db_table': 'event_pending_result',
                'managed': False,
            },
        ),
        migrations.CreateModel(
            name='WishTree',
            fields=[
                ('tree_uuid', models.UUIDField(editable=False, primary_key=True, serialize=False)),
                ('tree_code', models.CharField(max_length=48)),
                ('tree_name', models.CharField(max_length=100)),
                ('page_capacity', models.SmallIntegerField(default=30)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('event', models.ForeignKey(db_column='event_uuid', on_delete=django.db.models.deletion.PROTECT, to='wish_tree.eventdefinition')),
                ('zone', models.ForeignKey(db_column='zone_uuid', on_delete=django.db.models.deletion.PROTECT, related_name='+', to='eventing.mapzone')),
            ],
            options={
                'db_table': 'event_wish_tree',
                'managed': False,
            },
        ),
        migrations.CreateModel(
            name='Note',
            fields=[
                ('note_uuid', models.UUIDField(default=uuid.uuid4, primary_key=True, serialize=False)),
                ('topic_code', models.CharField(max_length=16)),
                ('body', models.TextField()),
                ('nickname', models.TextField(null=True)),
                ('page_no', models.SmallIntegerField()),
                ('slot_no', models.SmallIntegerField()),
                ('visibility', models.CharField(default='PUBLIC', max_length=16)),
                ('is_sample', models.BooleanField(default=False)),
                ('abnormal_confirmed_at', models.DateTimeField(null=True)),
                ('request_uuid', models.UUIDField()),
                ('received_at', models.DateTimeField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('visibility_changed_at', models.DateTimeField(null=True)),
                ('legacy_note_ref', models.CharField(max_length=64, null=True)),
                ('author', models.ForeignKey(db_column='author_user_uuid', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('tree', models.ForeignKey(db_column='tree_uuid', on_delete=django.db.models.deletion.PROTECT, to='wish_tree.wishtree')),
            ],
            options={
                'db_table': 'event_wish_note',
                'managed': False,
            },
        ),
        migrations.CreateModel(
            name='Heart',
            fields=[
                ('heart_uuid', models.UUIDField(default=uuid.uuid4, primary_key=True, serialize=False)),
                ('is_on', models.BooleanField(default=True)),
                ('action_seq', models.PositiveBigIntegerField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('user', models.ForeignKey(db_column='user_uuid', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('note', models.ForeignKey(db_column='note_uuid', on_delete=django.db.models.deletion.PROTECT, related_name='hearts', to='wish_tree.note')),
            ],
            options={
                'db_table': 'event_wish_heart',
                'managed': False,
            },
        ),
        migrations.CreateModel(
            name='Change',
            fields=[
                ('note_action_uuid', models.UUIDField(default=uuid.uuid4, primary_key=True, serialize=False)),
                ('action', models.CharField(max_length=16)),
                ('from_visibility', models.CharField(max_length=16)),
                ('to_visibility', models.CharField(max_length=16)),
                ('from_page_no', models.SmallIntegerField(null=True)),
                ('from_slot_no', models.SmallIntegerField(null=True)),
                ('to_page_no', models.SmallIntegerField(null=True)),
                ('to_slot_no', models.SmallIntegerField(null=True)),
                ('acted_at', models.DateTimeField(auto_now_add=True)),
                ('actor', models.ForeignKey(db_column='operator_user_uuid', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('note', models.ForeignKey(db_column='note_uuid', on_delete=django.db.models.deletion.PROTECT, related_name='history', to='wish_tree.note')),
            ],
            options={
                'db_table': 'event_wish_note_action',
                'managed': False,
            },
        ),
        migrations.CreateModel(
            name='Report',
            fields=[
                ('report_uuid', models.UUIDField(default=uuid.uuid4, primary_key=True, serialize=False)),
                ('reason_text', models.CharField(max_length=400)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('note', models.ForeignKey(db_column='note_uuid', on_delete=django.db.models.deletion.PROTECT, related_name='reports', to='wish_tree.note')),
                ('user', models.ForeignKey(db_column='reporter_user_uuid', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'db_table': 'event_wish_report',
                'managed': False,
            },
        ),
    ]

    operations = [migrations.SeparateDatabaseAndState(state_operations=model_state)]
