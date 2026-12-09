import socket
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from brunhilda.util import id_generator
from brunhilda.util.id_generator import generate_execution_id

FIXED_DT = datetime(2026, 12, 1, 14, 30, 15, 123456, tzinfo=timezone.utc)
EXPECTED_TS = '2026-12-01T14-30-15_123456Z'


def test_generate_execution_id_with_hostname():
    """Verify execution ID combines the UTC timestamp and hostname separated by '_'."""
    with patch('socket.gethostname', return_value='test-host'), patch.object(id_generator, 'datetime') as mock_datetime:
        mock_datetime.now.return_value = FIXED_DT

        result = generate_execution_id()

    assert result == f'{EXPECTED_TS}_test-host'
    assert ':' not in result
    assert '+' not in result


def test_generate_execution_id_with_empty_hostname():
    """Verify execution ID omits trailing '_' when hostname is an empty string."""
    with patch('socket.gethostname', return_value=''), patch.object(id_generator, 'datetime') as mock_datetime:
        mock_datetime.now.return_value = FIXED_DT

        result = generate_execution_id()

    assert result == EXPECTED_TS
    assert not result.endswith('_')


def test_generate_execution_id_when_gethostname_raises_oserror():
    """Verify OSError in socket.gethostname() is caught and falls back to datetime only."""
    with patch('socket.gethostname', side_effect=OSError('Network error')), patch.object(
        id_generator, 'datetime'
    ) as mock_datetime:
        mock_datetime.now.return_value = FIXED_DT

        result = generate_execution_id()

    assert result == EXPECTED_TS


def test_generate_execution_id_propagates_unexpected_error():
    """Verify non-OSError exceptions are not swallowed by the fallback."""
    with patch('socket.gethostname', side_effect=RuntimeError('Unexpected failure')), pytest.raises(
        RuntimeError, match='Unexpected failure'
    ):
        generate_execution_id()


def test_generate_execution_id_preserves_zero_microseconds():
    """Verify microsecond precision is always kept even when microseconds equal 0."""
    dt_zero_us = datetime(2026, 12, 1, 14, 30, 15, 0, tzinfo=timezone.utc)

    with patch('socket.gethostname', return_value='host1'), patch.object(id_generator, 'datetime') as mock_datetime:
        mock_datetime.now.return_value = dt_zero_us

        result = generate_execution_id()

    assert result == '2026-12-01T14-30-15_000000Z_host1'


def test_generate_execution_id_real_output_format():
    """Verify unmocked output produces a valid UTC timestamp without ':' or '+' and current hostname."""
    result = generate_execution_id()

    assert isinstance(result, str)
    assert ':' not in result
    assert '+' not in result

    expected_hostname = socket.gethostname()
    if expected_hostname:
        assert result.endswith(f'_{expected_hostname}')
        timestamp_part = result[: -(len(expected_hostname) + 1)]
    else:
        timestamp_part = result

    parsed_dt = datetime.strptime(timestamp_part, '%Y-%m-%dT%H-%M-%S_%f%z')
    assert parsed_dt.tzinfo == timezone.utc

    _, microseconds_with_z = timestamp_part.split('_')
    assert microseconds_with_z.endswith('Z')
    microseconds_part = microseconds_with_z[:-1]
    assert len(microseconds_part) == 6
    assert microseconds_part.isdigit()
