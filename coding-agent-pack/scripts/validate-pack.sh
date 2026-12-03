#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PACK_ROOT=$(cd -- "$SCRIPT_DIR/.." && pwd)
CATALOG="$PACK_ROOT/catalog"

failures=0
check() {
  if "$@"; then
    printf '✅ %s\n' "$*"
  else
    printf '❌ %s\n' "$*"
    failures=$((failures + 1))
  fi
}

check test -d "$CATALOG/core/agents"
check test -d "$CATALOG/core/skills"
check test -d "$CATALOG/adapters/copilot"
check test -d "$CATALOG/adapters/claude"
check test -d "$CATALOG/adapters/pi"
check test -d "$CATALOG/archived"
check test -f "$CATALOG/adapters/pi/APPEND_SYSTEM.md"
check grep -Fq 'When I write "kyas"(short for - keep your answer short) in my prompt Keep answers concise—usually to maximum 30 words. Give only the detail needed to answer; expand when I ask or when it’s necessary for accuracy.' "$CATALOG/adapters/pi/APPEND_SYSTEM.md"
check grep -Fq 'When I write "kyas"(short for - keep your answer short) in my prompt Keep answers concise—usually to maximum 30 words. Give only the detail needed to answer; expand when I ask or when it’s necessary for accuracy.' "$CATALOG/adapters/claude/CLAUDE.md"
check grep -Fq 'When I write "kyas"(short for - keep your answer short) in my prompt Keep answers concise—usually to maximum 30 words. Give only the detail needed to answer; expand when I ask or when it’s necessary for accuracy.' "$CATALOG/adapters/copilot/copilot-instructions.md"
check grep -Fq 'copy_file "$CATALOG/adapters/pi/APPEND_SYSTEM.md" "$DEST/APPEND_SYSTEM.md"' "$SCRIPT_DIR/install-pack.sh"
check test -x "$SCRIPT_DIR/install-pack.sh"
check bash -n "$SCRIPT_DIR/install-pack.sh"
check test -x "$CATALOG/core/skills/feature-planning/plan-spec/scripts/validate_plan.py"
check python3 -c 'import ast, pathlib, sys; ast.parse(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))' "$CATALOG/core/skills/feature-planning/plan-spec/scripts/validate_plan.py"
check test -x "$SCRIPT_DIR/sync-pi-models.py"
check python3 -c 'import ast, pathlib, sys; ast.parse(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))' "$SCRIPT_DIR/sync-pi-models.py"
check env PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s "$PACK_ROOT/tests"
check test -x "$SCRIPT_DIR/pi-config.py"
check python3 -c 'import ast, pathlib, sys; ast.parse(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))' "$SCRIPT_DIR/pi-config.py"
check test -f "$CATALOG/adapters/pi/packages.txt"

pi_catalog_provider() {
  python3 "$SCRIPT_DIR/pi-config.py" list-models "$CATALOG/adapters/pi/models.json" \
    | awk -F '\t' -v provider="$1" '$1 == provider { found = 1 } END { exit !found }'
}
check pi_catalog_provider lmstudio
check pi_catalog_provider omlx

while IFS= read -r -d '' file; do
  check grep -q '^---[[:space:]]*$' "$file"
  check grep -q '^name:' "$file"
  check grep -q '^description:' "$file"
done < <(find "$CATALOG/core/agents" -maxdepth 1 -type f -name '*.md' -print0)

while IFS= read -r -d '' file; do
  check grep -q '^---[[:space:]]*$' "$file"
  check grep -q '^name:' "$file"
  check grep -q '^description:' "$file"
done < <(find "$CATALOG/core/skills" -type f -name 'SKILL.md' -print0)

# Skills may bundle scripts: they must be executable and syntactically valid.
while IFS= read -r -d '' file; do
  check test -x "$file"
  case "$file" in
    *.sh) check bash -n "$file" ;;
    *.py) check python3 -c 'import ast, pathlib, sys; ast.parse(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))' "$file" ;;
  esac
done < <(find "$CATALOG/core/skills" -path '*/scripts/*' -type f \( -name '*.sh' -o -name '*.py' -o -name '*.mjs' \) -print0)

if rg -n -i '(/Users/|app-wizard|seal-module-opcua-client|Onboarding_Wizard_Semantic_Release|pipelines/Semantic_Release)' \
  "$CATALOG/core" >/dev/null; then
  printf '❌ core content contains project-specific paths or pipeline names\n'
  failures=$((failures + 1))
else
  printf '✅ core content contains no known project-specific paths\n'
fi

if find "$CATALOG/core" -type f \( -name '*opcua*' -o -name '*protocol*' \) | grep -q .; then
  printf '❌ project-specific OPCUA/protocol content is present in core\n'
  failures=$((failures + 1))
else
  printf '✅ project-specific OPCUA/protocol content is archived\n'
fi

if [ "$failures" -gt 0 ]; then
  printf '\nValidation failed with %d issue(s).\n' "$failures" >&2
  exit 1
fi

printf '\nPack validation passed.\n'
