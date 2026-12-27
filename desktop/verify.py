from main import *
from PIL import Image, ImageDraw, ImageFont
app = QApplication([])
def sample_image(text,size):
    if MAC:
        return macos.sample_image(text,size)
    if LINUX:
        return linux.sample_image(text,size)
    im = Image.new('RGB',(950,160),'white')
    ImageDraw.Draw(im).text((30,30),text,font=ImageFont.truetype('msyh.ttc',size),fill='black')
    return im

if LINUX:
    from types import SimpleNamespace
    from unittest.mock import patch
    from jeepney import HeaderFields, MessageType

    # Match D-Bus error names, even with localized or misleading messages.
    for error, message, count in [('Cancelled', 'Screenshot got cancelled', 3),
                                  ('NoAuthorized', 'Cancelled', 1)]:
        header = SimpleNamespace(message_type=MessageType.error,
                                 fields={HeaderFields.error_name: 'org.kde.KWin.ScreenShot2.Error.' + error})
        with patch.object(linux, '_conn') as conn, patch.object(linux, '_fallback_screen', return_value='Virtual-0'), \
                patch.object(linux.time, 'sleep') as sleep:
            send = conn.return_value.send_and_get_reply
            send.return_value = SimpleNamespace(header=header, body=(message,))
            try:
                linux.capture()
            except RuntimeError as exc:
                assert str(exc) == message
            else:
                raise AssertionError('expected KWin error')
            assert send.call_count == count and sleep.call_count == count - 1
    print('PASS: retry KWin cancellations only')

    with patch.object(linux.sys, 'frozen', True, create=True):
        with patch.dict(linux.os.environ, {'LD_LIBRARY_PATH': '/bundle'}, clear=True):
            assert 'LD_LIBRARY_PATH' not in linux._system_env()
            linux.os.environ['LD_LIBRARY_PATH_ORIG'] = '/custom/system'
            assert linux._system_env()['LD_LIBRARY_PATH'] == '/custom/system'
            assert linux.os.environ['LD_LIBRARY_PATH'] == '/bundle'
    print('PASS: restore host libraries for external Linux tools')

skip_zh = False
if not MAC and not LINUX and '--ci' in sys.argv:
    import os
    from pathlib import Path
    skip_zh = not (OcrEngine.is_language_supported(Language('zh-Hans-CN')) and
                   (Path(os.environ['WINDIR']) / 'Fonts/msyh.ttc').exists())
    if skip_zh:
        print('::warning::Chinese OCR or YaHei unavailable. Running matching and UI tests.')
        if os.getenv('GITHUB_ENV'):
            with open(os.environ['GITHUB_ENV'], 'a', encoding='utf-8') as env:
                print('SKIP_ZH_OCR=1',file=env)
if not skip_zh:
    im = sample_image('讲解政策  介绍当地石材',48)
    chars = asyncio.run(recognize(im))
    print(''.join(x[0] for x in chars))
    assert match(chars,1)
    assert not match(chars,0)
def check(s,m):
    return bool(match([(c,i*20,30,18,0,20,i) for i,c in enumerate(s)],m))
assert check('蒋介石',0) and check('江界时',1)
assert check('强切四',2) and not check('强切四',1)
assert check('石介蒋',3) and not check('石介蒋',2)
assert check('宋美龄',0) and check('松梅零',1)
assert check('颂媒玲',1) and not check('颂媒玲',0)
assert check('宋飞灵',2) and not check('宋飞灵',1)
assert check('龄美宋',3) and not check('龄美宋',2)

if not skip_zh:
    for s,expected in [('蒋介石',['蒋介石']),('讲解当地石材',['讲解','石']),('讲解介绍石材',['讲解','石'])]:
        im = sample_image(s,32)
        results = []
        for scale in (1,1.5):
            chars = asyncio.run(recognize(im,scale))
            path,score,_ = match(chars,1,True)
            boxes = blocks(path)
            results.append((score,boxes))
            print(scale,[c for c,_ in boxes])
        assert [c for c,_ in min(results,key=lambda a:a[0])[1]]==expected
# Exact words and consecutive homophones survive competing cross-line links.
def row(text,y=30):
    return [(c,30+24*i,y,22,0,22,i) for i,c in enumerate(text)]
both = match_all(row('蒋介石和宋美龄'),1)[0]
assert len(both)==2 and {''.join(a[0] for a in p) for p in both}=={'蒋介石','宋美龄'}
for text in ('蒋介石','讲解诗'):
    seq = row('蒋介'+text+'介石')
    paths = match_all(seq,1)[0]
    assert any([a[6] for a in p]==[2,3,4] for p in paths)
seq = row('蒋介石')
words,regions = fused_words([seq[:2],seq[1:]])
assert len(words)==1 and not regions
assert not fused_words([seq[:2],row('蒋介石',95)[2:]])[0]
cross = [seq[0],row('蒋介石',100)[1],seq[2]]
assert merge_readings([(0,1,[cross],[],''),(0,2,[seq],[],'')])==[seq]
# Far columns can complete an intact pair, even with many OCR tokens between.
far = row('江界'+'文'*125+'是')
assert match(far,1) and not match(far,0)
assert not match(row('江文界'+'文'*125+'是'),1)
pair = row('讲解诗')
assert fused_words([pair[:2],pair[1:]],1)[0]
assert not fused_words([pair[:2],pair[1:]],0)[0]
assert not fused_words([pair[::2]],1)[0] and fused_words([pair[::2]],1)[1]
# Components must stay visible in raw OCR without entering normal matches.
for mode in range(3):
    assert not match(row('江卩是'),mode)
assert match(row('江卩是'),3)
rare = row('江羯是')
assert uncommon('羯') and sound('羯')=='jie'
evidence = Readings()
evidence.record('原图',rare)
evidence.record('放大',row('江羯是',150))
assert not match_all(rare,1,evidence.evidence)[0]
assert match_all(rare,3,evidence.evidence)[0]
evidence.record('绿色通道',rare)
confirmed = match_all(rare,1,evidence.evidence)[0]
assert confirmed and '羯  jie   原图 / 绿色通道' in describe_hits(evidence,confirmed)
print('PASS: radical filtering, same-location evidence, diagnostics, unrestricted mode')
# Exercise real widgets with deterministic OCR results, without reading the desktop.
import main
from PySide6.QtTest import QTest
if MAC:
    # Keep real Vision and the timer/worker pipeline. Only fake screen pixels.
    from itertools import cycle
    still_frame = sample_image('蒋介石',48)
    animated = still_frame.copy()
    animated.paste('black',(800,20,830,50))
    frames = cycle([still_frame,animated])
    main.capture = lambda: next(frames)
    monitor = Monitor()
    monitor.start_panel()
    monitor.panel.switch.click()
    deadline = time.monotonic()+60
    while not monitor.overlay.isVisible() and time.monotonic()<deadline:
        # Yield the GIL to the Vision worker between Qt event batches.
        app.processEvents()
        time.sleep(.015)
    assert monitor.overlay.isVisible(), monitor.status.text()
    assert monitor.overlay.testAttribute(Qt.WA_MacAlwaysShowToolWindow)
    assert monitor.overlay.boxes
    monitor.panel.switch.click()
    monitor.panel.close()
    monitor.pool.shutdown()
    print('PASS: continuous capture with Vision and animated desktop region')

calls = []
path = [(c,x,y,30,i,30,i) for i,(c,x,y) in enumerate(
    [('讲',320,290),('介',780,400),('石',500,580)])]
def chars_at(points):
    return [(c,x,y,22,i,22,i) for i,(c,x,y) in enumerate(points)]

# First middle can use either start. Second middle needs the first start.
trap = chars_at([('蒋',850,50),('蒋',0,50),('介',800,50),('介',1600,50),
                 ('石',850,50),('石',1700,50)])
hits = match_all(trap,0)[0]
assert len(hits)==2 and hits[0][0][1]==0 and hits[1][0][1]==850
near = chars_at([(c,x,y) for c,x in zip('蒋介石',[100,200,300]) for y in (60,320)])
hits = match_all(near,0)[0]
assert len(hits)==2 and all(len(set(a[2] for a in p))==1 for p in hits)
assert len(merge_readings([(0,1,hits,None,None),(0,1.5,hits,None,None)]))==2
base = Image.new('L',(1000,700),'white')
blink = base.copy()
blink.paste(0,(10,10,12,32))
assert not moved(base,blink) and moved(base,Image.new('L',base.size,'black'))
# Simulate two pointer positions, including hover changes above the global threshold.
old,new = base.copy(),base.copy()
for frame,(x,y) in zip((old,new),[(120,200),(780,450)]):
    frame.info['pointer'] = (x,y)
    frame.paste(0,(x-20,y-20,x+40,y+40))
assert not moved(old,new)
assert screen_delta(old.convert('RGB'),new.convert('RGB')).getbbox() is None
assert screen_delta(old.convert('RGB').convert('L'),new.convert('RGB').convert('L')).getbbox() is None
new.paste(0,(370,300,450,390))
assert moved(old,new)
# Scroll twice, hold still, then replace the page during OCR.
white = base.convert('RGB')
black = Image.new('RGB',base.size,'black')
frames = iter([white,black,white])
main.capture = lambda: next(frames,white)
start = time.monotonic()
async def fake_ocr(im,scale,threads=1):
    assert time.monotonic()-start >= .93
    main.capture = lambda: black
    return near
main.recognize = fake_ocr
assert scan(0,None,Event(),lambda msg:None)=='moved'
print('PASS: movement, stale frame rejection, proximity, exclusive assignment, deduplication')
def sample(mode, previous, cancel, notify):
    calls.append(previous)
    return Image.new('RGB',(1000,700),'white'), [(0,1,[path,hits[0]],['讲','介','石'],'讲介石')], .1

main.scan = sample
m = Monitor()
m.start_panel()
assert m.panel.isVisible() and not m.isVisible() and not m.run.isChecked()
assert m.panel.windowFlags() & Qt.WindowStaysOnTopHint
m.panel.switch.click()
assert m.run.isChecked()
m.panel.switch.click()
assert not m.run.isChecked()
m.panel.details.click()
assert m.isVisible()
m.close()
assert not m.isVisible() and m.panel.isVisible() and not m.closing
m.panel.details.click()
m.once.click()
QTest.qWait(350)
assert m.overlay.isVisible() and not m.replay.isEnabled()
assert len(m.overlay.boxes)==2 and m.pix and m.text.toPlainText()
QTest.qWait(1300)
frame = m.overlay.grab().toImage()
assert frame.pixelColor(1,1).alpha() == 0
assert frame.pixelColor(frame.width()//2,70).alpha() == 0
assert any(frame.pixelColor(x,y).alpha() for x in range(280,360) for y in range(250,330))
QTest.qWait(4100)
assert not m.overlay.isVisible() and m.replay.isEnabled()
m.replay.click()
assert m.overlay.isVisible() and len(calls)==1
m.overlay.stop()
m.run.click()
QTest.qWait(600)
assert m.overlay.isVisible() and len(calls)==2
m.submit()
assert not m.job
m.overlay.stop()
QTest.qWait(650)
assert m.overlay.isVisible() and len(calls)==3
m.run.click()
assert not m.overlay.isVisible()
m.cooldown.setValue(45)
m.run.click()
QTest.qWait(550)
m.overlay.stop()
QTest.qWait(600)
assert not m.overlay.isVisible() and '冷却' in m.status.text()
# Freeze interrupts monitoring, bypasses cooldown and never recaptures.
captures = []
def still():
    captures.append(1)
    return Image.new('RGB',(1000,700),'white')
main.capture = still
main.read_screen = lambda *args: sample(1,None,None,None)[1]
print('Hotkey registered:',bool(m.hotkey))
panel_geometry = m.panel.geometry()
m.freeze.click()
QTest.qWait(350)
assert not m.panel.isVisible() and m.frozen.isVisible() and len(m.frozen.groups)==2
if MAC:
    assert not m.frozen.isFullScreen()
    assert m.frozen.geometry() == app.primaryScreen().geometry()
assert captures==[1] and not m.overlay.isVisible()
QTest.keyClick(m.frozen,Qt.Key_Right)
assert m.frozen.current==0
QTest.keyClick(m.frozen,Qt.Key_Space)
assert not m.frozen.ink
QTest.keyClick(m.frozen,Qt.Key_A)
assert m.frozen.current is None and m.frozen.ink
QTest.keyClick(m.frozen,Qt.Key_Escape)
QTest.qWait(600)
if MAC:
    assert m.panel.isVisible() and not m.panel.isFullScreen()
    assert m.panel.geometry() == panel_geometry
assert m.run.isChecked() and not m.frozen.isVisible() and len(calls)>=7
m.run.click()
m.freeze_now()
m.frozen.close()
assert not m.job and not m.run.isChecked()
assert m.panel.isVisible()
if MAC:
    assert not m.panel.isFullScreen() and m.panel.geometry() == panel_geometry
m.panel.exit_button.click()
assert m.closing and not m.timer.isActive()
m.pool.shutdown()
print('PASS: transparency, timed hide, single, replay, repeated hits, pause, cooldown')
# Equal width but shorter window: letterbox the whole frame instead of cropping it.
crop = FrozenView()
screen = app.primaryScreen().geometry()
ratio = app.primaryScreen().devicePixelRatio()
w, h = round(screen.width() * ratio), round(screen.height() * ratio) + 80
frame = Image.new('RGB',(w,h),'white')
mark = ImageDraw.Draw(frame)
mark.rectangle((0,0,w-1,29),fill=(255,0,0))
mark.rectangle((0,h-30,w-1,h-1),fill=(0,0,255))
crop.open_frame(frame,'等比测试')
crop.setGeometry(screen)
app.processEvents()
shot = crop.grab().toImage()
top = shot.pixelColor(shot.width()//2,2)
bottom = shot.pixelColor(shot.width()//2,shot.height()-3)
assert top.red()>200 and top.green()<60 and bottom.blue()>200 and bottom.green()<60, (top.name(),bottom.name())
crop.close()
print('PASS: equal-width shorter window letterboxes instead of cropping the frozen frame')
