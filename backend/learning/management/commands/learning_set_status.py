"""Read-only support lookup by the lesson number displayed on settlement errors."""
import json

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from learning.daily import deadline
from learning.models import LearningSession
from learning.views import session_data


class Command(BaseCommand):
    help = '학습 번호로 진행 상황과 포인트 지급 여부를 조회합니다.'

    def add_arguments(self, parser):
        parser.add_argument('session_id', type=int)

    def handle(self, *args, **options):
        try:
            lesson = LearningSession.objects.get(pk=options['session_id'])
        except LearningSession.DoesNotExist:
            raise CommandError('해당 학습 번호가 없습니다.')
        detail = session_data(lesson)
        closed = timezone.now() >= deadline(lesson.started_at)
        if lesson.completed_at:
            state = 'completed'
        elif not detail['pending_count']:
            state = 'awaiting_settlement'
        else:
            state = 'expired' if closed else 'in_progress'
        self.stdout.write(json.dumps({
            'session_id': lesson.pk, 'status': state,
            'started_at': detail['started_at'], 'completed_at': detail['completed_at'],
            'total': lesson.total_questions, 'finalized': detail['finalized_count'],
            'correct': detail['correct_count'], 'paid': detail['points_summary']['granted_total'],
            'ledger_entries': detail['points_summary']['granted_count'],
        }, ensure_ascii=False))
