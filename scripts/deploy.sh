#!/bin/zsh
# Deploy main through CI, from any computer: the build comes from GitHub, not from this machine,
# and CI commits the quotes added on the site. Needs the GitHub CLI (gh auth login).
CINFO="\033[0;36m"
CWARN="\033[0;33m"
CERROR="\033[0;31m"
RESET="\033[0m"

git fetch -q origin main || { echo -e "${CERROR}Error: cannot reach GitHub${RESET}"; exit 1; }
if [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ]; then
    echo -e "${CWARN}Warning: this checkout is not origin/main. CI deploys origin/main: unpushed commits won't ship.${RESET}"
fi

echo -e "${CINFO}- Starting the deploy of origin/main...${RESET}"
before=$(gh run list --workflow main.yml --limit 1 --json databaseId --jq '.[0].databaseId // 0')
gh workflow run main.yml --ref main || exit 1
for _ in {1..30}; do  # the new run takes a few seconds to show up
    run=$(gh run list --workflow main.yml --event workflow_dispatch --limit 1 --json databaseId --jq '.[0].databaseId // 0')
    [ "$run" -gt "$before" ] && break
    sleep 2
done
[ "$run" -gt "$before" ] || { echo -e "${CERROR}Error: the run did not start, see the Actions tab${RESET}"; exit 1; }
gh run watch "$run" --exit-status
