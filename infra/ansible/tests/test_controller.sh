#!/usr/bin/env bash
# Offline controller test. A fake Ansible command never contacts a host.
set -euo pipefail
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
export HOME="$root/home" PATH="$root/bin:$PATH"
mkdir -p "$HOME" "$root/bin" "$root/app/infra/ansible"
cp "$(dirname "$0")/../deploy-movement.sh" "$root/app/infra/ansible/"
cat > "$root/bin/ansible-playbook" <<'FAKE'
#!/bin/bash
echo called >> "$HOME/calls"
exit "$RESULT"
FAKE
chmod +x "$root/bin/ansible-playbook"
export GIT_AUTHOR_NAME=CI GIT_COMMITTER_NAME=CI
export GIT_AUTHOR_EMAIL=ci@example.invalid GIT_COMMITTER_EMAIL=ci@example.invalid
git init -q -b dev "$root/source"
cd "$root/source"
mkdir backend
echo one >backend/version
git add backend
git commit -qm one
sha=$(git rev-parse HEAD)
git switch -qc deploy
echo "$sha" >release.sha
git add release.sha
git commit -qm approve
git switch -q dev
git clone -q "$root/source" "$root/checkout"
cd "$root/checkout"
mkdir -p infra/ansible
cp "$root/app/infra/ansible/deploy-movement.sh" infra/ansible/
script=infra/ansible/deploy-movement.sh
state="$HOME/.local/state/christmas-movement/applied.sha"
if RESULT=1 bash "$script" --on-change; then exit 1; fi
test ! -e "$state"
RESULT=0 bash "$script" --on-change
test "$(cat "$state")" = "$sha"
RESULT=0 bash "$script" --on-change
test "$(wc -l < "$HOME/calls")" -eq 2
git -C "$root/source" switch -q deploy
echo invalid > "$root/source/release.sha"
git -C "$root/source" commit -qam invalid
if RESULT=0 bash "$script" --on-change; then exit 1; fi
test "$(cat "$state")" = "$sha"
echo "실패 후 재시도, 중복 실행 방지, 잘못된 승인 SHA 거부 통과"
