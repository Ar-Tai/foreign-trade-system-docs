"""Release selection, integrity and limited public-data hygiene regression tests."""
import hashlib
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile
from scripts.package_release import package, source_files
from scripts.release_policy import check_content, linked, safe_relative

class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'repo';self.root.mkdir()
        (self.root/'README.md').write_text('# Demo\n',encoding='utf-8')
        (self.root/'docs').mkdir()
        (self.root/'docs/demo.md').write_text('Demo only.\n',encoding='utf-8')
        self.output=Path(self.temp.name)/'release.zip'

    def git(self,*args):
        subprocess.run(['git','-C',str(self.root),*args],check=True,capture_output=True)

    def init_git(self):
        self.git('init','-q');self.git('add','README.md','docs/demo.md')

    def test_deterministic_zip_and_manifest(self):
        first=package(self.root,self.output)
        os.utime(self.root/'README.md',(12345678,12345678))
        second=package(self.root,Path(self.temp.name)/'second.zip')
        self.assertEqual(first['sha256'],second['sha256'])
        self.assertEqual(first['files'],2)
        with ZipFile(self.output) as archive:
            manifest=archive.read('foreign-trade-system-docs/MANIFEST.sha256').decode()
            for line in manifest.splitlines():
                digest,name=line.split('  ',1)
                self.assertEqual(hashlib.sha256(archive.read('foreign-trade-system-docs/'+name)).hexdigest(),digest)
            self.assertTrue(all(info.date_time==(1980,1,1,0,0,0) for info in archive.infolist()))

    def test_git_only_includes_tracked_working_tree(self):
        self.init_git()
        (self.root/'.github/workflows').mkdir(parents=True)
        (self.root/'.github/workflows/private.yml').write_text('name: not reviewed\n',encoding='utf-8')
        (self.root/'docs/untracked.md').write_text('not reviewed\n',encoding='utf-8')
        (self.root/'README.md').write_text('# Working copy\n',encoding='utf-8')
        report=package(self.root,self.output)
        self.assertEqual(report['selection'],'git_tracked_working_tree')
        with ZipFile(self.output) as archive:
            self.assertEqual(len(archive.namelist()),3)
            self.assertEqual(archive.read('foreign-trade-system-docs/README.md'),(self.root/'README.md').read_bytes())

    def test_staged_new_document_is_included(self):
        self.init_git()
        (self.root/'docs/new.md').write_text('reviewed',encoding='utf-8')
        self.git('add','docs/new.md')
        self.assertEqual(package(self.root,self.output)['files'],3)

    def test_missing_tracked_file_fails(self):
        self.init_git();(self.root/'docs/demo.md').unlink()
        with self.assertRaises(OSError):source_files(self.root)

    def test_git_error_does_not_fall_back_to_export(self):
        (self.root/'.git').mkdir()
        with self.assertRaises(ValueError):source_files(self.root)

    def test_no_overwrite_zip_or_checksum(self):
        for existing in (self.output,self.output.with_name(self.output.name+'.sha256')):
            existing.write_text('keep',encoding='utf-8')
            with self.assertRaises(ValueError):package(self.root,self.output)
            self.assertEqual(existing.read_text(encoding='utf-8'),'keep')
            existing.unlink()

    def test_sensitive_name_in_export_rejected(self):
        for name in ('.env','.env.local','.ENV.production','credentials.json','backup.pem'):
            p=self.root/'docs'/name;p.write_text('private',encoding='utf-8')
            with self.assertRaises(ValueError):package(self.root,self.output)
            self.assertFalse(self.output.exists());p.unlink()

    def test_tracked_sensitive_file_rejected(self):
        self.init_git();p=self.root/'docs/.env.local';p.write_text('private',encoding='utf-8')
        self.git('add','docs/.env.local')
        with self.assertRaises(ValueError):package(self.root,self.output)

    def test_unknown_export_root_entries_rejected(self):
        p=self.root/'private-notes.txt';p.write_text('private',encoding='utf-8')
        with self.assertRaises(ValueError):source_files(self.root)
        p.unlink();(self.root/'unreviewed').mkdir()
        with self.assertRaises(ValueError):source_files(self.root)

    def test_export_linked_directory_rejected(self):
        with patch('scripts.package_release.linked',side_effect=lambda path:path.name=='docs'):
            with self.assertRaises(ValueError):source_files(self.root)

    def test_git_linked_parent_rejected(self):
        self.init_git()
        with patch('scripts.package_release.linked',side_effect=lambda path:path.name=='docs'):
            with self.assertRaises(ValueError):source_files(self.root)

    def test_windows_reparse_detection(self):
        fake=SimpleNamespace(lstat=lambda:SimpleNamespace(st_mode=0,st_file_attributes=0x400))
        self.assertTrue(linked(fake))

    def test_private_directory_rejected(self):
        (self.root/'docs/secrets').mkdir()
        with self.assertRaises(ValueError):source_files(self.root)

    def test_unsafe_relative_paths(self):
        for path in ('../private','/root/file','docs/../../private','C:/private','docs\\private','docs//file','docs/./file','docs/a\nb'):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):safe_relative(path)

    def test_secret_patterns_cover_yaml_csv_and_fine_grained_tokens(self):
        fake_tokens=['gh'+'p_'+'a'*36,'github'+'_pat_'+'a'*60,'A'+'KIA'+'B'*16]
        for suffix in ('.yaml','.csv','.json','.yml','.txt'):
            for token in fake_tokens:
                with self.assertRaises(ValueError) as result:
                    check_content('docs/demo'+suffix,token.encode())
                self.assertNotIn(token,str(result.exception))

    def test_packaging_rejects_secret_before_creating_output(self):
        (self.root/'docs/private.csv').write_text('gh'+'p_'+'a'*36,encoding='utf-8')
        with self.assertRaises(ValueError):package(self.root,self.output)
        self.assertFalse(self.output.exists())

    def test_failure_cleans_only_new_output(self):
        checksum=self.output.with_name(self.output.name+'.sha256')
        with patch('scripts.package_release.ZipFile',side_effect=OSError('test failure')):
            with self.assertRaises(OSError):package(self.root,self.output)
        self.assertFalse(self.output.exists());self.assertFalse(checksum.exists())
        self.assertTrue((self.root/'README.md').exists())

    def test_cache_and_dist_excluded(self):
        for folder in ('dist','.checks','__pycache__'):
            (self.root/folder).mkdir()
            (self.root/folder/'temp.txt').write_text('generated',encoding='utf-8')
        self.assertEqual(package(self.root,self.output)['files'],2)

if __name__=='__main__':unittest.main()
