"""Decide what a graded answer earns; the points app records it in the same transaction."""
from django.db import connection

from points.service import grant_points, wallet_balance
from .point_policy import points_for

REASON_CODE = 'LEARNING_ANSWER'


def answer_description(answer):
    item = answer.session_question
    session = item.session
    return (f'{session.get_subject_display()} {session.get_difficulty_display()} · '
            f'{session.get_question_type_display()} {item.question_order}번 정답')


def grant_answer_points(answer):
    if not connection.in_atomic_block:
        raise RuntimeError('Answer, wallet and ledger must share one transaction')
    delta = points_for(answer.session_question.session.difficulty) if answer.is_correct else 0
    points = {'eligible': answer.is_correct, 'quoted_points': delta, 'granted_points': 0,
              'attempt_uuid': str(answer.attempt_uuid), 'ledger_uuid': None,
              'status': 'not_eligible' if not answer.is_correct else 'no_reward'}
    if delta == 0:
        return {**points, 'balance_after': wallet_balance(answer.user)}, None
    # The attempt is the request: one answer can never be paid twice.
    ledger, _ = grant_points(answer.user, delta, reason_code=REASON_CODE, request_uuid=answer.attempt_uuid,
                             description=answer_description(answer))
    points.update(status='granted', granted_points=ledger.delta, quoted_points=ledger.delta,
                  ledger_uuid=str(ledger.ledger_uuid), balance_after=ledger.balance_after)
    return points, ledger
