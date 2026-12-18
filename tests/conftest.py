"""No test reaches anything outside this computer. Nothing here is paid for, and nothing leaves."""
import asyncio
import ipaddress
import socket

import pytest


class ReachedOutside(BaseException):
    """Not an ordinary error, so that no code under test can catch it and carry on."""


def _only_here(host) -> None:
    if host in ("localhost", "", None, b"localhost"):
        return
    try:
        here = ipaddress.ip_address(host.decode() if isinstance(host, bytes) else host).is_loopback
    except ValueError:
        here = False
    if not here:
        raise ReachedOutside(f"a test tried to reach {host!r}")


def _guarded(real, host_of):
    def guarded(*given, **named):
        _only_here(host_of(given))
        return real(*given, **named)
    return guarded


# Set as the tests are collected, so that even loading a file cannot reach out.
for _name in ("connect", "connect_ex"):
    setattr(socket.socket, _name, _guarded(getattr(socket.socket, _name), lambda given: given[1][0]))
for _name in ("getaddrinfo", "gethostbyname", "create_connection"):
    setattr(socket, _name, _guarded(getattr(socket, _name),
                                    lambda given: given[0][0] if isinstance(given[0], tuple) else given[0]))
if hasattr(asyncio, "IocpProactor"):  # Windows' own way of connecting, which passes the socket by
    asyncio.IocpProactor.connect = _guarded(asyncio.IocpProactor.connect, lambda given: given[2][0])


@pytest.fixture
def reached_outside():
    return ReachedOutside


@pytest.fixture(scope="session")
def pg_pool(tmp_path_factory):
    from nm import installation
    from tests.pg_rehearsal import TestStores, temporary_cluster

    with temporary_cluster() as cluster:
        empty = tmp_path_factory.mktemp("pg_source") / "empty"
        installation.make_store(empty)
        yield TestStores(cluster, empty)


@pytest.fixture
def pg_stores(pg_pool):
    try:
        yield pg_pool
    finally:
        pg_pool.release()


@pytest.fixture(autouse=True)
def target_standins(request, monkeypatch):
    """Keep failure scripts and production cards. Resolve a disposable target only on use."""
    from standins import matter_store

    def database(key):
        return request.getfixturevalue("pg_stores").new("matters", key)

    monkeypatch.setattr(matter_store, "FailsWhenTold", database)
