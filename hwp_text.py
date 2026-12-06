"""Extract body text from HWP 5.x (OLE2) files without external services.

Reads BodyText/SectionN streams, inflates raw-deflate when the FileHeader flag says so,
and collects PARA_TEXT records (tag 67). Encrypted or distribution-protected files
raise ValueError so callers can record the failure instead of storing empty text.
"""
import struct
import zlib

import olefile

PARA_TEXT = 67
# Extended control codes occupy 8 WCHARs in PARA_TEXT: the code plus 7 payload units.
# Skip the payload, otherwise table/field bytes leak into the text as CJK noise (e.g. 捤獥汤捯).
EXTENDED_CONTROLS = {1, 2, 3, 11, 12, 14, 15, 16, 17, 18, 21, 22, 23}
LINE_CONTROLS = {10, 13}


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


def _para_text(body):
    units = [struct.unpack('<H', body[i:i + 2])[0] for i in range(0, len(body) - 1, 2)]
    out, i = [], 0
    while i < len(units):
        code = units[i]
        if 0xD800 <= code <= 0xDFFF:
            # Lone surrogates cannot be stored as UTF-8 and would abort the whole notice save.
            pass
        elif code >= 32:
            out.append(chr(code))
        elif code in EXTENDED_CONTROLS:
            i += 7
        elif code in LINE_CONTROLS:
            out.append('\n')
        elif code == 9:
            out.append('\t')
        elif code in (30, 31):
            out.append(' ')
        i += 1
    return ''.join(out)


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
                    lines.append(_para_text(body))
        return '\n'.join(lines)
    finally:
        ole.close()
