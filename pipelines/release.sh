#!/bin/sh
# Release a model version by committing it to git. ArgoCD does the rest.
# Usage: release.sh VERSION "REASON". Needs REPO and a deploy key at /ssh/key,
# or a full git address at /ssh/url. BRANCH defaults to main.
set -eu
version="$1"
case "$version" in ''|*[!0-9]*) echo "not a version: $version" >&2; exit 1;; esac
branch="$(cat /ssh/branch 2>/dev/null || echo main)"
if [ -f /ssh/url ]; then REPO="$(cat /ssh/url)"; else cp /ssh/key /tmp/key && chmod 600 /tmp/key; fi
export GIT_SSH_COMMAND="ssh -i /tmp/key -o IdentitiesOnly=yes -o UserKnownHostsFile=/ssh/known_hosts"
for attempt in 1 2 3; do
  rm -rf /tmp/repo && git clone -q --depth 1 -b "$branch" "$REPO" /tmp/repo && cd /tmp/repo
  file=clusters/local/triage/model-version.env
  if [ "$(cat $file)" = "MODEL_VERSION=$version" ]; then echo "already at $version"; exit 0; fi
  echo "MODEL_VERSION=$version" > $file
  git -c user.name=ml-platform-bot -c user.email=bot@ml-platform.invalid \
    commit -qam "Release triage model v$version" -m "$2"
  if git push -q origin "HEAD:$branch"; then echo "released v$version"; exit 0; fi
  cd /; sleep 5   # someone else pushed first: start again from the new state
done
exit 1
