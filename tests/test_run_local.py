import sys

import pytest

import run_local
import web_security


@pytest.mark.parametrize(
    ("allow_protected", "expected_levels"),
    [
        (False, web_security.PUBLIC_LEVELS),
        (True, web_security.ALL_LEVELS),
    ],
)
def test_local_launcher_imports_casefile_and_binds_loopback(
    tmp_path, monkeypatch, capsys, allow_protected, expected_levels
):
    casefile = tmp_path / "casefile.json"
    casefile.write_text("{}", encoding="utf-8")
    database = tmp_path / "nested" / "case.sqlite"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_local.py",
            "--casefile",
            str(casefile),
            "--database",
            str(database),
            *(["--allow-protected"] if allow_protected else []),
        ],
    )
    monkeypatch.setattr(run_local, "available_port", lambda _port: 8123)
    imports = []
    monkeypatch.setattr(
        run_local, "import_case", lambda db, source: imports.append((db, source))
    )
    monkeypatch.setattr(
        run_local.SignalLedgerHandler, "visible_levels", web_security.PUBLIC_LEVELS
    )

    class FakeServer:
        def __init__(self, address, handler):
            self.address = address
            self.handler = handler

        def serve_forever(self):
            raise KeyboardInterrupt

        def server_close(self):
            pass

    servers = []

    def create_server(address, handler):
        instance = FakeServer(address, handler)
        servers.append(instance)
        return instance

    monkeypatch.setattr(run_local, "ThreadingHTTPServer", create_server)

    assert run_local.main() == 0
    assert imports == [(database, casefile)]
    assert servers[0].address == ("127.0.0.1", 8123)
    assert run_local.SignalLedgerHandler.visible_levels is expected_levels
    assert run_local.SignalLedgerHandler.port == 8123
    assert servers[0].handler.keywords["directory"] == str(run_local.PROJECT_ROOT)
    assert "127.0.0.1:8123" in capsys.readouterr().out


def test_local_launcher_reports_missing_casefile(tmp_path, monkeypatch):
    missing_casefile = tmp_path / "missing.json"
    monkeypatch.setattr(
        sys, "argv", ["run_local.py", "--casefile", str(missing_casefile)]
    )

    with pytest.raises(SystemExit) as error:
        run_local.main()

    assert error.value.code == 2


def test_public_web_serves_existing_casefile_public_only(tmp_path, monkeypatch):
    monkeypatch.setattr(
        run_local.os,
        "environ",
        {k: v for k, v in run_local.os.environ.items() if k != "SIGNAL_LEDGER_ALLOW_ANY_HOST"},
    )
    casefile = tmp_path / "casefile.json"
    casefile.write_text('{"title": "Paragould Test"}', encoding="utf-8")
    database = tmp_path / "case.sqlite"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_local.py",
            "--public-web",
            "--casefile",
            str(casefile),
            "--database",
            str(database),
            "--allow-protected",
        ],
    )
    monkeypatch.setattr(run_local, "available_port", lambda _port: 8124)
    imports = []
    monkeypatch.setattr(run_local, "import_case", lambda db, source: imports.append((db, source)))
    monkeypatch.setattr(run_local.SignalLedgerHandler, "visible_levels", web_security.ALL_LEVELS)

    servers = []

    class FakeServer:
        def __init__(self, address, handler):
            self.address = address
            self.handler = handler

        def serve_forever(self):
            raise KeyboardInterrupt

        def server_close(self):
            pass

    monkeypatch.setattr(run_local, "ThreadingHTTPServer", lambda addr, h: servers.append(FakeServer(addr, h)) or servers[-1])

    assert run_local.main() == 0
    assert imports == [(database, casefile)]
    assert servers[0].address == ("0.0.0.0", 8124)
    assert run_local.SignalLedgerHandler.visible_levels is web_security.PUBLIC_LEVELS
    assert run_local.SignalLedgerHandler.runtime_mode == "hosted-public-web"


def test_fetch_public_dataset_unpacks_only_evidence(tmp_path):
    import zipfile
    from scripts.fetch_public_dataset import unpack_evidence_from_zip

    archive = tmp_path / "beta.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("signal-ledger-beta/evidence/casefile.json", '{"title": "Paragould"}')
        zf.writestr("signal-ledger-beta/evidence/records.json", "[]")
        zf.writestr("signal-ledger-beta/README.md", "ignored")
        zf.writestr("../evil.txt", "blocked")

    target = tmp_path / "out_evidence"
    count = unpack_evidence_from_zip(archive, target)
    assert count == 2
    assert (target / "casefile.json").is_file()
    assert (target / "records.json").is_file()
    assert not (tmp_path / "evil.txt").exists()
