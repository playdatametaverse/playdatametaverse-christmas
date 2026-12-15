# 크리스마스 로컬 실행

저장소 루트의 `.venv`에 프로젝트 의존성을 설치하고 루트 `.env`로 PostgreSQL DB 연결을 준비한 다음 `run-local.cmd`를 실행합니다. 다른 Python 환경을 사용할 때는 `CAMPUS_PYTHON_PATH`로 실행 파일을 지정합니다. Linux에서는 프로젝트 Python 환경에서 `python run-split.py`를 실행합니다.

| 서비스 | 기본 포트 |
| --- | --- |
| 캠퍼스 프런트엔드 | 14029 |
| 로그인·이동 백엔드 | 14030 (루프백 바인딩) |
| 숨바꼭질 | 14046 |

로그인과 이동을 같은 백엔드에 연결하며 숨바꼭질도 함께 시작·종료합니다. 실행 시 DB 연결을 먼저 확인하고 마이그레이션은 자동 실행하지 않습니다. 검토한 마이그레이션만 별도로 `python run-split.py --migrate`로 적용하세요.

기존 로컬 PostgreSQL Docker 컨테이너도 시작해야 한다면 `CAMPUS_DB_CONTAINER`에 해당 이름을 지정하세요. Docker Desktop은 미리 실행해야 합니다. DB 생성·초기화·계정 삭제는 수행하지 않습니다.

같은 망의 참가자는 `http://서버PC의IPv4주소:14029/`로 접속합니다. 서버 방화벽에서 14029와 14046을 허용하고, `HIDEOUT_SUBNET`을 실제 참가자 내부망 접두사로 설정하세요(기본값 `192.168.0.`). HTTPS 공개 서비스는 별도 프록시·TLS 구성이 필요하며 이 PR은 로컬 HTTP/LAN 실행을 대상으로 합니다.

옥상 계단 근처의 썰매 대포에서 E키 → 방 목록 → 방 생성/입장. 로그인한 계정 ID로 랭크를 기록하며 게스트·봇 포함 경기는 연습입니다. 게임 규칙은 [HIDEOUT_MULTIPLAYER.md](HIDEOUT_MULTIPLAYER.md)를 확인하세요.

누적 랭크 파일과 개인 데이터는 `local-data/`에 보관하며 Git에서 제외합니다. Windows 전용 경로·컨테이너 이름·로컬 계정·DB·로그는 배포 파일에 포함하지 않습니다.

## 검증

```sh
node --test frontend/minigames/hideout/tests/integration.test.cjs
node --test frontend/tests/christmas-public.test.cjs
python backend/manage.py test campus.test_christmas_public --noinput
```

Node 통합 검사는 임시 포트·임시 저장소·테스트용 인증 키만 사용하며 서비스 DB를 읽거나 바꾸지 않습니다.
