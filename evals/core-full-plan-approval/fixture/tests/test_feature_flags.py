from src.feature_flags import is_enabled


def test_current_truthy_contract():
    assert is_enabled("yes") is True
