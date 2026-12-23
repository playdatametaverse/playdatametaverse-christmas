"""Korean calendar days. No reset job or deletion of previous attempts."""
from datetime import datetime, timedelta, time

from django.conf import settings
from django.utils import timezone
from django.db.models import Count

from .models import Difficulty, LearningSession, Question, QuestionType, UserAnswer


def day_bounds(at):
    start = timezone.make_aware(datetime.combine(timezone.localdate(at), time.min))
    return start, start + timedelta(days=1)


def deadline(at):
    from christmas.closing import schedule
    end = day_bounds(at)[1]
    window = schedule(at)
    if window and window['open']:
        end = min(end, window['ends'])
    cutoff = getattr(settings, 'LEARNING_CLOSE_AT', '')
    if cutoff:
        cutoff = datetime.fromisoformat(cutoff)
        if timezone.is_naive(cutoff):
            cutoff = timezone.make_aware(cutoff)
        end = min(end, cutoff)
    return end


def reward_enabled(user):
    if user.groups.filter(name='learning-test').exists():
        return False
    if settings.SNOW_ARENA_EVENT_UUID:
        from christmas.models import Participant
        return not Participant.objects.filter(
            event_id=settings.SNOW_ARENA_EVENT_UUID, user=user, is_test=True).exists()
    return True


def lessons(user, subject, at):
    start, end = day_bounds(at)
    return LearningSession.objects.filter(user=user, subject=subject,
        started_at__gte=start, started_at__lt=end)


def history(sessions):
    # Count a final wrong once, regardless of retries. Correct always wins.
    rows = UserAnswer.objects.filter(session_question__session__in=sessions).order_by().values_list(
        'session_question__question_id', 'is_correct', 'attempt_no')
    correct, failed = set(), set()
    for qid, right, attempt in rows:
        if right:
            correct.add(qid)
        elif attempt >= 3:
            failed.add(qid)
    return correct, failed - correct


def availability(user, subject):
    now = timezone.now()
    sessions = lessons(user, subject, now)
    correct, _ = history(sessions)
    counts = {kind: dict.fromkeys(Difficulty.values, 0) for kind in QuestionType.values}
    pool = Question.objects.filter(subject=subject, is_active=True)
    for row in pool.exclude(pk__in=correct).order_by().values('question_type', 'difficulty').annotate(n=Count('pk')):
        counts[row['question_type']][row['difficulty']] = row['n']
    # A fully answered set still needs its completion button.
    resume = {}
    from christmas.closing import schedule
    window = schedule(now)
    active = sessions.filter(completed_at=None)
    if window and window['open']:
        active = active.filter(started_at__gte=window['starts'])
    for kind, level, size in active.order_by('pk').values_list(
            'question_type', 'difficulty', 'total_questions'):
        resume.setdefault(kind, {})[level] = size
    return {'remaining': counts, 'resume': resume, 'closed': now >= deadline(now),
            'closes_at': deadline(now).isoformat(), 'server_time': now.isoformat(),
            'reward_enabled': reward_enabled(user)}
