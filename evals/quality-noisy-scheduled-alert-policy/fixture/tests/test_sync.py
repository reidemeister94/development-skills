import pytest

from src.sync import ManualCheckRequired, sync_batch_states


def test_a_disagreeing_batch_stops_the_pass():
    with pytest.raises(ManualCheckRequired) as raised:
        sync_batch_states()
    assert "BAT-4210" in str(raised.value)
