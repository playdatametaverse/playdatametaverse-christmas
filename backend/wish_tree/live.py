"""신고 화면의 변경 신호만 전달한다. 쪽지와 신고 정보는 권한 검사 후 다시 조회한다."""
from django.db import connection, transaction

from .domain import Problem, require


def _channel(tree):
    return "wish_desk_" + tree.hex


def notify(tree):
    if connection.vendor != "postgresql":
        return

    def publish():
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_notify(%s, '')", [_channel(tree)])

    # 발행 실패로 이미 저장된 신고를 실패로 응답하지 않는다. 다음 구독에서 누락을 확인한다.
    transaction.on_commit(publish, robust=True)


def wait_for_change(tree, since):
    require(connection.vendor == "postgresql", "TEMPORARY_FAILURE")
    import psycopg
    from psycopg import sql

    # LISTEN은 세션에 남으므로 Django 풀의 연결과 분리한다.
    # nginx/프런트가 응답을 버퍼링하므로 스트림 대신 한 번의 알림에 한 번 응답한다.
    try:
        with psycopg.connect(**connection.get_connection_params(), autocommit=True) as listener:
            listener.execute(sql.SQL("LISTEN {}").format(sql.Identifier(_channel(tree.ctx.tree))))
            # 구독을 먼저 확정해야 마지막 조회와 대기 사이의 변경도 놓치지 않는다.
            if tree.revision() != since:
                return
            if not connection.in_atomic_block:
                connection.close()
            next(listener.notifies(timeout=6), None)
    except psycopg.Error as exc:
        raise Problem("TEMPORARY_FAILURE") from exc
