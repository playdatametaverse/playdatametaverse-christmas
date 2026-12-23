"""모든 쓰기는 같은 Django default 연결의 호출자 트랜잭션 안에서 수행한다."""
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, TypedDict
from uuid import UUID


class RewardDelayed(Exception):
    """지급 구간만 되돌리고 재처리 대상으로 기록할 수 있다."""


@dataclass(frozen=True)
class Context:
    user: UUID
    tree: UUID
    eligible: bool
    operator: bool  # API 진입 시 request.user.is_staff로 확정한다.
    opens_at: datetime
    closes_at: datetime
    # DB-07 §4.7. 신고 관리 화면의 원문 조회는 트리 공개 쪽지 열람과 별도 승인한다.
    can_read_reported_body: bool = False


class ParticipationInputs(TypedDict):
    windows: list[tuple[datetime, datetime]]
    roles: dict[UUID, str]
    test_accounts: set[UUID]
    excluded_notes: set[UUID]
    student_total: int


class EventGateway(Protocol):
    def participation_inputs(self, ctx: Context, phase: str) -> ParticipationInputs:
        """공식 회차 구간, 역할, 제외 대상과 교육생 모집단을 서버에서 조회한다."""
        ...
    def context(self, request, received_at: datetime) -> Context: ...
    def wallet(self, ctx: Context, lock: bool = False) -> dict: ...
    def participant(self, ctx: Context, lock: bool = False) -> tuple[bool, str]:
        """첫 등록 이력 유무, 튜토리얼 단계."""
        ...
    def first_note_id(self, ctx: Context) -> UUID | None:
        """event_participant.first_note_uuid. 삭제·숨김 후에도 유지한다."""
        ...
    def consume_note(self, ctx: Context, note_id: UUID, request_id: UUID) -> None: ...
    def complete_first_note(self, ctx: Context, note_id: UUID) -> None: ...
    def grant_reward(self, ctx: Context, note_id: UUID) -> None: ...
    def queue_reward(self, ctx: Context, note_id: UUID) -> None: ...
    def reward_snowballs(self, ctx: Context, note_id: UUID) -> int | None: ...
    def reward_status(self, ctx: Context, note_id: UUID) -> str:
        """첫 쪽지라도 튜토리얼 보상 대상이 아니면 NONE을 반환한다."""
        ...
