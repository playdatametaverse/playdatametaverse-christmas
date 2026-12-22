"""Let the ledger hold any grant or spend; keep every existing row and physical column name."""
from django.db import migrations, models

SUBJECTS = {'python': 'Python', 'sql': 'SQL', 'cs': 'CS'}
LEVELS = {'beginner': '초급', 'intermediate': '중급', 'advanced': '고급'}
TYPES = {'multiple_choice': '객관식', 'fill_blank': '코드 빈칸'}


def describe_existing(apps, schema_editor):
    alias = schema_editor.connection.alias
    Ledger = apps.get_model('learning', 'PointLedger')
    Answer = apps.get_model('learning', 'UserAnswer')
    paid = Ledger.objects.using(alias).values('request_uuid')
    for answer in Answer.objects.using(alias).filter(attempt_uuid__in=paid).select_related('session_question__session').iterator():
        item = answer.session_question
        session = item.session
        Ledger.objects.using(alias).filter(request_uuid=answer.attempt_uuid).update(
            reason_code='LEARNING_ANSWER',
            description=f'{SUBJECTS[session.subject]} {LEVELS[session.difficulty]} · {TYPES[session.question_type]} {item.question_order}번 정답')


class Migration(migrations.Migration):
    dependencies = [('learning', '0006_cs_subject')]
    operations = [
        migrations.RemoveConstraint('pointledger', 'learning_ledger_positive'),
        migrations.AlterModelOptions('pointledger', options={}),
        migrations.AlterField('pointledger', 'answer', models.UUIDField(db_column='attempt_uuid', editable=False)),
        migrations.RenameField('pointledger', 'answer', 'request_uuid'),
        migrations.AlterField('pointledger', 'granted_at', models.DateTimeField(auto_now_add=True, db_column='granted_at')),
        migrations.RenameField('pointledger', 'granted_at', 'created_at'),
        migrations.AlterField('pointledger', 'delta', models.BigIntegerField()),
        migrations.AddField('pointledger', 'reason_code', models.CharField(max_length=32, default=''), preserve_default=False),
        migrations.AddField('pointledger', 'description', models.CharField(max_length=120, blank=True, default=''), preserve_default=False),
        migrations.RunPython(describe_existing, migrations.RunPython.noop),
        migrations.AddConstraint('pointledger', models.CheckConstraint(condition=~models.Q(delta=0), name='point_ledger_nonzero')),
        migrations.AddConstraint('pointledger', models.UniqueConstraint(fields=('profile', 'request_uuid'), name='point_ledger_request_unique')),
    ]
