#!/bin/sh
# Fail if tracked files contain likely secrets, key files or personal home paths.
# A pattern screen, not a guarantee. Prints file names and line numbers, never the match.
set -eu
cd "$(git rev-parse --show-toplevel)"
status=0
report() {
  echo "screen: $1" >&2
  echo "$2" | cut -d: -f1,2 >&2
  status=1
}
secrets='-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,}|sk-(ant|proj)-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}|xox[abprs]-[A-Za-z0-9-]{10,}'
if found=$(git grep -InE -e "$secrets" -- .); then report "possible credential" "$found"; fi
# Placeholder accounts used by tests and examples are allowed.
if found=$(git grep -InE -e '/(home|Users)/[a-z][a-z0-9_-]+/' -- . |
  grep -vE '/(home|Users)/(user|u|me|someone|example|runner)/'); then
  report "personal home path" "$found"
fi
if found=$(git ls-files | grep -E '(^|/)(\.env(\..*)?|.*\.(pem|key|p12)|id_(rsa|ed25519))$' |
  grep -v '\.env\.example$'); then
  report "sensitive file name" "$found"
fi
[ "$status" = 0 ] && echo "screen: clean"
exit "$status"
