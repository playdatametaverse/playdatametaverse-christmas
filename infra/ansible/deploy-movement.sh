#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
# Keep the lock in this shell until both hosts finish.
exec 9>"$(git rev-parse --git-common-dir)/movement-deploy.lock"
python3 -c 'import fcntl; fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)' || {
  echo "다른 Movement 배포가 실행 중입니다." >&2
  exit 1
}
watch=false
state="$HOME/.local/state/christmas-movement"
if [[ $# == 1 && "$1" == --on-change ]]; then
  watch=true
  config="$HOME/.config/christmas-movement"
  mkdir -p "$state"
  export GIT_TERMINAL_PROMPT=0
  export ANSIBLE_VAULT_PASSWORD_FILE="$config/vault-key"
  export ANSIBLE_HOST_KEY_CHECKING=True
  export ANSIBLE_HOST_PATTERN_MISMATCH=error ANSIBLE_INVENTORY_UNPARSED_FAILED=True
  export ANSIBLE_SSH_COMMON_ARGS="-o BatchMode=yes -o StrictHostKeyChecking=yes -o ForwardAgent=no"
  set -- -i "$config/hosts.yml"
  exec >>"$state/deploy.log" 2>&1
  trap 'echo "$(date -u) 배포 실패"; exit 1' ERR
fi
git fetch --quiet origin +refs/heads/deploy:refs/remotes/origin/deploy +refs/heads/dev:refs/remotes/origin/dev
sha=$(git show origin/deploy:release.sha)
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] && git merge-base --is-ancestor "$sha" origin/dev || {
  echo "배포 대상이 dev 이력에 없습니다." >&2
  exit 1
}
if "$watch"; then
  if [[ -f "$state/applied.sha" && $(cat "$state/applied.sha") == "$sha" ]]; then exit 0; fi
  # Do not install an older approval while another dev check is in flight.
  if [[ "$sha" != "$(git rev-parse origin/dev)" ]]; then exit 0; fi
fi
echo "$(date -u) Movement $sha"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
git archive --format=tar "$sha:backend" > "$work/backend.tar"
ansible-playbook infra/ansible/movement.yml "$@" \
  -e "movement_sha=$sha" -e "movement_archive=$work/backend.tar"
if "$watch"; then
  printf '%s\n' "$sha" > "$state/applied.tmp"
  mv "$state/applied.tmp" "$state/applied.sha"
  echo "$(date -u) 배포 완료 $sha"
fi
