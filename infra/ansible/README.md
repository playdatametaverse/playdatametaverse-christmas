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

service01의 http://<서비스 IP>:14029/health/ 응답과 로그인, 이동 동기화, 게임 입장을 확인한다. 앱 코드는 /srv/christmas, 환경 파일은 /etc/christmas, 게임 데이터는 /var/lib/christmas에 둔다. 초기 설치 후 WSL의 ~/christmas-deploy/deploy.sh를 실행한다. 서비스 재시작 시 프런트엔드와 백그라운드 작업도 재시작된다. 이동 두 대와 게임은 각각 독립적으로 재시작된다. 의존성이나 환경 변수가 바뀌면 Ansible을 다시 적용한다.
