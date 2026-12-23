#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="${REPO_ROOT}/.work/mealie"
VERSION="v3.32.0"
DEPLOY_HOME=false
SSH_HOST="${MEALIE_SSH_HOST:-home}"
REMOTE_BUILD_DIR="~/containers/mealie/.density-build"

usage() {
  cat <<'EOF'
Usage: ./build-local.sh [version] [--deploy-home]

Build the density-patched Mealie frontend and Docker image locally (or on ssh home).

Arguments:
  version         Upstream Mealie tag to patch and build (default: v3.32.0)
  --deploy-home   Copy compiled SPA + Dockerfile.density to ssh home and build
                  mealie:<version>-density there instead of locally
  -h, --help      Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --deploy-home)
      DEPLOY_HOME=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    -*)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
    *)
      VERSION="$1"
      shift
      ;;
  esac
done

IMAGE_TAG="mealie:${VERSION}-density"

echo "==> Preparing upstream Mealie (${VERSION}) in ${WORK_DIR}"
mkdir -p "$(dirname "${WORK_DIR}")"
if [[ -d "${WORK_DIR}/.git" ]]; then
  git -C "${WORK_DIR}" fetch --depth 1 origin "refs/tags/${VERSION}:refs/tags/${VERSION}"
  git -C "${WORK_DIR}" checkout --force "tags/${VERSION}"
  git -C "${WORK_DIR}" reset --hard "tags/${VERSION}"
  git -C "${WORK_DIR}" clean -fd
else
  git clone --depth 1 --branch "${VERSION}" \
    https://github.com/mealie-recipes/mealie.git "${WORK_DIR}"
fi

echo "==> Applying density-conversion.patch"
git -C "${WORK_DIR}" apply --check "${REPO_ROOT}/density-conversion.patch"
git -C "${WORK_DIR}" apply "${REPO_ROOT}/density-conversion.patch"

echo "==> Installing frontend dependencies and running unit tests"
(
  cd "${WORK_DIR}/frontend"
  pnpm install --frozen-lockfile
  pnpm nuxt prepare
  pnpm test:ci \
    app/composables/recipes/__tests__/use-unit-conversion.test.ts \
    app/components/Domain/Recipe/RecipePage/RecipePage.test.ts
  echo "==> Generating Nuxt SPA bundle"
  NUXT_TELEMETRY_DISABLED=1 pnpm generate
)

if [[ "${DEPLOY_HOME}" == "true" ]]; then
  echo "==> Copying compiled SPA and Dockerfile.density to ${SSH_HOST}:${REMOTE_BUILD_DIR}"
  ssh "${SSH_HOST}" "rm -rf ${REMOTE_BUILD_DIR} && mkdir -p ${REMOTE_BUILD_DIR}/frontend/.output"
  tar -C "${WORK_DIR}/frontend/.output" -cf - public \
    | ssh "${SSH_HOST}" "tar -C ${REMOTE_BUILD_DIR}/frontend/.output -xf -"
  scp -q "${REPO_ROOT}/Dockerfile.density" "${SSH_HOST}:${REMOTE_BUILD_DIR}/Dockerfile.density"

  echo "==> Building ${IMAGE_TAG} on ${SSH_HOST}"
  ssh "${SSH_HOST}" "cd ${REMOTE_BUILD_DIR} && docker build --build-arg MEALIE_VERSION=${VERSION} -f Dockerfile.density -t ${IMAGE_TAG} ."

  echo ""
  echo "Built ${IMAGE_TAG} on ${SSH_HOST}."
  echo "To activate it, update image: in ~/containers/mealie/docker-compose.yml and run:"
  echo "  ssh ${SSH_HOST} 'cd ~/containers/mealie && docker compose up -d mealie'"
else
  if command -v docker >/dev/null 2>&1; then
    echo "==> Building ${IMAGE_TAG} locally"
    docker build \
      --build-arg "MEALIE_VERSION=${VERSION}" \
      -f "${REPO_ROOT}/Dockerfile.density" \
      -t "${IMAGE_TAG}" \
      "${WORK_DIR}"
    echo ""
    echo "Built ${IMAGE_TAG} locally."
  else
    echo ""
    echo "Frontend SPA generated at ${WORK_DIR}/frontend/.output/public."
    echo "Docker is not installed locally; rerun with --deploy-home to build on ${SSH_HOST}."
  fi
fi
