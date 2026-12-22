# Ansible로 사내망 서버 초기 설치

Ubuntu 24.04 앱 서버 세 대에 `deploy/release.sha`의 앱 커밋을 설치한다. 컨테이너 없이 systemd와 Nginx를 사용하며, DB와 Redis에는 기존 접속 주소를 입력한다. CI와 배포 감지 스크립트는 별도로 실행한다.

| 인벤토리 그룹 | 설치되는 구성 |
| --- | --- |
| `service` | Django 서비스 ASGI, Django 프런트 ASGI, Nginx |
| `movement` | 공용 Redis를 사용하는 Django 이동 ASGI 두 대 |
| `game` | `movement02`에 함께 실행하는 Node.js 숨바꼭질 방 서버 |

앱 저장소는 `/srv/christmas`, Django 환경 파일은 `/etc/christmas/app.env`, 게임 환경 파일은 `/etc/christmas/game.env`, 영구 데이터는 `/var/lib/christmas`에 둔다. `christmas-service.service`를 재시작하면 프런트엔드도 함께 재시작하고 정적 파일을 다시 수집한다. 이동과 게임의 유닛은 각각 `christmas-movement.service`, `christmas-game.service`다. `movement02`에서 이동 유닛을 재시작하면 게임 유닛도 함께 재시작한다. 기존 `deploy.sh`는 서비스 서버 한 대와 이동 서버 두 대를 대상으로 하고, `movement02`에서는 게임 유닛 상태도 함께 확인한다.

## WSL 실행

프로젝트가 Windows의 `C:\metaverse`에 있다면 Ubuntu WSL에서 다음을 실행한다.

```bash
cd /mnt/c/metaverse/infra/ansible
cp -n inventory.example.yml inventory.local.yml
nano inventory.local.yml
ansible-vault create vault.local.yml
```

`inventory.local.yml`에서 예시 IP를 실제 세 서버 주소로 교체한다. `game` 그룹에는 `movement` 그룹의 `movement02`를 같은 이름으로 지정한다. Vault 편집 화면에는 `vault.example.yml`의 변수 이름을 참고해 PostgreSQL 쓰기 주소와 DB 이름, 사용자, 비밀번호, 공용 Redis URL 및 서비스 시크릿을 입력한다. Django 시크릿은 서비스와 이동 노드에 동일하게, 숨바꼭질 시크릿은 서비스와 `movement02`의 게임 환경 파일에 동일하게 적용된다. 두 로컬 파일은 Git에서 제외된다.

```bash
ansible -i inventory.local.yml christmas -m ping
ansible-playbook -i inventory.local.yml bootstrap.yml --syntax-check
ansible-playbook -i inventory.local.yml bootstrap.yml -e @vault.local.yml --ask-vault-pass -K
```

`-K`는 서버의 sudo 비밀번호를 묻는다. 서버마다 sudo 비밀번호가 다르면 Vault의 호스트별 변수로 제공하거나, 해당 계정에 맞는 초기 관리자 실행 경로를 준비한다. 플레이북은 이후 배포 계정에 해당 앱 유닛의 `systemctl restart`만 비밀번호 없이 실행할 수 있도록 설정한다.

기본 실행은 PostgreSQL 스키마 확인까지만 한다. 신규 DB에 검토한 Django 마이그레이션을 적용해야 한다면 마지막 명령에 `-e christmas_apply_migrations=true`를 추가한다. 마이그레이션은 서비스 노드에서 한 번만 실행된다.

## 첫 설치 확인

- `http://<서비스 서버 주소>:14029/health/`로 프런트엔드 응답을 확인하고 로그인 화면의 정적 파일이 로딩되는지 확인한다.
- 계정으로 로그인한 뒤 서로 다른 브라우저에서 이동 상태가 공유되는지 확인한다.
- 같은 주소의 게임 포트 `14046`은 Nginx가 `movement02`의 게임 서비스로 전달한다. 캠퍼스 웹에서 게임 입장과 방 생성까지 확인한다.
- 서버를 초기 설치한 뒤에 기존 `deploy.sh`를 실행하거나 주기 실행을 켠다. 이후 파이썬 의존성 또는 DB 스키마가 변경된 릴리스에는 초기 설치 플레이북으로 변경을 적용하거나 별도의 업데이트 절차를 먼저 수행한다.

이 구성은 사내망 HTTP용이다. 외부에서 접속할 구성에는 HTTPS 종단과 게임 서버의 Origin 처리, 네트워크 접근 정책을 별도로 맞춘다.
