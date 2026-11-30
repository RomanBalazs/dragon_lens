"""Read PE resources and compare every launcher-icon image with approved ICO."""
import struct,hashlib
from pathlib import Path
import pefile

def embedded_icon(exe,ico):
    source=Path(ico).read_bytes();reserved,kind,count=struct.unpack_from('<HHH',source)
    assert (reserved,kind)==(0,1)
    approved={}
    for i in range(count):
        w,h,colors,zero,planes,bits,length,offset=struct.unpack_from('<BBBBHHII',source,6+i*16)
        approved[(w or 256,h or 256)]=hashlib.sha256(source[offset:offset+length]).hexdigest()
    pe=pefile.PE(str(exe));icons={};groups=[]
    try:
        for resource in pe.DIRECTORY_ENTRY_RESOURCE.entries:
            if resource.id==3:
                for entry in resource.directory.entries:
                    for language in entry.directory.entries:
                        data=language.data.struct;icons[(entry.id,language.id)]=pe.get_data(data.OffsetToData,data.Size)
            elif resource.id==14:
                for entry in resource.directory.entries:
                    for language in entry.directory.entries:
                        data=language.data.struct;groups.append((language.id,pe.get_data(data.OffsetToData,data.Size)))
        assert groups,'EXE has no launcher icon group'
        verified={}
        for language,group in groups:
            _,kind,n=struct.unpack_from('<HHH',group);assert kind==1
            frames={}
            for i in range(n):
                w,h,_,_,_,_,length,identifier=struct.unpack_from('<BBBBHHIH',group,6+i*14)
                raw=icons[(identifier,language)];assert len(raw)==length
                frames[(w or 256,h or 256)]=hashlib.sha256(raw).hexdigest()
            assert frames==approved,'EXE launcher-icon images differ from approved ICO'
            verified[str(language)]={f'{w}x{h}':digest for (w,h),digest in frames.items()}
        return dict(passed=True,frames=verified,ico_sha256=hashlib.sha256(source).hexdigest())
    finally:pe.close()
