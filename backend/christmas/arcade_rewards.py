"""DB-07 §6. Persist verified awards before settling them in account order."""
from django.db import models, transaction
from django.utils import timezone

from points.service import grant_points, lock_wallet
from .models import GamePlay, Participant, PendingResult

THRESHOLDS = {
    1: (5000, 7000, 9000, 11000, 13000),
    2: (12, 16, 20, 24, 28),
    3: (600, 900, 1200, 1500, 1800),
}


def amount(row):
    number = row.evidence['game']
    if number == 4:
        if row.status != 'SUCCESS' or row.clear_time_cs is None:
            return 0, 0
        return 10, 10 if row.clear_time_cs <= 500 else 0
    if row.status != 'FINISHED':
        return 0, 0
    if row.play_kind == 'TUTORIAL':
        return 100, 0
    if row.first_success_at is None:
        return 0, 0
    return 70, 10 * sum(row.score >= target for target in THRESHOLDS[number])


def queue_reward(row):
    # Called under the play lock, in the same transaction as the verified score.
    row.reward_base, row.reward_bonus = amount(row)
    if row.reward_base:
        row.reward_status = 'PENDING'
    GamePlay.objects.filter(user_id=row.user_id, pk=row.pk).update(
        reward_status=row.reward_status, reward_base=row.reward_base, reward_bonus=row.reward_bonus)
    if row.reward_status == 'PENDING':
        PendingResult.objects.create(event_id=row.event_id, user_id=row.user_id,
                                     request_kind='GAME_REWARD', request_uuid=row.pk, play=row)


@transaction.atomic
def settle(user, event_id):
    lock_wallet(user)
    member = Participant.objects.select_for_update().filter(event_id=event_id, user=user).first()
    if member is None:
        # Never assume a missing participant is eligible for a free-play award.
        return
    rows = GamePlay.objects.select_for_update().filter(user=user, event_id=event_id).filter(
        models.Q(status='RUNNING') | models.Q(reward_status='PENDING')
    ).order_by('started_at', 'pk')
    for row in rows:
        if row.status == 'RUNNING' or row.evidence.get('campus'):
            break
        tutorial = row.play_kind == 'TUTORIAL'
        if member.is_test and not tutorial:
            row.reward_status = 'EXCLUDED'
            row.reward_base = row.reward_bonus = 0
        else:
            grant_points(user, row.reward_base + row.reward_bonus,
                         reason_code='TUTORIAL_GAME_REWARD' if tutorial else 'GAME_REWARD',
                         request_uuid=row.pk, description=f"크리스마스 미니게임 {row.evidence['game']:02d}")
            row.reward_status = 'PAID'
            if tutorial and member.tutorial_step == 'MARKET_INTRO':
                member.tutorial_step = 'GAME01_DONE'
                Participant.objects.filter(user=user, event_id=event_id).update(
                    tutorial_step=member.tutorial_step, updated_at=timezone.now())
        GamePlay.objects.filter(user=user, pk=row.pk).update(
            reward_status=row.reward_status, reward_base=row.reward_base, reward_bonus=row.reward_bonus)
        PendingResult.objects.filter(user=user, play=row, request_kind='GAME_REWARD', status='PENDING').update(
            status='DONE', result_code=row.reward_status, resolved_at=timezone.now())
