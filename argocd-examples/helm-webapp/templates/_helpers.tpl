{{- define "helm-webapp.fullname" -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "helm-webapp.labels" -}}
app.kubernetes.io/name: {{ include "helm-webapp.fullname" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}
