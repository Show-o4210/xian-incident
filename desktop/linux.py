"""KDE Plasma (Wayland / X11) 适配：KWin 截图、KGlobalAccel 全局快捷键、Tesseract 中文 OCR。"""
import asyncio
import io
import os
import select
import shutil
import subprocess
import sys
import threading
import time

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QKeySequence

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = getattr(sys, '_MEIPASS', HERE)  # PyInstaller one-dir bundle keeps data in _internal
TESSDATA = os.path.join(BASE, 'tessdata')
HOTKEY = 'Ctrl+Alt+F'

# KGlobalAccel actionId: [componentUnique, actionUnique, componentFriendly, actionFriendly]
ACTION = ['xian-incident', 'freeze', '西安事变', '冻结搜查']
FLAG_SET_PRESENT = 1 << 1

_state = {'screen': None}
_thread = threading.local()


# ---------------------------------------------------------------- KWin 截图

def configure(screen=None):
    """记录主屏输出名（KWin 输出名，如 eDP-1）。在主线程拿到 QScreen 后调用。"""
    if screen:
        _state['screen'] = str(screen)
    return _state['screen']


def _fallback_screen():
    try:
        from PySide6.QtGui import QGuiApplication
        screen = QGuiApplication.primaryScreen()
        if screen and screen.name():
            return screen.name()
    except Exception:
        pass
    raise RuntimeError('未找到主屏：请先调用 linux.configure(QScreen.name())')


def _conn():
    """每线程一条带 fd 支持的 session bus 连接。"""
    conn = getattr(_thread, 'conn', None)
    if conn is None:
        from jeepney.io.blocking import open_dbus_connection
        conn = _thread.conn = open_dbus_connection(bus='SESSION', enable_fds=True)
    return conn


def _drop_conn():
    conn = getattr(_thread, 'conn', None)
    _thread.conn = None
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def _shot_addr():
    from jeepney import DBusAddress
    return DBusAddress('/org/kde/KWin/ScreenShot2',
                       bus_name='org.kde.KWin',
                       interface='org.kde.KWin.ScreenShot2')


def _read_exact(fd, count, timeout=10.0):
    data = bytearray()
    deadline = time.monotonic() + timeout
    while len(data) < count:
        remain = deadline - time.monotonic()
        if remain <= 0:
            raise RuntimeError(f'KWin 截图数据超时（{len(data)}/{count} 字节）')
        ready, _, _ = select.select([fd], [], [], min(remain, .5))
        if not ready:
            continue
        chunk = os.read(fd, min(1 << 20, count - len(data)))
        if not chunk:
            break
        data += chunk
    return data


class _CaptureCancelled(RuntimeError):
    """KWin reported a transient ScreenShot2 cancellation."""


def capture():
    """抓取一帧。KWin 偶尔瞬时取帧失败返回 Error.Cancelled（输出重配、翻页超时等），短重试。"""
    for attempt in range(3):
        try:
            return _capture_once()
        except _CaptureCancelled:
            if attempt == 2:
                raise
            time.sleep(0.15)


def _capture_once():
    """通过 org.kde.KWin.ScreenShot2 抓取主屏原生分辨率帧（RGBA/BGRA 原始缓冲），返回 PIL RGB 图像。

    hide-caller-windows 默认开启，KWin 会隐藏本进程自己的窗口（悬浮条、监控窗）。
    KWin 在另一个线程写 fd，信号量到达后需按结果里的 stride*height 读满。
    """
    from jeepney import HeaderFields, MessageType, new_method_call
    name = _state['screen'] or _fallback_screen()
    r, w = os.pipe()
    try:
        options = {
            'include-cursor': ('b', False),
            'native-resolution': ('b', True),
            'hide-caller-windows': ('b', True),
        }
        msg = new_method_call(_shot_addr(), 'CaptureScreen', 'sa{sv}h', (name, options, w))
        try:
            reply = _conn().send_and_get_reply(msg, timeout=10)
        except Exception:
            _drop_conn()
            raise
        if reply.header.message_type == MessageType.error:
            text = reply.body[0] if reply.body else 'KWin ScreenShot2 调用失败'
            if reply.header.fields.get(HeaderFields.error_name) == 'org.kde.KWin.ScreenShot2.Error.Cancelled':
                raise _CaptureCancelled(str(text))
            raise RuntimeError(str(text))
        body = reply.body[0] if reply.body else {}
        os.close(w)
        w = -1
        width = int(body['width'][1])
        height = int(body['height'][1])
        stride = int(body['stride'][1])
        fmt = int(body['format'][1])
        kind = body.get('type', ('s', 'raw'))[1]
        if width <= 0 or height <= 0:
            raise RuntimeError(f'KWin 返回了无效的截图尺寸: {body!r}')
        if kind != 'raw':
            raise RuntimeError(f'KWin 返回了不支持的截图类型: {body!r}')
        rawmode = {16: 'RGBX', 17: 'RGBA'}.get(fmt)  # QImage::Format_RGBX8888 / RGBA8888
        if rawmode is None:
            raise RuntimeError(f'不支持的 KWin 截图像素格式 {fmt}: {body!r}')
        need = stride * height
        data = _read_exact(r, need)
    finally:
        if w >= 0:
            try:
                os.close(w)
            except OSError:
                pass
        try:
            os.close(r)
        except OSError:
            pass
    if len(data) != need:
        raise RuntimeError(f'KWin 截图数据不完整: {len(data)}/{need} 字节')
    im = Image.frombuffer('RGB', (width, height), bytes(data), 'raw', rawmode, stride, 1).convert('RGB')
    im.info['scale'] = float(body.get('scale', ('d', 1.0))[1])
    return im


# ---------------------------------------------------------------- Tesseract OCR

def _system_env():
    """Keep PyInstaller's private libraries out of system OCR and font tools."""
    env = os.environ.copy()
    if getattr(sys, 'frozen', False):
        if 'LD_LIBRARY_PATH_ORIG' in env:
            env['LD_LIBRARY_PATH'] = env['LD_LIBRARY_PATH_ORIG']
        else:
            env.pop('LD_LIBRARY_PATH', None)
    return env


def _tesseract():
    exe = os.environ.get('XIAN_TESSERACT') or shutil.which('tesseract')
    if not exe:
        raise RuntimeError('缺少 Tesseract OCR，请安装 tesseract 与 chi_sim 语言包')
    return exe


def _ocr(im, scale=1, threads=1):
    scale = float(scale or 1)
    if scale != 1:
        size = (max(1, int(im.width * scale)), max(1, int(im.height * scale)))
        source = im.resize(size, Image.Resampling.LANCZOS)
    else:
        source = im
    if source.mode != 'L':
        # Tesseract 内部本就转灰度；直接送灰度 PNG 更小、解码更快。
        source = source.convert('L')
    buf = io.BytesIO()
    source.save(buf, format='PNG')
    psm = os.environ.get('XIAN_PSM', '6')
    cmd = [_tesseract(), 'stdin', 'stdout', '-l', 'chi_sim', '--psm', psm, '--dpi', '300',
           '-c', 'tessedit_create_tsv=1', '-c', 'tessedit_create_txt=0']
    if os.path.isfile(os.path.join(TESSDATA, 'chi_sim.traineddata')):
        cmd += ['--tessdata-dir', TESSDATA]
    env = _system_env()
    env['OMP_THREAD_LIMIT'] = str(max(1, int(threads or 1)))
    proc = subprocess.run(cmd, input=buf.getvalue(), capture_output=True, env=env, timeout=30)
    if proc.returncode != 0:
        err = proc.stderr.decode('utf-8', 'replace').strip()[-300:]
        raise RuntimeError('Tesseract OCR 失败: ' + err)
    chars = []
    rows = {}
    for line in proc.stdout.decode('utf-8', 'replace').splitlines()[1:]:
        cols = line.split('\t')
        if len(cols) < 12 or cols[0] != '5':
            continue
        text = cols[11].strip()
        if not text:
            continue
        try:
            left, top, width, height = (int(cols[i]) for i in (6, 7, 8, 9))
        except ValueError:
            continue
        if width <= 0 or height <= 0:
            continue
        row = rows.setdefault((cols[2], cols[3], cols[4]), len(rows))
        step = width / len(text)
        for i, c in enumerate(text):
            chars.append((c, (left + step * (i + .5)) / scale, (top + height / 2) / scale,
                          height / scale, row, step / scale, len(chars)))
    return chars


async def recognize(im, scale=1, threads=1):
    # Tesseract 是阻塞进程调用；丢到工作线程，保持与 Windows/macOS 相同的 async 接口。
    return await asyncio.to_thread(_ocr, im, scale, threads)


# ---------------------------------------------------------------- 测试用样张

def font_file():
    try:
        out = subprocess.run(['fc-match', '-f', '%{file}', 'Noto Sans CJK SC'],
                             capture_output=True, text=True, env=_system_env(), timeout=5)
        path = out.stdout.strip()
        if out.returncode == 0 and path and os.path.isfile(path):
            return path
    except Exception:
        pass
    for path in ('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
                 '/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc',
                 '/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc',
                 '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc'):
        if os.path.isfile(path):
            return path
    raise RuntimeError('缺少中文字体 Noto Sans CJK SC')


def sample_image(text, size=48):
    im = Image.new('RGB', (950, 160), 'white')
    font = ImageFont.truetype(font_file(), size)
    ImageDraw.Draw(im).text((30, 30), text, font=font, fill='black')
    return im


# ---------------------------------------------------------------- KGlobalAccel 全局快捷键

class _Relay(QObject):
    pressed = Signal()


_listeners = []


def _kga_addr():
    from jeepney import DBusAddress
    return DBusAddress('/kglobalaccel', bus_name='org.kde.kglobalaccel',
                       interface='org.kde.KGlobalAccel')


def _call(conn, method, signature, body):
    from jeepney import MessageType, new_method_call
    reply = conn.send_and_get_reply(new_method_call(_kga_addr(), method, signature, body), timeout=5)
    if reply.header.message_type == MessageType.error:
        text = reply.body[0] if reply.body else '未知错误'
        raise RuntimeError(f'KGlobalAccel.{method} 失败: {text}')
    return reply.body


def _key_code(seq=HOTKEY):
    keys = QKeySequence(seq)
    if keys.isEmpty():
        return 0
    return int(keys[0].toCombined())


def register(callback, seq=HOTKEY):
    """注册全局快捷键 freeze，回调通过 Qt 信号投递回主线程。

    成功返回注销函数（调用后停止监听并 unRegister），失败返回 None。
    """
    try:
        from jeepney import MatchRule, MessageType, message_bus
        from jeepney.io.blocking import open_dbus_connection
        code = _key_code(seq)
        if not code:
            return None
        conn = open_dbus_connection(bus='SESSION')
        try:
            action = list(ACTION)
            _call(conn, 'doRegister', 'as', (action,))
            keys = _call(conn, 'setShortcut', 'asaiu', (action, [code], FLAG_SET_PRESENT))[0]
            if not keys:
                _call(conn, 'unRegister', 'as', (action,))
                return None
            component = _call(conn, 'getComponent', 's', ('xian-incident',))[0]
            listen = open_dbus_connection(bus='SESSION')
            rule = MatchRule(type='signal', interface='org.kde.kglobalaccel.Component',
                             member='globalShortcutPressed', path=component)
            listen.send_and_get_reply(message_bus.AddMatch(rule), timeout=5)
        finally:
            conn.close()
        relay = _Relay()
        relay.pressed.connect(callback)
        entry = {'relay': relay, 'listen': listen, 'stop': threading.Event(), 'thread': None}

        def pump():
            try:
                while not entry['stop'].is_set():
                    msg = listen.receive()
                    if msg.header.message_type != MessageType.signal:
                        continue
                    from jeepney import HeaderFields
                    fields = msg.header.fields
                    if (fields.get(HeaderFields.member) != 'globalShortcutPressed' or
                            fields.get(HeaderFields.interface) != 'org.kde.kglobalaccel.Component'):
                        continue
                    if len(msg.body) >= 2 and msg.body[1] == 'freeze':
                        relay.pressed.emit()
            except Exception:
                pass

        def unregister():
            if entry['stop'].is_set():
                return
            entry['stop'].set()
            try:
                listen.close()
            except Exception:
                pass
            try:
                conn2 = open_dbus_connection(bus='SESSION')
                try:
                    _call(conn2, 'unRegister', 'as', (action,))
                finally:
                    conn2.close()
            except Exception:
                pass
            if entry in _listeners:
                _listeners.remove(entry)

        thread = threading.Thread(target=pump, name='xian-kglobalaccel', daemon=True)
        entry['thread'] = thread
        _listeners.append(entry)
        thread.start()
        return unregister
    except Exception:
        return None
