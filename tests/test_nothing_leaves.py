"""The guard of conftest.py works, whichever way a test tries to reach out."""
import asyncio
import socket
import urllib.request

import httpx2
import pytest

OUTSIDE = "203.0.113.7"  # an address kept for examples: nothing is there


@pytest.mark.parametrize("reach", [
    lambda: socket.create_connection(("example.com", 443), timeout=1),
    lambda: socket.socket().connect((OUTSIDE, 443)),
    lambda: urllib.request.urlopen("https://example.com", timeout=1),
    lambda: httpx2.get("https://example.com", timeout=1),
    lambda: asyncio.run(asyncio.wait_for(asyncio.open_connection(OUTSIDE, 443), 1)),
    lambda: asyncio.run(asyncio.wait_for(asyncio.open_connection("example.com", 443), 1)),
], ids=["socket", "address", "urllib", "httpx", "asyncio address", "asyncio name"])
def test_a_test_that_reaches_outside_fails(reach, reached_outside):
    with pytest.raises(reached_outside):
        reach()
