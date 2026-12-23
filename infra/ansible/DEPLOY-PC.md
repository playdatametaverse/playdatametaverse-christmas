# 팀원 PC에서 Movement 자동 배포하기

Windows PC와 WSL2 Ubuntu 24.04를 사용하는 배포 담당자 한 명이 설정한다. GitHub에 운영망 접근 권한을 부여하지 않는다. 이 문서의 자동 배포 대상은 Movement 두 대다. 웹과 게임 배포는 팀의 기존 절차를 유지한다.

```text
dev 대상 PR → CI 6개 검사
dev 병합 또는 직접 push → 6개 재검사 → deploy 브랜치의 release.sha 갱신
팀원 PC가 매분 조회 → movement01 전환·검증 → movement02 전환·검증 → applied.sha 기록
```

GitHub의 CD 단계 성공은 배포 요청 발행을 뜻한다. 두 노드의 배포 완료 여부는 PC의 적용 SHA와 로그에서 확인한다. PC가 절전 상태이거나 운영망에 연결되지 않은 동안 배포는 지연된다. 재개 시 최신 승인본을 사용한다.

## 1. 시작 전 확인

- dev에 이 배포기가 병합된 후 진행한다. 기존 배포 PC와 WSL 스크립트에서 Movement 체크아웃과 단일 프로세스 재시작을 먼저 제외한다. 같은 역할의 자동 배포기를 여러 곳에서 실행하지 않는다.
- 사내망 또는 승인된 VPN에서 service01, movement01, movement02의 SSH에 접근할 수 있어야 한다. 운영 담당자에게 호스트 주소, 사용자 이름, SSH 호스트 키 지문을 받는다. 개인 키를 공유하지 않고 배포 담당자 본인의 공개 키를 세 서버에 등록한다.
- service01은 게이트웨이에서의 접근 검사만 수행한다. Movement 두 계정은 Ansible의 sudo 권한이 필요하다. GitHub에서 dev와 deploy의 쓰기 권한을 신뢰할 수 있는 담당자에게 제한한다.
- PowerShell에서 `wsl -l -v`로 배포판 이름을 확인한다. 설치가 필요하면 관리자 PowerShell에서 `wsl --install -d Ubuntu-24.04`를 실행하고 초기 사용자 설정을 마친다.

기존에 설치한 배포기를 갱신할 때는 먼저 예약 작업을 중지하고 진행 중인 작업이 끝났는지 확인한다. 아래 명령으로 변경 내용을 검토하고 이번 PR이 병합된 dev 커밋을 지정해 전용 체크아웃을 갱신한다. 새로 설치할 때는 이 단계를 건너뛴다.

```bash
cd ~/christmas-cd
git status --short
git fetch origin dev
git diff HEAD origin/dev -- infra/ansible
# 작업 트리가 깨끗하고 변경을 검토한 경우에만 실행한다.
git merge --ff-only origin/dev
```

movement01에서 movement02의 TCP 14031로 연결할 수 있어야 한다. 두 서버에 각각 3개 워커가 유지되고 배포 중 한 대씩 정지·교체한다. 절차와 네트워크 조건은 [서버별 Rolling 배포](README.md#movement-서버별-rolling-배포)를 확인한다.

## 2. Ubuntu에서 전용 체크아웃과 접속 정보 준비

이하 Linux 명령은 배포 담당자의 WSL 계정에서 실행한다. 코드는 검토한 버전으로 유지한다. 실행할 때는 앱 스냅샷만 가져오고 배포기 자체를 자동으로 바꾸지 않는다.

```bash
sudo apt-get update
sudo apt-get install -y git openssh-client python3 ansible-core openssl
umask 077
git clone --branch dev https://github.com/playdatametaverse/playdatametaverse-christmas.git ~/christmas-cd
cd ~/christmas-cd
cfg="$HOME/.config/christmas-movement"
mkdir -p "$cfg/host_vars"
chmod 700 "$cfg" "$cfg/host_vars"
cp -n infra/ansible/inventory.example.yml "$cfg/hosts.yml"
nano "$cfg/hosts.yml"
```

예시 주소를 실제 주소로 바꾼다. service 그룹에는 service01, movement 그룹에는 movement01과 movement02만 둔다. 나머지 그룹은 이 배포에서 사용하지 않는다. 각 호스트의 ansible_user를 실제 SSH 계정으로 맞춘다. 별도 키 파일은 ansible_ssh_private_key_file에 WSL의 절대 경로로 지정한다.

호스트마다 `ssh 계정@호스트`로 접속해 지문을 대조한 뒤 등록한다. Windows 작업 스케줄러에서도 비대화식 SSH 인증이 가능해야 한다. 키나 암호를 Git 디렉터리에 저장하지 않는다.

```bash
ansible -i "$cfg/hosts.yml" 'service:movement' -m ping --ssh-common-args='-o BatchMode=yes -o StrictHostKeyChecking=yes'
```

## 3. 호스트별 sudo 인증을 로컬에 설정

팀의 비밀 관리 도구가 있으면 그 도구에서 Vault 암호를 출력하는 실행 파일을 `$cfg/vault-key`에 둔다. 아래는 전용 PC에서 파일로 관리하는 경우다. 동일 계정이 키와 암호문 모두를 읽을 수 있으므로 PC 접근을 제한한다. 기존 키를 덮어쓰지 않는다.

```bash
umask 077
test -e "$cfg/vault-key" || openssl rand -base64 32 > "$cfg/vault-key"
chmod 600 "$cfg/vault-key"
export ANSIBLE_VAULT_PASSWORD_FILE="$cfg/vault-key"
EDITOR=nano ansible-vault create "$cfg/host_vars/movement01.yml"
EDITOR=nano ansible-vault create "$cfg/host_vars/movement02.yml"
```

각 편집기에서 `ansible_become_password`를 키로 하고 해당 서버의 sudo 암호를 YAML 문자열로 입력한다. 저장 후 수정할 때는 같은 파일에 `ansible-vault edit`을 사용한다. 채팅과 명령줄 인수에 비밀번호를 쓰지 않는다.

```bash
ansible -i "$cfg/hosts.yml" movement -b -m command -a 'id -u'
bash infra/ansible/deploy-movement.sh -i "$cfg/hosts.yml" --syntax-check
```

두 호스트에서 모두 0이 반환되고 구문 검사가 성공해야 한다.

## 4. 최초 실행과 Windows 작업 스케줄러

아래 명령은 실제 배포를 실행한다. 먼저 담당자 간에 배포 시점을 맞춘다.

```bash
cd ~/christmas-cd
bash infra/ansible/deploy-movement.sh --on-change
state="$HOME/.local/state/christmas-movement"
tail -40 "$state/deploy.log"
git show origin/deploy:release.sha
cat "$state/applied.sha"
echo "$HOME"
```

두 SHA가 같고 양쪽의 실패 건수가 0인지 확인한다. dev에 새 커밋이 생겨 CI가 끝나지 않았으면 적용을 기다린다. 이후 Windows 작업 스케줄러에서 현재 WSL 사용자의 계정으로 다음 작업을 하나 등록한다.

| 항목 | 설정 |
| --- | --- |
| 이름 | Christmas Movement CD |
| 트리거 | 사용자 로그온 시 시작, 매 1분마다 무기한 반복 |
| 프로그램 | `C:\Windows\System32\wsl.exe` |
| 인수 | `-d Ubuntu-24.04 --exec /bin/bash /home/USER/christmas-cd/infra/ansible/deploy-movement.sh --on-change` |
| 중복 실행 | 이미 실행 중이면 새 인스턴스 시작 안 함 |

배포판 이름과 `/home/USER`를 앞에서 확인한 값으로 바꾼다. 등록 전에 Windows PowerShell에서 아래 명령으로 작업 스케줄러가 사용할 경로와 인증을 시험한다. 두 번째 명령은 승인된 새 버전이 있으면 실제로 배포한다.

```powershell
wsl.exe -l -v
wsl.exe -d Ubuntu-24.04 --exec /bin/bash /home/USER/christmas-cd/infra/ansible/deploy-movement.sh --on-change
$LASTEXITCODE
```

종료 코드가 0이어도 적용된 버전은 applied.sha로 확인한다. SYSTEM 계정으로 실행하면 해당 사용자의 WSL과 SSH 설정을 찾지 못할 수 있다. 로그온 후 작업을 수동으로 한 번 실행하고 마지막 실행 결과와 로그를 확인한다.

## 5. 실패와 복구

1. `tail -60 ~/.local/state/christmas-movement/deploy.log`로 실패 호스트를 확인한다. 실패하면 완료 SHA를 쓰지 않는다. 다음 주기에는 같은 SHA를 다시 시도한다. 원인 확인이 필요할 때는 예약 작업을 일시 중지한다.
2. 워커 준비 실패 시 해당 서버에서 이전 버전을 재기동한다. 기존 연결이 300초 이상 남으면 해당 서버의 교체를 보류하고 신규 연결 접수를 복원한다. 다음 서버로 넘어가지 않는다.
3. 각 서버에서 `systemctl list-units 'christmas-motion*'`와 `curl -fsS http://127.0.0.1:14033/_ready`를 확인한다. 정상 상태는 서버별 프록시 1개와 고정 포트 14201–14203의 워커 3개다. `curl -fsS http://127.0.0.1:14033/_mode`의 정상 응답은 `local`이다.
4. 이미 적용된 버전의 기능 오류는 dev에서 해당 커밋을 되돌리고 CI를 다시 통과시켜 복구한다. DB 마이그레이션과 공용 Python 환경 변경은 자동화 대상에서 제외한다.

문제 해결 후 같은 명령으로 재시도한다. 로그 보관과 PC 절전 설정을 관리하고, 배포기 코드 변경은 검토 후 전용 체크아웃에 반영한다. [WSL 명령](https://learn.microsoft.com/en-us/windows/wsl/basic-commands), [Windows 반복 작업](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-create), [Ansible Vault](https://docs.ansible.com/ansible/latest/vault_guide/vault_using_encrypted_content.html)에서 설정을 확인할 수 있다.
