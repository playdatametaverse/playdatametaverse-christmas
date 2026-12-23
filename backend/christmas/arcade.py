"""Authenticated arcade rounds. Results are verified, wallet settlement is separate."""
import hashlib
import json
import logging
import secrets
from datetime import timedelta
from uuid import NAMESPACE_DNS, uuid5

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import DatabaseError, transaction
from django.http import JsonResponse
from django.utils import timezone

from eventing.events import ensure_platform_session
from points.service import PointError, parse_uuid4, wallet_balance
from points.views import body, endpoint
from .arcade_rewards import queue_reward, settle
from .arcade_rules import LIMIT, InvalidRound, replay
from .closing import schedule
from .models import GameDefinition, GamePlay, Participant

NAMES = ('', '뒤섞인 트리 장식', '산타의 선물 분류', '루돌프의 선물 배달', '얼어붙은 선물상자')
NETWORK_MS = 4000
TUTORIAL_WAIT = timedelta(minutes=5)


def check(condition, message='진행 중인 판을 확인해 주세요.', status=409):
    if not condition:
        raise PointError(message, 'invalid_round', status)


def check_open(at):
    check(settings.SNOW_ARENA_EVENT_UUID, '이벤트 설정이 필요해요.', 503)
    window = schedule(at)
    check(window and window['open'], '현재는 운영 시간이 아니에요.')


def identity(request):
    return ensure_platform_session(request.user, request.session, touch=False)


def setup(row):
    return JsonResponse({'play': str(row.pk), **row.evidence})


def interrupt(row, at):
    row.status = 'INTERRUPTED'
    row.ended_at = at
    row.end_reason = 'INTERRUPTED'
    GamePlay.objects.filter(user_id=row.user_id, pk=row.pk).update(
        status=row.status, ended_at=at, end_reason=row.end_reason)


@endpoint('POST')
@transaction.atomic
def start(request):
    data = body(request)
    number = data.get('game')
    tutorial = data.get('tutorial', False)
    check(type(number) is int and number in range(1, 5) and type(tutorial) is bool
          and (not tutorial or number == 1), '게임 종류를 확인해 주세요.', 400)
    key = parse_uuid4(data.get('request_uuid'))
    user = request.user
    if settings.CHRISTMAS_TUTORIAL_MODE == 'integration':
        # Guided starts require the campus position and stage checks.
        check(not tutorial and Participant.objects.filter(user=user, event_id=settings.SNOW_ARENA_EVENT_UUID,
              tutorial_step='COMPLETED').exists(), '튜토리얼을 먼저 완료해 주세요.')
    return setup(start_round(user, identity(request), number, tutorial, key))


def start_round(user, session, number, tutorial, key):
    """Shared by HTTP and the authenticated campus socket inside a transaction."""
    get_user_model().objects.select_for_update().get(pk=user.pk)
    at = timezone.now()
    check_open(at)
    rounds = GamePlay.objects.filter(user=user)
    old = rounds.filter(start_request_uuid=key).first()
    if old:
        check(str(old.session_id) == session and old.event_id == settings.SNOW_ARENA_EVENT_UUID
              and old.status == 'RUNNING' and old.evidence.get('game') == number
              and old.evidence.get('tutorial') == tutorial)
        return old
    rounds = rounds.filter(event_id=settings.SNOW_ARENA_EVENT_UUID)
    for previous in rounds.select_for_update().filter(status='RUNNING'):
        measured = previous.measure_started_at
        expires = (measured + timedelta(milliseconds=LIMIT[previous.evidence['game']] + NETWORK_MS
                       + (15000 if previous.evidence['game'] == 1 else 0))
                   if measured and previous.evidence.get('game') in range(1, 5)
                   else previous.started_at + TUTORIAL_WAIT)
        check(at > expires or previous.session.ended_at is not None, '이미 진행 중인 게임이 있어요.')
        check(not previous.evidence.get("tutorial_submission"), "이전 판의 결과를 확인 중이에요.")
        interrupt(previous, at)
    if tutorial:
        check(not rounds.filter(play_kind='TUTORIAL', reward_status__in=['PENDING', 'PAID']).exists(),
              '이미 튜토리얼을 완료했어요.')
    code = f'CHRISTMAS_{number:02d}'
    game, _ = GameDefinition.objects.get_or_create(game_code=code, defaults={
        'game_uuid': uuid5(NAMESPACE_DNS, 'christmas-2026.playdatametaverse.' + code),
        'game_name': NAMES[number], 'is_enabled': True, 'is_placed': True})
    check(game.is_enabled and game.is_placed, '운영 중인 게임이 아니에요.')
    info = dict(game=number, tutorial=tutorial, seed=secrets.randbits(32))
    if number == 3:
        last = rounds.filter(game=game).order_by('-started_at').values_list('evidence', flat=True).first()
        info['layout'] = secrets.choice([i for i in range(5) if i != (last or {}).get('layout')])
    return GamePlay.objects.create(
        user=user, event_id=settings.SNOW_ARENA_EVENT_UUID, session_id=session, game=game, started_at=at,
        measure_started_at=None if tutorial else at, start_request_uuid=key,
        play_kind='TUTORIAL' if tutorial else 'FREE', evidence=info)


def locked(request, pk):
    row = GamePlay.objects.select_for_update().filter(
        pk=pk, user=request.user, session_id=identity(request), event_id=settings.SNOW_ARENA_EVENT_UUID).first()
    check(row and row.evidence.get('game') in range(1, 5))
    return row


@endpoint('POST')
@transaction.atomic
def measure(request, pk):
    row = locked(request, pk)
    check(not row.evidence.get('campus'))
    measure_round(row)
    return JsonResponse({'ok': True})


def measure_round(row):
    check(row.status == 'RUNNING' and row.play_kind == 'TUTORIAL')
    if row.measure_started_at is None:
        at = timezone.now()
        check_open(at)
        check(at <= row.started_at + TUTORIAL_WAIT, '첫 교환 대기 시간이 지났어요.')
        row.measure_started_at = at
        GamePlay.objects.filter(user_id=row.user_id, pk=row.pk).update(measure_started_at=at)


@endpoint('POST')
@transaction.atomic
def abort(request, pk):
    row = locked(request, pk)
    check(not row.evidence.get('campus'))
    if row.status == 'RUNNING':
        interrupt(row, timezone.now())
    return JsonResponse({'status': row.status})


def result(row, **extra):
    return JsonResponse({'status': row.status, 'value': row.clear_time_cs if row.evidence['game'] == 4 else row.score,
                         'achieved': row.first_success_at is not None, **extra})


@endpoint('POST')
def finish(request, pk):
    at = getattr(request, 'event_received', None) or timezone.now()
    check(len(request.body) <= 256000, '입력 기록이 너무 많아요.', 413)
    data = body(request)
    digest = hashlib.sha256(request.body).hexdigest()
    with transaction.atomic():
        row = locked(request, pk)
        if not row.evidence.get('campus'):
            fresh = row.status == 'RUNNING'
            response = save_result(row, data, digest, at)
            if response.status_code != 200:
                return response
            if fresh:
                queue_reward(row)
        else:
            from campus.tutorial_game import receive_result, resolve_result
            receive_result(row, data, digest, at)
    # The campus tutorial owns its receipt, payment and progression log.
    if row.evidence.get('campus'):
        return resolve_result(row.user_id, pk)
    if row.reward_status == 'PENDING':
        try:
            settle(request.user, row.event_id)
            row = GamePlay.objects.get(user_id=row.user_id, pk=row.pk)
        except (DatabaseError, PointError, OverflowError):
            logging.getLogger(__name__).exception('Arcade reward deferred for %s', row.pk)
    return result(row, reward_status=row.reward_status, reward_base=row.reward_base,
                  reward_bonus=row.reward_bonus, wallet_balance=wallet_balance(request.user) if row.reward_status == "PAID" else None)


def save_result(row, data, digest, at):
    if row.status != 'RUNNING':
        check(row.evidence.get('submission') == digest)
        return result(row)
    check(row.measure_started_at is not None)
    elapsed = int((at - row.measure_started_at) / timedelta(milliseconds=1))
    number = row.evidence['game']
    try:
        if set(data) != {'inputs', 'value'}:
            raise InvalidRound()
        value, first, expected = replay(number, row.evidence, data['inputs'])
        if not (expected <= elapsed <= expected + NETWORK_MS
                and type(data['value']) is type(value) and data['value'] == value):
            raise InvalidRound()
    except InvalidRound:
        interrupt(row, at)
        return JsonResponse({'message': '게임 시간 또는 입력 기록이 일치하지 않아 결과가 반영되지 않았어요.'},
                            status=422)
    row.evidence.update(submission=digest, inputs=len(data['inputs']), expected_ms=expected)
    row.duration_ms = elapsed
    row.ended_at = at
    row.result_saved_at = timezone.now()
    if first is not None:
        row.first_success_at = row.measure_started_at + timedelta(milliseconds=first)
    if number == 4:
        row.clear_time_cs = value
        row.status = 'SUCCESS' if value is not None else 'FAILED'
    else:
        row.score = value
        row.status = 'FINISHED'
    # 계정과 판 번호로 저장 대상을 한정하고 분산 키인 계정은 변경하지 않는다.
    GamePlay.objects.filter(user_id=row.user_id, pk=row.pk).update(
        evidence=row.evidence, duration_ms=row.duration_ms, ended_at=row.ended_at, result_saved_at=row.result_saved_at,
        first_success_at=row.first_success_at, clear_time_cs=row.clear_time_cs, score=row.score, status=row.status)
    return result(row)
