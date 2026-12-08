import importlib.util
from pathlib import Path
import tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('export_installation',ROOT/'tools/export_installation.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class ExportTests(unittest.TestCase):
    def test_excludes_state_music_keys_and_environment(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for n,t in {'main.py':'print(1)','config.json':'{}','song.mp3':'media','.env':'secret','password.key':'secret','requirements.txt':'numpy==1.0'}.items():(p/n).write_text(t)
            approved,skipped=m.collect(p)
            self.assertEqual({n for n,_ in approved},{'main.py','requirements.txt'})
            self.assertEqual(len(skipped),4)
    def test_excludes_private_key_embedded_in_source(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'bad.py').write_text('x="-----BEGIN OPENSSH PRIVATE KEY-----"')
            self.assertEqual(m.collect(p)[0],[])
    def test_does_not_export_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'a.py').write_text('pass');(p/'link.py').symlink_to(p/'a.py')
            self.assertEqual([n for n,_ in m.collect(p)[0]],['a.py'])

class ReleaseToolingTests(unittest.TestCase):
    def _load(self, name, relpath):
        spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_update_manifest_matches_committed_manifest_with_lf(self):
        import json
        mod = self._load('hnls_update_manifest', 'tools/update_manifest.py')
        raw = (ROOT / 'release-manifest.json').read_bytes()
        self.assertNotIn(b'\r', raw)
        self.assertEqual(json.loads(raw.decode('utf-8')), mod.payload())

    def test_bootstrap_render_preserves_utf8_and_lf(self):
        mod = self._load('hnls_bootstrap_release', 'tools/bootstrap_release.py')
        with tempfile.TemporaryDirectory() as d:
            tmp_root = Path(d)
            (tmp_root / 'setup.sh').write_text(
                "#!/usr/bin/env bash\nDEFAULT_REPOSITORY=''\nDEFAULT_VERSION=''\nprintf 'Downloading\u2026\\n'\n",
                encoding='utf-8',
                newline='\n',
            )
            rendered = mod.render(tmp_root, 'TestOwner/HNLS', '0.1.0-rc.16')
            self.assertIn('DEFAULT_REPOSITORY=TestOwner/HNLS', rendered)
            self.assertIn('DEFAULT_VERSION=0.1.0-rc.16', rendered)
            self.assertIn('Downloading\u2026', rendered)
            self.assertNotIn('\r', rendered)
            out = tmp_root / 'hnls-setup.sh'
            out.write_text(rendered, encoding='utf-8', newline='\n')
            raw = out.read_bytes()
            self.assertNotIn(b'\r', raw)
            self.assertIn('Downloading\u2026'.encode('utf-8'), raw)

    def test_validate_rejects_crlf_shell_script(self):
        import re
        from unittest.mock import patch
        mod = self._load('hnls_validate', 'tools/validate.py')
        scripts = {
            'setup.sh': b'#!/usr/bin/env bash\nset -euo pipefail\n',
            'install.sh': b'#!/usr/bin/env bash\nexec python3 install.py "$@"\n',
        }
        for bad in ('setup.sh', 'install.sh'):
            with self.subTest(script=bad):
                with tempfile.TemporaryDirectory() as d:
                    root = Path(d)
                    for rel in ['README.md', 'VERSION', 'THIRD_PARTY.md', 'docs/RELEASE_STATUS.md',
                                'src/controller/server/main.py', 'src/receiver/receiver.py']:
                        p = root / rel
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_text('pass\n', encoding='utf-8', newline='\n')
                    for name, content in scripts.items():
                        (root / name).write_bytes(content.replace(b'\n', b'\r\n') if name == bad else content)
                    with patch.object(mod, 'ROOT', root):
                        with self.assertRaisesRegex(AssertionError, f'{re.escape(bad)}.*LF'):
                            mod.validate()

if __name__=='__main__':unittest.main()
