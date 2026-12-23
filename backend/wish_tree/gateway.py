"""DB-07 §4.1. 요청마다 생성하며 등록의 트랜잭션 경계는 Tree가 소유한다."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import DatabaseError
from django.utils import timezone

from christmas.models import Inventory, InventoryLedger, OpenWindow, Participant, PendingResult
from points import service as points
from points.models import PointLedger

from .domain import Problem, require
from .models import WishTree
from .ports import Context, RewardDelayed


REWARD = "TUTORIAL_NOTE_REWARD"


def inventory_service():
    # 공통 보유품 모듈이 배포되기 전에도 앱 로딩과 결과 조회는 가능해야 한다.
    try:
        from event_inventory import service
    except ModuleNotFoundError as exc:
        if exc.name != "event_inventory":
            raise
        raise Problem("TEMPORARY_FAILURE") from exc
    require(callable(getattr(points, "lock_wallet", None)), "TEMPORARY_FAILURE")
    return service


class ChristmasGateway:
    def __init__(self):
        self.event = settings.SNOW_ARENA_EVENT_UUID

    def _tree(self):
        return WishTree.objects.filter(event_id=self.event, tree_code="christmas-signature-tree",
                                       zone__floor__code="campus", zone__code="class3-4").first()

    def _windows(self):
        # DB-08 B1. 진입·등록과 참여 집계 모두 같은 시즌의 개방 회차를 기준으로 한다.
        return OpenWindow.objects.filter(event_id=self.event)

    def _window(self, at):
        rows = list(self._windows().filter(starts_at__lte=at, ends_at__gt=at)[:2])
        require(len(rows) <= 1, "TEMPORARY_FAILURE")
        return rows[0] if rows else None

    def available(self):
        inventory_service()
        return bool(self.event and self._tree() and self._window(timezone.now()))

    def context(self, request, received_at):
        self.user = request.user
        require(self.event, "TEMPORARY_FAILURE")
        tree = self._tree()
        require(tree, "TEMPORARY_FAILURE")
        self.members = Participant.objects.filter(event_id=self.event, user_id=self.user.pk)
        window = self._window(received_at)
        # 닫힌 회차에도 기존 요청 결과와 운영 이력은 조회한다. 새 쓰기는 require_open에서 거절한다.
        return Context(
            user=self.user.pk, tree=tree.pk, operator=self.user.is_staff,
            # 행사 참여 자격과 운영자 권한(is_staff)은 별도로 판정한다.
            eligible=self.members.exists(),
            opens_at=window.starts_at if window else received_at,
            closes_at=window.ends_at if window else received_at,
        )

    def participant(self, ctx, lock=False):
        members = self.members.select_for_update() if lock else self.members
        row = members.first()
        if lock:
            require(row, "NOT_ELIGIBLE")
        return (bool(row.first_note_id), row.tutorial_step) if row else (False, "NOT_STARTED")

    def first_note_id(self, ctx):
        return self.members.values_list("first_note_id", flat=True).first()

    def wallet(self, ctx, lock=False):
        if lock:
            service = inventory_service()
            try:
                # #38·#50과 동일하게 최초 행 준비 후 지갑 → 보유품 → 참여자 순으로 잠근다.
                service.ensure_inventory(self.user)
                balance = points.lock_wallet(self.user).balance
                stock = service.lock_inventory(self.user)
            except service.InventoryError as exc:
                raise Problem("TEMPORARY_FAILURE") from exc
        else:
            balance = points.wallet_balance(self.user)
            stock = Inventory.objects.filter(event_id=self.event, user_id=ctx.user).first() or Inventory()
        return dict(shard_balance=balance, note_count=stock.note_count, snowball_count=stock.snowball_count,
                    updated_at=stock.updated_at or timezone.now())

    def consume_note(self, ctx, note_id, request_id):
        service = inventory_service()
        try:
            service.change_inventory(self.user, reason_code="NOTE_USE", source_uuid=note_id,
                                     request_uuid=request_id, note=-1)
        except service.InventoryError as exc:
            code = {"insufficient_inventory": "NO_PAPER", "request_conflict": "REQUEST_MISMATCH"}
            raise Problem(code.get(exc.code, "TEMPORARY_FAILURE")) from exc

    def complete_first_note(self, ctx, note_id):
        # 구매 단계는 마켓·튜토리얼이 확정한다. 보유 수량만 보고 단계를 건너뛰지 않는다.
        at = timezone.now()
        changed = self.members.filter(first_note__isnull=True, tutorial_step="NOTE_BOUGHT").update(
            first_note_id=note_id, first_noted_at=at, tutorial_step="COMPLETED",
            tutorial_completed_at=at, updated_at=at)
        require(changed == 1, "TUTORIAL_STEP_INVALID")

    def grant_reward(self, ctx, note_id):
        service = inventory_service()
        try:
            stock = service.lock_inventory(self.user)
            # 보유 한도를 넘는 몫은 버린다. 0개여도 지급 이력은 남긴다.
            granted = min(50, 1000 - stock.snowball_count)
            points.grant_points(self.user, 100, reason_code=REWARD, request_uuid=note_id,
                                description="소원트리 첫 등록 보상")
            service.change_inventory(self.user, reason_code=REWARD, source_uuid=note_id,
                                     snowball=granted)
        except (points.PointError, service.InventoryError, DatabaseError, OverflowError,
                TimeoutError, ConnectionError) as exc:
            # Tree의 안쪽 저장 구간에서만 두 보상을 함께 되돌린다.
            raise RewardDelayed from exc

    def queue_reward(self, ctx, note_id):
        PendingResult.objects.get_or_create(event_id=self.event, user_id=ctx.user,
                                            request_kind="TUTORIAL_REWARD", note_id=note_id)

    def reward_snowballs(self, ctx, note_id):
        return inventory_service().tutorial_reward_snowballs(self.event, ctx.user, note_id)

    def reward_status(self, ctx, note_id):
        pending = PendingResult.objects.filter(
            event_id=self.event, user_id=ctx.user, request_kind="TUTORIAL_REWARD", note_id=note_id,
        ).values_list("status", flat=True).first()
        if pending in ("PENDING", "FAILED"):
            return pending
        paid = InventoryLedger.objects.filter(user_id=ctx.user, inventory__user_id=ctx.user, inventory__event_id=self.event,
                                              note_id=note_id, reason_code=REWARD).exists()
        credited = PointLedger.objects.filter(profile__user_id=ctx.user, request_uuid=note_id,
                                              reason_code=REWARD, delta=100).exists()
        if paid and credited:
            return "DONE"
        return "FAILED" if paid or credited or pending else "NONE"

    def participation_inputs(self, ctx, phase):
        windows = list(self._windows().filter(phase=phase)
                       .values_list("starts_at", "ends_at"))
        require(windows, "TEMPORARY_FAILURE")
        # DB-08 §2.3. 분산 참여자 행과 조정 서버의 계정·기수 테이블을 직접 조인하지 않는다.
        ids = list(Participant.objects.filter(event_id=self.event).values_list("user_id", flat=True))
        members = get_user_model().objects.filter(pk__in=ids).values_list(
            "pk", "is_staff", "campus_profile__cohort__code")
        roles = {user: Participant.Role.OPERATOR if staff else Participant.Role.STUDENT
                 for user, staff, _ in members}
        # DB-08 §3.7. 전체 교육생 명단이 없어 고정 인원 기준 참여율은 계산하지 않는다.
        return dict(windows=windows, roles=roles,
                    test_accounts={user for user, _, cohort in members if cohort == "test-account"},
                    excluded_notes=set(), student_total=0)
