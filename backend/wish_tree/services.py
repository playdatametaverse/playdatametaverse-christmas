import hashlib
import json
import logging
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from django.core import signing
from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import Case, Count, Exists, F, Max, OuterRef, Q, Value, When
from django.db.models.functions import Coalesce, Substr
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.functional import cached_property

from .domain import TOPICS, TRANSITIONS, Problem, register_input, require, topic_code
from . import live
from .models import Change, Heart, Note, Receipt, Report, WishTree
from .ports import Context, EventGateway, RewardDelayed

logger = logging.getLogger(__name__)


class Tree:
    def __init__(self, ctx: Context, gateway: EventGateway, received):
        self.ctx, self.gateway, self.received = ctx, gateway, received
        self.notes = Note.objects.filter(tree=ctx.tree)
        self.public = self.notes.filter(visibility="PUBLIC")

    @cached_property
    def tree(self):
        tree = WishTree.objects.filter(pk=self.ctx.tree).first()
        require(tree, "TEMPORARY_FAILURE")
        return tree

    @property
    def receipts(self):
        return Receipt.objects.filter(event_uuid=self.tree.event_id, user_uuid=self.ctx.user,
                                      request_kind="NOTE_REGISTER")

    def state(self):
        first, step = self.gateway.participant(self.ctx)
        wallet = self.gateway.wallet(self.ctx)
        return dict(can_read=first or self.ctx.operator, tutorial_completed=step == "COMPLETED",
                    wallet={k: wallet[k] for k in ("shard_balance", "note_count", "snowball_count",
                                                  "updated_at")})

    def my_note_count(self):
        # 05-2. 집계 쿼리 실패가 진행 중인 등록 트랜잭션까지 취소하지 않도록 격리한다.
        try:
            with transaction.atomic():
                return Note.objects.filter(tree__event_id=self.tree.event_id, author_id=self.ctx.user,
                                           is_sample=False, abnormal_confirmed_at__isnull=True).count()
        except (DatabaseError, TimeoutError, ConnectionError):
            logger.warning("소원트리 메인퀘스트 진행 수량을 조회하지 못했습니다.", exc_info=True)
            return None

    def overview(self):
        state = self.state()
        totals = dict(self.public.values_list("topic_code").annotate(total=Count("pk")))
        topics = [dict(topic_code=k, label=label, title=title, public_count=totals.get(k, 0),
                       enabled=state["can_read"] or k == "WISH") for k, (label, title) in TOPICS.items()]
        return dict(**state, my_note_count=self.my_note_count(), can_moderate=self.ctx.operator,
                    topics=topics, tree_code=self.tree.tree_code,
                    server_time=self.received, closes_at=self.ctx.closes_at)

    def positions(self, topic, page):
        qs = self.public.filter(topic_code=topic)
        latest = qs.aggregate(high=Max("page_no"))["high"] or 1
        full = qs.filter(page_no=latest).count() == self.tree.page_capacity
        number = latest if page is None else page
        require(1 <= number <= min(32767, latest + int(full)), "INVALID_PAGE")
        return qs.filter(page_no=number), number, latest, number < latest or (number == latest and full and latest < 32767)

    def page(self, topic, page):
        topic_code(topic)
        require(topic == "WISH" or self.ctx.operator or self.gateway.participant(self.ctx)[0], "FIRST_TOPIC_ONLY")
        qs, number, latest, more = self.positions(topic, page)
        items = qs.values("note_uuid", "slot_no").annotate(
            heart_count=Count("hearts", filter=Q(hearts__is_on=True))).order_by("slot_no")
        return dict(topic_code=topic, page_no=number, latest_page=latest,
                    page_capacity=self.tree.page_capacity, has_next=more, items=list(items))

    def result(self, rid):
        row = self.registration_rows().filter(request_uuid=rid).first()
        require(row, "REQUEST_NOT_FOUND")
        first_id = self.gateway.first_note_id(self.ctx) if row.note_id else None
        return dict(**self.state(), my_note_count=self.my_note_count(), **self.registration_status(row, first_id))

    def registration_rows(self):
        # 결과 복구에는 본문이나 서명이 필요하지 않다.
        return self.receipts.filter(request_uuid__isnull=False).select_related("note").only(
            "request_uuid", "status", "result_code", "note__tree_id", "note__author_id",
            "note__request_uuid", "note__slot_no",
        )

    def registration_status(self, row, first_id):
        if row.status == "PENDING":
            return dict(request_uuid=row.request_uuid, status="PENDING")
        require(row.status == "FAILED" or (row.status == "DONE" and row.result_code), "TEMPORARY_FAILURE")
        require(not row.note_id or (row.note.tree_id == self.ctx.tree and row.note.author_id == self.ctx.user
                                    and row.note.request_uuid == row.request_uuid and row.status == "DONE"
                                    and row.result_code == "REGISTERED"), "REQUEST_MISMATCH")
        first = first_id == row.note_id if row.note_id else None
        reward = self.gateway.reward_status(self.ctx, row.note_id) if first else "NONE"
        return dict(request_uuid=row.request_uuid, status="DONE" if row.note_id else "FAILED",
                    result_code=row.result_code, note_uuid=row.note_id, slot_no=row.note.slot_no if row.note_id else None,
                    first_registration=first, reward_status=reward,
                    reward_snowballs=self.gateway.reward_snowballs(self.ctx, row.note_id) if reward == "DONE" else None)

    def unnotified(self):
        # 안내 확인 요청이 장기간 유실돼도 한 화면에서 보낼 확인 수를 제한한다.
        limit = 10
        rows = list(self.registration_rows().filter(notified_at__isnull=True)
                    .order_by("status", "wait_started_at", "pk")[:limit + 1])
        first_id = self.gateway.first_note_id(self.ctx) if any(row.note_id for row in rows) else None
        return dict(**self.state(), has_more=len(rows) > limit,
                    items=[self.registration_status(row, first_id) for row in rows[:limit]])

    def acknowledge(self, rid):
        # DB-07 §10.2 단일 조건부 갱신으로 동시 확인·재시도에도 최초 안내 시각을 보존한다.
        rows = self.receipts.filter(request_uuid=rid)
        if rows.filter(status__in=("DONE", "FAILED"), notified_at__isnull=True).update(notified_at=timezone.now()):
            return
        row = rows.only("notified_at").first()
        require(row, "REQUEST_NOT_FOUND")
        require(row.notified_at is not None, "REQUEST_PENDING")

    @transaction.atomic
    def register(self, data):
        rid, entry = register_input(data)
        digest = hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()
        wallet = self.gateway.wallet(self.ctx, lock=True)
        row = self.receipts.filter(request_uuid=rid).first()
        if row:
            require(row.request_hash == digest, "REQUEST_MISMATCH")
        else:
            row = Receipt(event_uuid=self.tree.event_id, user_uuid=self.ctx.user, request_uuid=rid,
                          request_kind="NOTE_REGISTER", request_hash=digest, wait_started_at=self.received)
            try:
                with transaction.atomic():
                    note = self.place(entry, rid, wallet)
            except Problem as exc:
                if exc.code not in {"WINDOW_CLOSED", "NO_PAPER", "FIRST_TOPIC_ONLY", "PAGE_FULL",
                                     "TUTORIAL_STEP_INVALID", "INVALID_PAGE"}:
                    raise
                row.result_code = exc.code
            else:
                row.result_code, row.note = "REGISTERED", note
            # DB-05 §3.8 거절도 처리 완료된 요청이다. API는 기존 FAILED 응답을 유지한다.
            row.status = "DONE"
            row.resolved_at = timezone.now()
            row.save(force_insert=True)
        return self.result(rid)

    def require_open(self):
        require(self.ctx.opens_at <= self.received < self.ctx.closes_at, "WINDOW_CLOSED")

    def place(self, entry, rid, wallet):
        ctx, event = self.ctx, self.gateway
        self.require_open()
        read, step = event.participant(ctx, lock=True)
        require(read or entry["topic_code"] == "WISH", "FIRST_TOPIC_ONLY")
        require(wallet["note_count"] > 0, "NO_PAPER")
        require(step == "COMPLETED" or (not read and step == "NOTE_BOUGHT"), "TUTORIAL_STEP_INVALID")
        qs, *_ = self.positions(entry["topic_code"], entry["page_no"])
        for _ in range(self.tree.page_capacity + 1):
            used = set(qs.values_list("slot_no", flat=True))
            require(len(used) < self.tree.page_capacity, "PAGE_FULL")
            slot = next(i for i in range(1, self.tree.page_capacity + 1) if i not in used)
            try:
                with transaction.atomic():
                    note = Note.objects.create(tree_id=ctx.tree, author_id=ctx.user, request_uuid=rid,
                                               received_at=self.received,
                                               slot_no=slot, **entry)
                break
            except IntegrityError:
                if not qs.filter(slot_no=slot).exists():
                    raise
        else:
            raise Problem("TEMPORARY_FAILURE")
        event.consume_note(ctx, note.pk, rid)
        if not read:
            event.complete_first_note(ctx, note.pk)
        if not read and step == "NOTE_BOUGHT":
            try:
                with transaction.atomic():
                    event.grant_reward(ctx, note.pk)
            except RewardDelayed:
                event.queue_reward(ctx, note.pk)
        return note

    def find(self, uid, *, lock=False):
        require(self.ctx.operator or self.gateway.participant(self.ctx)[0], "FIRST_NOTE_REQUIRED")
        qs = self.public.select_for_update() if lock else self.public
        if self.ctx.operator and not lock:
            # 열람 시점의 처리 이력으로 기존 운영 API의 동시 변경 검사를 유지한다.
            qs = qs.annotate(action_count=Count("history"))
        note = qs.filter(pk=uid).first()
        require(note, "NOTE_NOT_FOUND")
        return note

    def hearts(self, note):
        mine = note.hearts.filter(user_id=self.ctx.user).first()
        return dict(is_on=mine.is_on if mine else False, action_seq=mine.action_seq if mine else 0,
                    heart_count=note.hearts.filter(is_on=True).count())

    def detail(self, uid):
        note = self.find(uid)
        result = dict(note_uuid=uid, body=note.body, nickname=note.nickname,
                      is_mine=note.author_id == self.ctx.user,
                      reported_by_me=note.reports.filter(user_id=self.ctx.user).exists(), **self.hearts(note))
        if self.ctx.operator:
            result.update(can_delete=True, version=str(note.action_count))
        return result

    @transaction.atomic
    def heart(self, uid, is_on, action_seq):
        self.require_open()
        require(type(is_on) is bool and type(action_seq) is int and 0 < action_seq <= 9007199254740991)
        note = self.find(uid, lock=True)
        current = note.hearts.filter(user_id=self.ctx.user).first()
        if not current or action_seq > current.action_seq:
            Heart.objects.update_or_create(note=note, user_id=self.ctx.user,
                                           defaults=dict(is_on=is_on, action_seq=action_seq))
        return self.hearts(note)

    @transaction.atomic
    def report(self, uid, reason):
        self.require_open()
        note = self.find(uid, lock=True)
        _, created = Report.objects.get_or_create(note=note, user_id=self.ctx.user, defaults=dict(reason_text=reason))
        if created:
            live.notify(self.ctx.tree)
        return {"reported_by_me": True}

    def revision(self):
        require(self.ctx.operator, "OPERATOR_REQUIRED")
        return [Report.objects.filter(note__tree_id=self.ctx.tree).count(),
                Change.objects.filter(note__tree_id=self.ctx.tree).count()]

    def cases(self, cursor, limit, tab="pending"):
        require(self.ctx.operator, "OPERATOR_REQUIRED")
        require(tab in ("summary", "pending", "hidden", "history"))
        # 신고와 처리 이력을 동시에 JOIN하면 신고 수 × 처리 수로 늘어난다.
        pending = Report.objects.filter(note_id=OuterRef("pk"), resolved_note_action__isnull=True)
        actions = Change.objects.filter(note_id=OuterRef("pk"))
        queues = {
            "pending": self.public.filter(Exists(pending)),
            "hidden": self.notes.filter(visibility="HIDDEN"),
            "history": self.notes.filter(Exists(actions)),
        }
        if tab == "summary":
            # 접수와 이력은 추가만 된다. 배지가 같아도 새 신고/처리를 감지한다.
            revision = self.revision()
            counts = self.notes.aggregate(
                pending=Count("pk", filter=Q(visibility="PUBLIC") & Exists(pending)),
                hidden=Count("pk", filter=Q(visibility="HIDDEN")),
                history=Count("pk", filter=Exists(actions)))
            return dict(counts=counts, revision=revision)

        stamp = (Max("reports__created_at", filter=Q(reports__resolved_note_action__isnull=True))
                 if tab == "pending" else Coalesce(actions.order_by("-acted_at").values("acted_at")[:1], "created_at"))
        qs = queues[tab].annotate(
            report_count=Count("reports"), last_report_at=Max("reports__created_at"),
            pending_count=Count("reports", filter=Q(reports__resolved_note_action__isnull=True)),
            latest=stamp, last_action=actions.order_by("-acted_at", "-pk").values("action")[:1],
            preview=Case(When(visibility="DELETED", then=Value("")),
                         default=Substr("body", 1, 50), output_field=Note._meta.get_field("body")),
        ).order_by("-latest", "-pk")
        salt = "wish-tree-" + tab
        if cursor:
            try:
                raw, pk = signing.loads(cursor, salt=salt)
                at = parse_datetime(raw)
                require(at)
                qs = qs.filter(Q(latest__lt=at) | Q(latest=at, pk__lt=UUID(pk)))
            except (signing.BadSignature, ValueError, TypeError):
                raise Problem() from None
        items = list(qs.values("note_uuid", "visibility", "topic_code", "page_no", "slot_no",
                               "report_count", "pending_count", "last_report_at", "latest", "last_action", "preview")[:limit+1])
        nxt = None
        if len(items) > limit:
            tail = items[limit-1]
            nxt = signing.dumps([tail["latest"].isoformat(), str(tail["note_uuid"])], salt=salt)
        return dict(items=items[:limit], next_cursor=nxt)

    def _moderation_note(self, uid):
        require(self.ctx.operator, "OPERATOR_REQUIRED")
        note = self.notes.select_for_update().only(
            "note_uuid", "visibility", "topic_code", "page_no", "slot_no").filter(pk=uid).first()
        require(note, "NOTE_NOT_FOUND")
        return note

    def reported_body(self, uid):
        require(self.ctx.operator, "OPERATOR_REQUIRED")
        result = self.notes.filter(pk=uid, visibility__in=("PUBLIC", "HIDDEN"),
                                   reports__isnull=False).values("note_uuid", "body").first()
        require(result, "NOTE_NOT_FOUND")
        return result

    @transaction.atomic
    def review(self, uid):
        note = self._moderation_note(uid)
        history = list(note.history.order_by("-acted_at", "-pk").values(
            "note_action_uuid", "action", "from_visibility", "to_visibility", "acted_at", "from_page_no", "from_slot_no",
            "to_page_no", "to_slot_no", actor_type=Value("OPERATOR"), operator=F("actor__username"),
        ).annotate(report_count=Count("resolved_reports")))
        reports = list(note.reports.order_by("-created_at", "-pk").values(
            "report_uuid", "reason_text", "created_at", "resolved_note_action_id"))
        result = dict(note_uuid=uid, visibility=note.visibility, version=str(len(history)),
                      topic_code=note.topic_code, page_no=note.page_no, slot_no=note.slot_no,
                      reports=reports, history=history)
        if reports and note.visibility != "DELETED":
            result.update(can_read_reported_body=True, body=note.body)
        return result

    def _republish(self, note):
        capacity = self.tree.page_capacity
        original_page, slot = note.page_no, note.slot_no
        page = original_page
        while page <= 32767:
            occupied = self.public.filter(topic_code=note.topic_code, page_no=page)
            used = set(occupied.values_list("slot_no", flat=True))
            candidates = [i for i in range(1, capacity + 1) if i not in used]
            if page == original_page and slot in candidates:
                candidates.remove(slot)
                candidates.insert(0, slot)
            for candidate in candidates:
                try:
                    with transaction.atomic():
                        note.page_no, note.slot_no = page, candidate
                        note.save(update_fields=["visibility", "visibility_changed_at", "page_no", "slot_no"])
                    return
                except IntegrityError:
                    if not occupied.filter(slot_no=candidate).exists():
                        raise
            page += 1
        raise Problem("PAGE_FULL")

    @transaction.atomic
    def change(self, uid, action, version, report_ids=None):
        note = self._moderation_note(uid)
        require(isinstance(action, str) and action in ("KEEP", "HIDE", "REPUBLISH", "DELETE")
                and isinstance(version, str) and version.isascii() and version.isdecimal())
        before = note.visibility
        current = str(note.history.count())
        if action == "DELETE" and before == "DELETED":
            return dict(visibility=before, version=current)
        require(version == current, "VERSION_CONFLICT")
        target = TRANSITIONS.get((before, action))
        require(target, "INVALID_TRANSITION")
        pending = note.reports.filter(resolved_note_action__isnull=True)
        if action in ("KEEP", "HIDE"):
            require(isinstance(report_ids, list) and all(isinstance(pk, str) for pk in report_ids))
            expected = {str(pk) for pk in pending.values_list("pk", flat=True)}
            require(expected, "INVALID_TRANSITION")
            require(len(expected) == len(report_ids) and expected == set(report_ids), "REPORTS_CHANGED")
        old = note.page_no, note.slot_no
        note.visibility = target
        note.visibility_changed_at = timezone.now()
        move = {}
        if action == "REPUBLISH":
            self._republish(note)
            if old != (note.page_no, note.slot_no):
                move = dict(from_page_no=old[0], from_slot_no=old[1],
                            to_page_no=note.page_no, to_slot_no=note.slot_no)
        elif action != "KEEP":
            note.save(update_fields=["visibility", "visibility_changed_at"])
        decision = note.history.create(actor_id=self.ctx.user, action=action,
                                       from_visibility=before, to_visibility=target, **move)
        if action != "REPUBLISH":
            pending.update(resolved_note_action=decision)
        live.notify(self.ctx.tree)
        return dict(visibility=target, version=str(int(current)+1), topic_code=note.topic_code,
                    page_no=note.page_no, slot_no=note.slot_no)

    def metrics(self, accounts):
        """공개 상태와 별도로 집계하는 계정별 등록 수. 공식 통계는 participation 사용."""
        return self._counts(self.notes.filter(author__in=accounts))

    @staticmethod
    def _counts(notes):
        counts = notes.values("author").annotate(
            total=Count("pk"), visible=Count("pk", filter=Q(visibility="PUBLIC"))
        ).values_list("total", "visible")
        registrations = authors = repeat = public = 0
        for total, visible in counts:
            registrations += total
            authors += 1
            repeat += int(total >= 2)
            public += visible
        # DB-08 B1의 round(numeric, 2)와 같은 반올림 규칙.
        avg = (Decimal(registrations) / authors).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if authors else None
        return dict(registrations=registrations, authors=authors, repeat_authors=repeat,
                    average=float(avg) if authors else None, public=public)

    def participation(self, *, phase, windows, roles, test_accounts, excluded_notes, student_total):
        """DB-08 B1. 역할·회차와 제외 명단은 서버에서 확정한 값만 받는다.

        같은 회차의 여러 개방 구간을 합쳐 중복 작성자를 한 번만 센다.
        원본 쪽지 기준으로 집계한다. 결과 영수증 유무·이관 여부·공개 상태는 제외 조건이 아니다.
        """
        require(self.ctx.operator, "OPERATOR_REQUIRED")
        require(phase in ("PRE_OPEN", "MAIN") and type(student_total) is int and student_total >= 0)
        during = Q()
        for start, end in windows:
            require(start < end)
            during |= Q(received_at__gte=start, received_at__lt=end)
        require(bool(during))
        confirmed = self.notes.filter(
            during, is_sample=False, abnormal_confirmed_at__isnull=True,
        ).exclude(author__in=test_accounts).exclude(pk__in=excluded_notes)
        result = {}
        for role in ("STUDENT", "OPERATOR"):
            members = [user for user, category in roles.items() if category == role]
            stats = self._counts(confirmed.filter(author__in=members))
            stats["rate_pct"] = None
            if phase == "MAIN" and role == "STUDENT" and student_total:
                stats["rate_pct"] = round(100 * stats["authors"] / student_total, 1)
            result[role] = stats
        return result
