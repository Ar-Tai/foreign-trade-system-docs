"""Limited public-release checks. Not a comprehensive secret or personal-data detector."""
from __future__ import annotations
import re
import stat
from pathlib import PurePosixPath

EXCLUDE={'.git','.venv','__pycache__','.checks','dist'}
ALLOWED_DIRS={'docs','api','data','examples','schemas','scripts','tests','templates','references','.github'}
ALLOWED_ROOT_FILES={'.editorconfig','.gitattributes','.gitignore','README.md','START_HERE.md',
    'CHANGELOG.md','CONTRIBUTING.md','LICENSE_POLICY.md','SECURITY.md','requirements-docs.txt','MANIFEST.sha256'}
TEXT_SUFFIXES={'.md','.json','.py','.yml','.yaml','.txt','.csv','.tsv','.toml','.ini','.xml','.ps1','.sh'}
SECRET=re.compile(r'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)')
MAX_FILE_BYTES=10*1024*1024

def safe_relative(value):
    path=PurePosixPath(value)
    if (not value or not path.parts or path.is_absolute() or path.as_posix()!=value or
        any(x in ('.','..') for x in path.parts) or '\\' in value or ':' in value or
        any(x.endswith((' ','.')) for x in path.parts) or
        any(ord(c)<32 for c in value)):
        raise ValueError('Unsafe release path')
    return path

def private_name(value):
    name=value.casefold()
    return (name=='.env' or name.startswith('.env.') or
        name in {'secrets','secrets.json','access.txt','credentials.json','.git-credentials','.netrc'} or
        PurePosixPath(name).suffix in {'.pem','.key','.pfx','.p12'})

def linked(path):
    info=path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400))

def check_content(relative,body):
    path=safe_relative(relative)
    if any(private_name(part) for part in path.parts):raise ValueError(f'Private filename: {relative}')
    if len(body)>=MAX_FILE_BYTES:raise ValueError(f'Unexpected large file: {relative}')
    if path.suffix.casefold() in TEXT_SUFFIXES or len(path.parts)==1 and path.name.startswith('.'):
        try:text=body.decode('utf-8-sig')
        except UnicodeError:raise ValueError(f'Expected UTF-8 text: {relative}') from None
        if SECRET.search(text):raise ValueError(f'Possible credential: {relative}')
        if re.search(r'[A-Za-z]:[\\/]Users[\\/]',text):raise ValueError(f'Local personal path: {relative}')
