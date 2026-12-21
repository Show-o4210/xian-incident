import asyncio
from collections import defaultdict, deque
from threading import Event
import sys
import time
import math
import ctypes
from ctypes.wintypes import POINT
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QImage, QPixmap
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QComboBox, QSpinBox, QPlainTextEdit, QSplitter, QScrollArea
from PIL import ImageGrab, Image, ImageChops
from pypinyin import lazy_pinyin
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
from winrt.windows.storage.streams import Buffer

MODES = ['精准', '谐音', '空耳', '魔怔']
TARGET = '蒋介石'
SOUNDS = ['jiang', 'jie', 'shi']
NEAR = ['jiang jin jian qiang xiang', 'jie jia jue qie xie', 'shi si chi zhi']
INKS = ('#ff3038', '#00b9ed', '#ff9617', '#a076ff',
        '#00c67d', '#fa489e', '#347afd', '#a4c623')


def group_color(index):
    if index < len(INKS):
        return QColor(INKS[index])
    # Spread extra hues out instead of immediately repeating the palette.
    return QColor.fromHsv((index*137+27)%360, 207, 227)


@lru_cache(None)
def sound(c):
    return lazy_pinyin(c)[0]


# GB2312 level 1 is a heuristic for common characters. Familiar variants
# and deliberately supported homophones need no extra pass.
RADICALS = frozenset('卩阝氵亻扌忄讠纟钅饣犭礻衤辶灬冫艹宀囗刂彳疒丬爫罒丷亠彡廴巛攵糹訁釒飠卪')
FAMILIAR = frozenset('蒋蔣介石讲講江姜将將疆僵奖獎酱醬降匠浆界届屆解节節接街结結借阶階杰傑姐诫戒时時十史是事世市式诗詩师師失食实實识識使试試士尸屍示室')

@lru_cache(None)
def uncommon(c):
    code = c.encode('gb2312',errors='ignore')
    return c not in FAMILIAR and not (len(code)==2 and 0xb0 <= code[0] <= 0xd7)


class Readings(list):
    def __init__(self):
        super().__init__()
        self.sources = defaultdict(list)

    def record(self, label, chars):
        for a in chars:
            if '一' <= a[0] <= '鿿':
                self.sources[a[0]].append((label,a))

    def evidence(self, a):
        return list(dict.fromkeys(label for label,b in self.sources[a[0]]
                                  if same_spot(a,b)))


def describe_hits(readings, paths):
    lines = []
    for n,path in enumerate(paths,1):
        lines.append(f'第 {n} 组   '+' → '.join(c for c,_ in blocks(path)))
        for a in path:
            labels = readings.evidence(a) if isinstance(readings, Readings) else []
            lines.append(f'  {a[0]}  {sound(a[0])}   '+ ' / '.join(labels))
    return '\n'.join(lines)


def match_all(chars, mode, evidence=None, rejected=None):
    groups = [[], [], []]
    for i, (c, x, y, h, *meta) in enumerate(chars):
        if not '一' <= c <= '鿿':
            continue
        for k in range(3):
            cost = (0 if c == TARGET[k] else
                    1 if mode and sound(c) == SOUNDS[k] else
                    2 if mode >= 2 and sound(c) in NEAR[k].split() else None)
            if cost is not None:
                if mode != 3:
                    reason = None
                    if c in RADICALS:
                        reason = '独立偏旁'
                    elif uncommon(c) and (h < 1 or evidence is None or len(evidence(chars[i])) < 2):
                        reason = '生僻字未获两遍确认'
                    if reason:
                        if rejected is not None:
                            rejected.add(f'{c} ({sound(c)}) · {reason}')
                        break
                groups[k].append((i, cost, chars[i]))
                break
    candidates = [''.join(dict.fromkeys(a[0] for _,_,a in g)) or '—' for g in groups]
    locked = []
    taken = set()
    # Lock phrases before maximizing the number of scattered matches.
    # For each middle, try both possible contiguous pairs, then same-line triples.
    for tier in range(4):
        options = []
        for j,penalty,b in groups[1]:
            if j in taken:
                continue
            sides = [[],[]]
            for side,choices in zip((-1,1),sides):
                for i,cost,a in groups[side+1]:
                    if i in taken or (i-j)*side <= 0:
                        continue
                    d = math.hypot(a[1]-b[1],a[2]-b[2])
                    if d > 900 or abs(i-j)>100:
                        continue
                    tight = abs(i-j)==1 and adjacent(a,b)
                    if tier < 2 and not tight:
                        continue
                    if tier == 3 and a[4]!=b[4]:
                        continue
                    choices.append((d+cost*55,i,tight,cost))
            if not all(sides):
                continue
            for left in sides[0]:
                for right in sides[1]:
                    tight = left[2]+right[2]
                    costs = (left[3],penalty,right[3])
                    if tier == 0 and any(costs):
                        continue
                    if tier == 1 and max(costs)>1:
                        continue
                    if tier == 2 and not tight:
                        continue
                    options.append((-tight,left[0]+right[0]+penalty*55,left[1],j,right[1]))
        for _,_,i,j,k in sorted(options):
            if not taken.intersection((i,j,k)):
                locked.append([chars[i],chars[j],chars[k]])
                taken.update((i,j,k))
    groups = [[entry for entry in g if entry[0] not in taken] for g in groups]
    # Unit-capacity flow: source → 蒋 → 介(in/out) → 石 → sink.
    # Reverse edges let a later group reclaim a closer or indispensable letter.
    source, sink = -1, -2
    graph = defaultdict(list)
    def edge(u,v,cost):
        forward = [v,cost,1,None]
        reverse = [u,-cost,0,forward]
        forward[3] = reverse
        graph[u].append(forward)
        graph[v].append(reverse)
        return forward

    for i,cost,_ in groups[0]:
        edge(source,i,cost*55)
    for i,cost,_ in groups[2]:
        edge(i,sink,cost*55)
    links = []
    for j,penalty,b in groups[1]:
        out = j+len(chars)
        middle = edge(j,out,penalty*55)
        sides = [[],[]]
        for side,choices in zip((-1,1),sides):
            for i,_,a in groups[1+side]:
                d = math.hypot(a[1]-b[1],a[2]-b[2])
                if mode < 3 and (not 0 < (i-j)*side <= 100 or d > 900):
                    continue
                bonus = 300 if abs(i-j)==1 and adjacent(a,b) else 0
                u,v = (i,j) if side < 0 else (out,i)
                choices.append((a,edge(u,v,round(d)-bonus)))
        links.append((middle,b,sides))

    total = 0
    while True:
        dist = {source:0}
        prev = {}
        queue = deque([source])
        queued = {source}
        while queue:
            u = queue.popleft()
            queued.remove(u)
            for arc in graph[u]:
                v,cost,cap,_ = arc
                if cap and dist[u]+cost < dist.get(v,math.inf):
                    dist[v] = dist[u]+cost
                    prev[v] = (u,arc)
                    if v not in queued:
                        queued.add(v)
                        queue.append(v)
        if sink not in prev:
            break
        total += dist[sink]
        v = sink
        while v != source:
            v,arc = prev[v]
            arc[2] = 0
            arc[3][2] = 1

    paths = []
    for middle,b,sides in links:
        if not middle[2]:
            a,c = [next(ch for ch,arc in side if not arc[2]) for side in sides]
            paths.append([a,b,c])
    return locked+paths,total,candidates


def match(chars, mode, details=False):
    paths,score,candidates = match_all(chars,mode)
    result = paths[0] if paths else None
    return (result,score if paths else math.inf,candidates) if details else result


def adjacent(a,b):
    h = max(a[3], b[3])
    return (a[4] == b[4] and abs(a[2]-b[2]) < .48*h and
            abs(a[1]-b[1]) <= .5*(a[5]+b[5]) + .55*h)


def blocks(path):
    parts = []
    for a in path or []:
        if parts and a[6] == parts[-1][-1][6]+1 and adjacent(parts[-1][-1], a):
            parts[-1].append(a)
        else:
            parts.append([a])
    boxes = []
    for part in parts:
        rect = QRectF()
        for c,x,y,h,line,w,index in part:
            rect = rect.united(QRectF(x-w/2,y-h/2,w,h))
        boxes.append((''.join(a[0] for a in part),rect))
    return boxes


async def recognize(im, scale=1):
    engine = OcrEngine.try_create_from_language(Language('zh-Hans-CN'))
    if not engine:
        raise RuntimeError('缺少 Windows 简体中文 OCR')
    scale = min(scale, OcrEngine.max_image_dimension / max(im.size))
    if scale != 1:
        im = im.resize(tuple(int(n*scale) for n in im.size), Image.Resampling.LANCZOS)
    raw = im.convert('RGBA').tobytes('raw', 'BGRA')
    buf = Buffer(len(raw))
    buf.length = len(raw)
    memoryview(buf)[:] = raw
    chars = []
    with SoftwareBitmap(BitmapPixelFormat.BGRA8, *im.size, BitmapAlphaMode.IGNORE) as bmp:
        bmp.copy_from_buffer(buf)
        result = await engine.recognize_async(bmp)
        for row,line in enumerate(result.lines):
            for word in line.words:
                r = word.bounding_rect
                step = r.width / max(1, len(word.text))
                for i, c in enumerate(word.text):
                    chars.append((c, r.x/scale + step*(i+.5)/scale, (r.y+r.height/2)/scale, r.height/scale, row, step/scale, len(chars)))
    return chars



STILL_SECONDS = .65
SAMPLE_SECONDS = .15


def capture():
    frame = ImageGrab.grab(include_layered_windows=True)
    pt = POINT()
    if ctypes.windll.user32.GetPhysicalCursorPos(ctypes.byref(pt)):
        frame.info['pointer'] = (pt.x,pt.y)
    return frame


def screen_delta(first, latest):
    # Ignore both cursor footprints, never the entire path between them.
    # Keep the original pixels for OCR and the preview.
    delta = ImageChops.difference(first, latest)
    for frame in (first,latest):
        if 'pointer' in frame.info:
            x,y = frame.info['pointer']
            delta.paste(0,(x-48,y-48,x+64,y+64))
    return delta


def moved(first, latest, ratio=.001, delta=None):
    if first.size != latest.size:
        return True
    if delta is None:
        delta = screen_delta(first,latest)
    return sum(delta.histogram()[20:]) > ratio * first.width * first.height


def same_spot(a,b):
    return (abs(a[1]-b[1]) < .55*max(a[5],b[5]) and
            abs(a[2]-b[2]) < .55*max(a[3],b[3]))


def priority(path):
    tight = sum(b[6]==a[6]+1 and adjacent(a,b) for a,b in zip(path,path[1:]))
    if tight == 2:
        if ''.join(a[0] for a in path)==TARGET:
            return 0
        if [sound(a[0]) for a in path]==SOUNDS:
            return 1
    if tight:
        return 2
    if len({a[4] for a in path})==1 and path[0][6]<path[1][6]<path[2][6]:
        return 3
    return 4


def merge_readings(readings):
    paths,used = [],[]
    # An intact word from any pass wins over a longer list of fragments.
    matches = [p for _,_,batch,_,_ in readings for p in batch]
    for path in sorted(matches,key=priority):
        if not any(same_spot(a,b) for a in path for b in used):
            paths.append(path)
            used.extend(path)
    return sorted(paths,key=lambda p:(p[1][2],p[1][1]))


def fused_words(batches):
    # Only combine literal glyphs with consistent baseline, size and spacing.
    columns = [[],[],[]]
    for chars in batches:
        for a in chars:
            if a[0] in TARGET:
                col = columns[TARGET.index(a[0])]
                if not any(same_spot(a,b) for b in col):
                    col.append(a)
    words,regions = [],[]
    for b in columns[1]:
        ends = []
        for side in (-1,1):
            choices = []
            for a in columns[1+side]:
                h = max(b[3],a[3])
                gap = (a[1]-b[1])*side
                if (min(b[3],a[3]) >= .65*h and abs(a[2]-b[2]) < .32*h
                        and .56*h <= gap <= 1.45*h):
                    choices.append((abs(gap-h)+abs(a[2]-b[2]),a))
            ends.append(min(choices)[1] if choices else None)
        if all(ends):
            words.append([(a[0],a[1],a[2],a[3],0,a[5],i)
                          for i,a in enumerate((ends[0],b,ends[1]))])
        elif any(ends):
            h = b[3]
            regions.append(tuple(round(v) for v in
                           (b[1]-6*h,b[2]-1.2*h,b[1]+6*h,b[2]+1.2*h)))
    return words,regions


def read_screen(im,mode,cancel,notify):
    readings,batches,labels = Readings(),[],[]
    green = im.getchannel('G')
    for label,source,scale in [('原图 1×',im,1),('原图 1.5×',im,1.5),
                               ('绿色通道 1.5×',green,1.5)]:
        notify('正在识别 · '+label)
        chars = asyncio.run(recognize(source,scale))
        if cancel.is_set():
            return []
        batches.append(chars)
        labels.append(label)
    words,regions = fused_words(batches)
    if regions:
        notify('局部复查中…')
        for x,y,r,b in regions[:8]:
            if cancel.is_set():
                return []
            x,y = max(0,x),max(0,y)
            crop = green.crop((x,y,min(r,im.width),min(b,im.height)))
            local = asyncio.run(recognize(crop,2))
            labels.append("局部复查 2×")
            batches.append([(c,u+x,v+y,h,row,w,i) for c,u,v,h,row,w,i in local])
        words,_ = fused_words(batches)
    for label,chars in zip(labels,batches):
        readings.record(label,chars)
    for label,chars in zip(labels,batches):
        rejected = set()
        paths,score,candidates = match_all(chars,mode,readings.evidence,rejected)
        rows = {}
        for c,_,_,_,row,_,_ in chars:
            rows[row] = rows.get(row,'') + c
        raw = '\n'.join(rows.values())
        if rejected:
            raw = '已过滤  '+'，'.join(sorted(rejected))+'\n\n'+raw
        readings.append((score,label,paths,candidates,raw))
    readings.sort(key=lambda e:(-len(e[2]),e[0]))
    if words:
        readings.append((0,'跨遍对齐及局部复查',words,list(TARGET),
                         '仅合并位置、字号和间距相符的原字'))
    return readings


def scan(mode, previous, cancel, notify):
    notify('等待画面静止 · 0.65 秒')
    im = capture()
    anchor = im.convert('L')
    since = time.monotonic()
    while not cancel.wait(SAMPLE_SECONDS):
        im = capture()
        gray = im.convert('L')
        now = time.monotonic()
        if moved(anchor,gray):
            anchor,since = gray,now
        elif now-since >= STILL_SECONDS:
            break
    if cancel.is_set():
        return None
    if previous is not None and im.size == previous.size and screen_delta(previous,im).getbbox() is None:
        return None
    notify('正在识别…')
    start = time.monotonic()
    readings = read_screen(im,mode,cancel,notify)
    if cancel.is_set():
        return None
    paths = merge_readings(readings)
    latest = capture().convert('L')
    if gray.size != latest.size:
        return 'moved'
    delta = screen_delta(gray,latest)
    if moved(gray,latest,delta=delta):
        return 'moved'
    # Even a small scrolling panel can move fewer than 0.1% of screen pixels.
    for path in paths:
        for _,x,y,h,_,w,_ in path:
            area = (int(x-w/2)-2,int(y-h/2)-2,int(x+w/2)+2,int(y+h/2)+2)
            patch = delta.crop(area)
            if sum(patch.histogram()[20:]) > .025*patch.width*patch.height:
                return 'moved'
    return im, readings, time.monotonic()-start


def ease(x):
    x = max(0., min(1., x))
    return x*x*(3-2*x)


def stroke(p, point, fraction, width, color):
    # Draw in short segments so pen pressure can follow the hand.
    end = ease(fraction)
    prev = point(0)
    pen = QPen(color)
    pen.setCapStyle(Qt.RoundCap)
    for j in range(1, math.ceil(end*80)+1):
        u = min(j/80, end)
        cur = point(u)
        pen.setWidthF(width*(.78 + .23*math.sin(math.pi*u) + .06*math.sin(17*u)))
        p.setPen(pen)
        p.drawLine(prev,cur)
        prev = cur


def draw(p, groups, scale, seconds=2):
    for color,boxes in groups:
        draw_group(p,boxes,scale,seconds,color)


def draw_group(p, boxes, scale, seconds, color):
    p.setRenderHint(QPainter.Antialiasing)
    last = None
    for i, (_, box) in enumerate(boxes):
        center = box.center()*scale
        rx = box.width()*scale*.55 + 6
        ry = box.height()*scale*.56 + 5
        phase = seconds/.3 - 2*i
        if last and phase > -1:
            origin, ax, ay = last
            d = center-origin
            length = max(1,math.hypot(d.x(),d.y()))
            def edge(x,y):
                return 1/max(.001,math.hypot(d.x()/x,d.y()/y))
            a,b = edge(ax,ay), 1-edge(rx,ry)
            if a < b:
                bend = QPointF(-d.y(),d.x())*(min(13,length*.03)/length)
                def line(u):
                    return origin + d*(a+(b-a)*u) + bend*(4*u*(1-u))
                stroke(p,line,phase+1,2.8,color)
        if phase <= 0:
            break

        def loop(u):
            theta = -1.95 + u*6.85
            x = (rx + .8*math.sin(theta*3+i))*math.cos(theta)
            y = (ry + .65*math.sin(theta*4)) * math.sin(theta)
            return center + QPointF(x, y-.06*x+2*u-1)

        stroke(p,loop,phase,3.4,color)
        if len(boxes) > 1 and phase >= .93:
            # Order within this color only. Leave one-piece matches unobstructed.
            x = max(8,center.x()-.68*rx)
            y = center.y()-.8*ry
            if y < 8:
                y = center.y()+.8*ry
            tag = QRectF(x-7.5,y-7.5,15,15)
            p.save()
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(tag)
            font = QFont('Segoe UI')
            font.setPixelSize(12)
            font.setBold(True)
            p.setFont(font)
            p.setPen(QColor('#10131a'))
            p.drawText(tag,Qt.AlignCenter,str(i+1))
            p.restore()
        last = center,rx,ry


class Overlay(QWidget):
    finished = Signal()

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint |
                         Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput |
                         Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.timer = QTimer(self, interval=16)
        self.timer.timeout.connect(self.tick)

    def reveal(self, boxes):
        self.setGeometry(QApplication.primaryScreen().geometry())
        self.boxes = boxes
        self.start = time.monotonic()
        self.show()
        self.timer.start(16)
        self.update()

    def stop(self):
        self.timer.stop()
        self.hide()
        self.finished.emit()

    def tick(self):
        elapsed = time.monotonic()-self.start
        if elapsed >= 5.5:
            self.stop()
            return
        # No redraws while the completed annotation is still.
        if 1.55 <= elapsed < 5:
            self.timer.setInterval(max(16,int((5-elapsed)*1000)))
        else:
            self.timer.setInterval(16)
        self.update()

    def paintEvent(self,event):
        p = QPainter(self)
        elapsed = time.monotonic()-self.start
        p.setOpacity(1-ease((elapsed-5)/.5))
        draw(p,self.boxes,1/self.devicePixelRatioF(),elapsed)
        p.end()


class Monitor(QWidget):
    progress = Signal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle('西安事变  /  识别现场')
        self.resize(1110,610)
        self.setStyleSheet("""
            QWidget {background:#171b22;color:#edf0f6;font:10pt 'Microsoft YaHei UI'}
            QPushButton,QComboBox {background:#303949;padding:7px 14px;border-radius:5px}
            QPushButton:hover {background:#465571}
            QPushButton:checked {background:#ac303b}
            QPlainTextEdit {background:#101319;border:none;padding:10px}
        """)
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.mode = QComboBox()
        self.mode.addItems(MODES)
        self.mode.setCurrentIndex(1)
        self.run = QPushButton('开始监控')
        self.run.setCheckable(True)
        self.once = QPushButton('单次识别')
        self.replay = QPushButton('重播标注')
        self.replay.setEnabled(False)
        self.replay.setToolTip('按上次命中时的屏幕位置重画')
        self.cooldown = QSpinBox()
        self.cooldown.setRange(0,600)
        self.cooldown.setPrefix('冷却 ')
        self.cooldown.setSuffix(' 秒')
        self.cooldown.setSpecialValueText('冷却关闭')
        self.cooldown.setToolTip('仅限制自动监控中相同文字、相同位置的重复演出')
        self.zoom = QPushButton('原尺寸')
        self.zoom.setCheckable(True)
        quitbtn = QPushButton('退出')
        for w in (self.mode,self.run,self.once,self.replay,self.cooldown,self.zoom,quitbtn):
            bar.addWidget(w)
        self.status = QLabel('就绪 · 仅识别主屏，窗口可最小化')
        bar.insertWidget(6,self.status,1)
        self.hit = QLabel('点击单次识别，检查屏幕和识别原文')
        self.hit.setStyleSheet('color:#ff9898;font-size:16px;padding:6px')
        layout.addWidget(self.hit)
        split = QSplitter()
        layout.addWidget(split,1)
        self.view = QScrollArea()
        self.preview = QLabel()
        self.view.setWidget(self.preview)
        self.view.setAlignment(Qt.AlignCenter)
        split.addWidget(self.view)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        split.addWidget(self.text)
        split.setSizes([620,340])
        self.overlay = Overlay()
        self.last_boxes = []
        self.overlay.finished.connect(self.after_show)
        self.replay.clicked.connect(lambda: self.play(self.last_boxes))
        self.pool = ThreadPoolExecutor(1)
        self.job = self.previous = self.pix = None
        self.recent = {}
        self.cancel = Event()
        self.progress.connect(self.show_progress)
        self.due = 0
        self.run.toggled.connect(self.toggle)
        self.once.clicked.connect(self.single)
        self.mode.currentIndexChanged.connect(self.reset_frame)
        self.zoom.toggled.connect(self.fit)
        quitbtn.clicked.connect(self.close)
        self.timer = QTimer(self,interval=100)
        self.timer.timeout.connect(self.poll)
        self.timer.start()

    def show_progress(self,message):
        if self.job and not self.cancel.is_set():
            self.status.setText(message)

    def reset_frame(self):
        self.previous = None
        self.recent.clear()
        self.due = 0

    def controls(self):
        ready = self.job is None and not self.overlay.isVisible()
        self.mode.setEnabled(ready)
        self.once.setEnabled(not self.run.isChecked() and not self.overlay.isVisible())
        self.once.setText('取消识别' if self.job and not self.automatic else '单次识别')
        self.replay.setEnabled(ready and bool(self.last_boxes))
        self.run.setEnabled(ready or self.run.isChecked())

    def play(self, boxes):
        if boxes and not self.job and not self.overlay.isVisible():
            self.overlay.reveal(boxes)
            self.controls()

    def after_show(self):
        self.due = time.monotonic()+.25
        self.controls()

    def toggle(self,on):
        if not on:
            self.cancel.set()
        self.run.setText('暂停监控' if on else '开始监控')
        self.reset_frame()
        if self.overlay.isVisible():
            self.overlay.stop()
        self.controls()
        self.status.setText('监控中' if on else '已暂停')

    def single(self):
        if self.job:
            self.cancel.set()
            self.status.setText('已取消')
        else:
            self.submit()

    def submit(self):
        if self.job or self.overlay.isVisible():
            return
        self.automatic = self.run.isChecked()
        self.mode.setEnabled(False)
        self.once.setEnabled(False)
        self.cancel = Event()
        self.status.setText('等待画面静止 · 0.65 秒')
        self.job = self.pool.submit(scan,self.mode.currentIndex(),
                                    self.previous if self.automatic else None,
                                    self.cancel,self.progress.emit)
        self.controls()

    def fit(self):
        if self.pix:
            pix = self.pix if self.zoom.isChecked() else self.pix.scaled(
                self.view.viewport().size(),Qt.KeepAspectRatio,Qt.SmoothTransformation)
            self.preview.setPixmap(pix)
            self.preview.resize(pix.size())

    def resizeEvent(self,event):
        QTimer.singleShot(0,self.fit)

    def poll(self):
        now = time.monotonic()
        if not self.job:
            if self.run.isChecked() and now >= self.due and not self.overlay.isVisible():
                self.submit()
            return
        if not self.job.done():
            return
        job,self.job = self.job,None
        self.controls()
        if self.cancel.is_set():
            return
        self.due = now+.65
        try:
            data = job.result()
        except Exception as exc:
            self.run.setChecked(False)
            self.status.setText('识别失败')
            self.text.setPlainText(str(exc))
            return
        if data == 'moved':
            self.submit()
            return
        if not data:
            self.status.setText('监控中 · 画面未变化')
            return
        im, readings, elapsed = data
        self.previous = im
        selected = merge_readings(readings)
        groups = [blocks(path) for path in selected]
        self.status.setText(f'{"监控中" if self.run.isChecked() else "单次完成"} · {elapsed:.2f} 秒')
        self.hit.setText(f'{self.mode.currentText()}  /  命中 {len(groups)} 组')
        summary = describe_hits(readings,selected)
        self.text.setPlainText((summary or '未命中')+'\n\n'+'\n\n'.join(
            f'【{s} OCR】  {len(paths)} 组'+
            '\n候选   '+'  /  '.join(candidates)+'\n\n'+(raw or '未读到文字')
            for _,s,paths,candidates,raw in readings))
        raw = im.tobytes()
        self.pix = QPixmap.fromImage(QImage(raw,*im.size,im.width*3,QImage.Format_RGB888))
        painter = QPainter(self.pix)
        colored = [(group_color(i),boxes) for i,boxes in enumerate(groups)]
        draw(painter,colored,1)
        painter.end()
        self.fit()
        if groups:
            self.last_boxes = colored
            self.previous = None
            wait = self.cooldown.value()
            self.recent = {k:v for k,v in self.recent.items() if now-v < wait}
            visible = []
            for color,boxes in colored:
                signature = tuple((c,round(r.x()/10),round(r.y()/10)) for c,r in boxes)
                if self.automatic and signature in self.recent:
                    continue
                if self.automatic and wait:
                    self.recent[signature] = now
                visible.append((color,boxes))
            if len(visible) < len(groups):
                self.status.setText(f'{len(groups)-len(visible)} 组冷却中')
            self.play(visible)
            self.controls()

    def closeEvent(self,event):
        self.timer.stop()
        self.cancel.set()
        self.overlay.close()
        QApplication.quit()


if __name__ == '__main__':
    from PySide6.QtCore import QLockFile, QDir
    app = QApplication(sys.argv)
    lock = QLockFile(QDir.tempPath()+'/xian-ocr-tray.lock')
    if not lock.tryLock(0):
        sys.exit(0)
    monitor = Monitor()
    monitor.show()
    if not ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(int(monitor.winId())),0x11):
        monitor.hit.setText('窗口无法排除，请最小化后监控')
    app.exec()
    monitor.pool.shutdown()
