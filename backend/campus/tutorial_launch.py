"""Check the integration provider and required game assets before startup."""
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
    dist = settings.BASE_DIR.parent / "frontend" / "dist"
    files = ["winter-fixtures.js", "arcade.js", "tutorial.js", "tutorial.css",
             config["gameScript"], config["gameCss"]]
    if config["gameScript"] == "tutorial-arcade.js":
        files.extend("arcade/" + name for name in ("index.html", "games.js", "effects.js", "play.js", "style.css"))
        files.append("winter-progress.js")
    for name in files:
        if name and not (dist / name).is_file():
            raise ImproperlyConfigured(f"튜토리얼 파일 누락 · {name}")
    print(f"Tutorial {config['mode']} · configuration OK", flush=True)


if __name__ == "__main__":
    try:
        main()
    except ImproperlyConfigured as exc:
        sys.exit(str(exc))
