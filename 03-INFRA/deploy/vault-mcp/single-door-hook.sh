# nexgen: allow reason="body of a Git pre-receive hook, run by Git on the server beside the post-receive one"
# single-door-hook.sh -- the single write door of a memory space's repository. Not run by itself:
# provision-vault-repo.sh writes the hook as a shebang, BARE, BRANCH and ALLOWS, then this file.
# shellcheck shell=bash disable=SC2154
if [ -n "$(find "$BARE/nexgen-allow-push" -mmin -15 2>/dev/null)" ]; then
  echo "nexgen: push accepted through the owner's emergency door" >&2
  exit 0
fi
outside=""
# True when every ref is the branch moving forward and nothing outside $ALLOWS changes, neither in
# the result nor in any commit on the way (a merge is judged by the result).
only_allowed_folder() {
  local old new ref result commits seen=1
  [ -n "$ALLOWS" ] || return 1
  while read -r old new ref; do
    [ "$ref" = "refs/heads/$BRANCH" ] || return 1
    git merge-base --is-ancestor "$old" "$new" 2>/dev/null || return 1
    result="$(git -c core.quotePath=false diff --no-renames --name-only "$old" "$new")" || return 1
    commits="$(git -c core.quotePath=false log --no-merges --no-renames --name-only --format= "$old..$new")" || return 1
    outside="$(printf '%s\n%s\n' "$result" "$commits" | grep -v -e '^$' -e "^$ALLOWS" | sort -u || true)"
    [ -z "$outside" ] || return 1
    seen=0
  done
  return $seen
}
only_allowed_folder && exit 0
echo "nexgen: push refused. Notes are written through the vault server, never pushed." >&2
if [ -n "$ALLOWS" ]; then
  echo "nexgen: a push is accepted only when it moves $BRANCH forward and changes files under $ALLOWS alone." >&2
fi
if [ -n "$outside" ]; then
  echo "nexgen: files outside it (first 10):" >&2
  printf '%s\n' "$outside" | head -n 10 | sed 's/^/nexgen:   /' >&2
fi
echo "nexgen: first alignment of a computer that holds notes the server does not have yet:" >&2
echo "nexgen:   1. on the server: touch $BARE/nexgen-allow-push" >&2
echo "nexgen:   2. on that computer, within 15 minutes: nexgen vault push" >&2
echo "nexgen:   3. on the server: rm $BARE/nexgen-allow-push" >&2
exit 1
