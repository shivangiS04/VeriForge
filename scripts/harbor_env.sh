# Source this file before running the Harbor factory:   . scripts/harbor_env.sh
#
# * puts a working docker client first on PATH (Homebrew), ahead of stale symlinks left
#   by an uninstalled Docker Desktop;
# * uses a private Docker client config under .work/ so a stale credential helper or
#   context in ~/.docker/config.json cannot break image pulls (your ~/.docker is untouched);
# * points Docker at Colima's socket when Colima is the running engine.
if [ -d /opt/homebrew/bin ]; then
    export PATH="/opt/homebrew/bin:$PATH"
fi
if [ -z "${DOCKER_CONFIG:-}" ]; then
    export DOCKER_CONFIG="$(pwd)/.work/docker-config"
    mkdir -p "$DOCKER_CONFIG"
    if [ ! -f "$DOCKER_CONFIG/config.json" ]; then
        printf '{\n  "cliPluginsExtraDirs": ["/opt/homebrew/lib/docker/cli-plugins"]\n}\n' \
            > "$DOCKER_CONFIG/config.json"
    fi
fi
if [ -z "${DOCKER_HOST:-}" ] && [ -S "$HOME/.colima/default/docker.sock" ]; then
    export DOCKER_HOST="unix://$HOME/.colima/default/docker.sock"
fi
export VERIFORGE_HARBOR_BIN="${VERIFORGE_HARBOR_BIN:-$(pwd)/.venv-harbor/bin/harbor}"
