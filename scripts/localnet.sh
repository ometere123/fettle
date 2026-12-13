#!/usr/bin/env bash
set -euo pipefail

readonly container_name="fettle-localnet"
readonly image_default="ghcr.io/raofoundation/subtensor-localnet@sha256:6199daa887c28a3fcbc6524ba4e34a714ab9c0c9e181d1da90eca97c2f27cd9e"
image="${FETTLE_LOCALNET_IMAGE:-$image_default}"
fast_blocks="${FETTLE_LOCALNET_FAST_BLOCKS:-false}"
volume="${FETTLE_LOCALNET_VOLUME:-fettle-slowlocalnet-data}"
[[ "$fast_blocks" == true || "$fast_blocks" == false ]] || { echo "FETTLE_LOCALNET_FAST_BLOCKS must be true or false" >&2; exit 2; }
[[ "$volume" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo "FETTLE_LOCALNET_VOLUME must be a Docker volume name" >&2; exit 2; }
if [[ "$fast_blocks" == true ]]; then
  image_args=(True --no-purge)
  expected_cmd='["True","--no-purge"]'
else
  image_args=(False --no-purge)
  expected_cmd='["False","--no-purge"]'
fi

owned_container() {
  docker inspect "$container_name" >/dev/null 2>&1 || return 1
  [[ "$(docker inspect "$container_name" --format '{{ index .Config.Labels "org.fettle.managed" }}')" == "true" ]]
}

case "${1:-status}" in
  start)
    [[ "$image" == ghcr.io/raofoundation/subtensor-localnet@sha256:* ]] || { echo "FETTLE_LOCALNET_IMAGE must be an official RaoFoundation localnet pinned by digest" >&2; exit 2; }
    if docker inspect "$container_name" >/dev/null 2>&1; then
      owned_container || { echo "Container name is in use by a container not labeled as Fettle-managed" >&2; exit 2; }
      existing_image="$(docker inspect "$container_name" --format '{{.Config.Image}}')"
      [[ "$existing_image" == "$image" ]] || { echo "Refusing to start managed container with image $existing_image; expected $image" >&2; exit 2; }
      existing_cmd="$(docker inspect "$container_name" --format '{{json .Config.Cmd}}')"
      [[ "$existing_cmd" == "$expected_cmd" ]] || { echo "Runtime mode mismatch (container=$existing_cmd requested=$expected_cmd). Use '$0 reset' to remove this Fettle local chain and create a fresh genesis." >&2; exit 2; }
      existing_volume="$(docker inspect "$container_name" --format '{{range .Mounts}}{{if eq .Destination "/tmp"}}{{.Name}}{{end}}{{end}}')"
      [[ "$existing_volume" == "$volume" ]] || { echo "Data volume mismatch (container=$existing_volume requested=$volume). Refusing to reuse or reset a different local chain." >&2; exit 2; }
      existing_state="$(docker inspect "$container_name" --format '{{.State.Status}}')"
      if [[ "$existing_state" != running ]]; then
        docker start "$container_name" >/dev/null
      fi
    else
      docker run --detach --name "$container_name" \
        --label org.fettle.managed=true \
        --label org.fettle.purpose=localnet \
        --publish 127.0.0.1:9944:9944 \
        --volume "$volume:/tmp" \
        "$image" "${image_args[@]}" >/dev/null
    fi
    for attempt in $(seq 1 90); do
      if curl --silent --show-error --fail --max-time 2 \
        --header 'content-type: application/json' \
        --data '{"id":1,"jsonrpc":"2.0","method":"system_health","params":[]}' \
        http://127.0.0.1:9944 >/dev/null 2>&1; then
        echo "Localnet RPC is responding at ws://127.0.0.1:9944; chain identity still needs verification."
        exit 0
      fi
      sleep 2
    done
    echo "Localnet did not become RPC-ready within 180 seconds. Inspect: docker logs $container_name" >&2
    exit 3
    ;;
  status)
    if ! owned_container; then echo "Localnet not running as an Fettle-managed container."; exit 3; fi
    docker inspect "$container_name" --format 'state={{.State.Status}} image={{.Config.Image}} command={{json .Config.Cmd}} volume={{range .Mounts}}{{if eq .Destination "/tmp"}}{{.Name}}{{end}}{{end}}'
    ;;
  stop)
    if ! owned_container; then echo "Refusing to stop an unmanaged or missing container." >&2; exit 3; fi
    existing_volume="$(docker inspect "$container_name" --format '{{range .Mounts}}{{if eq .Destination "/tmp"}}{{.Name}}{{end}}{{end}}')"
    [[ "$existing_volume" == "$volume" ]] || { echo "Refusing to stop a different localnet volume (container=$existing_volume requested=$volume)." >&2; exit 3; }
    docker stop "$container_name"
    ;;
  reset)
    if ! owned_container; then echo "Refusing to reset an unmanaged or missing container." >&2; exit 3; fi
    existing_volume="$(docker inspect "$container_name" --format '{{range .Mounts}}{{if eq .Destination "/tmp"}}{{.Name}}{{end}}{{end}}')"
    [[ "$existing_volume" == "$volume" ]] || { echo "Refusing to reset a different localnet volume (container=$existing_volume requested=$volume)." >&2; exit 3; }
    echo "This permanently removes only Fettle's localnet container and chain volume. Type 'reset' to continue:"
    read -r confirmation
    [[ "$confirmation" == reset ]] || { echo "Reset cancelled."; exit 0; }
    docker stop "$container_name" >/dev/null 2>&1 || true
    docker rm "$container_name" >/dev/null
    docker volume rm "$volume" >/dev/null 2>&1 || true
    echo "Fettle localnet chain state removed. Run scripts/localnet.sh start to create a fresh chain."
    ;;
  *) echo "Usage: $0 {start|status|stop|reset}" >&2; exit 2 ;;
esac
