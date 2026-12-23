import hashlib
from threading import Event, Lock
from unittest.mock import Mock, patch

import pytest
import requests

from desktop_friends import DesktopFriends
from sparky_identity import ORIGIN, ProjectError, SessionEnded, SparkyID
from update_manager import UpdateSecurityError, download_verified_package


URL = ORIGIN + "/launcher/releases/1.0.28/SparkyLauncher-Setup-1.0.28.exe"
BODY = b"installer fixture for transport tests"
DIGEST = hashlib.sha256(BODY).hexdigest()


@pytest.fixture
def client():
    user = SparkyID()
    user.account = Mock()
    user.http.cookies.set("session", "local-test", domain="sparky-project.online", path="/", secure=True)
    yield user
    user.close()


def response(status, content):
    reply = requests.Response()
    reply.status_code = status
    reply._content_consumed = True
    reply._content = content
    reply.headers["Content-Length"] = str(len(content))
    return reply


def transfer(path, user):
    release = {"size": len(BODY), "url": URL, "sha256": DIGEST}
    return download_verified_package(release, path, {"sparky-project.online"},
                                     resumable=True, installer_get=user.installer_get)


def test_authenticated_resume_uses_only_bound_session(client, tmp_path):
    path = tmp_path / "setup.exe"
    path.with_name(path.name + "." + DIGEST + ".part").write_bytes(BODY[:6])
    reply = response(206, BODY[6:])
    reply.headers["Content-Range"] = f"bytes 6-{len(BODY)-1}/{len(BODY)}"
    with patch.object(client.http, "send", return_value=reply) as send, \
            patch("requests.get", side_effect=AssertionError("anonymous fallback")):
        assert transfer(path, client).read_bytes() == BODY
    send.assert_called_once()
    request = send.call_args.args[0]
    assert request.url == URL
    assert request.headers["Cookie"] == "session=local-test"
    assert request.headers["Range"] == "bytes=6-"
    assert not send.call_args.kwargs["allow_redirects"]


@pytest.mark.parametrize("url", [URL + "?x=1", URL.replace("https:", "http:"),
                                 URL.replace(".online/", ".online.invalid/"),
                                 URL.replace("1.0.28/", "1.0.27/"), ORIGIN + "/api/me"])
def test_no_session_sent_outside_pinned_path(client, url):
    with patch.object(client.http, "send") as send, pytest.raises(ProjectError):
        client.installer_get(url, headers={}, timeout=1, allow_redirects=False, stream=True)
    send.assert_not_called()


@pytest.mark.parametrize("status", [401, 302, 200])
def test_expired_session_redirect_or_wrong_hash_keep_existing_file(client, tmp_path, status):
    path = tmp_path / "setup.exe"
    path.write_bytes(b"previous")
    reply = response(status, bytes(len(BODY)))
    reply.headers["Location"] = "https://invalid.invalid/"
    with patch.object(client.http, "send", return_value=reply) as send, \
            patch("requests.get", side_effect=AssertionError("anonymous fallback")), \
            pytest.raises(SessionEnded if status == 401 else UpdateSecurityError):
        transfer(path, client)
    send.assert_called_once()
    assert path.read_bytes() == b"previous"
    if status == 401:
        assert client.account is None and not client.http.cookies


def test_session_ended_between_attempts_aborts_without_anonymous_fallback(client, tmp_path):
    path = tmp_path / "setup.exe"
    path.write_bytes(b"previous")
    with patch.object(client.http, "send", side_effect=requests.Timeout) as send, \
            patch("installer_transfer.time.sleep", side_effect=lambda _: client.close()) as wait, \
            patch("requests.get", side_effect=AssertionError("anonymous fallback")), \
            pytest.raises((ProjectError, SessionEnded)):
        transfer(path, client)
    wait.assert_called_once_with(0.5)
    send.assert_called_once()
    assert path.read_bytes() == b"previous"


def test_resume_after_login_cannot_reuse_another_account():
    panel = Mock(account=None, busy=False, session_lock=Lock(), cancel=Event())
    panel.authenticated_download = DesktopFriends.authenticated_download.__get__(panel)
    start = Mock()
    panel.authenticated_download(start)
    start.assert_not_called()
    original = panel.client
    panel.account = Mock()
    panel.account_action.call_args.kwargs["after_login"]()
    start.assert_called_once()
    get = start.call_args.args[0]
    panel.client = Mock()
    with pytest.raises(SessionEnded):
        get(URL)
    original.installer_get.assert_not_called()
    panel.client.installer_get.assert_not_called()


@pytest.mark.parametrize("cancelled", [True, False])
def test_update_confirmed_during_telegram_wait_is_bound_to_attempt(cancelled):
    panel = Mock(account=None, busy=False, session_lock=Lock(), cancel=Event())
    panel.authenticated_download = DesktopFriends.authenticated_download.__get__(panel)
    panel._guest = DesktopFriends._guest.__get__(panel)
    panel._signed_in = DesktopFriends._signed_in.__get__(panel)
    panel.shell.cards = [Mock(), Mock()]
    panel.buttons = {"incoming": Mock()}
    panel.list.winfo_children.return_value = []
    start, duplicate = Mock(), Mock()
    DesktopFriends.account_action(panel)
    finish = panel._run.call_args.args[1]
    panel.busy = True
    panel.authenticated_download(start)
    panel.authenticated_download(duplicate)
    start.assert_not_called()
    if cancelled:
        panel.cancel.set()
        panel._guest()
        DesktopFriends.account_action(panel)
        finish = panel._run.call_args.args[1]
    panel.busy = False
    finish(Mock(username="test"))
    assert panel._after_login is None
    assert start.call_count == (0 if cancelled else 1)
    duplicate.assert_not_called()
