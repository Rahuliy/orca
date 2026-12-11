"""Inactive narrow proposal. Not imported by any consumed parser/controller.

The caller would have to compute verified_outer_digest from the bounded raw bytes,
after authenticated compressed input and checksum validation, inside its reviewed
parser. This function is not an archive validator or authority to accept an input.
"""
OUTER_SHA256 = '23f706b71d387f309effb90910568121f52506d1991b68df199a9fef4241374f'

def strict_text(field):
    parts=field.split(b'\0',1)
    if len(parts)==2 and any(parts[1]): raise ValueError('TAR field junk after NUL')
    return parts[0].decode('utf-8','strict')

def prefix_text(header, header_offset, verified_outer_digest):
    if (len(header)==512 and verified_outer_digest==OUTER_SHA256 and header_offset==0
        and header[257:265]==b'ustar\x0000' and header[156:157]==b'5'
        and strict_text(header[:100]).rstrip('/')=='express'
        and header[345:476]==b'\0'*131 and header[476:500]==b'15113375750\0'*2):
        return ''
    return strict_text(header[345:500])
