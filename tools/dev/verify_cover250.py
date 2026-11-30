"""After-fix actual WindowsOCR + shared raster; never overwrite baseline evidence."""
from pathlib import Path
script=Path(__file__).with_name('diagnose_cover250.py')
source=script.read_text(encoding='utf-8')
source=source.replace("OUT=QA/'diagnostic'","OUT=QA/'diagnostic-after'")
source=source.replace('diagnostic-before.json','diagnostic-after.json')
# D1's final expanded rectangle was not an independent glyph reproduction.
# Keep real-OCR 1/2/3-line cases; the valid regrouping reproduction is D2/tests.
start=source.index('    image,truth,known=fixture(2)\n    # Same occurrence')
end=source.index('finally:backend.close()',start)
source=source[:start]+source[end:]
exec(compile(source,str(script),'exec'))
