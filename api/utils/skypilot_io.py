import io
import queue
import re

from typing_extensions import override


denylist = [
    # Hide optimizer output while there's nothing to optimize
    "Estimated cost:",
    "Considered resources",
    "--------------------",
    "INFRA",
    "AWS (",
    "Azure (",
    # Hide references to SkyPilot logs
    "View logs:",
]

class SkyPilotIO(io.TextIOBase):
    def __init__(self):
        super().__init__()
        self.q: queue.Queue[str | None] = queue.Queue()
        self._buffer: str = ""

    @override
    def read(self, _: int | None = 0):
        while True:
            line = self.q.get()

            # EOF
            if line is None:
                return ""

            # Filter SkyPilot log prefix
            line = re.sub(r"^(D|I) \d\d-\d\d \d\d:\d\d:\d\d [a-z_]+\.py:\d+] ", "", line)

            # Filter SkyPilot job ID
            line = re.sub(r"Job submitted, ID: \d+", "Job submitted.", line)

            should_print = True
            for substring in denylist:
                if substring in line:
                    should_print = False
                    break

            if should_print:
                return line

    @override
    def write(self, s: str) -> int:
        """Collect chunks until we see full lines, then enqueue them."""
        self._buffer += s
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            self.q.put(line + "\n")
        return len(s)

    @override
    def close(self):
        """Flush any remaining text as the final line."""
        if self._buffer:
            self.q.put(self._buffer)
            self._buffer = ""
        # EOF
        self.q.put(None)

# Convert the io.TextIOBase from SkyPilot to a byte generator for django.http.StreamingHttpResponse
def streaming_content(skypilot_io: SkyPilotIO, inspect_callback=None):
    """
    Stream content from SkyPilotIO to HTTP response.

    Args:
        skypilot_io: The SkyPilotIO stream to read from
        inspect_callback: Optional callback function(line) to inspect each line before yielding
    """
    while True:
        chunk = skypilot_io.read()
        if not chunk:
            break

        # Optionally inspect the line (e.g., for AdviserRunner status messages)
        if inspect_callback:
            try:
                inspect_callback(chunk)
            except Exception as e:
                # Don't let inspection errors break the stream
                from .logger import get_structured_logger
                logger = get_structured_logger()
                logger.error("Error in streaming inspection callback", error=str(e))

        yield chunk
