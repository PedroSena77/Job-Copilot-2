from typing import Any

import pytest
from botocore.exceptions import ClientError

from app.core.storage_setup import ensure_bucket, ensure_bucket_with_retry


class FakeS3:
    def __init__(self, existing: set[str] | None = None, fail_times: int = 0) -> None:
        self.buckets = set(existing or set())
        self.fail_times = fail_times

    def head_bucket(self, Bucket: str) -> dict[str, Any]:
        if self.fail_times > 0:
            self.fail_times -= 1
            raise ConnectionError("storage subindo")
        if Bucket not in self.buckets:
            raise ClientError({"Error": {"Code": "404"}}, "HeadBucket")
        return {}

    def create_bucket(self, Bucket: str) -> dict[str, Any]:
        self.buckets.add(Bucket)
        return {}


def test_creates_missing_bucket() -> None:
    s3 = FakeS3()
    assert ensure_bucket(s3, "job-copilot") is True
    assert "job-copilot" in s3.buckets


def test_keeps_existing_bucket() -> None:
    s3 = FakeS3(existing={"job-copilot"})
    assert ensure_bucket(s3, "job-copilot") is False


def test_retries_while_storage_is_starting() -> None:
    s3 = FakeS3(fail_times=2)
    assert ensure_bucket_with_retry(s3, "job-copilot", attempts=5, delay_s=0) is True


def test_gives_up_after_max_attempts() -> None:
    s3 = FakeS3(fail_times=10)
    with pytest.raises(ConnectionError):
        ensure_bucket_with_retry(s3, "job-copilot", attempts=3, delay_s=0)


def test_access_errors_are_not_retried() -> None:
    class Denied(FakeS3):
        def head_bucket(self, Bucket: str) -> dict[str, Any]:
            raise ClientError({"Error": {"Code": "403"}}, "HeadBucket")

    with pytest.raises(ClientError):
        ensure_bucket_with_retry(Denied(), "job-copilot", attempts=3, delay_s=0)
