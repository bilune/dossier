#!/usr/bin/env bash
# pre-push hook: main only changes through merged pull requests. The single
# exception is the first push that creates main on the remote.
set -euo pipefail

zero="0000000000000000000000000000000000000000"
while read -r _local_ref _local_sha remote_ref remote_sha; do
  if [[ "$remote_ref" == "refs/heads/main" && "$remote_sha" != "$zero" ]]; then
    echo "error: pushing to main is not allowed; open a pull request with make pr" >&2
    exit 1
  fi
done
