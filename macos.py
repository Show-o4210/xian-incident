"""Apple Vision, ScreenCaptureKit and global shortcut support for macOS 14+."""
import ctypes as ct
import os
from itertools import groupby
from threading import Event

from Foundation import NSDictionary
import objc
import Quartz as Q
import ScreenCaptureKit as SC
import Vision
from PIL import Image
from PySide6.QtCore import QTimer


async def recognize(im, scale=1):
    with objc.autorelease_pool():
        if scale != 1:
            im = im.resize(tuple(max(1, round(n * scale)) for n in im.size),
                           Image.Resampling.LANCZOS)
        data = im.convert('RGBA').tobytes()
        provider = Q.CGDataProviderCreateWithCFData(data)
        image = Q.CGImageCreate(*im.size, 8, 32, im.width * 4,
                                Q.CGColorSpaceCreateDeviceRGB(), Q.kCGImageAlphaNoneSkipLast,
                                provider, None, False, Q.kCGRenderingIntentDefault)
        request = Vision.VNRecognizeTextRequest.new()
        request.setRecognitionLanguages_(['zh-Hans', 'en-US'])
        request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        request.setUsesLanguageCorrection_(False)
        handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(image, NSDictionary.dictionary())
        ok, error = handler.performRequests_error_([request], None)
        if not ok:
            raise RuntimeError(str(error))
        chars = []
        for row, observation in enumerate(request.results()):
            for candidate in observation.topCandidates_(1):
                text = str(candidate.string())
                # Accurate Vision reports word boxes. Split each word as on Windows.
                offset = 0
                bounds = []
                for c in text:
                    length = len(c.encode('utf-16-le')) // 2
                    box, _ = candidate.boundingBoxForRange_error_((offset, length), None)
                    offset += length
                    (x, y), (w, h) = (box or observation).boundingBox()
                    bounds.append(((x, y, w, h), c))
                for (x, y, w, h), group in groupby(bounds, key=lambda item: item[0]):
                    word = [c for _, c in group]
                    step = w * im.width / scale / len(word)
                    for i, c in enumerate(word):
                        chars.append((c, x*im.width/scale + (i+.5)*step,
                                      (1-y-h/2)*im.height/scale, h*im.height/scale,
                                      row, step, len(chars)))
        return chars


def _wait(start):
    ready = Event()
    result = []

    def done(value, error):
        result.extend((value, error))
        ready.set()

    start(done)
    if not ready.wait(5):
        raise TimeoutError('屏幕捕捉超时')
    value, error = result
    if error or value is None:
        raise RuntimeError(str(error))
    return value


def capture():
    with objc.autorelease_pool():
        if not Q.CGPreflightScreenCaptureAccess() and not Q.CGRequestScreenCaptureAccess():
            raise PermissionError('请在系统设置 → 隐私与安全性 → 屏幕与系统音频录制中授权并重新启动')
        content = _wait(lambda cb: SC.SCShareableContent
                        .getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(
                            False, True, cb))
        display = next(d for d in content.displays() if d.displayID() == Q.CGMainDisplayID())
        own = [a for a in content.applications() if a.processID() == os.getpid()]
        filt = SC.SCContentFilter.alloc().initWithDisplay_excludingApplications_exceptingWindows_(
            display, own, [])
        config = SC.SCStreamConfiguration.new()
        config.setWidth_(round(display.width() * filt.pointPixelScale()))
        config.setHeight_(round(display.height() * filt.pointPixelScale()))
        config.setShowsCursor_(False)
        image = _wait(lambda cb: SC.SCScreenshotManager.captureImageWithFilter_configuration_completionHandler_(
            filt, config, cb))
        width, height = Q.CGImageGetWidth(image), Q.CGImageGetHeight(image)
        buf = bytearray(width * height * 4)
        ctx = Q.CGBitmapContextCreate(buf, width, height, 8, width * 4,
                                      Q.CGColorSpaceCreateDeviceRGB(), Q.kCGImageAlphaNoneSkipLast)
        Q.CGContextDrawImage(ctx, ((0, 0), (width, height)), image)
        return Image.frombytes('RGB', (width, height), bytes(buf), 'raw', 'RGBX')


def sample_image(text, size):
    from PySide6.QtGui import QImage, QPainter, QFont
    image = QImage(950, 160, QImage.Format_RGB32)
    image.fill(0xffffffff)
    font = QFont('PingFang SC')
    font.setPixelSize(size)
    with QPainter(image) as painter:
        painter.setFont(font)
        painter.drawText(30, 90, text)
    return Image.frombytes('RGB', (950, 160), bytes(image.bits()), 'raw', 'BGRX')


# Carbon's registered hotkeys don't require a keyboard event tap.
class Pair(ct.Structure):
    _fields_ = [('first', ct.c_uint32), ('second', ct.c_uint32)]


def register(callback):
    api = ct.CDLL('/System/Library/Frameworks/Carbon.framework/Carbon')
    ptr = ct.c_void_p
    api.GetApplicationEventTarget.restype = ptr
    target = ptr(api.GetApplicationEventTarget())
    handler, key = ptr(), ptr()
    event = Pair(0x6b657962, 5)  # 'keyb', kEventHotKeyPressed

    @ct.CFUNCTYPE(ct.c_int32, ptr, ptr, ptr)
    def pressed(call, message, data):
        QTimer.singleShot(0, callback)
        return 0

    if api.InstallEventHandler(target, pressed, 1, ct.byref(event), None, ct.byref(handler)):
        return None
    if api.RegisterEventHotKey(3, 0x1800, Pair(0x5849414e, 1), target, 0, ct.byref(key)):
        api.RemoveEventHandler(handler)
        return None

    def unregister(keep_alive=pressed):
        api.UnregisterEventHotKey(key)
        api.RemoveEventHandler(handler)
    return unregister
