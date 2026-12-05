#!/usr/bin/env bash
# Each program of Nous is a folder of this repo; rrotor deploys a commit whose root is one program. This makes that
# commit for each program named (all of them by default) with `git subtree split`, pushes it as a tag
# deploy/<program>/<sha>, and prints the repo and commit to hand to rrotor (program_deploy, or POST /v1/programs).
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
programs=("$@")
[ ${#programs[@]} -eq 0 ] && programs=(nous_discover nous_evaluate nous_voice nous_interact nous_construct nous_loop nous_app)
for p in "${programs[@]}"; do
  sha=$(git subtree split -q --prefix "programs/$p" HEAD)
  tag="deploy/$p/${sha:0:12}"
  git tag -f "$tag" "$sha" >/dev/null
  git push -q -f origin "refs/tags/$tag"
  echo "$p glyphh-ai/nous $sha"
done
