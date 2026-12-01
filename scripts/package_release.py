"""Reproducible public-doc package; Git-tracked working files only when .git exists."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from scripts.release_policy import (EXCLUDE, ALLOWED_DIRS, ALLOWED_ROOT_FILES,
    MAX_FILE_BYTES, check_content, linked, private_name, safe_relative)

def git_output(root,*args):
    try:
        return subprocess.run(['git','-C',str(root),*args],check=True,stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,timeout=30).stdout
    except (OSError,subprocess.SubprocessError):
        raise ValueError('Cannot read Git index; no fallback to untracked files') from None

def source_files(root):
    root=Path(root).resolve()
    if not root.is_dir():raise ValueError('Source must be a directory')
    if (root/'.git').exists():
        top=git_output(root,'rev-parse','--show-toplevel').decode('utf-8').strip()
        if Path(top).resolve()!=root:raise ValueError('Source must be the Git repository root')
        if git_output(root,'ls-files','--unmerged'):raise ValueError('Resolve index conflicts before packaging')
        names=git_output(root,'ls-files','--cached','-z').decode('utf-8').split('\0')
        names=[name for name in names if name]
    else:
        names=[]
        def walk_error(error):raise ValueError('Cannot enumerate export directory') from error
        for current,dirs,files in os.walk(root,followlinks=False,onerror=walk_error):
            current=Path(current)
            for name in list(dirs):
                if name in EXCLUDE:dirs.remove(name);continue
                if linked(current/name):raise ValueError('Linked directory is not allowed in a release')
                if private_name(name):raise ValueError('Private directory is not allowed in a release')
                if current==root and name not in ALLOWED_DIRS:raise ValueError('Unexpected root directory; review before packaging')
            names.extend((current/name).relative_to(root).as_posix() for name in files)
    result=[]
    for name in sorted(set(names)):
        rel=safe_relative(name)
        if any(private_name(p) for p in rel.parts):raise ValueError(f'Private path: {name}')
        if any(p in EXCLUDE for p in rel.parts):continue
        if rel.suffix in {'.zip','.pyc','.log'} or rel.name.endswith('.zip.sha256'):continue
        if len(rel.parts)==1 and rel.name not in ALLOWED_ROOT_FILES:raise ValueError(f'Unexpected root file: {name}')
        if len(rel.parts)>1 and rel.parts[0] not in ALLOWED_DIRS:raise ValueError(f'Unexpected root directory: {rel.parts[0]}')
        path=root
        for part in rel.parts:
            path=path/part
            if linked(path):raise ValueError(f'Linked path is not allowed: {name}')
        if not path.is_file():raise ValueError(f'Expected regular source file: {name}')
        if name!='MANIFEST.sha256':result.append(path)
    if not result:raise ValueError('No reviewed source files to package')
    return result

def package(root,output):
    root=Path(root).resolve();output=Path(output).absolute()
    checksum=output.with_name(output.name+'.sha256')
    if output.exists() or output.is_symlink() or checksum.exists() or checksum.is_symlink():
        raise ValueError('Release output or checksum already exists; use a new destination')
    selected=source_files(root)
    payload={}
    for path in selected:
        name=path.relative_to(root).as_posix()
        with path.open('rb') as stream:body=stream.read(MAX_FILE_BYTES+1)
        check_content(name,body)
        payload[name]=body
    manifest=''.join(f'{hashlib.sha256(body).hexdigest()}  {name}\n' for name,body in sorted(payload.items()))
    payload['MANIFEST.sha256']=manifest.encode('utf-8')
    output.parent.mkdir(parents=True,exist_ok=True)
    created=[]
    try:
        # Exclusive creation prevents accidental overwrites, including races.
        with output.open('xb') as stream:
            created.append(output)
            with ZipFile(stream,'w',ZIP_DEFLATED,compresslevel=9) as archive:
                for name,body in sorted(payload.items()):
                    info=ZipInfo('foreign-trade-system-docs/'+name,date_time=(1980,1,1,0,0,0))
                    info.create_system=3;info.external_attr=0o100644<<16
                    archive.writestr(info,body,compress_type=ZIP_DEFLATED,compresslevel=9)
        with ZipFile(output) as archive:
            if archive.testzip() is not None:raise ValueError('Release ZIP integrity check failed')
            if len(archive.namelist())!=len(payload):raise ValueError('Release entry count mismatch')
            for name,body in payload.items():
                if archive.read('foreign-trade-system-docs/'+name)!=body:raise ValueError('Release readback mismatch')
        digest=hashlib.sha256(output.read_bytes()).hexdigest()
        with checksum.open('x',encoding='utf-8',newline='\n') as stream:
            created.append(checksum);stream.write(f'{digest}  {output.name}\n')
    except Exception:
        for path in reversed(created):path.unlink(missing_ok=True)
        raise
    return {'files':len(selected),'manifest_entries':len(selected),'zip_bytes':output.stat().st_size,
        'sha256':digest,'selection':'git_tracked_working_tree' if (root/'.git').exists() else 'reviewed_export_allowlist',
        'secret_scan':'limited_patterns_not_a_guarantee'}

def main():
    parser=argparse.ArgumentParser(description='只打包审查范围内的文档，不提交或上传。')
    parser.add_argument('--output',type=Path,default=ROOT/'dist'/'foreign-trade-system-docs-0.3.0.zip')
    args=parser.parse_args()
    try:print(json.dumps(package(ROOT,args.output),indent=2));return 0
    except (ValueError,OSError) as e:
        print(json.dumps({'status':'failed','message':str(e) if isinstance(e,ValueError) else 'File access failed'}),file=sys.stderr)
        return 2

if __name__=='__main__':sys.exit(main())
