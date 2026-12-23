#!/usr/bin/env bash
set -euo pipefail
[[ "$AZURE_REGISTRY" =~ ^[a-z0-9]{5,50}$ ]]
[[ "$GITHUB_SHA" =~ ^[0-9a-f]{40}$ ]]
repo="https://github.com/$GITHUB_REPOSITORY"
host=$(az acr show --name "$AZURE_REGISTRY" --resource-group "$AZURE_RESOURCE_GROUP" --query loginServer -o tsv)
[[ "$host" =~ ^${AZURE_REGISTRY}(-[a-z0-9]+)?\.azurecr\.io$ ]]
az acr login --name "$AZURE_REGISTRY" --resource-group "$AZURE_RESOURCE_GROUP"
image="$host/${GITHUB_REPOSITORY##*/}"
metadata="$RUNNER_TEMP/metadata.json"
docker buildx build --platform linux/amd64 --network=none --push \
  --tag "$image:$GITHUB_SHA" --label "org.opencontainers.image.revision=$GITHUB_SHA" \
  --provenance=mode=max --metadata-file "$metadata" "$repo.git#$GITHUB_SHA"
[[ $(wc -c < "$metadata") -le 1048576 ]]
digest=$(jq -er --arg repo "$repo" --arg sha "$GITHUB_SHA" '
  def same_source: .uri | split("#")[0] | ltrimstr("git+") | rtrimstr(".git") | . == $repo;
  .["buildx.build.provenance"] as $proof |
  select($proof.invocation.configSource | same_source and .digest.sha1 == $sha) |
  [$proof.materials[] | select(same_source)] as $materials |
  select(($materials | length) > 0 and all($materials[]; .digest.sha1 == $sha)) |
  .["containerimage.digest"] | select(test("^sha256:[0-9a-f]{64}$"))
' "$metadata")
printf 'LAB_IMAGE=%s@%s\n' "$image" "$digest" >> "$GITHUB_ENV"
