# 사내망 앱 서버 초기 설치

Ubuntu 24.04에서 Ansible이 배포 브랜치의 release.sha에 기록된 앱 버전을 설치한다. 인벤토리의 주소는 예시다. 실제 주소는 Git에서 제외된 inventory.local.yml에 넣는다.

| 호스트 | 설치 및 실행 범위 |
| --- | --- |
| service01 | Nginx, 프런트엔드, Django API와 채팅, campus_jobs, PgBouncer, 선택적 Cloudflared |
| movement01 | 이동 ASGI, Redis, PgBouncer |
| movement02 | 이동 ASGI, PgBouncer |
| game01 | Node.js 미니게임. 기존 PostgreSQL 16 및 Citus 코디네이터와 서버를 공유한다. |
| worker01, worker02 | 기존 PostgreSQL 16 및 Citus 워커. 앱 설치 대상에서 제외한다. |

## 설치 전 준비

- DB 담당자에게 앱 DB 이름, 계정, 비밀번호, 접속 포트를 받는다. DB 설치와 운영, 스키마 변경 및 마이그레이션은 DB 담당자가 수행한다.
- Django 세 호스트가 game01의 5432와 movement01의 16379에 접근할 수 있어야 한다. Redis 접근을 해당 호스트로 제한한다. 앱은 로컬 PgBouncer 127.0.0.1:16432를 통해 코디네이터에 연결한다. Redis와 PgBouncer는 별도 systemd 인스턴스로 실행한다.
- service01의 Nginx가 두 이동 서버의 14031과 게임 서버의 14046에 접근할 수 있어야 한다.
- 서비스 서버의 기존 `/etc/nginx/conf.d/christmas-movement.conf`가 `127.0.0.1:14032`에서 두 이동 서버의 14031 포트로 요청을 분배한다. 이 파일과 방화벽은 별도로 관리한다. Ansible은 `christmas.conf`에 프런트엔드와 게임 프록시만 생성하고 서비스 서버에서 각 이동 서버로 TCP 연결을 확인한다.
- Cloudflared는 선택 사항이다. service01에 공식 APT 저장소를 구성하고 토큰 파일을 지원하는 cloudflared 패키지를 준비한다. 토큰이 비어 있으면 터널 작업을 건너뛰며 기존 터널은 중지하지 않는다. 외부 호스트명과 터널 라우팅은 별도 설정한다. 터널의 웹 원본을 http://127.0.0.1:14029 로 지정한다. 공개 호스트와 CSRF 허용 주소는 christmas_domain에서 가져온다. 게임의 14046 포트와 HTTP Origin 처리는 별도 확인한다.

## WSL에서 실행

~~~bash
cd /mnt/c/metaverse/infra/ansible
cp -n inventory.example.yml inventory.local.yml
nano inventory.local.yml
vault="$HOME/christmas-deploy/secrets/vault.local.yml"
mkdir -p "$(dirname "$vault")"
if test -f "$vault"; then
  ansible-vault edit "$vault"
else
  ansible-vault create "$vault"
fi
~~~

vault.example.yml을 참고한다. 기존 키 3개와 실제 앱 DB 이름, 사용자, 비밀번호, 포트를 유지한다. DB 이름과 계정은 영문자 또는 밑줄로 시작하고 영숫자와 밑줄만 허용한다. christmas_postgres_host와 christmas_redis_url은 삭제한다. 주소는 인벤토리에서 가져온다. christmas_redis_password에는 openssl rand -hex 32로 한 번 생성한 64자리 값을 따옴표로 감싸 넣는다. christmas_cloudflared_token은 관리형 터널을 사용할 때만 채운다.

~~~bash
ansible -i inventory.local.yml christmas -m ping
ansible-playbook -i inventory.local.yml bootstrap.yml --syntax-check
ansible-playbook -i inventory.local.yml bootstrap.yml -e "@$vault" --ask-vault-pass -K
~~~

-K는 서버 sudo 비밀번호를 요청한다. 서버마다 다르면 암호화한 호스트별 become 변수를 사용한다. 앱 서버는 PgBouncer를 통해 앱 계정으로 접속해 `SELECT 1` 응답만 확인한다. 테이블 준비 여부는 배포 전에 DB 담당자와 확인한다.

## 기존 서비스의 공개 도메인 갱신

기존 Nginx에 루프백 리스너와 HTTPS 전달 설정이 있을 때 다음 명령으로 앱 환경 파일의 허용 호스트와 CSRF 주소만 갱신한다. 값이 바뀌면 서비스와 연결된 프런트엔드 및 작업 프로세스를 재시작하고 회원가입 화면의 HTTP 응답을 검사한다.

~~~bash
ansible-playbook -i inventory.local.yml bootstrap.yml --limit service01 --tags web_domain -K
~~~

## 배포 확인

service01의 http://<서비스 IP>:14029/health/ 응답과 로그인, 이동 동기화, 게임 입장을 확인한다. 앱 코드는 /srv/christmas, 환경 파일은 /etc/christmas, 게임 데이터는 /var/lib/christmas에 둔다. 초기 설치 후 WSL의 ~/christmas-deploy/deploy.sh를 실행한다. 서비스 재시작 시 프런트엔드와 백그라운드 작업도 재시작된다. 이동 서버는 아래 순차 배포기로 분리한다. 기존 배포기의 이동 서버 체크아웃과 단일 서비스 재시작 단계는 제거한다.

## Movement 서버별 Rolling 배포

서버 한 대당 Daphne 3개를 고정 포트로 운영한다. 기존 워커가 모두 종료된 다음 같은 포트에서 새 버전을 시작한다. 배포 중에는 남은 서버 한 대가 전체 신규 접속을 처리하므로 단일 서버 용량을 먼저 확인한다.

| 단계 | movement01 | movement02 |
| --- | --- | --- |
| 평상시 | 워커 3개 | 워커 3개 |
| 첫 서버 교체 | 새 연결을 두 번째 서버에 전달하고 기존 연결이 끝나면 3개 교체 | 신규 연결 처리 |
| 첫 서버 복귀 | 준비 상태와 로컬 경로 확인 | 기존 연결 유지 |
| 두 번째 서버 교체 | 신규 연결 처리 | 외부 리스너를 잠시 내리고 기존 연결이 끝나면 3개 교체 |
| 완료 | 워커 3개 | 워커 3개 |

### 전제 조건

- 두 대의 호스트 이름은 movement01과 movement02다. service01의 Nginx는 두 서버의 TCP 14031에 접속할 수 있어야 한다. 이동 WebSocket 업그레이드 요청은 연결 오류와 시간 초과 시 다른 서버로 재시도해야 한다. WireGuard 진입점은 movement01에 있고 movement02를 백업으로 사용한다.
- movement02는 service01과 movement01에서 오는 TCP 14031만 허용한다. 운영자가 관리하는 방화벽에 이 단방향 허용 규칙을 유지한다. 반대 방향 포트를 열 필요는 없다. 배포기는 방화벽을 수정하지 않는다.
- 최초 단일 프로세스 설치에서 옮길 때는 연결이 없는 시간에 시작한다. 이전 그룹 방식에서 옮길 때는 기존에 사용하지 않는 워커가 모두 정지돼 있어야 한다. 전환은 현재 연결을 보존하며 이전 앱 소스는 디스크 복구용으로만 남긴다.
- 한 대의 신뢰된 배포 PC에서만 실행한다. [Windows 배포 담당자 안내](DEPLOY-PC.md)에 따라 기존 WSL 스크립트의 Movement 재시작을 제외한다. 웹과 게임은 기존 배포 담당자가 관리한다. 초기 설치용 bootstrap.yml은 관리 중인 Movement 노드를 건너뛴다. 공용 Python 환경, Redis, PgBouncer와 DB는 별도로 관리한다.

### 실행과 장애 처리

```bash
bash infra/ansible/deploy-movement.sh -i infra/ansible/inventory.local.yml -K
```

- CI가 승인한 deploy 브랜치의 release.sha가 dev 이력에 있는지 확인한 뒤 backend를 한 번 묶어 배포한다. 자동 실행은 최신 dev와 일치할 때만 진행한다. 공용 환경의 requirements.txt와 설치 대상이 다르면 중단한다.
- Ansible은 `serial: 1`과 `any_errors_fatal: true`를 사용한다. 게이트웨이에서 다른 서버에 도달하는지 확인하고, 해당 서버의 내부 준비 상태를 점검한다. 현재 노드의 기존 WebSocket은 Nginx가 유지한다. 기본 300초 안에 종료되지 않으면 기존 경로를 복원하고 배포를 중단한다.
- 각 노드의 포트 14201–14203에서 PostgreSQL 조회와 Redis PING이 모두 통과한 후 외부 연결을 받는다. 127.0.0.1:14033의 `/_ready`는 실행 SHA와 워커 포트를, `/_mode`는 신규 연결 처리 상태를 반환한다. `forward`는 다른 호스트로 전달, `offline`은 외부 접수 중단, `local`은 현재 노드 처리를 뜻한다.
- 새 앱 기동 실패 시 해당 노드에서 이전 소스로 워커 3개를 복구한다. 이미 교체를 완료한 다른 노드는 유지한다. 원인을 해결하고 재실행하면 완료된 노드는 건너뛴다. 외부에서 강제 종료된 뒤 복구되지 않는 노드는 운영자가 확인할 때까지 자동 배포를 보류한다.
- 같은 SHA를 명시적으로 재기동할 때만 `-e movement_recycle=true`를 사용한다. 배포기 자체는 담당자가 검토한 뒤 별도로 갱신한다.

### 검증

```bash
python3 infra/ansible/tests/test_rollout.py
ansible-playbook -i infra/ansible/inventory.example.yml --syntax-check infra/ansible/movement.yml
# Linux에서 nginx와 Daphne가 있는 환경으로 실행한다. localhost 임시 포트만 사용한다.
python3 infra/ansible/tests/test_handoff.py
# 각 Movement 호스트에서 확인한다.
systemctl list-units 'christmas-motion*'
curl -fsS http://127.0.0.1:14033/_mode
curl -fsS http://127.0.0.1:14033/_ready
```

통합 시험은 독립 에코 앱으로 기존 WebSocket과 새 연결을 확인한다. 운영 인수 시험은 로그인한 두 브라우저에서 캠퍼스에 입장해 이동 동기화와 재접속을 확인한다.

Windows와 WSL을 사용하는 팀원은 [배포 PC 설정과 장애 대응](DEPLOY-PC.md)을 따른다.
