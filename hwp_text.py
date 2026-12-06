"""Extract body text from HWP 5.x (OLE2) files without external services.

Reads BodyText/SectionN streams, inflates raw-deflate when the FileHeader flag says so,
and collects PARA_TEXT records (tag 67). Encrypted or distribution-protected files
raise ValueError so callers can record the failure instead of storing empty text.
"""
import struct
import zlib

import olefile

PARA_TEXT = 67


def _records(data):
    i = 0
    while i + 4 <= len(data):
        header = struct.unpack('<I', data[i:i + 4])[0]
        tag, size = header & 0x3FF, (header >> 20) & 0xFFF
        i += 4
        if size == 0xFFF:
            size = struct.unpack('<I', data[i:i + 4])[0]
            i += 4
        yield tag, data[i:i + size]
        i += size


def extract_text(path):
    ole = olefile.OleFileIO(path)
    try:
        flags = struct.unpack('<I', ole.openstream('FileHeader').read()[36:40])[0]
        if flags & 0x2 or flags & 0x4:
            raise ValueError('encrypted or distribution-protected HWP')
        compressed = bool(flags & 0x1)
        sections = sorted((s for s in ole.listdir() if s[0] == 'BodyText'), key=lambda s: s[1])
        if not sections:
            raise ValueError('no BodyText sections')
        lines = []
        for section in sections:
            raw = ole.openstream('/'.join(section)).read()
            data = zlib.decompress(raw, -15) if compressed else raw
            for tag, body in _records(data):
                if tag == PARA_TEXT:
                    text = body.decode('utf-16-le', errors='ignore')
                    lines.append(''.join(ch for ch in text if ch >= ' ' or ch in '\n\t'))
        return '\n'.join(lines)
    finally:
        ole.close()
