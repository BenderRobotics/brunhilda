from __future__ import annotations

import socket
from datetime import datetime, timezone


def generate_execution_id() -> str:
    """
    Generate an execution ID from the current UTC timestamp and the hostname (if available), separated by '_'.

    :return: generated execution ID
    """
    try:
        hostname = socket.gethostname()
    except OSError:
        hostname = ''
    datetime_now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H-%M-%S_%fZ')
    execution_id = f'{datetime_now}_{hostname}' if hostname else datetime_now

    return execution_id
