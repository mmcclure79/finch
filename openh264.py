"""Finch local video helper. No web content or browser state is passed here."""
import bz2
import ctypes as c
import hashlib
import os
from pathlib import Path
import platform
import sys
import tempfile
import urllib.request

BINARIES = {
    ('linux', 'x86_64'): ('libopenh264-2.7.0-linux64.8.so', '1522f873a482923c5ec018a4415e1866898197528828c50f90fd300c94620df3'),
    ('win32', 'amd64'): ('openh264-2.7.0-win64.dll', '0ef5e7f3b38753b15c13afa0418d4d7805fa228e6adfd3e425bbf758cff1c288'),
    ('darwin', 'arm64'): ('libopenh264-2.7.0-mac-arm64.dylib', '2e1ae3cd10c08328ca03a1f304fd2a1a2a7e5658c6d5a8582101a963f7995ef0'),
    ('darwin', 'x86_64'): ('libopenh264-2.7.0-mac-x64.dylib', '31d38bcbe9348e9b44ca38dd08fa1e2af79ffce6521276449ef05e3cd39136f4'),
}
TARGET = BINARIES.get((sys.platform, platform.machine().lower()))
LIMIT = 8 << 20


def verify(data):
    if hashlib.sha256(data).hexdigest() != TARGET[1]:
        raise ValueError("OpenH264 integrity check failed")


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Unexpected download redirect")


def install(path):
    url = 'https://ciscobinary.openh264.org/' + TARGET[0] + '.bz2'
    with urllib.request.build_opener(Direct).open(url, timeout=20) as response:
        decoder = bz2.BZ2Decompressor()
        data = decoder.decompress(response.read(LIMIT), max_length=LIMIT)
        if not decoder.eof:
            raise ValueError("Invalid download")
    verify(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def number(data, pos, size=4):
    if pos + size > len(data):
        raise ValueError("Truncated MP4")
    return int.from_bytes(data[pos:pos+size], 'big')


def boxes(data, name):
    pos = 0
    while pos < len(data):
        length = number(data, pos)
        header = 8
        if length == 1:
            length = number(data, pos+8, 8)
            header = 16
        if length < header or pos + length > len(data):
            raise ValueError("Invalid MP4 box")
        if data[pos+4:pos+8] == name:
            yield data[pos+header:pos+length]
        pos += length


def box(data, name):
    value = next(boxes(data, name), None)
    if value is None:
        raise ValueError("Unsupported MP4 structure")
    return value


def units(data):
    # Non-fragmented AVC1, one sample description, constant frame duration.
    for track in boxes(box(data, b'moov'), b'trak'):
        media = box(track, b'mdia')
        if box(media, b'hdlr')[8:12] == b'vide':
            break
    else:
        raise ValueError("No video")
    table = box(box(media, b'minf'), b'stbl')
    mdhd = box(media, b'mdhd')
    scale = number(mdhd, 20 if mdhd[0] else 12)
    times = box(table, b'stts')
    sizes = box(table, b'stsz')
    count = number(sizes, 8)
    if not 0 < count <= 500000 or number(times, 4) != 1 or number(times, 8) != count:
        raise ValueError("Expected constant frame rate")
    yield max(10, min(1000, round(1000 * number(times, 12) / scale)))
    config = box(box(box(table, b'stsd')[8:], b'avc1')[78:], b'avcC')
    width = (config[4] & 3) + 1
    start = b'\0\0\0\1'
    prefix = bytearray()
    pos = 5
    for mask in (31, 255):
        n = config[pos] & mask
        pos += 1
        for _ in range(n):
            length = number(config, pos, 2)
            pos += 2
            prefix += start + config[pos:pos+length]
            pos += length
    offsets = next(boxes(table, b'stco'), None)
    step = 4
    if offsets is None:
        offsets = box(table, b'co64')
        step = 8
    mapping = box(table, b'stsc')
    row = 8
    index = 0
    for chunk in range(number(offsets, 4)):
        if row+24 <= len(mapping) and number(mapping, row+12) == chunk+1:
            row += 12
        pos = number(offsets, 8+step*chunk, step)
        for _ in range(number(mapping, row+4)):
            length = number(sizes, 4) or number(sizes, 12+4*index)
            end = pos + length
            if index >= count or end > len(data) or not 0 < length <= LIMIT:
                raise ValueError("Invalid sample")
            unit = bytearray() if index else prefix
            while pos < end:
                size = number(data, pos, width)
                pos += width
                if not size or pos+size > end:
                    raise ValueError("Invalid NAL")
                unit += start + data[pos:pos+size]
                pos += size
            yield bytes(unit)
            index += 1
    if index != count:
        raise ValueError("Missing samples")


# Cisco 2.7.0 codec_api.h C vtable and codec_def.h SBufferInfo, 64-bit ABI.
P = c.c_void_p
I = c.c_int


class Info(c.Structure):
    _fields_ = [('ready', I), ('timestamps', c.c_uint64*2), ('width', I),
                ('height', I), ('format', I), ('stride', I*2), ('planes', P*3)]


def frames(path, samples):
    with path.open('rb') as f:
        verify(f.read(LIMIT))
    lib = c.CDLL(str(path.resolve()))
    obj = P()
    if lib.WelsCreateDecoder(c.byref(obj)):
        raise ValueError("Decoder unavailable")
    table = c.cast(obj, c.POINTER(c.POINTER(P)))[0]

    def call(slot, *args):
        if c.CFUNCTYPE(I, P, *([P]*len(args)))(table[slot])(obj, *args):
            raise ValueError("OpenH264 rejected stream")

    initialized = False
    try:
        # SDecodingParam: SVideoProperty at offset 24, size 8, AVC = 0.
        params = (I*8)(0, 0, 0, 0, 0, 0, 8, 0)
        call(0, params)
        initialized = True
        planes = (P*3)()
        left = I()
        def stream():
            yield from samples
            call(9, 18, c.byref(left))
            for _ in range(left.value):
                yield None
        for sample in stream():
            info = Info()
            if sample is None:
                call(5, planes, c.byref(info))
            else:
                call(3, sample, len(sample), planes, c.byref(info))
            if info.ready:
                w, h = info.width, info.height
                if not (0 < w <= 1920 and 0 < h <= 1080 and not (w%2 or h%2)):
                    raise ValueError("Unsupported dimensions")
                pixels = bytearray()
                for i, base in enumerate(planes):
                    divisor = 2 if i else 1
                    stride = info.stride[min(i, 1)]
                    if not base or stride < w//divisor:
                        raise ValueError("Invalid plane")
                    for y in range(h//divisor):
                        pixels += c.string_at(base+y*stride, w//divisor)
                yield w, h, pixels
    finally:
        if initialized:
            c.CFUNCTYPE(I, P)(table[1])(obj)
        lib.WelsDestroyDecoder(obj)


def helper(mode, folder):
    import base64
    import struct
    path = Path(folder) / TARGET[0]
    if mode == '--install-codec':
        install(path)
        return
    name = sys.stdin.buffer.readline(32768).decode('utf8').rstrip('\n')
    if name:
        with open(name, 'rb') as source:
            data = source.read((256 << 20)+1)
        if len(data) > 256 << 20:
            raise ValueError("File too large")
    else:
        from media_samples import MP4
        data = base64.b64decode(MP4)
    samples = units(memoryview(data))
    delay = next(samples)
    for width, height, pixels in frames(path, samples):
        sys.stdout.buffer.write(struct.pack('>III', width, height, delay))
        sys.stdout.buffer.write(pixels)
        sys.stdout.buffer.flush()
        if not sys.stdin.buffer.read(1):
            break


if __name__ == '__main__':
    helper(*sys.argv[1:])
