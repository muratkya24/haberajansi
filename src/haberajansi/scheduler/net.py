"""İnternet denetimi: hat başlamadan önce bilinen bir sunucuya bağlanılabiliyor mu."""
from __future__ import annotations

import asyncio
from collections.abc import Sequence

from haberajansi import log

logger = log.get("scheduler")


async def _reachable(host: str, port: int, timeout: float) -> bool:
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=timeout)
    except (OSError, TimeoutError):
        return False
    writer.close()
    try:
        await writer.wait_closed()
    except OSError:
        pass
    return True


async def online(hosts: Sequence[str], timeout: float) -> bool:
    """"sunucu:kapı" listesinden biri bağlanırsa internet var sayılır. İstek gönderilmez, yalnızca bağlanılır."""
    for entry in hosts:
        host, _, port = entry.rpartition(":")
        if host and port.isdigit() and await _reachable(host, int(port), timeout):
            return True
    return False
