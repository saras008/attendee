# Cleaning evidence photos require an evidence contract before expansion

The root project context states that Cleaning area-photo evidence and storage are not implemented and must stay unavailable until a privacy/retention-safe evidence contract and durable storage workflow exist. The mobile app already ships Before/After photo capture, presigned upload, an encrypted device-local queue that retains photo bytes and raw coordinates, and backup files on decrypt failure that are never cleaned up. We decided to treat the shipped code as the source of truth, correct the documentation, and expand no further photo features until an explicit evidence contract covering purpose, subjects, retention, access, deletion and consent is agreed.

Considered options:

- **Disable capture until the contract exists** — rejected because it discards working field capability and hides the gap rather than resolving it.
- **Leave the documentation contradiction in place** — rejected because a document forbidding shipped behavior is worse than a documented, bounded gap.

Consequences:

- The context documentation must be updated to describe the implemented behavior.
- Photo-related expansion is blocked pending the evidence contract; this includes area-photo evidence and any offline photo workflow beyond the current queue.
- Retention, purging and backup-file cleanup remain outstanding work, not evidence that a contract already exists.
