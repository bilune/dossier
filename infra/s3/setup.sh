#!/bin/sh
# Creates the evidence bucket with Object Lock, so evidence is write-once as in production.
set -eu
endpoint=http://s3:9000
tries=0
until aws --endpoint-url "$endpoint" s3api list-buckets >/dev/null 2>&1; do
  tries=$((tries + 1))
  if [ "$tries" -ge 30 ]; then
    aws --endpoint-url "$endpoint" s3api list-buckets
    exit 1
  fi
  sleep 1
done
if ! aws --endpoint-url "$endpoint" s3api head-bucket --bucket evidence 2>/dev/null; then
  aws --endpoint-url "$endpoint" s3api create-bucket --bucket evidence --object-lock-enabled-for-bucket
fi
aws --endpoint-url "$endpoint" s3api put-object-lock-configuration --bucket evidence \
  --object-lock-configuration '{"ObjectLockEnabled":"Enabled","Rule":{"DefaultRetention":{"Mode":"COMPLIANCE","Days":1}}}'
aws --endpoint-url "$endpoint" s3api get-object-lock-configuration --bucket evidence
