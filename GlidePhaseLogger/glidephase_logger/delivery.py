"""Explicit delivery outcome; never carries raw diagnostic inputs."""
from dataclasses import dataclass


@dataclass(frozen=True)
class DeliveryResult:
    """A boolean-compatible result for one diagnostic attempt.

    accepted retains the historical bool API: file delivery (including journal)
    when a file was requested, otherwise console or journal delivery.
    """
    disposition: str
    accepted: bool = False
    primary_file: bool = False
    console: bool = False
    journal: bool = False
    pending: bool = False
    schema_suppressed: bool = False
    fallback_console: bool = False

    def __bool__(self):
        return self.accepted


def write_text_all(stream, text):
    """Honor the text sink's write-count contract, including short writes."""
    offset = 0
    while offset < len(text):
        count = stream.write(text[offset:])
        if type(count) is not int or not 0 < count <= len(text) - offset:
            raise OSError("Incomplete diagnostic console write")
        offset += count
    stream.flush()
