from unittest.mock import Mock, patch
from pathlib import Path
import pytest
from match_window import MatchWindow


@pytest.mark.parametrize("system", ["linux", "darwin"])
@pytest.mark.parametrize("success", [True, False])
def test_match_uses_embedded_surface(system, success):
    window = Mock(assets=Path(__file__).resolve().parents[1] / "assets" / "match",
                  host="127.0.0.1:12345", ticket="fixture")
    with patch("match_window.threading.Thread"), \
            patch("webbrowser.open") as outside:
        launch = Mock(return_value=success)
        assert MatchWindow.open(window, launch) is success
        outside.assert_not_called()
        launch.assert_called_once_with("http://127.0.0.1:12345/match.html#fixture")
        assert window.stop.set.called is not success

