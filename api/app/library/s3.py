"""Bounded read of one private S3 object.

The deployed library seed is a single markdown file uploaded to an encrypted bucket for the minutes
between upload and the one-off import task reading it. Everything here is about refusing to trust
the object: its declared size, its actual size, and its encoding.
"""

# 5 MiB. master.md is roughly 80 KB, so this is two orders of magnitude of headroom while still
# refusing to pull an arbitrarily large object into the task's memory.
MAX_OBJECT_BYTES = 5 * 1024 * 1024


def read_utf8_object(
    client,
    bucket: str,
    key: str,
    max_bytes: int = MAX_OBJECT_BYTES,
) -> str:
    """Return the object's text, or raise ValueError.

    Never includes object content in an exception message: these errors land in CloudWatch, and the
    object is Basil's resume.
    """
    response = client.get_object(Bucket=bucket, Key=key)

    # Cheap rejection first, so an obviously oversize object costs no transfer.
    declared = response.get("ContentLength")
    if declared is not None and declared > max_bytes:
        raise ValueError(
            f"s3://{bucket}/{key} declares {declared} bytes, above the {max_bytes} cap"
        )

    # ContentLength is server-reported metadata, so the read is bounded independently. Asking for
    # one byte past the cap is what makes an over-cap object detectable rather than silently cut.
    payload = response["Body"].read(max_bytes + 1)
    if len(payload) > max_bytes:
        raise ValueError(
            f"s3://{bucket}/{key} exceeds the {max_bytes} byte cap"
        )

    try:
        return payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        # Deliberately does not chain or quote the offending bytes: `raise ... from None` keeps the
        # decoder's context, which includes a slice of the object, out of the traceback.
        raise ValueError(
            f"s3://{bucket}/{key} is not valid utf-8 at byte {exc.start}"
        ) from None
