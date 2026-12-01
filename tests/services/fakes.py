"""Recording fakes for urllib.request.urlopen and requests.get."""

import json
from dataclasses import dataclass, field


__all__ = ['FakeFetch', 'FakeHttpResponse', 'FakeRequestsResponse', 'Recorder', 'RecordingCall']


@dataclass(frozen=True)
class RecordingCall:
    """One call made to a fake network function."""

    args: tuple[object, ...]
    kwargs: dict[str, object]


@dataclass(frozen=True)
class FakeHttpResponse:
    """Stands in for the object urlopen returns; only read() is used."""

    body: bytes

    def read(self) -> bytes:
        """Return the canned body."""
        return self.body


@dataclass(frozen=True)
class FakeRequestsResponse:
    """Stands in for requests.Response; only raise_for_status and text are used."""

    text: str
    error: BaseException | None = None

    def raise_for_status(self) -> None:
        """Raise the canned error, if any."""
        if self.error is not None:
            raise self.error


@dataclass(frozen=True)
class Recorder:
    """A fake network callable that records calls and returns or raises."""

    result: object = None
    error: BaseException | None = None
    calls: list[RecordingCall] = field(default_factory=list)

    def __call__(self, *args: object, **kwargs: object) -> object:
        """Record the call, then raise the canned error or return the result."""
        self.calls.append(RecordingCall(args=args, kwargs=dict(kwargs)))
        if self.error is not None:
            raise self.error
        return self.result

    @classmethod
    def json_body(cls, payload: object) -> 'Recorder':
        """A urlopen fake that returns payload as a JSON body."""
        return cls(result=FakeHttpResponse(json.dumps(payload).encode('utf-8')))


@dataclass(frozen=True)
class FakeFetch:
    """An ``http_fetch.HttpGet`` that records (url, timeout_s) and returns or raises."""

    text: str = ''
    error: BaseException | None = None
    calls: list[tuple[str, float]] = field(default_factory=list)

    def __call__(self, url: str, timeout_s: float, /) -> str:
        """Record the call, then raise the canned error or return the text."""
        self.calls.append((url, timeout_s))
        if self.error is not None:
            raise self.error
        return self.text
