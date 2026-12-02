#!/bin/bash
# Server side of the deploy. Installed once on the server as ~/bin/receive-release, and
# used as the forced command of the CI deploy key (see README, "Deployment"). Deploys only come
# from CI; by hand, use it to list releases and roll back:
#
#   inbox             print the quotes inbox (JSON), so CI can commit the quotes added on the site
#   release <name>    read a .tar.gz of dist/ + flask_app/ on stdin, switch the site to it, and drop
#                     from the inbox the quotes now live (CI committed them to git just before)
#   rollback [name]   switch back to the previous release (or to <name>)
#   list              list the releases, the live one marked with *
#   setup             move the site to the layout below (done by the first release too; idempotent)
#
# Layout, under $ROOT:
#   releases/<name>/{dist,flask_app}   one folder per release, the last $KEEP are kept
#   current -> releases/<name>         switched atomically
#   dist -> current/dist, flask_app -> current/flask_app   so Caddy and the service need no change
#   quotes_inbox.json                  shared by all releases, written by Flask
#   .deploys                           history of switches, the last line is live
#   .update                            rewritten on each switch: the watcher restarts the service
#   .deploy.lock                       one release or rollback at a time (CI, or a rollback by hand)
set -euo pipefail

ROOT=${DEPLOY_ROOT:-/var/www/thomasdargent}
RELEASES=$ROOT/releases
INBOX=$ROOT/quotes_inbox.json
KEEP=5

die() { echo "receive-release: $*" >&2; exit 1; }

valid_name() { [[ $1 =~ ^[A-Za-z0-9._-]+$ && $1 != .* ]] || die "bad release name: '$1'"; }

live() { basename "$(readlink "$ROOT/current")"; }

switch_to() {
    ln -sfn "releases/$1" "$ROOT/current.tmp"
    mv -Tf "$ROOT/current.tmp" "$ROOT/current"  # rename is atomic: no moment without a site
    echo "$1" >> "$ROOT/.deploys"
    echo "Last update: $(date +%F-%T) ($1)" > "$ROOT/.update"
    echo "Live: $1"
}

cleanup() {
    local current old
    current=$(live)
    # Newest first; never delete the live release
    ls -1t "$RELEASES" | { grep -vxF "$current" || true; } | tail -n +"$KEEP" | while read -r old; do
        rm -rf "${RELEASES:?}/$old"
    done
}

# One-time switch to the layout above. The site in place, if any, becomes the release "initial":
# it stays live, through the new symlinks. Safe to run again: it only does what is missing.
setup() {
    local d
    mkdir -p "$RELEASES"
    if [[ ! -L $ROOT/current && ( -e $ROOT/dist || -e $ROOT/flask_app ) ]]; then
        for d in dist flask_app; do
            [[ -d $ROOT/$d && ! -L $ROOT/$d ]] || die "$ROOT/$d: expected a folder (site not deployed the old way?)"
        done
        mkdir "$RELEASES/initial"
        mv "$ROOT/dist" "$ROOT/flask_app" "$RELEASES/initial/"
        ln -s releases/initial "$ROOT/current"
        echo initial >> "$ROOT/.deploys"
        echo "Existing site moved to releases/initial"
    fi
    for d in dist flask_app; do
        [[ -L $ROOT/$d ]] || ln -s "current/$d" "$ROOT/$d"
    done
}

release() {
    local name=$1 dir incoming
    valid_name "$name"
    setup
    dir=$RELEASES/$name
    incoming=$(mktemp -d "$RELEASES/.incoming.XXXXXX")
    trap "rm -rf '$incoming'" EXIT  # expanded now: $incoming is local

    tar -xzf - -C "$incoming"
    [[ -f $incoming/dist/backend/data/quotes.json && -f $incoming/flask_app/wsgi.py ]] \
        || die "archive must hold dist/ and flask_app/"
    if [[ -e $dir ]]; then
        echo "Release $name already on the server, reusing it"
    else
        chmod 775 "$incoming"  # mktemp gives 700
        mv "$incoming" "$dir"
    fi

    switch_to "$name"

    # Quotes of the inbox now in the live quotes.json are dropped from the inbox. Only after the
    # switch, so a quote is always served by one or the other. CI commits them to git before this.
    if ! (cd "$dir" && python3 -m flask_app.quote_store prune "$INBOX" "$dir/dist/backend/data/quotes.json"); then
        echo "Warning: failed to prune the quote inbox (quotes stay duplicated until next deploy)" >&2
    fi

    cleanup
}

rollback() {
    local target=${1:-}
    if [[ -z $target ]]; then
        target=$({ grep -vxF "$(live)" "$ROOT/.deploys" || true; } | tail -n 1)
        [[ -n $target ]] || die "no previous release in .deploys"
    fi
    valid_name "$target"
    [[ -d $RELEASES/$target ]] || die "no release $target"
    switch_to "$target"
}

# Through the forced command, the client's command is in SSH_ORIGINAL_COMMAND;
# run by hand, it is in the arguments.
if [[ -n ${SSH_ORIGINAL_COMMAND:-} ]]; then
    read -r -a args <<< "$SSH_ORIGINAL_COMMAND"
    set -- "${args[@]}"
fi

lock() {
    exec 9> "$ROOT/.deploy.lock"
    flock -w 300 9 || die "another deploy has held the lock for 5 minutes"
}

case "${1:-}" in
    inbox)    if [[ -f $INBOX ]]; then cat "$INBOX"; else echo "[]"; fi ;;
    release)  [[ $# -eq 2 ]] || die "usage: release <name>"; lock; release "$2" ;;
    rollback) [[ $# -le 2 ]] || die "usage: rollback [name]"; lock; rollback "${2:-}" ;;
    setup)    lock; setup; echo "Ready, live: $(readlink "$ROOT/current" || echo none yet)" ;;
    list)     current=$(live); ls -1t "$RELEASES" | sed "s/^$current\$/* &/" ;;
    *)        die "usage: inbox | release <name> | rollback [name] | list | setup" ;;
esac
