# 크리스마스 메타버스

눈 내리는 18층 캠퍼스와 옥상을 탐험하고, 친구들과 크리스마스 숨바꼭질을 즐기는 웹 메타버스입니다.

## 포함 기능

- 크리스마스 맵·산타 NPC·접속 일러스트·층 이동 연출
- 로그인·캐릭터 이동·달리기·점프·채팅·게시판·공지·학습교실
- 옥상 썰매 대포와 상호작용하여 숨바꼭질 방 생성·입장
- 방당 최대 5명, 빈자리는 연습봇, 여러 방 동시 플레이
- 술래의 3·2·1 카운트다운 동안 숨는 팀 먼저 이동
- 계정별 플레이 점수·누적 랭크·로비 전용 티어 훈장

현재 동작에 필요한 소스와 에셋만 포함한 독립 공개본입니다. 기존 이벤트 시나리오·보상 데이터나 실제 참가자 DB·계정·게시물·학습 문제은행은 포함하지 않습니다. 학습교실을 운영하려면 직접 준비한 문제은행을 `backend/learning/management/commands/import_learning_bank.py`의 형식으로 등록하세요.

## 로컬 실행

Python, Node.js와 Docker/PostgreSQL이 필요합니다.

1. 저장소를 내려받고 루트에서 Python 가상환경을 만듭니다.

```sh
python -m venv .venv
# Windows
.venv\Scripts\python -m pip install -r backend/requirements.txt
# Linux/macOS: .venv/bin/python -m pip install -r backend/requirements.txt
```

2. `.env.example`을 `.env`로 복사하고 `POSTGRES_PASSWORD`, `DJANGO_SECRET_KEY`를 본인 설정으로 바꿉니다.

3. 새 전용 DB를 시작하고 초기 테이블을 만듭니다.

```sh
docker compose up -d db
# Windows
.venv\Scripts\python backend/manage.py migrate --noinput
# Linux/macOS: .venv/bin/python backend/manage.py migrate --noinput
```

4. Windows에서는 `run-local.cmd`, Linux/macOS에서는 가상환경에서 `python run-split.py`를 실행합니다.

5. `http://127.0.0.1:14029/`에 접속해 회원가입합니다. 옥상 썰매 대포 가까이에서 E키로 숨바꼭질 대기실에 입장할 수 있습니다.

게시판은 PostgreSQL 전용 시퀀스를 사용하므로 기본 설치는 PostgreSQL 기준입니다. 런처는 시작할 때 DB 연결만 확인하며 마이그레이션을 자동 적용하지 않습니다.

## 네트워크와 포트

| 서비스 | 기본 포트 |
| --- | --- |
| 메타버스 웹 화면 | 14029 |
| 로그인·이동 백엔드 | 14030, 루프백 바인딩 |
| 숨바꼭질 방 서버 | 14046 |
| 로컬 PostgreSQL | 25447, 루프백 바인딩 |

같은 망에서는 `http://서버PC의IPv4주소:14029/`로 접속합니다. 웹 화면·숨바꼭질 포트를 방화벽에서 허용하고 `HIDEOUT_SUBNET`을 실제 내부망 접두사로 지정하세요. 다른 포트가 필요하면 `python run-split.py --frontend-port 14529 --backend-port 14530 --hideout-port 14546`처럼 실행합니다.

공개 인터넷 운영에는 HTTPS 프록시·운영용 계정 정책을 별도로 구성해야 합니다. 현재 게임은 진행 담당 브라우저가 타격 시뮬레이션을 맡는 LAN 시안이며, 공개 경쟁 시즌용 서버 권위 타격 검증과 대규모 부하 검증을 완료한 버전은 아닙니다.

## 랭크와 데이터

술래는 발견 1명당 100점, 생존자는 생존 1초당 4점과 90초 완주 시 40점을 얻습니다. 역할별 최대 400점입니다. 서로 다른 로그인 계정 5명이 끝까지 참가한 경기만 누적 랭크에 반영하고, 봇·게스트 포함 경기와 중도 퇴장 경기는 연습으로 표시합니다.

누적 랭크는 `local-data/hideout-ranks.json`에 저장합니다. `.env`, `local-data/`, DB·로그는 Git에서 제외됩니다. 설치 시 생성하는 DB와 랭크 기록은 운영자가 별도로 백업해야 합니다.

상세 규칙은 [HIDEOUT_MULTIPLAYER.md](HIDEOUT_MULTIPLAYER.md), 실행 설정은 [CHRISTMAS_LOCAL.md](CHRISTMAS_LOCAL.md)를 참고하세요.

## 검증

```sh
node --test frontend/tests/christmas-public.test.cjs frontend/tests/gift-market.test.cjs frontend/minigames/hideout/tests/integration.test.cjs
.venv\Scripts\python backend/manage.py test campus.test_christmas_public points event_inventory gift_market --noinput
```

게임 검사는 임시 포트와 임시 파일만 사용하며 실제 참가자 DB를 읽거나 수정하지 않습니다. 공개본 최초 설치·로그인·이동·안내·게임 포탈·계정 연결·다중 플레이는 별도 검증 환경에서 확인했습니다.
