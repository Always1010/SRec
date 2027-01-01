from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import deploy


class DeploymentSafetyTest(TestCase):
    def test_refuse_existing_service_or_database(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.multiple(deploy, ROOT=root, RUNTIME=root / 'runtime'))
        query = self.enterContext(patch.object(deploy.subprocess, 'check_output', return_value='loaded'))
        with self.assertRaisesRegex(SystemExit, 'rust-srec.service'):
            deploy.check_installation()
        query.return_value = 'not-found'
        deploy.RUNTIME.mkdir()
        (deploy.RUNTIME / 'library.sqlite3').touch()
        with self.assertRaisesRegex(SystemExit, 'library.sqlite3'):
            deploy.check_installation()

    def test_unauthenticated_site_stays_on_trusted_networks(self):
        self.assertEqual(deploy.networks('10.1.0.0/16'), '127.0.0.0/8,10.1.0.0/16')
        for value in ('0.0.0.0/0', '192.168.1.0/24,8.8.8.8', '10.0.0.0/7'):
            with self.subTest(value=value), self.assertRaises(SystemExit):
                deploy.networks(value)

    def test_engine_checksum_failure_does_not_replace_existing_binary(self):
        engine = Path(self.enterContext(TemporaryDirectory())) / 'rust-srec'
        engine.write_bytes(b'another architecture')
        with self.assertRaisesRegex(SystemExit, 'SHA-256'):
            deploy.artifacts.fetch(engine, 'unused', '0' * 64)
        self.assertEqual(engine.read_bytes(), b'another architecture')
