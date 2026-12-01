#!/usr/bin/env bash

set -Eeuo pipefail

image="${1:?Usage: k3s_deploy.sh testsonar21/mcp:<commit-sha>}"

if [[ ! "$image" =~ ^testsonar21/mcp:[0-9a-f]{40,64}$ ]]; then
    echo "ERROR: Expected a commit-SHA image from testsonar21/mcp."
    exit 1
fi

export KUBECONFIG=/home/deploy/.kube/config
namespace="mcp-system"
deployment="mcp-server"

if [[ ! -r "$KUBECONFIG" ]]; then
    echo "ERROR: Kubeconfig is not readable: $KUBECONFIG"
    exit 1
fi

containers="$(kubectl get deployment "$deployment" \
    --namespace "$namespace" \
    --output 'jsonpath={.spec.template.spec.containers[*].name}')"
read -r -a container_names <<< "$containers"

if [[ "${#container_names[@]}" -ne 1 ]]; then
    echo "ERROR: Expected one container in $deployment; found ${#container_names[@]}."
    exit 1
fi

kubectl set image "deployment/$deployment" \
    "${container_names[0]}=$image" \
    --namespace "$namespace"

kubectl rollout status "deployment/$deployment" \
    --namespace "$namespace" \
    --timeout=180s
