"""Event rankings from completed, server-validated rounds and lessons."""
from collections import Counter
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Min, Q
from django.db.models.functions import TruncDate
from django.http import JsonResponse

from accounts.models import Profile
from learning.models import Difficulty, Subject, UserAnswer
from points.views import endpoint
from .models import GameDefinition, GamePlay, OpenWindow, Participant


def names(ids):
    return dict(Profile.objects.filter(user_id__in=ids).values_list('user_id', 'nickname'))


def arcade(event, members, user, number, play):
    timed = number == 4
    field = 'clear_time_cs' if timed else 'score'
    game = GameDefinition.objects.filter(game_code=f'CHRISTMAS_{number:02d}').values_list('pk', flat=True).first()
    rows = GamePlay.objects.filter(
        event_id=event, user_id__in=members, game_id=game, play_kind='FREE',
        status='SUCCESS' if timed else 'FINISHED', ended_at__isnull=False,
        abnormal_confirmed_at=None, **{field+'__isnull': False}
    ).order_by(field if timed else '-score', 'ended_at', 'pk').values_list('user_id', field, 'pk')
    top = list(rows[:3])
    labels = names([uid for uid, _, _ in top])
    mine = rows.filter(user_id=user)
    best = mine.first()
    current = mine.filter(pk=play).first() if play else None
    ranks = {}
    for index, (_, value, _) in enumerate(top, 1):
        ranks.setdefault(value, index)

    def entry(row):
        if row is None:
            return None
        uid, value, _ = row
        if value not in ranks:
            ranks[value] = 1 + rows.filter(**{field+('__lt' if timed else '__gt'): value}).count()
        return dict(name=labels.get(uid) or '참가자', value=value, rank=ranks[value], mine=uid == user)

    return dict(top=list(map(entry, top)), best=entry(best), current=entry(current),
                record=bool(current and current == best))


def study(event, members, user, subject, difficulty):
    windows = Q(pk__in=[])
    for start, end in OpenWindow.objects.filter(event_id=event).values_list('starts_at', 'ends_at'):
        windows |= Q(session_question__session__started_at__gte=start,
                     session_question__session__started_at__lt=end)
    answers = UserAnswer.objects.exclude(user__groups__name='learning-test').filter(
        windows, user_id__in=members, is_correct=True,
        session_question__session__completed_at__isnull=False,
        session_question__session__subject=subject,
        session_question__session__difficulty=difficulty
    ).annotate(day=TruncDate('session_question__session__started_at', tzinfo=ZoneInfo('Asia/Seoul')))
    firsts = answers.order_by().values('user_id', 'session_question__question_id', 'day').annotate(
        first=Min('answered_at'))
    counts, attained = Counter(), {}
    for uid, at in firsts.values_list('user_id', 'first').iterator():
        counts[uid] += 1
        attained[uid] = max(at, attained.get(uid, at))
    leaders = sorted(counts, key=lambda uid: (-counts[uid], attained[uid], uid))[:10]
    labels = names(leaders)
    ranks = {v: i for i, v in enumerate(sorted(set(counts.values()), reverse=True), 1)}

    def entry(uid):
        return dict(name=labels.get(uid) or '참가자', value=counts[uid],
                    rank=ranks.get(counts[uid], '—'), mine=uid == user)

    return dict(top=list(map(entry, leaders)), mine=entry(user))


@endpoint('GET')
def rankings(request):
    event = settings.SNOW_ARENA_EVENT_UUID
    if not event:
        return JsonResponse({'error': 'event_unavailable'}, status=503)
    params = request.GET
    # Materialize IDs separately from coordinator-local learning and profile tables.
    members = list(Participant.objects.filter(event_id=event, is_test=False).values_list('user_id', flat=True))
    if params.get('game') in ('1', '2', '3', '4'):
        try:
            play = UUID(params['play']) if params.get('play') else None
        except ValueError:
            return JsonResponse({'error': 'invalid_play'}, status=400)
        return JsonResponse(arcade(event, members, request.user.pk, int(params['game']), play))
    if params.get('subject') in Subject.values and params.get('level') in Difficulty.values:
        return JsonResponse(study(event, members, request.user.pk, params['subject'], params['level']))
    return JsonResponse({'error': 'invalid_ranking'}, status=400)
