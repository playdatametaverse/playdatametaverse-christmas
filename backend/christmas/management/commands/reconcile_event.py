"""Recheck durable settlement requests independently of the browser."""
import logging
import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import close_old_connections, models, transaction
from django.utils import timezone

from christmas.arcade_rewards import settle
from christmas.closing import pending_rows, schedule
from christmas.models import Participant
from learning.services import complete_session
from points.service import lock_wallet
from wish_tree.gateway import ChristmasGateway


def reconcile(pk, user_id):
    with transaction.atomic():
        item = pending_rows().select_for_update().filter(pk=pk, user_id=user_id, status="PENDING").first()
        if not item:
            return
        if item.request_kind == "LEARNING_SETTLE":
            session = item.learning_session
            if not session or session.user_id != item.user_id:
                return
            window = schedule(session.started_at)
            if not window or not window['open']:
                return
            if not session.completed_at:
                if timezone.now() < window['ends']:
                    return
                session = complete_session(item.user, session.pk)
            if session.completed_at < window['ends']:
                item.notified_at = session.completed_at
            item.result_code = "SETTLED"
        elif item.request_kind == "TUTORIAL_REWARD":
            if not item.note_id or not Participant.objects.filter(
                    event_id=item.event_id, user_id=item.user_id, first_note_id=item.note_id).exists():
                return
            gateway = ChristmasGateway()
            gateway.user = item.user
            lock_wallet(item.user)
            gateway.grant_reward(None, item.note_id)
            item.result_code = "REWARDED"
        else:
            return
        item.status = "DONE"
        item.resolved_at = timezone.now()
        # save()는 번호만으로 찾으므로, 계정 조건을 넣어 직접 고친다.
        pending_rows().filter(pk=pk, user_id=user_id).update(
            status=item.status, result_code=item.result_code, resolved_at=item.resolved_at, notified_at=item.notified_at)


class Command(BaseCommand):
    help = "미니게임, 마감된 학습 세트와 지급 대기 중인 첫 소원 보상을 다시 확인합니다."

    def add_arguments(self, parser):
        parser.add_argument('--watch', action='store_true')

    def handle(self, *args, **options):
        if not settings.SNOW_ARENA_EVENT_UUID:
            return
        while True:
            try:
                rewards = pending_rows().filter(status='PENDING', request_kind='GAME_REWARD',
                    play__reward_status='PENDING').filter(
                        models.Q(play__play_kind='FREE') | models.Q(play__evidence__campus__isnull=True))
                for user_id in list(rewards.values_list('user_id', flat=True).distinct()):
                    try:
                        settle(get_user_model().objects.get(pk=user_id), settings.SNOW_ARENA_EVENT_UUID)
                    except Exception:
                        logging.exception('Game settlement deferred for %s', user_id)
                rows = pending_rows().filter(status='PENDING',
                    request_kind__in=['LEARNING_SETTLE','TUTORIAL_REWARD']).values_list('pk','user_id')
                for pk, user_id in list(rows):
                    try:
                        reconcile(pk, user_id)
                    except Exception:
                        logging.exception('Settlement deferred for %s', pk)
                if settings.CHRISTMAS_TUTORIAL_MODE == "integration":
                    from campus.tutorial_game import recover
                    users = pending_rows().filter(status="PENDING", request_kind__in=("GAME_RESULT", "GAME_REWARD"),
                        play__play_kind="TUTORIAL", play__evidence__campus=True).values_list("user_id", flat=True).distinct()
                    for user_id in users:
                        try:
                            recover(user_id)
                        except Exception:
                            logging.exception("Tutorial settlement deferred for %s", user_id)
            except Exception:
                logging.exception('Could not read pending settlements')
            finally:
                # One-shot callers may own an open transaction. Only the worker
                # needs to recycle its connections between polling cycles.
                if options['watch']:
                    close_old_connections()
            if not options['watch']:
                return
            time.sleep(5)
