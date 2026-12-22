import uuid

from django.db import migrations, models


def assign_keys(apps, schema_editor):
    alias = schema_editor.connection.alias
    sessions = apps.get_model('learning', 'LearningSession').objects.using(alias)
    answers = apps.get_model('learning', 'UserAnswer').objects.using(alias)
    ledger = apps.get_model('points', 'PointLedger').objects.using(alias)
    # Before 0007 the local set prototype linked a whole payment to its
    # first pending answer. Preserve that request UUID, amount and balance.
    legacy = answers.filter(response_snapshot__points__status='pending_set',
                            session_question__session__completed_at__isnull=False,
                            attempt_uuid__in=ledger.filter(reason_code='LEARNING_ANSWER').values('request_uuid'))
    for answer in legacy.select_related('session_question__session').iterator():
        session = answer.session_question.session
        if ledger.filter(profile__user_id=session.user_id, request_uuid=answer.attempt_uuid,
                         reason_code='LEARNING_ANSWER').update(
                             reason_code='LEARNING_REWARD',
                             description=f'{session.get_subject_display()} {session.get_difficulty_display()} · 10문제 세트 학습 보상'):
            sessions.filter(pk=session.pk).update(settlement_uuid=answer.attempt_uuid)
    for pk in sessions.filter(settlement_uuid__isnull=True).values_list('pk', flat=True).iterator():
        sessions.filter(pk=pk).update(settlement_uuid=uuid.uuid4())


class Migration(migrations.Migration):
    dependencies = [('learning', '0008_move_points')]
    operations = [
        migrations.AddField('learningsession', 'settlement_uuid', models.UUIDField(null=True, editable=False)),
        migrations.RunPython(assign_keys),
        migrations.AlterField('learningsession', 'settlement_uuid',
                              models.UUIDField(default=uuid.uuid4, unique=True, editable=False)),
    ]
