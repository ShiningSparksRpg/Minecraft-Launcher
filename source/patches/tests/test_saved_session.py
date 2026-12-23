import json
import time
from threading import Event, Lock
from unittest.mock import Mock, patch

import pytest
import requests

import sparky_session as vault
from desktop_friends import DesktopFriends
from sparky_identity import Account, ORIGIN, ProjectError, SessionEnded, SparkyID

VALUE = 's%3A' + 'a' * 32 + '.' + '%2F' * 3 + 'b' * 40


@pytest.fixture
def store(monkeypatch):
    items = {}
    monkeypatch.setattr(vault.secure_store, 'store_secret', lambda s, k, v: items.update({(s,k): v}))
    monkeypatch.setattr(vault.secure_store, 'delete_secret', lambda s, k: items.pop((s,k), None))
    monkeypatch.setattr(vault.secure_store, 'load_secret', lambda s, k: items.get((s,k), ''))
    return items


def seed():
    client = SparkyID(persistent=True)
    client.account = Account('17','Previous')
    client.http.cookies.set(vault.NAME, VALUE, domain=vault.HOST, path='/', secure=True,
                            expires=int(time.time())+600, rest={'HttpOnly': None})
    cookie = next(iter(client.http.cookies))
    cookie.domain_specified = False
    return client


def test_upgrade_revalidates_identity_and_never_reuses_challenge(store):
    previous = seed()
    previous.account = None
    stop = Mock(wait=Mock(return_value=False), is_set=Mock(return_value=False))
    with patch.object(previous, '_request', side_effect=[
            dict(url=ORIGIN+'/project-telegram-login.html#launcher='+'x'*43, pin='12345678', expiresIn=300),
            dict(status='approved'), {}, dict(user=dict(id=17,username='Previous'))]):
        previous.login_with_browser(lambda url, pin: True, stop)
    assert previous.saved and '12345678' not in next(iter(store.values()))
    panel = Mock(client=previous,session_lock=Lock(),cancel=Event())
    panel.shell.host = None
    with patch.object(previous, 'logout', side_effect=AssertionError):
        DesktopFriends.sign_out(panel, closing=True)
    assert previous.account is None and not previous.http.cookies and store
    client = SparkyID(persistent=True)
    reply = Mock(status_code=200,json=lambda:dict(success=True,user=dict(id=17,username='New')))
    with patch.object(client.http,'send',return_value=reply) as send:
        assert client.restore()==Account('17','New')
        req = send.call_args.args[0]
        assert req.url==ORIGIN+'/api/me' and req.headers['Cookie']==vault.NAME+'='+VALUE
        assert send.call_args.kwargs['allow_redirects'] is False
    client.close()


@pytest.mark.parametrize('bad', ['value','domain','secure','path','expires','http_only','domain_cookie'])
def test_scope_and_expiry(store,bad):
    client=seed()
    cookie=next(iter(client.http.cookies))
    if bad=='http_only':
        cookie._rest.clear()
    else:
        setattr(cookie, 'domain_specified' if bad=='domain_cookie' else bad,
                dict(value='raw',domain='other.invalid',secure=False,path='/api',expires=1,domain_cookie=True)[bad])
    assert not vault.remember(client.http,client.account) and not store


@pytest.mark.parametrize('status', [401,503,200])
def test_no_stale_identity(store,status):
    old=seed()
    assert vault.remember(old.http,old.account)
    client=SparkyID(persistent=True)
    reply=Mock(status_code=status,json=lambda:dict(success=True,user=dict(id=18,username='Other')))
    with patch.object(client.http,'request',return_value=reply):
        if status==200:
            assert client.restore() is None
        else:
            with pytest.raises(SessionEnded if status==401 else ProjectError):
                client.restore()
    assert not client.account and not client.http.cookies
    assert bool(store)==(status==503)


def test_user_signout_forgets_even_if_offline(store):
    client=seed()
    vault.remember(client.http,client.account)
    panel=Mock(client=client, session_lock=Lock(), cancel=Event())
    panel.shell.host=None
    with patch.object(client.http,'request',side_effect=requests.ConnectionError), \
         patch('desktop_friends.Thread',side_effect=lambda target,**kw: Mock(start=target)):
        DesktopFriends.sign_out(panel)
    assert not store and not client.account


def test_expired_and_malformed_never_sent(store):
    for raw in ['broken',json.dumps(['17',VALUE,1]),json.dumps(['17','injected',int(time.time())+20])]:
        store[vault.SERVICE,vault.PROFILE]=raw
        with patch.object(SparkyID,'_request',side_effect=AssertionError):
            assert SparkyID(persistent=True).restore() is None
        assert not store
