"""Quote per answer, then post one common wallet transaction per completed set."""
from django.db import connection

from points.service import grant_points
from points.models import PointLedger
from .models import UserAnswer
from . import daily
from .point_policy import points_for

REASON_CODE = 'LEARNING_ANSWER'  # Historical imports only.
SET_REASON = 'LEARNING_REWARD'


def answer_description(answer):
    item = answer.session_question
    session = item.session
    return (f'{session.get_subject_display()} {session.get_difficulty_display()} · '
            f'{session.get_question_type_display()} {item.question_order}번 정답')


def quote_answer_points(answer):
    eligible = answer.is_correct and daily.reward_enabled(answer.user)
    amount = points_for(answer.session_question.session.difficulty) if eligible else 0
    return {
        'eligible': eligible, 'quoted_points': amount, 'granted_points': 0,
        'attempt_uuid': str(answer.attempt_uuid), 'ledger_uuid': None,
        'status': 'pending_set' if amount else ('no_reward' if answer.is_correct else 'not_eligible'),
    }


def pending_amount(answers):
    # Only new, server-quoted answers qualify. Never re-pay historical grants.
    quotes = (a.response_snapshot.get('points', {}) for a in answers if a.is_correct)
    return sum(q['quoted_points'] for q in quotes if q.get('status') == 'pending_set')


def settle_learning_set(session, items):
    """Caller holds owner and session locks and has checked finalization."""
    if not connection.in_atomic_block:
        raise RuntimeError('Set completion and reward must share one transaction')
    if session.completed_at or len(items) != session.total_questions or not daily.reward_enabled(session.user):
        return
    # The user lock also covers overlaps from sessions created by older clients.
    others = daily.lessons(session.user, session.subject, session.started_at).exclude(pk=session.pk)
    prior = others.filter(completed_at__isnull=False)
    credited, _ = daily.history(prior)
    legacy = PointLedger.objects.filter(profile__user=session.user, reason_code=REASON_CODE,
                                        delta__gt=0).values('request_uuid')
    credited.update(UserAnswer.objects.filter(session_question__session__in=others,
        attempt_uuid__in=legacy).values_list('session_question__question_id', flat=True))
    amount = pending_amount(a for item in items if item.question_id not in credited for a in item.answers.all())
    if amount:
        grant_points(session.user, amount, reason_code=SET_REASON,
                     request_uuid=session.settlement_uuid,
                     description=f'{session.get_subject_display()} {session.get_difficulty_display()} · {session.total_questions}문제 세트 학습 보상')
