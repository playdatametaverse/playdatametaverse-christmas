"""DB 제약이 설계대로 막는지 확인한다. 실행: manage.py test christmas (PostgreSQL)"""
from datetime import date, timedelta
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from christmas import models as m
from eventing.models import ClassGroup, MapFloor, MapZone, PlatformSession
from learning.models import LearningSession, Question, SessionQuestion, UserAnswer


class EventTableTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.now = timezone.now()
        User = get_user_model()
        cls.user = User.objects.create(username="a")
        cls.other = User.objects.create(username="b")
        cls.group = ClassGroup.objects.get(code="mlo-1")
        cls.event = m.EventDefinition.objects.create(event_uuid=uuid4(), event_type="CAMPAIGN", event_name="시즌")
        cls.game = m.GameDefinition.objects.create(
            game_uuid=uuid4(), game_code="g1", game_name="게임", is_enabled=True, is_placed=True)
        cls.login = PlatformSession.objects.create(user=cls.user, started_at=cls.now, last_seen_at=cls.now)
        zone = MapZone.objects.create(floor=MapFloor.objects.first(), code="test-hall", zone_type="CONTENT", name="홀")
        cls.tree = m.WishTree.objects.create(
            tree_uuid=uuid4(), event=cls.event, zone=zone, tree_code="t", tree_name="트리")
        cls.inventory = m.Inventory.objects.create(event=cls.event, user=cls.user)
        cls.study = LearningSession.objects.create(
            user=cls.user, subject="python", question_type="fill_blank", difficulty="beginner", total_questions=1)
        cls.question = Question.objects.create(
            subject="python", question_type="fill_blank", difficulty="beginner",
            category="c", question_text="q", correct_answer="a")
        item = SessionQuestion.objects.create(session=cls.study, question=cls.question, question_order=1)
        cls.answer = UserAnswer.objects.create(
            user=cls.user, session_question=item, submitted_answer="a", is_correct=True)

    def blocked(self, constraint, create, **values):
        with self.assertRaisesMessage(IntegrityError, constraint), transaction.atomic():
            create(**values)

    def note(self, **values):
        defaults = dict(tree=self.tree, topic_code="WISH", author_user=self.user, body="소원", page_no=1,
                        slot_no=1, request_uuid=uuid4(), received_at=self.now)
        return m.WishNote.objects.create(**{**defaults, **values})

    def order(self, **values):
        defaults = dict(user=self.user, inventory=self.inventory, request_uuid=uuid4(), product_code="NOTE", unit_qty=1,
                        price=100, status="SUCCEEDED", received_at=self.now, decided_at=self.now)
        return m.MarketOrder.objects.create(**{**defaults, **values})

    def ledger(self, **values):
        defaults = dict(user=self.user, inventory=self.inventory, note_after=0, snowball_after=0, big_snowball_after=0)
        return m.InventoryLedger.objects.create(**{**defaults, **values})

    def play(self, **values):
        defaults = dict(user=self.user, session=self.login, game=self.game, event=self.event,
                        start_request_uuid=uuid4())
        return m.GamePlay.objects.create(**{**defaults, **values})

    def participant(self, **values):
        defaults = dict(event=self.event, user=self.user, class_group=self.group,
                        participant_role="STUDENT")
        return m.Participant.objects.create(**{**defaults, **values})

    def pending(self, **values):
        defaults = dict(event=self.event, user=self.user, request_kind="PURCHASE", request_uuid=uuid4())
        return m.PendingResult.objects.create(**{**defaults, **values})

    def test_open_window(self):
        def create(**values):
            return m.OpenWindow.objects.create(**{**dict(
                event=self.event, window_no=1, phase="MAIN", starts_at=self.now,
                ends_at=self.now + timedelta(hours=1)), **values})
        create()
        self.blocked("event_window_no_unique", create)
        self.blocked("event_window_no_positive", create, window_no=0)
        self.blocked("event_window_time_order", create, window_no=2, ends_at=self.now)
        self.blocked("event_window_phase_valid", create, window_no=2, phase="X")

    def test_participant(self):
        note = self.note()
        self.blocked("event_participant_role_valid", self.participant, participant_role="MANAGER")
        self.blocked("event_participant_first_note_pair", self.participant, first_note=note)
        self.blocked("event_participant_first_note_pair", self.participant, first_noted_at=self.now)
        self.blocked("event_participant_done_has_note", self.participant, tutorial_completed_at=self.now)
        self.participant(first_note=note, first_noted_at=self.now, tutorial_completed_at=self.now)
        self.blocked("event_participant_user_unique", self.participant)
        another = m.EventDefinition.objects.create(event_uuid=uuid4(), event_type="CAMPAIGN", event_name="다른 시즌")
        self.blocked("event_participant_note_unique", self.participant, event=another,
                     first_note=note, first_noted_at=self.now)

    def test_inventory_limits(self):
        def change(**values):
            m.Inventory.objects.filter(pk=self.inventory.pk).update(**values)
        change(note_count=100, snowball_count=1000, big_snowball_count=100)
        for field, value, name in (("note_count", 101, "note_range"), ("note_count", -1, "note_range"),
                                   ("snowball_count", 1001, "snowball_range"),
                                   ("snowball_count", -1, "snowball_range"),
                                   ("big_snowball_count", 101, "big_range"),
                                   ("big_snowball_count", -1, "big_range")):
            self.blocked("event_inventory_" + name, change, **{field: value})
        self.blocked("event_inventory_user_unique", m.Inventory.objects.create, event=self.event, user=self.user)

    def test_order(self):
        order = self.order()
        self.order(status="REJECTED", reject_reason="CLOSED")
        self.blocked("event_order_request_unique", self.order, request_uuid=order.request_uuid)
        self.blocked("event_order_reject_reason", self.order, reject_reason="CLOSED")
        self.blocked("event_order_reject_reason", self.order, status="REJECTED")
        self.blocked("event_order_amount_positive", self.order, price=0)
        self.blocked("event_order_amount_positive", self.order, unit_qty=0)

    def test_ledger_applies_each_source_once(self):
        order, note, action, request = self.order(), self.note(), uuid4(), uuid4()
        self.ledger(reason_code="PURCHASE", order=order, request_uuid=request)
        self.ledger(reason_code="NOTE_USE", note=note)
        self.ledger(reason_code="TUTORIAL_NOTE_REWARD", note=note)
        self.ledger(reason_code="SNOWBALL_FIRE", action_uuid=action)
        self.ledger(reason_code="ADJUSTMENT", adjust_reason="보정")
        self.ledger(reason_code="ADJUSTMENT", adjust_reason="보정")
        self.blocked("event_ledger_order_unique", self.ledger, reason_code="PURCHASE", order=order)
        self.blocked("event_ledger_note_unique", self.ledger, reason_code="NOTE_USE", note=note)
        self.blocked("event_ledger_tutorial_unique", self.ledger,
                     reason_code="TUTORIAL_NOTE_REWARD", note=self.note(slot_no=2))
        self.blocked("event_ledger_action_unique", self.ledger, reason_code="BIG_SNOWBALL_FIRE", action_uuid=action)
        self.blocked("event_ledger_request_unique", self.ledger,
                     reason_code="PURCHASE", order=self.order(), request_uuid=request)

    def test_rows_of_one_user_cannot_point_to_another_users_rows(self):
        order, play = self.order(), self.play()
        self.blocked("event_market_order_inventory_fk", self.order, user=self.other)
        self.blocked("event_inventory_ledger_inventory_fk", self.ledger,
                     user=self.other, reason_code="SNOWBALL_CRAFT", action_uuid=uuid4())
        other_stock = m.Inventory.objects.create(event=self.event, user=self.other)
        self.blocked("event_inventory_ledger_order_fk", self.ledger,
                     user=self.other, inventory=other_stock, reason_code="PURCHASE", order=order)
        self.blocked("event_pending_result_order_fk", self.pending, user=self.other, order=order)
        self.blocked("event_pending_result_play_fk", self.pending, user=self.other, play=play)

    def test_per_user_tables_can_be_split_by_user(self):
        """나눠 저장하려면 기본키와 고유 색인에 계정 칸이 모두 있어야 한다."""
        tables = [model._meta.db_table for model in (m.Participant, m.Inventory, m.InventoryLedger, m.MarketOrder,
                                                     m.GamePlay, m.TutorialStepLog, m.PendingResult)]
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT i.indexrelid::regclass::text FROM pg_index i
                WHERE i.indisunique AND i.indrelid = ANY(%s::regclass[]) AND NOT EXISTS (
                    SELECT 1 FROM pg_attribute a WHERE a.attrelid = i.indrelid
                    AND a.attname = 'user_uuid' AND a.attnum = ANY(i.indkey))""", [tables])
            self.assertEqual(cursor.fetchall(), [])

    def test_snowball_craft(self):
        action = uuid4()
        self.ledger(reason_code="SNOWBALL_CRAFT", action_uuid=action, snowball_delta=100, snowball_after=100)
        self.blocked("event_ledger_action_unique", self.ledger, reason_code="SNOWBALL_CRAFT", action_uuid=action)
        self.blocked("event_ledger_source_valid", self.ledger, reason_code="SNOWBALL_CRAFT")
        self.blocked("event_ledger_source_valid", self.ledger,
                     reason_code="SNOWBALL_CRAFT", action_uuid=uuid4(), order=self.order())
        self.blocked("event_ledger_source_valid", self.ledger,
                     reason_code="SNOWBALL_CRAFT", action_uuid=uuid4(), note=self.note())
        self.blocked("event_ledger_after_range", self.ledger,
                     reason_code="SNOWBALL_CRAFT", action_uuid=uuid4(), snowball_after=1001)

    def test_ledger_values(self):
        order, note = self.order(), self.note()
        self.blocked("event_ledger_source_valid", self.ledger, reason_code="PURCHASE")
        self.blocked("event_ledger_source_valid", self.ledger, reason_code="PURCHASE", order=order, note=note)
        self.blocked("event_ledger_source_valid", self.ledger, reason_code="NOTE_USE", order=order)
        self.blocked("event_ledger_source_valid", self.ledger, reason_code="X")
        self.blocked("event_ledger_adjust_reason", self.ledger, reason_code="ADJUSTMENT")
        self.blocked("event_ledger_adjust_reason", self.ledger, reason_code="ADJUSTMENT", adjust_reason=" ")
        self.blocked("event_ledger_adjust_reason", self.ledger, reason_code="NOTE_USE", note=note, adjust_reason="x")
        self.blocked("event_ledger_after_range", self.ledger, reason_code="NOTE_USE", note=note, note_after=101)
        self.blocked("event_ledger_after_range", self.ledger, reason_code="NOTE_USE", note=note, big_snowball_after=101)

    def test_game_play(self):
        play = self.play()
        self.play(status="FINISHED", score=0)
        self.play(status="SUCCESS", clear_time_cs=1000)
        self.blocked("event_play_request_unique", self.play, start_request_uuid=play.start_request_uuid)
        self.blocked("event_uuid", self.play, event=None)
        self.blocked("event_play_score_nonneg", self.play, score=-1)
        self.blocked("event_play_clear_time_range", self.play, clear_time_cs=1001)
        self.blocked("event_play_duration_nonneg", self.play, duration_ms=-1)
        self.blocked("event_play_reward_nonneg", self.play, reward_base=-1)
        self.blocked("event_play_reward_nonneg", self.play, reward_base=70, reward_bonus=-1)
        self.blocked("event_play_reward_valid", self.play, reward_status="X")
        self.play(play_kind="TUTORIAL", status="INTERRUPTED")
        self.play(play_kind="TUTORIAL", reward_status="PAID")
        self.blocked("event_play_tutorial_paid_unique", self.play, play_kind="TUTORIAL", reward_status="PAID")

    def test_note_slot_is_returned_when_hidden(self):
        note = self.note()
        self.note(topic_code="CHEER")
        self.blocked("event_note_public_slot_unique", self.note, author_user=self.other)
        m.WishNote.objects.filter(pk=note.pk).update(visibility="HIDDEN")
        self.note(author_user=self.other)
        self.blocked("event_note_public_slot_unique",
                     m.WishNote.objects.filter(pk=note.pk).update, visibility="PUBLIC")

    def test_note_values(self):
        note = self.note(body="가" * 1000, nickname="나" * 200, legacy_note_ref="old-1")
        self.blocked("event_note_request_unique", self.note, slot_no=2, request_uuid=note.request_uuid)
        self.blocked("event_note_legacy_unique", self.note, slot_no=2, legacy_note_ref="old-1")
        self.blocked("event_note_topic_valid", self.note, slot_no=2, topic_code="X")
        self.blocked("event_note_visibility_valid", self.note, slot_no=2, visibility="X")
        self.blocked("event_note_position_positive", self.note, slot_no=0)
        self.blocked("event_note_position_positive", self.note, page_no=0)
        for body in ("", "   ", "가" * 1001):
            self.blocked("event_note_body_length", self.note, slot_no=2, body=body)
        self.blocked("event_note_nickname_length", self.note, slot_no=2, nickname="나" * 201)

    def test_tree_heart_report_action(self):
        note = self.note()
        self.blocked("event_tree_code_unique", m.WishTree.objects.create, tree_uuid=uuid4(), event=self.event,
                     zone=self.tree.zone, tree_code="t", tree_name="x")
        self.blocked("event_tree_capacity_positive", m.WishTree.objects.create, tree_uuid=uuid4(),
                     event=self.event, zone=self.tree.zone, tree_code="u", tree_name="x", page_capacity=0)
        self.blocked("event_heart_seq_nonneg", m.WishHeart.objects.create, note=note, user=self.user, action_seq=-1)
        m.WishHeart.objects.create(note=note, user=self.user, action_seq=1)
        self.blocked("event_heart_user_unique", m.WishHeart.objects.create, note=note, user=self.user, action_seq=2)
        self.blocked("event_report_reason_not_blank", m.WishReport.objects.create,
                     note=note, reporter_user=self.user, reason_text=" ")
        report = m.WishReport.objects.create(note=note, reporter_user=self.user, reason_text="신고")
        self.blocked("event_report_user_unique", m.WishReport.objects.create,
                     note=note, reporter_user=self.user, reason_text="다시")
        action = dict(note=note, from_visibility="PUBLIC", to_visibility="HIDDEN")
        self.blocked("operator_user_uuid", m.WishNoteAction.objects.create, **action, action="HIDE")
        unresolved = m.WishReport.objects.filter(note=note, resolved_note_action__isnull=True)
        self.assertEqual(unresolved.get(), report)
        keep = m.WishNoteAction.objects.create(
            **{**action, "to_visibility": "PUBLIC"}, action="KEEP", operator_user=self.user)
        unresolved.update(resolved_note_action=keep)
        self.assertFalse(unresolved.exists())
        with self.assertRaises(ProtectedError):
            keep.delete()

    def test_learning(self):
        run = dict(session=self.study, event=self.event, desk_code="Python-desk-0")
        self.blocked("event_run_settled_after_end", m.LearningRun.objects.create, **run, settled_at=self.now)
        self.blocked("event_run_reward_nonneg", m.LearningRun.objects.create, **run, reward_total=-1)
        m.LearningRun.objects.create(**run)
        other_study = LearningSession.objects.create(
            user=self.other, subject="python", question_type="fill_blank", difficulty="beginner", total_questions=1)
        m.LearningRun.objects.create(**{**run, "session": other_study})
        self.assertEqual(m.LearningRun.objects.filter(desk_code="Python-desk-0").count(), 2)

        correct = dict(event=self.event, user=self.user, question=self.question, session=self.study,
                       answer=self.answer, received_at=self.now)
        create = m.LearningDailyCorrect.objects.create
        self.blocked("event_daily_reward_valid", create, **correct, study_date=date(2026, 12, 23), reward_amount=20 + 5)
        create(**correct, study_date=date(2026, 12, 23), reward_amount=10)
        next_study = LearningSession.objects.create(
            user=self.user, subject="python", question_type="fill_blank", difficulty="beginner", total_questions=1)
        item = SessionQuestion.objects.create(session=next_study, question=self.question, question_order=1)
        again = UserAnswer.objects.create(
            user=self.user, session_question=item, submitted_answer="a", is_correct=True)
        self.blocked("event_daily_question_unique", create, **{**correct, "answer": again},
                     study_date=date(2026, 12, 23), reward_amount=10)
        self.blocked("event_daily_answer_unique", create, **correct, study_date=date(2026, 12, 24), reward_amount=10)

    def test_pending_result(self):
        order, note, play = self.order(), self.note(), self.play()
        first = self.pending()
        self.blocked("event_pending_request_unique", self.pending, request_uuid=first.request_uuid)
        self.blocked("event_pending_has_source", self.pending, request_uuid=None)
        self.blocked("event_pending_resolved_state", self.pending, resolved_at=self.now)
        self.blocked("event_pending_resolved_state", self.pending, status="DONE")
        for name, kind, source in (("order", "PURCHASE", dict(order=order)),
                                   ("note", "NOTE_REGISTER", dict(note=note)),
                                   ("play", "GAME_REWARD", dict(play=play)),
                                   ("learning", "LEARNING_SETTLE", dict(learning_session=self.study))):
            self.pending(request_kind=kind, request_uuid=None, **source)
            self.blocked(f"event_pending_{name}_unique", self.pending, request_kind=kind, **source)

    def test_visit_step_and_session(self):
        visit = dict(event=self.event, visitor_uuid=uuid4(), visit_date=date(2026, 12, 23))
        m.AnonymousVisit.objects.create(**visit)
        self.blocked("event_visit_day_unique", m.AnonymousVisit.objects.create, **visit)
        self.blocked("event_visit_time_order", m.AnonymousVisit.objects.create, event=self.event,
                     visitor_uuid=uuid4(), visit_date=date(2026, 12, 23),
                     first_seen_at=self.now, last_seen_at=self.now - timedelta(seconds=1))
        step = dict(event=self.event, user=self.user, step_code="U01", action_uuid=uuid4())
        m.TutorialStepLog.objects.create(**step)
        self.blocked("event_step_action_unique", m.TutorialStepLog.objects.create, **step)
        m.SessionUse.objects.create(session=self.login, event=self.event)
        self.blocked("event_session_use_pkey", m.SessionUse.objects.create, session=self.login, event=self.event)

    def test_sql_delete_is_blocked_by_foreign_key(self):
        """SQL로 직접 지워도 참조되는 행은 DB 외래키가 막는다."""
        note = self.note()
        m.WishHeart.objects.create(note=note, user=self.user, action_seq=1)
        with self.assertRaises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("DELETE FROM event_wish_note WHERE note_uuid = %s", [note.pk])
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
