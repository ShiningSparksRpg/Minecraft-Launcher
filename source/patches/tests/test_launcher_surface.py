from launcher_surface import allowed
from project_services import ROUTES, project_url


def test_services_in_workspace():
    assert all(allowed(project_url(k)) for k in ROUTES)
    assert allowed(project_url("server", 2))
    host = "127.0.0.1:23456"
    assert allowed("http://" + host + "/match.html#fixture", host)
    for target in ["http://sparky-project.online/", "https://sparky-project.online.evil.invalid",
                   "https://user@sparky-project.online", "https://sparky-project.online\\@example.org",
                   "file:///etc/hosts", "javascript:void(0)", "http://127.0.0.1:23457/match.html",
                   "http://" + host + "/launch", "https://[", "https://sparky-project.online:443"]:
        assert not allowed(target, host)

