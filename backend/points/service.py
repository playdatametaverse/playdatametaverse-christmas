"""Grant and spend points. Callers decide the amount; this module owns wallet and ledger."""
import re
import uuid

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from eventing.events import get_profile
from .models import PointLedger, PointWallet

MAX_POINTS = 2**63 - 1


class PointError(Exception):
    def __init__(self, message, code='invalid_request', status=400):
        super().__init__(message)
        self.code = code
        self.status = status


def parse_uuid4(value):
    try:
        parsed = uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        parsed = None
    if parsed is None or parsed.version != 4:
        raise PointError('요청 번호는 UUIDv4여야 합니다.', 'invalid_request_uuid')
    return parsed


def validate_amount(amount):
    if type(amount) is not int or not 1 <= amount <= MAX_POINTS:
        raise PointError('포인트는 1 이상의 정수여야 합니다.', 'invalid_amount')
    return amount


def ensure_wallet(user):
    return PointWallet.objects.get_or_create(profile=get_profile(user), defaults={'balance': 0})[0]


def lock_wallet(user):
    """Call inside a transaction. Lock order is always account, wallet, then event inventory (DB-07 3.1)."""
    # Learning holds the account while it waits for the wallet. A new row that points at the account
    # needs it too, so take it first; otherwise the two can wait for each other.
    get_user_model().objects.select_for_update(no_key=True).get(pk=user.pk)
    ensure_wallet(user)
    return PointWallet.objects.select_for_update().get(profile__user=user)


def wallet_balance(user):
    return PointWallet.objects.filter(profile__user=user).values_list('balance', flat=True).first() or 0


def grant_points(user, amount, *, reason_code, request_uuid, description=''):
    """Return (ledger, created). Server code only; never expose this over HTTP."""
    return _record(user, validate_amount(amount), reason_code, request_uuid, description)


def spend_points(user, amount, *, reason_code, request_uuid, description=''):
    """Return (ledger, created). Deliver goods only when created is true."""
    return _record(user, -validate_amount(amount), reason_code, request_uuid, description)


def _record(user, delta, reason_code, request_uuid, description):
    if not isinstance(reason_code, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,31}', reason_code):
        raise PointError('사용처 코드를 확인해 주세요.', 'invalid_reason_code')
    if not isinstance(description, str) or len(description) > 120:
        raise PointError('설명은 120자까지 입력할 수 있습니다.', 'invalid_description')
    request_uuid = parse_uuid4(request_uuid)
    # Joins the caller's transaction, so a failed delivery also undoes the spend.
    with transaction.atomic():
        wallet = lock_wallet(user)
        previous = PointLedger.objects.filter(profile_id=wallet.pk, request_uuid=request_uuid).first()
        if previous:
            if (previous.delta, previous.reason_code) != (delta, reason_code):
                raise PointError('이미 다른 내용으로 처리한 요청 번호입니다.', 'request_conflict', 409)
            return previous, False
        balance = wallet.balance + delta
        if balance < 0:
            raise PointError(f'포인트가 {-balance:,}P 부족합니다.', 'insufficient_points', 409)
        if balance > MAX_POINTS:
            raise OverflowError('Point balance exceeds signed 64-bit range')
        PointWallet.objects.filter(pk=wallet.pk).update(balance=balance, updated_at=timezone.now())
        return PointLedger.objects.create(profile_id=wallet.pk, request_uuid=request_uuid, reason_code=reason_code,
                                          description=description, delta=delta, balance_after=balance), True
