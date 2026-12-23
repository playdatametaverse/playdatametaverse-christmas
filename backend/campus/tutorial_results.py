"""Tutorial projections of the owning services' committed records (DB-07 §§9–10)."""
from django.db.models import Count, Exists, OuterRef, Q

from accounts.models import Profile
from christmas.models import GamePlay, MarketOrder, OpenWindow, Participant, PendingResult, TutorialStepLog, WishNote
from event_inventory.service import tutorial_reward_snowballs
from points.models import PointLedger

from .tutorial import STEPS, require

GAME_KINDS = ("GAME_RESULT", "GAME_REWARD")


def record(participant, number, action, when):
    """Use one stable source id per success, even after a lost response or a restart."""
    row, created = TutorialStepLog.objects.get_or_create(
        user_id=participant.user_id, step_code=f"U{number:02d}", action_uuid=action,
        defaults={"event_id": participant.event_id, "occurred_at": when},
    )
    require(row.event_id == participant.event_id, "다른 행사의 요청 번호입니다.")
    return created


def _report_participants(event_id, participants=None):
    """Use the current cohort even when reporting a previous window."""
    if participants is None:
        participants = Participant.objects.all()
    test_users = Profile.objects.filter(cohort__code="test-account").values("user_id")
    return participants.filter(event_id=event_id).exclude(user_id__in=test_users)


def step_counts(window, participants=None):
    """DB-08 E1. Count distinct participants and actions in one window."""
    users = _report_participants(window.event_id, participants).values("user_id")
    return TutorialStepLog.objects.filter(
        event_id=window.event_id, user_id__in=users,
        occurred_at__gte=window.starts_at, occurred_at__lt=window.ends_at,
        step_code__in=[f"U{i:02d}" for i in range(1, 18)],
    ).values("step_code").annotate(reached_users=Count("user_id", distinct=True),
                                   actions=Count("pk")).order_by("step_code")


def completion_counts(event_id):
    """DB-08 E2. Pre-open completions are neither main completions nor unfinished."""
    main = OpenWindow.objects.filter(
        event_id=event_id, phase=OpenWindow.Phase.MAIN,
        starts_at__lte=OuterRef("tutorial_completed_at"), ends_at__gt=OuterRef("tutorial_completed_at"))
    done = Q(tutorial_step=Participant.TutorialStep.COMPLETED)
    return _report_participants(event_id).values("participant_role").annotate(
        completed_main=Count("pk", filter=done & Exists(main)),
        not_completed=Count("pk", filter=~done),
    ).order_by("participant_role")


def unfinished_counts(event_id):
    """DB-08 E3. Treat unfinished users as in progress until pending registrations settle."""
    return _report_participants(event_id).exclude(
        tutorial_step=Participant.TutorialStep.COMPLETED
    ).values("tutorial_step").annotate(users=Count("pk")).order_by("tutorial_step")


def plays(participant):
    return GamePlay.objects.filter(event_id=participant.event_id, user_id=participant.user_id,
                                   play_kind=GamePlay.PlayKind.TUTORIAL)


def orders(participant):
    return MarketOrder.objects.filter(user_id=participant.user_id, inventory__event_id=participant.event_id,
                                      inventory__user_id=participant.user_id,
                                      is_tutorial=True, product_code="NOTE")


def results(participant):
    """Exclude other games, post-tutorial shopping, later notes and learning sessions."""
    query = Q(request_kind__in=GAME_KINDS, play__in=plays(participant))
    query |= Q(request_kind="PURCHASE", order__in=orders(participant))
    if participant.first_note_id:
        query |= Q(request_kind__in=("NOTE_REGISTER", "TUTORIAL_REWARD"),
                   note_id=participant.first_note_id)
    elif participant.tutorial_step == "NOTE_BOUGHT":
        # A rejected registration has a request but no note.
        query |= Q(request_kind="NOTE_REGISTER", note__isnull=True)
    return PendingResult.objects.filter(query, event_id=participant.event_id,
                                        user_id=participant.user_id, notified_at=None)


def acknowledge(participant, receipts, now):
    require(isinstance(receipts, list) and 0 < len(receipts) <= 32)
    # Compare the server-issued references, never a client-supplied user or outcome.
    ids = [row.pk for row in results(participant).exclude(status="PENDING")
           if _receipt(row) in receipts]
    if ids:
        results(participant).filter(pk__in=ids, status__in=("DONE", "FAILED")).update(notified_at=now)


def _receipt(row):
    return {"kind": row.request_kind, "id": str(row.request_uuid or row.pk)}


def _notice(row):
    failed = (row.status == "FAILED"
              or (row.request_kind == "PURCHASE" and row.order.status == "REJECTED")
              or (row.request_kind == "NOTE_REGISTER" and not row.note_id))
    return {**_receipt(row), "status": "FAILED" if failed else "DONE"}


def _registration_reward(participant):
    """Only a point credit and a matching stock receipt confirm this registration."""
    points = PointLedger.objects.filter(profile_id=participant.user_id,
        request_uuid=participant.first_note_id, reason_code="TUTORIAL_NOTE_REWARD", delta=100)
    if points.exists():
        return tutorial_reward_snowballs(participant.event_id, participant.user_id, participant.first_note_id)
    return None


def project(participant, opened_at=None):
    """Called with the participant locked. Never settle, charge or advance a stage here."""
    step = participant.tutorial_step
    index = STEPS.index(step)
    rows = list(results(participant).select_related("order").order_by("wait_started_at"))
    pending = {r.request_kind for r in rows if r.status == "PENDING"}
    # The common results dialog owns previous-window receipts, including acknowledgement.
    notices = [_notice(r) for r in rows if r.status != "PENDING"
               and (opened_at is None or r.wait_started_at >= opened_at)]
    state = {"rewardPending": "TUTORIAL_REWARD" in pending}
    if index >= 3:
        # The game owns the timer, score and payout. Reconstruct only actual successes.
        play = plays(participant).defer("evidence").order_by("-started_at").first()
        if play:
            if play.measure_started_at:
                record(participant, 8, play.pk, play.measure_started_at)
            if play.status == "FINISHED" and play.result_saved_at:
                record(participant, 9, play.pk, play.ended_at or play.result_saved_at)
                if play.reward_status == "PAID" and index >= 4:
                    paid_at = PointLedger.objects.filter(
                        profile_id=participant.user_id, request_uuid=play.pk,
                        reason_code="TUTORIAL_GAME_REWARD", delta=100,
                    ).values_list("created_at", flat=True).first()
                    if paid_at:
                        record(participant, 10, play.pk, paid_at)
                        state["completedRoundId"] = str(play.pk)
                elif step == "MARKET_INTRO":
                    pending.add("GAME_REWARD")
            elif play.status == "RUNNING":
                state["runningId"] = str(play.pk)
    if index == 4 and not state.get("completedRoundId"):
        pending.add("GAME_REWARD")
    if index >= 5:
        order = orders(participant).filter(status="SUCCEEDED", unit_qty=1, price=100).order_by("decided_at").first()
        if order:
            record(participant, 14, order.pk, order.decided_at)
            state.update(purchaseId=str(order.pk), purchaseRequestId=str(order.request_uuid))
        elif index == 5:
            pending.add("PURCHASE")
    if step == "COMPLETED":
        note = WishNote.objects.filter(pk=participant.first_note_id, tree__event_id=participant.event_id,
                                       author_user_id=participant.user_id).values("pk", "request_uuid", "created_at").first()
        require(note and participant.tutorial_completed_at, "첫 등록 결과를 확인해 주세요.")
        record(participant, 17, note["pk"], note["created_at"])
        state.update(registrationId=str(note["pk"]), registrationRequestId=str(note["request_uuid"]))
        awarded = _registration_reward(participant)
        if awarded is not None and not state["rewardPending"]:
            state["rewardSnowballs"] = awarded
        else:
            state["rewardPending"] = True
            pending.add("TUTORIAL_REWARD")
    state["notices"] = [n for n in notices if n["status"] == "FAILED" or n["kind"] not in pending][:32]
    state["waiting"] = sorted(pending - {"TUTORIAL_REWARD"})
    return state
