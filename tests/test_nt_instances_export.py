import os

SRC = open(os.path.join(os.path.dirname(__file__), "..", "tools", "nt", "EdgeLogBridge.cs"),
           encoding="utf-8").read()


def _body():
    i = SRC.index("private string Instances(bool save)")
    return SRC[i:SRC.index("private string Strategies()", i)]


def test_route_is_get_and_read_only():
    assert 'case "/instances":' in SRC
    b = _body()
    for bad in ("SetValue(", "StrategyEnable", "Submit", "Cancel", "SetState("):
        assert bad not in b, bad


def test_empty_nt_never_overwrites_last_good_spec():
    assert "if (save && rows.Count > 0)" in _body()


def test_spec_carries_rebuild_fields():
    b = _body()
    for k in ("bars_type", "bars_value", "trading_hours", "instrument", "account", "params"):
        assert '\\"' + k + '\\"' in b, k
    for k in ("StartBehavior", "ConnectionLossHandling", "DisconnectDelaySeconds", "ExitOnSessionCloseSeconds"):
        assert '"' + k + '"' in SRC
