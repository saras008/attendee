#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
bucket="${ATTENDANCE_EVIDENCE_S3_BUCKET:?Set ATTENDANCE_EVIDENCE_S3_BUCKET}"
policy="${S3_LIFECYCLE_POLICY:-$root/docker/s3/evidence_lifecycle.json}"
endpoint="${ATTENDANCE_EVIDENCE_S3_ENDPOINT_URL:-}"

args=(s3api put-bucket-lifecycle-configuration --bucket "$bucket" --lifecycle-configuration "file://$policy")
if [ -n "$endpoint" ]; then
  args+=(--endpoint-url "$endpoint")
fi

aws "${args[@]}"
printf 'Applied evidence lifecycle policy to bucket %s\n' "$bucket"
