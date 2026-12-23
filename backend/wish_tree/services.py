import hashlib
import json
from uuid import UUID

from django.core import signing
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Max, Q, Value
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.functional import cached_property

from .domain import TOPICS, TRANSITIONS, Problem, register_input, require, topic_code
from .models import Heart, Note, Receipt, Report, WishTree
from .ports import Context, EventGateway, RewardDelayed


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

    def overview(self):
        state = self.state()
        totals = dict(self.public.values_list("topic_code").annotate(total=Count("pk")))
        topics = [dict(topic_code=k, label=label, title=title, public_count=totals.get(k, 0),
                       enabled=state["can_read"] or k == "WISH") for k, (label, title) in TOPICS.items()]
        return dict(**state, topics=topics, tree_code=self.tree.tree_code,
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
        return dict(**self.state(), **self.registration_status(row, first_id))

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
        Report.objects.get_or_create(note=note, user_id=self.ctx.user, defaults=dict(reason_text=reason))
        return {"reported_by_me": True}

    def cases(self, cursor, limit):
        require(self.ctx.operator, "OPERATOR_REQUIRED")
        qs = self.notes.annotate(report_count=Count("reports"), last_report_at=Max("reports__created_at")
                                 ).filter(report_count__gt=0).order_by("-last_report_at", "-pk")
        if cursor:
            try:
                raw, pk = signing.loads(cursor, salt="wish-tree")
                stamp = parse_datetime(raw)
                require(stamp)
                qs = qs.filter(Q(last_report_at__lt=stamp) | Q(last_report_at=stamp, pk__lt=UUID(pk)))
            except (signing.BadSignature, ValueError, TypeError):
                raise Problem() from None
        items = list(qs.values("note_uuid", "visibility", "report_count", "last_report_at")[:limit+1])
        nxt = None
        if len(items) > limit:
            tail = items[limit-1]
            nxt = signing.dumps([tail["last_report_at"].isoformat(), str(tail["note_uuid"])], salt="wish-tree")
        return dict(items=items[:limit], next_cursor=nxt)

    def _moderation_note(self, uid):
        require(self.ctx.operator, "OPERATOR_REQUIRED")
        # 일반 검토·처리에서는 작성자, 닉네임, 본문을 DB에서 읽지 않는다.
        note = self.notes.select_for_update().only("note_uuid", "visibility", "slot_no").filter(pk=uid).first()
        require(note, "NOTE_NOT_FOUND")
        return note

    def reported_body(self, uid):
        require(self.ctx.operator, "OPERATOR_REQUIRED")
        require(self.ctx.can_read_reported_body is True, "BODY_ACCESS_REQUIRED")
        # 일반 열람 자격과 분리한다. 별도 승인이 있어도 숨김·삭제된 글은 제외한다.
        result = self.public.filter(pk=uid, reports__isnull=False).values("note_uuid", "body").first()
        require(result, "NOTE_NOT_FOUND")
        return result

    @transaction.atomic
    def review(self, uid):
        note = self._moderation_note(uid)
        history = list(note.history.order_by("acted_at", "pk").values(
            "action", "from_visibility", "to_visibility", "acted_at", actor_type=Value("OPERATOR")))
        reports = list(note.reports.order_by("created_at").values("report_uuid", "reason_text", "created_at"))
        result = dict(note_uuid=uid, visibility=note.visibility, version=str(len(history)),
                      reports=reports, history=history)
        if self.ctx.can_read_reported_body is True and reports and note.visibility == "PUBLIC":
            result["can_read_reported_body"] = True
        return result

    @transaction.atomic
    def change(self, uid, action, version):
        note = self._moderation_note(uid)
        require(isinstance(action, str) and action in ("HIDE", "REPUBLISH", "DELETE")
                and isinstance(version, str) and version.isascii() and version.isdecimal())
        require(version == str(note.history.count()), "VERSION_CONFLICT")
        before = note.visibility
        target = TRANSITIONS.get((before, action))
        require(target, "INVALID_TRANSITION")
        if target == "PUBLIC":
            require(note.slot_no <= self.tree.page_capacity, "SLOT_OCCUPIED")
        note.visibility = target
        note.visibility_changed_at = timezone.now()
        try:
            with transaction.atomic():
                note.save(update_fields=["visibility", "visibility_changed_at"])
        except IntegrityError:
            if target == "PUBLIC":
                raise Problem("SLOT_OCCUPIED") from None
            raise
        note.history.create(actor_id=self.ctx.user,
                            from_visibility=before, to_visibility=target, action=action)
        return dict(visibility=target, version=str(note.history.count()))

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
        return dict(registrations=registrations, authors=authors, repeat_authors=repeat,
                    average=registrations / authors if authors else None, public=public)

    def participation(self, *, phase, windows, roles, test_accounts, excluded_notes, student_total):
        """DB-08 B1. 역할·회차와 제외 명단은 서버에서 확정한 값만 받는다.

        같은 회차의 여러 개방 구간을 합쳐 중복 작성자를 한 번만 센다.
        예시·이관·비정상 확정 쪽지는 제외하고 삭제·숨김은 유효 등록으로 유지한다.
        """
        require(self.ctx.operator, "OPERATOR_REQUIRED")
        require(phase in ("PRE_OPEN", "MAIN") and type(student_total) is int and student_total >= 0)
        during = Q()
        for start, end in windows:
            require(start < end)
            during |= Q(received_at__gte=start, received_at__lt=end)
        require(bool(during))
        confirmed = self.notes.filter(
            during, is_sample=False, abnormal_confirmed_at__isnull=True, legacy_note_ref__isnull=True,
            receipts__event_uuid=self.tree.event_id, receipts__request_kind="NOTE_REGISTER",
            receipts__status="DONE", receipts__result_code="REGISTERED",
            receipts__user_uuid=F("author_id"), receipts__request_uuid=F("request_uuid"),
        ).exclude(author__in=test_accounts).exclude(pk__in=excluded_notes)
        result = {}
        # 행사에서 매니저와 강사는 모두 MANAGER로 기록된다.
        for role in ("STUDENT", "MANAGER", "OPERATOR"):
            members = [user for user, category in roles.items() if category == role]
            stats = self._counts(confirmed.filter(author__in=members))
            stats["rate_pct"] = None
            if phase == "MAIN" and role == "STUDENT" and student_total:
                stats["rate_pct"] = round(100 * stats["authors"] / student_total, 1)
            result[role] = stats
        return result
