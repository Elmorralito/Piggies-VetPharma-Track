{{- define "piggies.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "piggies.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- include "piggies.name" . -}}
{{- end -}}
{{- end -}}

{{- define "piggies.labels" -}}
app.kubernetes.io/name: {{ include "piggies.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end -}}

{{/*
Pod-level hardening shared by app pods (backend, frontend, workers).
Renders nothing when neither automountServiceAccountToken nor podSecurityContext is set,
so lab/public renders stay byte-for-byte unchanged.
*/}}
{{- define "piggies.podSecurity" -}}
{{- if kindIs "bool" .Values.automountServiceAccountToken }}
automountServiceAccountToken: {{ .Values.automountServiceAccountToken }}
{{- end }}
{{- with .Values.podSecurityContext }}
securityContext:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end -}}

{{/* Container-level hardening shared by app containers. */}}
{{- define "piggies.containerSecurity" -}}
{{- with .Values.containerSecurityContext }}
securityContext:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end -}}

{{/*
DATABASE_URL composed from the in-cluster Postgres Secret (JSON list of env vars).
Only non-empty when postgres.enabled. Kubernetes expands $(DB_*) from earlier entries,
so the password is never copied into a second Secret.
*/}}
{{- define "piggies.dbEnv" -}}
{{- $items := list -}}
{{- if .Values.postgres.enabled -}}
{{- $secret := .Values.postgres.existingSecret -}}
{{- $items = append $items (dict "name" "DB_USER" "valueFrom" (dict "secretKeyRef" (dict "name" $secret "key" "POSTGRES_USER"))) -}}
{{- $items = append $items (dict "name" "DB_PASSWORD" "valueFrom" (dict "secretKeyRef" (dict "name" $secret "key" "POSTGRES_PASSWORD"))) -}}
{{- $items = append $items (dict "name" "DB_NAME" "valueFrom" (dict "secretKeyRef" (dict "name" $secret "key" "POSTGRES_DB"))) -}}
{{- $url := printf "postgresql+psycopg://$(DB_USER):$(DB_PASSWORD)@%s-postgres:5432/$(DB_NAME)" (include "piggies.fullname" .) -}}
{{- $items = append $items (dict "name" "DATABASE_URL" "value" $url) -}}
{{- end -}}
{{- toJson $items -}}
{{- end -}}

{{/*
Env list for backend-image workloads: DB (if in-cluster), REDIS_URL (if in-cluster Redis),
then user env. Chart-injected REDIS_URL / DATABASE_URL win over same-named user env.
Call with: (dict "root" $ "extra" .Values.<component>.env); add "noRedis" true to skip REDIS_URL
(migrate Job). Renders YAML list items, or nothing.
*/}}
{{- define "piggies.appEnv" -}}
{{- $root := .root -}}
{{- $items := fromJsonArray (include "piggies.dbEnv" $root) -}}
{{- if and $root.Values.redis.enabled (not .noRedis) -}}
{{- $items = append $items (dict "name" "REDIS_URL" "value" (printf "redis://%s-redis:6379/0" (include "piggies.fullname" $root))) -}}
{{- end -}}
{{- range $k, $v := .extra -}}
{{- $reservedRedis := and (eq $k "REDIS_URL") $root.Values.redis.enabled -}}
{{- $reservedDb := and (eq $k "DATABASE_URL") $root.Values.postgres.enabled -}}
{{- if not (or $reservedRedis $reservedDb) -}}
{{- $items = append $items (dict "name" $k "value" ($v | toString)) -}}
{{- end -}}
{{- end -}}
{{- range $items }}
- name: {{ .name }}
{{- if hasKey . "valueFrom" }}
  valueFrom:
    {{- toYaml .valueFrom | nindent 4 }}
{{- else }}
  value: {{ .value | quote }}
{{- end }}
{{- end }}
{{- end -}}

{{/* Components that talk to PostgreSQL/Redis (JSON list, valid as a YAML flow sequence). */}}
{{- define "piggies.datastoreClients" -}}
{{- toJson (list "backend" "worker-outbox" "worker-projector" "worker-scans" "worker-receipt-extract" "worker-heavy" "worker-realtime" "migrate") -}}
{{- end -}}

{{/* Release-scoped pod selector labels. */}}
{{- define "piggies.instanceSelector" -}}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{/*
Barely-AI (Kev / FinSentQwen) env vars for any container that runs System One or embeddings.
Receipt extract + insights triage run on orchestrator workers, not only the API.
*/}}
{{- define "piggies.barelyAiEnv" -}}
{{- if .Values.barelyAi.enabled -}}
{{- if .Values.barelyAi.kevBaseUrl }}
- name: KEV_BASE_URL
  value: {{ .Values.barelyAi.kevBaseUrl | quote }}
{{- end }}
{{- if .Values.barelyAi.finsentqwenBaseUrl }}
- name: FINSENTQWEN_BASE_URL
  value: {{ .Values.barelyAi.finsentqwenBaseUrl | quote }}
{{- end }}
{{- if .Values.barelyAi.scoreHeadPath }}
- name: FINSENTQWEN_SCORE_HEAD_PATH
  value: {{ .Values.barelyAi.scoreHeadPath | quote }}
{{- end }}
{{- if .Values.barelyAi.kevTimeoutSeconds }}
- name: KEV_TIMEOUT_SECONDS
  value: {{ .Values.barelyAi.kevTimeoutSeconds | quote }}
{{- end }}
{{- if .Values.barelyAi.finsentqwenTimeoutSeconds }}
- name: FINSENTQWEN_TIMEOUT_SECONDS
  value: {{ .Values.barelyAi.finsentqwenTimeoutSeconds | quote }}
{{- end }}
{{- end -}}
{{- end -}}

{{- define "piggies.barelyAiEnvFrom" -}}
{{- if and .Values.barelyAi.enabled .Values.barelyAi.existingSecret }}
- secretRef:
    name: {{ .Values.barelyAi.existingSecret }}
{{- end -}}
{{- end -}}

{{- define "piggies.barelyAiVolumeMount" -}}
{{- if and .Values.barelyAi.enabled .Values.barelyAi.scoreHeadConfigMap .Values.barelyAi.scoreHeadPath }}
- name: finsentqwen-score-head
  mountPath: {{ .Values.barelyAi.scoreHeadPath | dir | quote }}
  readOnly: true
{{- end -}}
{{- end -}}

{{- define "piggies.barelyAiVolume" -}}
{{- if and .Values.barelyAi.enabled .Values.barelyAi.scoreHeadConfigMap }}
- name: finsentqwen-score-head
  configMap:
    name: {{ .Values.barelyAi.scoreHeadConfigMap | quote }}
{{- end -}}
{{- end -}}

{{- define "piggies.reportingBiEnv" -}}
{{- if .Values.reportingBi.enabled -}}
- name: SUPERSET_EMBED_ENABLED
  value: "true"
{{- if .Values.reportingBi.publicUrl }}
- name: SUPERSET_PUBLIC_URL
  value: {{ .Values.reportingBi.publicUrl | quote }}
{{- end }}
{{- if .Values.reportingBi.internalUrl }}
- name: SUPERSET_INTERNAL_URL
  value: {{ .Values.reportingBi.internalUrl | quote }}
{{- end }}
{{- end -}}
{{- end -}}

{{- define "piggies.reportingBiEnvFrom" -}}
{{- if and .Values.reportingBi.enabled .Values.reportingBi.existingSecret }}
- secretRef:
    name: {{ .Values.reportingBi.existingSecret }}
{{- end -}}
{{- end -}}
