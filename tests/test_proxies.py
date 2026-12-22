def test_no_proxies_means_no_crash(make_release):
    pool = make_release().proxies
    pool.proxies = []
    proxy = pool.get()
    for _ in range(5):
        pool.failed(proxy)
    assert proxy.name == "no proxy"
    assert proxy.url is None
    assert not pool.is_benched(proxy)


def test_tasks_get_different_proxies(make_release):
    pool = make_release().proxies
    assert len({pool.get().name for _ in range(8)}) == 8


def test_bad_proxy_gets_benched_and_comes_back(make_release):
    release = make_release()
    pool = release.proxies
    bad = pool.get()
    pool.failed(bad)
    assert not pool.is_benched(bad)
    pool.failed(bad)
    assert pool.is_benched(bad)
    assert all(pool.get() is not bad for _ in range(20))
    release.clock.now = 30.0
    assert not pool.is_benched(bad)


def test_working_proxy_starts_clean(make_release):
    pool = make_release().proxies
    proxy = pool.get()
    pool.failed(proxy)
    pool.worked(proxy)
    pool.failed(proxy)
    assert not pool.is_benched(proxy)


def test_everything_benched_still_gives_a_proxy(make_release):
    pool = make_release().proxies
    for proxy in pool.proxies:
        proxy.benched_until = 50
    pool.proxies[3].benched_until = 10
    assert pool.get() is pool.proxies[3]


def test_tester_shows_every_proxy_without_password(make_release, config):
    release = make_release()
    release.test_proxies()
    text = "\n".join(release.lines)
    assert len(release.lines) == 8
    assert all(f"{host}:{port}" in text for host, port, _, _ in config.proxies)
    assert "example" not in text
