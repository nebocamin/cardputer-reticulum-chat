import fcntl
import mmap
import os
import struct

try:
    import numpy as np
except ImportError:
    np = None

FBIOGET_VSCREENINFO = 0x4600
FBIOGET_FSCREENINFO = 0x4602

VAR_FMT = "8I"
FIX_FMT = "16sLIIIIHHHILIIHHH"


def _read_var_screeninfo(fd):
    buf = bytearray(160)
    fcntl.ioctl(fd, FBIOGET_VSCREENINFO, buf)
    xres, yres, _xres_v, _yres_v, _xoff, _yoff, bpp, _grayscale = struct.unpack_from(
        VAR_FMT, buf, 0
    )
    return xres, yres, bpp


def _read_fix_screeninfo(fd):
    buf = bytearray(max(struct.calcsize(FIX_FMT), 160))
    fcntl.ioctl(fd, FBIOGET_FSCREENINFO, buf)
    fields = struct.unpack_from(FIX_FMT, buf)
    return fields[2], fields[9]


def _to_rgb565(image):
    if np is not None:
        arr = np.asarray(image, dtype=np.uint16)
        red = (arr[..., 0] >> 3) & 0x1F
        green = (arr[..., 1] >> 2) & 0x3F
        blue = (arr[..., 2] >> 3) & 0x1F
        return ((red << 11) | (green << 5) | blue).astype("<u2").tobytes()

    out = bytearray()
    pixels = image.load()
    width, height = image.size
    for y in range(height):
        for x in range(width):
            red, green, blue = pixels[x, y]
            value = ((red >> 3) << 11) | ((green >> 2) << 5) | (blue >> 3)
            out.append(value & 0xFF)
            out.append((value >> 8) & 0xFF)
    return bytes(out)


class Framebuffer:
    def __init__(self, device=None):
        self.device = device or os.environ.get(
            "APPLAUNCH_LINUX_FBDEV_DEVICE", "/dev/fb0"
        )
        self.fd = None
        self.mm = None
        self.width = 320
        self.height = 170
        self.line_length = 640

    def open(self):
        self.fd = os.open(self.device, os.O_RDWR)
        try:
            width, height, bpp = _read_var_screeninfo(self.fd)
            if bpp != 16:
                raise RuntimeError("expected 16 bpp RGB565, got {} bpp".format(bpp))
            memory_length, line_length = _read_fix_screeninfo(self.fd)
            self.mm = mmap.mmap(
                self.fd, memory_length, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE
            )
            self.width = width
            self.height = height
            self.line_length = line_length
        except Exception:
            os.close(self.fd)
            self.fd = None
            raise

    def show(self, image):
        if image.size != (self.width, self.height):
            image = image.resize((self.width, self.height))
        frame = _to_rgb565(image)
        row_bytes = self.width * 2
        if self.line_length == row_bytes:
            self.mm.seek(0)
            self.mm.write(frame)
            return
        for y in range(self.height):
            self.mm.seek(y * self.line_length)
            self.mm.write(frame[y * row_bytes : (y + 1) * row_bytes])

    def close(self):
        if self.mm is not None:
            try:
                self.mm.close()
            finally:
                self.mm = None
        if self.fd is not None:
            try:
                os.close(self.fd)
            finally:
                self.fd = None
