"""모든 쓰기는 같은 Django default 연결의 호출자 트랜잭션 안에서 수행한다."""
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


class RewardDelayed(Exception):
    """지급 구간만 되돌리고 재처리 대상으로 기록할 수 있다."""


@dataclass(frozen=True)
class Context:
    user: UUID
    tree: UUID
    eligible: bool
    operator: bool
    opens_at: datetime
    closes_at: datetime
    # DB-07 §4.7. 별도 승인 전에는 운영자도 신고 대상 원문을 볼 수 없다.
    can_read_reported_body: bool = False


class EventGateway(Protocol):
    def context(self, request, received_at: datetime) -> Context: ...
    def wallet(self, ctx: Context, lock: bool = False) -> dict: ...
    def participant(self, ctx: Context, lock: bool = False) -> tuple[bool, str]:
        """첫 등록 이력 유무, 튜토리얼 단계."""
        ...
    def consume_note(self, ctx: Context, note_id: UUID, request_id: UUID) -> None: ...
    def complete_first_note(self, ctx: Context, note_id: UUID) -> None: ...
    def grant_reward(self, ctx: Context, note_id: UUID) -> None: ...
    def queue_reward(self, ctx: Context, note_id: UUID) -> None: ...
    def reward_status(self, ctx: Context, note_id: UUID) -> str: ...
