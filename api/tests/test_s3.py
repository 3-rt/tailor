import io

import pytest

from app.library.s3 import MAX_OBJECT_BYTES, read_utf8_object


class FakeBody:
    """Mimics botocore's StreamingBody: read(n) returns at most n bytes."""

    def __init__(self, payload: bytes):
        self._stream = io.BytesIO(payload)

    def read(self, amount=None):
        return self._stream.read(amount)


class FakeS3:
    def __init__(self, payload: bytes, content_length=None):
        self.payload = payload
        self.content_length = (
            len(payload) if content_length is None else content_length
        )
        self.calls = []

    def get_object(self, Bucket, Key):
        self.calls.append((Bucket, Key))
        return {"Body": FakeBody(self.payload), "ContentLength": self.content_length}


def test_reads_valid_utf8_below_the_cap():
    text = "# Master\n\nCafé résumé content.\n"
    client = FakeS3(text.encode())

    assert read_utf8_object(client, "bucket", "master.md") == text
    assert client.calls == [("bucket", "master.md")]


def test_rejects_invalid_utf8():
    client = FakeS3(b"\xff\xfe not valid utf-8")

    with pytest.raises(ValueError) as excinfo:
        read_utf8_object(client, "bucket", "master.md")

    assert "utf-8" in str(excinfo.value).lower()


def test_rejects_an_oversize_content_length_before_reading_the_body():
    """Cheap rejection: a declared size over the cap must not stream the body at all."""
    client = FakeS3(b"small", content_length=MAX_OBJECT_BYTES + 1)

    with pytest.raises(ValueError):
        read_utf8_object(client, "bucket", "master.md")


def test_rejects_a_body_that_exceeds_the_cap_even_when_metadata_lies():
    """ContentLength is server-reported metadata, so the read itself has to be bounded too."""
    payload = b"a" * (MAX_OBJECT_BYTES + 10)
    client = FakeS3(payload, content_length=10)

    with pytest.raises(ValueError):
        read_utf8_object(client, "bucket", "master.md")


def test_an_exact_cap_sized_object_is_accepted():
    payload = b"a" * MAX_OBJECT_BYTES
    client = FakeS3(payload)

    assert read_utf8_object(client, "bucket", "master.md") == payload.decode()


def test_no_exception_message_contains_object_content():
    """Errors surface in CloudWatch, so a decode failure must not echo the resume into logs."""
    secret = "PHONE 647-555-0100 basil@example.com"
    client = FakeS3(secret.encode() + b"\xff")

    with pytest.raises(ValueError) as excinfo:
        read_utf8_object(client, "bucket", "master.md")

    message = str(excinfo.value)
    assert "647" not in message
    assert "basil@example.com" not in message
    assert secret not in message


def test_a_custom_cap_is_honoured():
    client = FakeS3(b"a" * 100)

    with pytest.raises(ValueError):
        read_utf8_object(client, "bucket", "master.md", max_bytes=50)
