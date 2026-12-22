"""Quote per answer, then post one common wallet transaction per completed set."""
from django.db import connection

from points.service import grant_points
from .point_policy import points_for

REASON_CODE = 'LEARNING_ANSWER'  # Historical imports only.
SET_REASON = 'LEARNING_REWARD'


def answer_description(answer):
    item = answer.session_question
    session = item.session
    return (f'{session.get_subject_display()} {session.get_difficulty_display()} · '
            f'{session.get_question_type_display()} {item.question_order}번 정답')


def quote_answer_points(answer):
    amount = points_for(answer.session_question.session.difficulty) if answer.is_correct else 0
    return {
        'eligible': answer.is_correct, 'quoted_points': amount, 'granted_points': 0,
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
    if session.completed_at or session.total_questions != 10 or len(items) != 10:
        return
    amount = pending_amount(a for item in items for a in item.answers.all())
    if amount:
        grant_points(session.user, amount, reason_code=SET_REASON,
                     request_uuid=session.settlement_uuid,
                     description=f'{session.get_subject_display()} {session.get_difficulty_display()} · 10문제 세트 학습 보상')
