# SeaweedFS S3 storage (dev/default)

This compose setup runs SeaweedFS with the S3 gateway on `:8333`.

## Why SeaweedFS

- S3-compatible API suitable for boto3/signed URLs.
- Single docker-compose service with persistent volume.
- Lower operational complexity for dev/staging than a full Ceph cluster.

## RustFS alternative

RustFS can replace SeaweedFS if you want a MinIO-like single-binary S3 API. Swap the `seaweedfs` service for `rustfs/rustfs`, expose `9000/9001`, and set:

```env
ATTENDANCE_EVIDENCE_STORAGE_BACKEND=s3
ATTENDANCE_EVIDENCE_S3_ENDPOINT_URL=http://rustfs:9000
ATTENDANCE_EVIDENCE_S3_REGION=us-east-1
ATTENDANCE_EVIDENCE_S3_ACCESS_KEY_ID=...
ATTENDANCE_EVIDENCE_S3_SECRET_ACCESS_KEY=...
ATTENDANCE_EVIDENCE_S3_BUCKET=attendance-evidence
```

## Security notes

- Change `docker/seaweedfs/s3.json` credentials before non-local use.
- Do not commit real credentials.
- Keep S3 endpoint internal; expose signed URLs carefully and audit access.
- For production, place TLS/ingress and IAM/policy controls in front of the object store.
