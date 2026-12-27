import asyncio
import os
from collections import defaultdict, deque
from threading import Event
import sys
import time
import math
import ctypes
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QImage, QPixmap, QIcon
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QComboBox, QSpinBox, QPlainTextEdit, QSplitter, QScrollArea
from PIL import ImageGrab, Image, ImageChops
from pypinyin import lazy_pinyin
MAC = sys.platform == 'darwin'
LINUX = sys.platform.startswith('linux')
RESOURCE_BASE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
APP_ID = 'xian-incident'
if MAC:
    import macos
elif LINUX:
    import linux
else:
    from ctypes.wintypes import POINT, MSG
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
    from winrt.windows.storage.streams import Buffer

MODES = ['精准', '谐音', '空耳', '魔怔']
TARGETS = [
    ('蒋介石', ['jiang', 'jie', 'shi'],
     ['jiang jin jian qiang xiang', 'jie jia jue qie xie', 'shi si chi zhi']),
    ('宋美龄', ['song', 'mei', 'ling'],
     ['song zong cong zhong chong seng xiong',
      'mei fei wei bei pei men mi',
      'ling lin ning ming qing xing ying jing ting']),
]
INKS = ('#ff3038', '#00b9ed', '#ff9617', '#a076ff',
        '#00c67d', '#fa489e', '#347afd', '#a4c623')


def platform_style(css):
    if MAC:
        return css.replace('Microsoft YaHei UI', 'PingFang SC').replace('Segoe UI', 'Helvetica Neue')
    if LINUX:
        return css.replace('Microsoft YaHei UI', 'Noto Sans CJK SC').replace('Segoe UI', 'Noto Sans')
    return css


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
FAMILIAR = frozenset('蒋蔣介石讲講江姜将將疆僵奖獎酱醬降匠浆界届屆解节節接街结結借阶階杰傑姐诫戒时時十史是事世市式诗詩师師失食实實识識使试試士尸屍示室'
                   '宋松送颂誦耸聳怂慫讼訟淞嵩菘悚竦崧忪凇鬆每梅妹媒煤眉霉枚玫媚魅昧镁酶莓楣湄嵋寐'
                   '龄齡零灵靈铃鈴凌玲陵菱岭嶺领領令另伶羚聆翎苓泠瓴囹绫綾棱')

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


def _match_target(chars, target, sounds, near, mode, evidence, rejected, taken):
    groups = [[], [], []]
    for i, (c, x, y, h, *meta) in enumerate(chars):
        if i in taken or not '一' <= c <= '鿿':
            continue
        for k in range(3):
            cost = (0 if c == target[k] else
                    1 if mode and sound(c) == sounds[k] else
                    2 if mode >= 2 and sound(c) in near[k].split() else None)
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
                    # A real adjacent pair may span distant columns to complete a name.
                    if tier != 2 and (d > 900 or abs(i-j)>100):
                        continue
                    tight = abs(i-j)==1 and adjacent(a,b)
                    if tier < 2 and not tight:
                        continue
                    if tier == 3 and a[4]!=b[4]:
                        continue
                    choices.append((d+cost*55,i,tight,cost))
            if not all(sides):
                continue
            if tier == 2:
                # Avoid the Cartesian product of two lists of distant characters.
                pairs = [(a,b) for a in sides[0] if a[2] for b in sides[1]]
                pairs.extend((a,b) for b in sides[1] if b[2] for a in sides[0] if not a[2])
            else:
                pairs = ((a,b) for a in sides[0] for b in sides[1])
            for left,right in pairs:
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
    # Unit-capacity flow: source → first char → second(in/out) → third → sink.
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
    where = {id(a): i for i, a in enumerate(chars)}
    for path in paths:
        taken.update(where[id(a)] for a in path)
    return locked+paths,total,candidates,taken


def match_all(chars, mode, evidence=None, rejected=None):
    paths, candidates, taken = [], [], set()
    total = 0
    for target, sounds, near in TARGETS:
        found, score, cand, taken = _match_target(
            chars, target, sounds, near, mode, evidence, rejected, taken)
        paths += found
        total += score
        candidates += cand
    return paths, total, candidates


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


async def recognize(im, scale=1, threads=1):
    if MAC:
        return await macos.recognize(im, scale)
    if LINUX:
        return await linux.recognize(im, scale, threads)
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
    if MAC:
        return macos.capture()
    if LINUX:
        return linux.capture()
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
        text = ''.join(a[0] for a in path)
        readings = [sound(a[0]) for a in path]
        for target, sounds, near in TARGETS:
            if text == target:
                return 0
            if readings == sounds:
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


def fused_words(batches,mode=0):
    # Align real observations by position, independent of OCR word/line boundaries.
    def aligned(left,right,steps):
        h = max(left[3],right[3])
        gap = (right[1]-left[1])/steps
        return (min(left[3],right[3]) >= .65*h and
                abs(left[2]-right[2]) < .32*h and .60*h <= gap <= 1.45*h)

    words,regions = [],[]
    def retry(x,y,h):
        if not any(l <= x <= r and t <= y <= b for l,t,r,b in regions):
            regions.append(tuple(round(v) for v in
                           (x-5*h,y-1.25*h,x+5*h,y+1.25*h)))

    for target, sounds, near in TARGETS:
        columns = [[],[],[]]
        for chars in batches:
            for a in chars:
                c = a[0]
                if c in target:
                    k = target.index(c)
                elif mode and c in FAMILIAR and sound(c) in sounds:
                    k = sounds.index(sound(c))
                else:
                    continue
                col = columns[k]
                hit = next((i for i,b in enumerate(col) if same_spot(a,b)),None)
                if hit is None:
                    col.append(a)
                elif c == target[k] and col[hit][0] != c:
                    col[hit] = a

        for b in columns[1]:
            ends = []
            for side in (-1,1):
                choices = []
                for a in columns[1+side]:
                    left,right = (a,b) if side < 0 else (b,a)
                    if aligned(left,right,1):
                        gap = abs(a[1]-b[1])
                        choices.append((abs(gap-b[3])+abs(a[2]-b[2]),a))
                ends.append(min(choices)[1] if choices else None)
            if all(ends):
                words.append([(a[0],a[1],a[2],a[3],0,a[5],i)
                              for i,a in enumerate((ends[0],b,ends[1]))])
            elif any(ends):
                retry(b[1],b[2],b[3])

        # Missing middle: use both flanks to request a fresh crop, never infer a glyph.
        for a in columns[0]:
            for c in columns[2]:
                if aligned(a,c,2) and not any(same_spot(a,p[0]) and same_spot(c,p[2]) for p in words):
                    retry((a[1]+c[1])/2,(a[2]+c[2])/2,max(a[3],c[3]))
    return words,regions


CPU = max(1, os.cpu_count() or 1)


def recognize_passes(passes, cancel):
    """Run (label, image, scale) OCR passes; KDE/Linux uses parallel Tesseract processes."""
    async def run():
        workers = max(1, min(len(passes), CPU))
        # Tesseract's OpenMP scaling saturates early; >2 threads per pass adds
        # contention instead of speed once all 4 passes run at once.
        threads = max(1, min(2, CPU // workers))
        sem = asyncio.Semaphore(workers)

        async def one(image, scale):
            async with sem:
                if cancel.is_set():
                    return []
                return await recognize(image, scale, threads)

        return await asyncio.gather(*(one(image, scale) for _, image, scale in passes))
    return asyncio.run(run())
def word_candidates(words):
    out = []
    for target, sounds, near in TARGETS:
        cols = [[], [], []]
        for p in words:
            if [sound(a[0]) for a in p] == sounds or ''.join(a[0] for a in p) == target:
                for i, a in enumerate(p):
                    cols[i].append(a[0])
        out += [''.join(dict.fromkeys(c)) or '—' for c in cols]
    return out


def read_screen(im,mode,cancel,notify):
    readings,batches,labels = Readings(),[],[]
    green = im.getchannel('G')
    passes = [('原图 1×',im,1),('原图 1.5×',im,1.5),
              ('绿色通道 1.5×',green,1.5),('缩小 0.65×',im,.65)]
    if LINUX:
        notify('正在识别 · 4 个通道并行')
        results = recognize_passes(passes, cancel)
    else:
        results = []
        for label,source,scale in passes:
            notify('正在识别 · '+label)
            if cancel.is_set():
                return []
            results.append(asyncio.run(recognize(source, scale)))
    if cancel.is_set():
        return []
    for (label,_,_),chars in zip(passes,results):
        batches.append(chars)
        labels.append(label)
    words,regions = fused_words(batches,mode)
    if regions:
        notify('局部复查中…')
        jobs = []
        for x,y,r,b in regions[:8]:
            x,y = max(0,x),max(0,y)
            area = (x,y,min(r,im.width),min(b,im.height))
            # Normalize big display text as well as enlarging small print.
            zoom = min(3,max(.4,80/(b-y)))
            for label,source,scale in [('局部原图',im,zoom),('局部绿色通道',green,2)]:
                jobs.append((f"{label} {scale:.2f}×",source.crop(area),scale,x,y))
        if LINUX:
            local_results = recognize_passes([(l,s,sc) for l,s,sc,_,_ in jobs], cancel)
        else:
            local_results = []
            for _,source,scale,_,_ in jobs:
                if cancel.is_set():
                    return []
                local_results.append(asyncio.run(recognize(source, scale)))
        if cancel.is_set():
            return []
        for (label,_,_,x,y),local in zip(jobs,local_results):
            labels.append(label)
            batches.append([(c,u+x,v+y,h,row,w,i) for c,u,v,h,row,w,i in local])
        words,_ = fused_words(batches,mode)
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
        readings.append((0,'跨遍对齐及局部复查',words,word_candidates(words),
                         '按位置、字号和间距合并原字或常用同音字'))
    return readings


def scan(mode, previous, cancel, notify):
    notify('等待画面静止 · 0.65 秒')
    im = capture()
    # Allow small desktop animations on macOS and KDE (pets, widgets, clocks).
    # Each matched glyph is rechecked for movement below.
    motion_limit = .01 if (MAC or LINUX) else .001
    anchor = im.convert('L')
    since = time.monotonic()
    while not cancel.wait(SAMPLE_SECONDS):
        im = capture()
        gray = im.convert('L')
        now = time.monotonic()
        if moved(anchor,gray,motion_limit):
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
    if moved(gray,latest,motion_limit,delta=delta):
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
            font = QFont('Helvetica Neue' if MAC else 'Noto Sans CJK SC' if LINUX else 'Segoe UI')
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
        if MAC:
            # Qt.Tool panels normally disappear when another app takes focus.
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.timer = QTimer(self, interval=16)
        self.timer.timeout.connect(self.tick)
        self.frame_scale = None

    def reveal(self, boxes):
        self.setGeometry(QApplication.primaryScreen().geometry())
        self.boxes = boxes
        self.start = time.monotonic()
        if LINUX:
            # Wayland clamps full-screen-sized ordinary windows short of the
            # screen edge, so cover the whole screen explicitly.
            self.showFullScreen()
        else:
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
        # KWin reports the logical-to-physical scale of its capture. Qt can
        # round fractional scaling, so prefer the capture's own ratio.
        scale = 1/self.frame_scale if self.frame_scale else 1/self.devicePixelRatioF()
        draw(p,self.boxes,scale,elapsed)
        p.end()


def frozen_scan(im, mode, cancel, notify):
    start = time.monotonic()
    readings = read_screen(im,mode,cancel,notify)
    return im,readings,time.monotonic()-start


class FrozenView(QWidget):
    dismissed = Signal()

    def __init__(self):
        super().__init__(None,Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle('西安事变 · 冻结搜查')
        self.bar = QWidget(self)
        self.bar.setStyleSheet(platform_style("""
            QWidget {background:#161d28;color:white;font:10pt 'Microsoft YaHei UI';border-radius:8px}
            QPushButton {background:#354358;padding:6px 10px}
            QPushButton:hover {background:#536988}
        """))
        layout = QHBoxLayout(self.bar)
        self.label = QLabel()
        layout.addWidget(self.label)
        for title,action in [('←',lambda:self.step(-1)),('→',lambda:self.step(1)),
                             ('全部',self.all_groups),('显隐 Space',self.toggle_ink),
                             ('退出 Esc',self.close)]:
            button = QPushButton(title)
            button.setFocusPolicy(Qt.NoFocus)
            button.clicked.connect(action)
            layout.addWidget(button)

    def open_frame(self,im,mode):
        self.mode = mode
        self.groups = []
        self.current = None
        self.ink = True
        raw = im.tobytes()
        self.frame = QPixmap.fromImage(QImage(raw,*im.size,im.width*3,QImage.Format_RGB888))
        self.setGeometry(QApplication.primaryScreen().geometry())
        if MAC:
            # Native fullscreen creates a Space that can pull in the panel on exit.
            # The frameless window already covers the primary screen.
            self.show()
        else:
            self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.message('正在识别…')

    def message(self,text):
        self.label.setText(f'  冻结搜查   /   {self.mode}   ·   {text}  ')
        self.bar.adjustSize()
        self.bar.move((self.width()-self.bar.width())//2,16)

    def step(self,direction):
        if self.groups:
            if self.current is None:
                self.current = 0 if direction>0 else len(self.groups)-1
            else:
                self.current = (self.current+direction)%len(self.groups)
            self.ink = True
            boxes = self.groups[self.current][1]
            self.message(f'{self.current+1} / {len(self.groups)}   '+' → '.join(c for c,_ in boxes))
            self.update()

    def all_groups(self):
        if self.groups:
            self.current = None
            self.ink = True
            self.message(f'命中 {len(self.groups)} 组')
            self.update()

    def toggle_ink(self):
        self.ink = not self.ink
        self.update()

    def keyPressEvent(self,event):
        actions = {Qt.Key_Escape:self.close,Qt.Key_Space:self.toggle_ink,
                   Qt.Key_Left:lambda:self.step(-1),Qt.Key_Right:lambda:self.step(1),
                   Qt.Key_A:self.all_groups}
        action = actions.get(event.key())
        if action:
            action()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self,event):
        # Move the controls away from any words underneath them.
        if event.button()==Qt.LeftButton:
            y = self.height()-self.bar.height()-16 if self.bar.y()==16 else 16
            self.bar.move(self.bar.x(),y)
        elif event.button()==Qt.RightButton:
            self.close()

    def paintEvent(self,event):
        p = QPainter(self)
        # OCR uses physical pixels. Keep native screen captures pixel-perfect,
        # including fractional desktop scaling and rounded logical widths.
        ratio = self.devicePixelRatioF()
        w,h = self.frame.width(),self.frame.height()
        native = abs(self.width()*ratio-w)<=1 and abs(self.height()*ratio-h)<=1
        if native:
            scale = 1/ratio
        else:
            scale = min(self.width()/w,self.height()/h)
        p.fillRect(self.rect(),Qt.black)
        if not native:
            p.translate((self.width()-w*scale)/2,(self.height()-h*scale)/2)
        p.drawPixmap(QRectF(0,0,w*scale,h*scale),self.frame,QRectF(self.frame.rect()))
        if self.ink:
            groups = self.groups if self.current is None else [self.groups[self.current]]
            draw(p,groups,scale)
        p.end()

    def closeEvent(self,event):
        self.groups = []
        self.frame = QPixmap()
        self.dismissed.emit()
        event.accept()


class CaptureBar(QWidget):
    """Compact controls. Monitor owns all capture state and worker jobs."""
    def __init__(self, monitor):
        super().__init__(None,Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.monitor = monitor
        self.setWindowTitle('西安事变 · 抓捕控制')
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(platform_style("""
            QLabel, QPushButton {font: 13px 'Microsoft YaHei UI'; color:#e6edf6;
                                  background:transparent; border:0; padding:0}
            QLabel#name {font-weight:700; color:#f6f8fc}
            QPushButton {border-radius:7px; padding:0 8px}
            QPushButton:hover {background:#354050}
            QPushButton#capture {background:#abf5d0; color:#122f27; font-weight:700}
            QPushButton#capture:hover {background:#cdfde6}
            QPushButton#capture:checked {background:#ffb6a8; color:#521f1e}
            QPushButton#exit {font:20px 'Segoe UI';color:#b3bfce}
            QPushButton#exit:hover {background:#ae3949; color:white}
            QPushButton:pressed {padding-top:2px}
        """))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(33,6,6,6)
        layout.setSpacing(3)
        name = QLabel('西安事变')
        self.name = name
        name.setObjectName('name')
        name.setAttribute(Qt.WA_TransparentForMouseEvents)
        layout.addWidget(name)
        layout.addSpacing(7)
        self.setCursor(Qt.OpenHandCursor if MAC else Qt.SizeAllCursor)

        def button(text,tip,callback,style=''):
            b = QPushButton(text)
            b.setObjectName(style)
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(30)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(callback)
            layout.addWidget(b)
            return b

        self.switch = button('开始抓捕','开启或暂停实时监控',self.toggle,'capture')
        self.switch.setFixedWidth(78)
        self.switch.setCheckable(True)
        self.freeze = button('冻结',monitor.freeze.toolTip(),monitor.freeze_now)
        self.details = button('详情','查看识别记录、切换模式和调整冷却',self.toggle_details)
        self.exit_button = button('×','退出西安事变',self.close,'exit')
        self.exit_button.setFixedWidth(28)
        self.setFixedSize(layout.sizeHint())
        desktop = QApplication.primaryScreen().availableGeometry()
        self.move(desktop.right()-self.width()-18,desktop.top()+20)
        monitor.run.toggled.connect(self.sync)
        monitor.mode.currentIndexChanged.connect(self.sync)
        self.sync()

    def activity(self, text):
        if MAC:
            self.name.setText(text)

    def sync(self,*args):
        on = self.monitor.run.isChecked()
        self.switch.setChecked(on)
        self.switch.setText('暂停抓捕' if on else '开始抓捕')
        self.setToolTip('拖动调整位置  ·  '+self.monitor.mode.currentText()+'模式')
        self.update()

    def toggle(self):
        self.monitor.run.setChecked(not self.monitor.run.isChecked())
        self.sync()

    def toggle_details(self):
        m = self.monitor
        if m.isVisible() and not m.isMinimized():
            m.hide()
        else:
            m.showNormal()
            m.raise_()
            m.activateWindow()
            QTimer.singleShot(0,m.fit)

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.windowHandle().startSystemMove()

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor('#465160'),1))
        p.setBrush(QColor('#161d28'))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),12,12)
        color = QColor('#72efb2' if self.monitor.run.isChecked() else '#9baabc')
        p.setPen(QPen(color,1.6))
        p.drawEllipse(QPointF(18,21),7,7)
        p.setBrush(color)
        p.drawEllipse(QPointF(18,21),2,2)
        p.end()

    def closeEvent(self,event):
        self.monitor.shutdown()
        event.accept()


class Monitor(QWidget):
    progress = Signal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle('西安事变  /  识别现场')
        self.resize(1110,610)
        self.setStyleSheet(platform_style("""
            QWidget {background:#171b22;color:#edf0f6;font:10pt 'Microsoft YaHei UI'}
            QPushButton,QComboBox {background:#303949;padding:7px 14px;border-radius:5px}
            QPushButton:hover {background:#465571}
            QPushButton:checked {background:#ac303b}
            QPlainTextEdit {background:#101319;border:none;padding:10px}
        """))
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
        self.frozen = FrozenView()
        self.frozen.dismissed.connect(self.unfreeze)
        if MAC:
            self.hotkey = macos.register(self.freeze_now)
        elif LINUX:
            self.hotkey = linux.register(self.freeze_now)
        else:
            self.hotkey = ctypes.windll.user32.RegisterHotKey(
                ctypes.c_void_p(int(self.winId())),0x5849,0x4003,ord('F'))
        self.freeze = QPushButton(('冻结搜查  ⌃⌥F' if MAC else '冻结搜查  Ctrl+Alt+F') if self.hotkey else '冻结搜查')
        self.freeze.setToolTip('立即锁定主屏，按 Esc 返回' if self.hotkey else '快捷键被占用，请点击按钮')
        self.freeze.setStyleSheet('background:#176351')
        self.freeze.clicked.connect(self.freeze_now)
        bar.insertWidget(3,self.freeze)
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
        self.closing = False
        self.panel = CaptureBar(self)
        quitbtn.clicked.connect(self.panel.close)
        self.timer = QTimer(self,interval=100)
        self.timer.timeout.connect(self.poll)
        self.timer.start()

    def start_panel(self):
        self.panel.show()
        if MAC or LINUX:
            return
        for window in (self,self.panel):
            if not ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(int(window.winId())),0x11):
                self.hit.setText('窗口无法排除，请避开待识别区域')
                self.panel.details.setText('详情 !')

    def nativeEvent(self,event_type,message):
        if MAC or LINUX:
            return super().nativeEvent(event_type,message)
        msg = MSG.from_address(int(message))
        if msg.message == 0x0312 and msg.wParam == 0x5849:  # WM_HOTKEY
            self.freeze_now()
            return True,0
        return super().nativeEvent(event_type,message)

    def freeze_now(self):
        if self.frozen.isVisible():
            self.frozen.close()
            return
        if self.overlay.isVisible():
            self.overlay.stop()
            if not MAC and not LINUX:
                ctypes.windll.dwmapi.DwmFlush()
        try:
            im = capture()
        except Exception as exc:
            self.status.setText('截屏失败')
            self.text.setPlainText(str(exc))
            return
        self.cancel.set()
        if self.job:
            self.job.cancel()
        self.cancel = Event()
        self.automatic = False
        self.panel.hide()
        self.frozen.open_frame(im,self.mode.currentText())
        self.job = self.pool.submit(frozen_scan,im,self.mode.currentIndex(),
                                    self.cancel,self.progress.emit)
        self.controls()

    def unfreeze(self):
        if self.closing:
            return
        self.panel.show()
        self.cancel.set()
        if self.job:
            self.job.cancel()
            self.job = None
        self.due = time.monotonic()+.4
        self.previous = None
        self.status.setText('监控中' if self.run.isChecked() else '已退出冻结')
        QTimer.singleShot(0,self.controls)

    def show_progress(self,message):
        if self.job and not self.cancel.is_set():
            self.status.setText(message)
            if self.run.isChecked() and not self.frozen.isVisible():
                self.panel.activity('等待静止' if message.startswith('等待') else '正在识别')
            if self.frozen.isVisible():
                self.frozen.message(message)

    def reset_frame(self):
        self.previous = None
        self.recent.clear()
        self.due = 0

    def controls(self):
        frozen = self.frozen.isVisible()
        for widget in (self.freeze,self.mode,self.once,self.run,self.replay):
            widget.setEnabled(not frozen)
        if frozen:
            return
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
        if self.job:
            # Detach a cancelled scan so rapid off/on works even during OCR.
            self.cancel.set()
            self.job.cancel()
            self.job = None
        self.panel.activity('等待静止' if on else '西安事变')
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
            if self.frozen.isVisible():
                return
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
            if self.frozen.isVisible():
                self.frozen.message('识别失败，按 Esc 查看详情')
            self.panel.activity('识别失败')
            self.status.setText('识别失败')
            self.text.setPlainText(str(exc))
            return
        if data == 'moved':
            self.submit()
            return
        if not data:
            self.panel.activity('画面相同')
            self.status.setText('监控中 · 画面未变化')
            return
        im, readings, elapsed = data
        self.previous = im
        selected = merge_readings(readings)
        groups = [blocks(path) for path in selected]
        scale = im.info.get('scale')
        self.overlay.frame_scale = float(scale) if scale else None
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
        if self.frozen.isVisible():
            self.last_boxes = colored
            self.frozen.groups = colored
            self.frozen.message(f'命中 {len(groups)} 组')
            self.frozen.update()
            return
        if self.automatic:
            self.panel.activity('已命中' if groups else '未命中')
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
            if not visible:
                self.panel.activity('冷却中')
            if len(visible) < len(groups):
                self.status.setText(f'{len(groups)-len(visible)} 组冷却中')
            self.play(visible)
            self.controls()

    def closeEvent(self,event):
        if not self.panel.isVisible() and not self.frozen.isVisible():
            self.shutdown()
        event.accept()

    def shutdown(self):
        if self.closing:
            return
        self.closing = True
        self.timer.stop()
        self.cancel.set()
        if (MAC or LINUX) and self.hotkey:
            self.hotkey()
        elif self.hotkey:
            ctypes.windll.user32.UnregisterHotKey(ctypes.c_void_p(int(self.winId())),0x5849)
        self.frozen.close()
        self.overlay.close()
        QApplication.quit()


def self_test(app):
    """Exercise the packaged GUI and Chinese OCR without capturing the desktop."""
    from PIL import ImageDraw, ImageFont
    import os
    monitor = Monitor()
    try:
        monitor.start_panel()
        app.processEvents()
        if not monitor.panel.isVisible() or monitor.run.isChecked():
            return 2
        if MAC:
            sample = macos.sample_image('讲解当地石材',48)
        elif LINUX:
            sample = linux.sample_image('讲解当地石材',48)
        else:
            sample = Image.new('RGB',(950,160),'white')
            font = ImageFont.truetype(os.path.join(os.environ['WINDIR'],'Fonts','msyh.ttc'),48)
            ImageDraw.Draw(sample).text((30,30),'讲解当地石材',font=font,fill='black')
        readings = read_screen(sample,1,Event(),lambda _: None)
        for path in merge_readings(readings):
            if [c for c,_ in blocks(path)] == ['讲解','石']:
                return 0
        return 3
    finally:
        monitor.panel.close()
        monitor.pool.shutdown()


if __name__ == '__main__':
    from PySide6.QtCore import QLockFile, QDir
    app = QApplication(sys.argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName('西安事变')
    if LINUX:
        app.setDesktopFileName(APP_ID)
        icon = QIcon(os.path.join(RESOURCE_BASE, 'assets', APP_ID + '.png'))
        if not icon.isNull():
            app.setWindowIcon(icon)
        linux.configure(app.primaryScreen().name())
    if '--self-test' in sys.argv:
        sys.exit(self_test(app))
    lock = QLockFile(QDir.tempPath()+'/xian-ocr-tray.lock')
    if not lock.tryLock(0):
        sys.exit(0)
    monitor = Monitor()
    monitor.start_panel()
    app.exec()
    monitor.pool.shutdown()
