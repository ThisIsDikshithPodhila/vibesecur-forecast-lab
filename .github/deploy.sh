#!/usr/bin/env bash
set -euo pipefail
[[ "$AZURE_CONTAINER_APP" == vibesecur-forecast-lab && "$AZURE_RESOURCE_GROUP" == rg-vs-lab-forecast ]]
[[ "$LAB_IMAGE" =~ ^${AZURE_REGISTRY}(-[a-z0-9]+)?\.azurecr\.io/${AZURE_CONTAINER_APP}@sha256:[a-f0-9]{64}$ ]]
arm="https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP/providers/Microsoft.App/containerApps/$AZURE_CONTAINER_APP"
version=2024-03-01
app_url="$arm?api-version=$version"
suffix="r${GITHUB_SHA:0:10}-$GITHUB_RUN_ID"
revision="$AZURE_CONTAINER_APP--$suffix"
[[ ${#revision} -le 63 ]]
app=$(az rest --method get --url "$app_url")
host=$(jq -er '
  .properties | select(.configuration.activeRevisionsMode == "Single" and
    .configuration.ingress.external == true and .configuration.ingress.targetPort == 8090 and .configuration.ingress.allowInsecure != true and
    (.template.containers | length) == 1 and (.template.scale.minReplicas >= 1)) |
  .configuration.ingress.fqdn' <<< "$app")
[[ "$host" == "$AZURE_CONTAINER_APP".* && "$host" =~ ^[a-z0-9-]+(\.[a-z0-9-]+){1,5}\.azurecontainerapps\.io$ ]]
origin="https://$host"
container=$(jq -er '.properties.template.containers[0].name' <<< "$app")
body=$(jq -ce --arg image "$LAB_IMAGE" --arg suffix "$suffix" '
  {properties:{template:.properties.template}} |
  .properties.template.revisionSuffix = $suffix |
  .properties.template.containers[0].image = $image' <<< "$app")
repo="repos/$GITHUB_REPOSITORY"
log_url="https://github.com/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"
[[ "$(gh api "$repo/commits/main" --jq .sha)" == "$GITHUB_SHA" ]]
# Actions may return an explicit null app. In that case require its exact bot.
actions_response() {
  jq -ce '
    (.creator | .id == 41898282 and .type == "Bot" and .login == "github-actions[bot]") as $bot |
    select(if .performed_via_github_app == null then has("performed_via_github_app") and $bot
           else .performed_via_github_app.id == 15368 and ((has("creator") | not) or $bot)
           end)'
}

created=$(jq -nc --arg ref "$GITHUB_SHA" '{
  ref:$ref, environment:"lab", auto_merge:false, required_contexts:[],
  production_environment:false, transient_environment:false
}' | gh api "$repo/deployments" --method POST --input -)
deployment=$(actions_response <<< "$created" | jq -er --arg sha "$GITHUB_SHA" '
  select(.sha == $sha and .environment == "lab" and .production_environment == false) | .id')
[[ "$deployment" =~ ^[1-9][0-9]*$ ]]

publish_status() {
  jq -nc --arg state "$1" --arg origin "$origin" --arg log "$log_url" \
    '{state:$state,environment_url:$origin,log_url:$log}' |
    gh api "$repo/deployments/$deployment/statuses" --method POST --input - |
    actions_response | jq -e --arg state "$1" '.state == $state' >/dev/null
}
publish_status in_progress
trap 'publish_status failure || true' EXIT
az rest --method patch --url "$app_url" --body "$body" --output none

app_ready() {
  az rest --method get --url "$app_url" | jq -e \
    --arg revision "$revision" --arg image "$LAB_IMAGE" --arg host "$host" --arg name "$container" '
    .properties | .configuration.ingress as $ingress |
    .provisioningState == "Succeeded" and .configuration.activeRevisionsMode == "Single" and
    .latestRevisionName == $revision and .latestReadyRevisionName == $revision and
    $ingress.external == true and $ingress.fqdn == $host and $ingress.targetPort == 8090 and
    $ingress.allowInsecure != true and ($ingress.traffic|length) == 1 and
    ($ingress.traffic[0] | .weight == 100 and
      (.latestRevision == true or .revisionName == $revision) and
      ((.revisionName // "") == "" or .revisionName == $revision)) and
    (.template.containers | length) == 1 and .template.containers[0].image == $image and
    .template.containers[0].name == $name' > /dev/null
}
revision_ready() {
  az rest --method get --url "$arm/revisions/$revision?api-version=$version" | jq -e \
    --arg image "$LAB_IMAGE" --arg name "$container" '
    .properties | .active == true and .trafficWeight == 100 and .replicas >= 1 and
    .provisioningState == "Provisioned" and .healthState == "Healthy" and
    (.runningState == "Running" or .runningState == "RunningAtMaxScale") and
    (.template.containers | length) == 1 and .template.containers[0].image == $image and
    .template.containers[0].name == $name' > /dev/null
}
forecast_ready() {
  local response="$RUNNER_TEMP/forecast.json" code
  code=$(curl --silent --show-error --fail --max-time 10 --max-filesize 65536 \
    --output "$response" --write-out '%{http_code}' "$origin/forecast") || return 1
  [[ "$code" == 200 ]] && jq -es '
    length == 1 and (.[0] | type == "object" and
      keys == ["criticalForecast","regularForecast"] and all(.[]; type == "number"))
  ' "$response" >/dev/null
}
for _ in {1..54}; do
  if app_ready && revision_ready && forecast_ready && app_ready; then
    [[ "$(gh api "$repo/commits/main" --jq .sha)" == "$GITHUB_SHA" ]]
    trap - EXIT
    publish_status success
    exit 0
  fi
  sleep 10
done
echo "The expected healthy serving revision could not be confirmed" >&2
exit 1
