"""Check the integration provider and required game assets before startup."""
from importlib import import_module
from pathlib import Path
import sys

import django
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def main():
    django.setup()
    from .tutorial_runtime import view_config
    config = view_config()
    if not config:
        raise ImproperlyConfigured("튜토리얼 실행 모드를 지정해 주세요.")
    if settings.CHRISTMAS_TUTORIAL_PROVIDER == "campus.tutorial_db":
        if not settings.CHRISTMAS_EVENT_UUID:
            raise ImproperlyConfigured("CHRISTMAS_EVENT_UUID에 기존 시즌 UUID를 지정해 주세요.")
        gateway = settings.CHRISTMAS_TUTORIAL_GATEWAY
        try:
            module = import_module(gateway) if gateway else None
        except ImportError as exc:
            raise ImproperlyConfigured(f"튜토리얼 팀 서비스 모듈을 불러올 수 없습니다. {exc}") from exc
        missing = []
        if not callable(getattr(module, "game", None)):
            from . import tutorial_game
            owner = "튜토리얼" if settings.CHRISTMAS_TUTORIAL_SETTLE else "외부 정산 대기"
            print(f"01 게임 · {tutorial_game.__name__} / 완주 보상 · {owner}", flush=True)
        if not settings.WISH_TREE_GATEWAY:
            missing.append("tree (WISH_TREE_ENABLED=1)")
        if missing:
            print("미연결 서비스 · " + ", ".join(missing), flush=True)
    dist = settings.BASE_DIR.parent / "frontend" / "dist"
    files = ["winter-fixtures.js", "arcade.js", "tutorial.js", "tutorial.css",
             "gift-market.js", "wish-entry.js", "wish-tree.js", "point-wallet.js", "snowfight.js", "event-closing.js",
             config["gameScript"], config["gameCss"]]
    if config["gameScript"] == "tutorial-arcade.js":
        files.extend("arcade/" + name for name in ("index.html", "round.js", "games.js", "effects.js", "play.js", "style.css"))
        files.append("winter-progress.js")
    for name in files:
        if name and not (dist / name).is_file():
            raise ImproperlyConfigured(f"튜토리얼 파일 누락 · {name}")
    print(f"Tutorial {config['mode']} · 설정 및 화면 파일 확인 완료 (DB 접속 제외)", flush=True)


if __name__ == "__main__":
    try:
        main()
    except ImproperlyConfigured as exc:
        sys.exit(str(exc))
