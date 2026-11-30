from pathlib import Path
import pytest
from scripts.build_policy import external_microsoft_runtime,filter_binaries
from scripts.build_policy import assert_ocr_bundle
from scripts.build_policy import normalize_external_runtime_imports
import hashlib,json,zipfile

@pytest.mark.parametrize('name',['VCRUNTIME140.dll','nested/PySide6/MSVCP140_2.dll','vcruntime140_threads.dll','ucrtbase.dll','api-ms-win-crt-runtime-l1-1-0.dll'])
def test_microsoft_prerequisites_are_detected_case_and_location_independently(name):
    assert external_microsoft_runtime(name)

def test_allowed_qt_stays_replaceable_while_runtime_and_os_copies_are_omitted(tmp_path):
    library=tmp_path/'custom-qt';system=tmp_path/'Windows';library.mkdir();system.mkdir()
    rows=[('PySide6/Qt6Core.dll',str(library/'Qt6Core.dll'),'BINARY'),
          ('PySide6/MSVCP140.dll',str(library/'MSVCP140.dll'),'BINARY'),
          ('kernel32.dll',str(system/'kernel32.dll'),'BINARY')]
    kept,excluded=filter_binaries(rows,[library],system)
    assert kept==rows[:1] and len(excluded)==2

def test_agent_library_is_rejected_even_when_parent_is_declared_allowed(tmp_path):
    path=tmp_path/'codex-primary-runtime/python313.dll'
    with pytest.raises(RuntimeError,match='Agent runtime'):
        filter_binaries([('python313.dll',str(path),'BINARY')],[tmp_path],tmp_path/'Windows')

def test_unreviewed_host_dll_cannot_silently_enter_the_package(tmp_path):
    with pytest.raises(RuntimeError,match='reviewed build-environment origin'):
        filter_binaries([('injected.dll',str(tmp_path/'other/injected.dll'),'BINARY')],[tmp_path/'approved'],tmp_path/'Windows')
    # A produced helper is a single hash-bound exception, never a trusted directory.
    helper=tmp_path/'build/DragonLensUpdater.exe';helper.parent.mkdir();helper.write_bytes(b'owned helper fixture')
    rows=[('DragonLensUpdater.exe',str(helper),'BINARY')]
    approved={str(helper.resolve()):hashlib.sha256(helper.read_bytes()).hexdigest()}
    assert filter_binaries(rows,[tmp_path/'approved'],tmp_path/'Windows',approved)[0]==rows
    helper.write_bytes(b'tampered helper fixture')
    with pytest.raises(RuntimeError,match='output changed'):
        filter_binaries(rows,[tmp_path/'approved'],tmp_path/'Windows',approved)

@pytest.mark.parametrize('case',['extra_member','wrong_file_hash','runtime_copy','wrong_zip_hash'])
def test_ocr_manifest_cannot_approve_unreviewed_archive_bytes(tmp_path,case):
    (tmp_path/'licenses').mkdir();(tmp_path/'.tools').mkdir()
    payload={'tesseract.exe':b'reviewed executable fixture'}
    if case=='extra_member':payload['unknown.dll']=b'unreviewed'
    if case=='runtime_copy':payload['vcruntime140.dll']=b'external prerequisite'
    archive=tmp_path/'.tools/ocr-runtime.zip'
    with zipfile.ZipFile(archive,'w') as output:
        for name,data in payload.items():output.writestr(name,data)
    files=[dict(path=k,sha256=hashlib.sha256(v).hexdigest()) for k,v in payload.items() if case!='extra_member' or k=='tesseract.exe']
    if case=='wrong_file_hash':files[0]['sha256']='0'*64
    manifest=dict(zip_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),files=files)
    if case=='wrong_zip_hash':manifest['zip_sha256']='0'*64
    (tmp_path/'licenses/ocr-source-build-manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(RuntimeError):assert_ocr_bundle(tmp_path)


def test_numpy_runtime_alias_uses_external_prerequisite_without_modifying_code(tmp_path):
    import importlib.util,pefile
    source=Path(importlib.util.find_spec('numpy').origin).parent/'_core'
    source=next(source.glob('_multiarray_umath*.pyd'))
    target=tmp_path/'_internal/numpy/_core'/source.name;target.parent.mkdir(parents=True);target.write_bytes(source.read_bytes())
    before=pefile.PE(data=source.read_bytes());old_imports={e.dll for e in before.DIRECTORY_ENTRY_IMPORT}
    assert any(b'msvcp140-' in name.lower() for name in old_imports)
    result=normalize_external_runtime_imports(tmp_path)
    assert len(result['changed_files'])==1
    after=pefile.PE(data=target.read_bytes());new_imports={e.dll for e in after.DIRECTORY_ENTRY_IMPORT}
    assert b'MSVCP140.dll' in new_imports
    assert not any(b'msvcp140-' in name.lower() for name in new_imports)
    assert {n for n in old_imports if not n.lower().startswith(b'msvcp140-')}==new_imports-{b'MSVCP140.dll'}
    for section in before.sections:
        if section.Characteristics & 0x20000000:
            changed=next(s for s in after.sections if s.Name==section.Name)
            assert section.get_data()==changed.get_data()
    assert normalize_external_runtime_imports(tmp_path)['changed_files']==[]
    assert not list(tmp_path.rglob('MSVCP140*.dll'))
    before.close();after.close()
