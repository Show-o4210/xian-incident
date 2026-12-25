package org.showcheer.xian

import android.app.*
import android.content.*
import android.content.pm.ServiceInfo
import android.graphics.*
import android.hardware.display.*
import android.media.ImageReader
import android.media.projection.*
import android.os.*
import android.provider.Settings
import android.view.*
import android.view.WindowManager.LayoutParams as Params
import android.widget.*
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.chinese.ChineseTextRecognizerOptions
import kotlin.math.*

class HuntService:Service(){
    companion object { @Volatile var running=false; @Volatile var auto=false }
    private val handler=Handler(Looper.getMainLooper())
    private val wm by lazy { getSystemService(WindowManager::class.java) }
    private val recognizer=lazy { TextRecognition.getClient(ChineseTextRecognizerOptions.Builder().build()) }
    private var projection: MediaProjection?=null
    private var vd: VirtualDisplay?=null
    private var reader: ImageReader?=null
    private var ball: View?=null
    private var result: View?=null
    private var busy=false
    private var version=0
    private var captureSize:Point?=null
    private val callback=object:MediaProjection.Callback(){
        override fun onStop(){stopSelf()}
        override fun onCapturedContentResize(width:Int,height:Int){
            if(width>0 && height>0){
                val old=screenSize()
                captureSize=Point(width,height)
                if(auto && !busy && old!=captureSize){resetWatch();later(350)}
            }
        }
    }
    override fun onBind(i:Intent?)=null
    private fun note(msg:String)=Toast.makeText(this,msg,Toast.LENGTH_SHORT).show()
    override fun onStartCommand(intent:Intent?,flags:Int,id:Int):Int{
        if(intent?.action=="stop"){stopSelf();return START_NOT_STICKY}
        if(running){
            if(intent?.action=="mode")setAuto(intent.getBooleanExtra("auto",false))
            return START_NOT_STICKY
        }
        @Suppress("DEPRECATION")
        val consent=intent?.getParcelableExtra<Intent>("projection")
        if(consent==null || !Settings.canDrawOverlays(this)){stopSelf();return START_NOT_STICKY}
        val nm=getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel("session","抓捕",NotificationManager.IMPORTANCE_LOW))
        val stop=PendingIntent.getService(this,1,Intent(this,HuntService::class.java).setAction("stop"),PendingIntent.FLAG_IMMUTABLE)
        val open=PendingIntent.getActivity(this,0,Intent(this,MainActivity::class.java),PendingIntent.FLAG_IMMUTABLE)
        val n=Notification.Builder(this,"session").setSmallIcon(R.drawable.ink)
            .setContentTitle("西安事变 · 抓捕就绪").setContentText("单击冻结，双击开关监控，长按停止共享")
            .setContentIntent(open).setOngoing(true).addAction(Notification.Action.Builder(null,"停止",stop).build()).build()
        try{
            startForeground(11,n,ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
            projection=requireNotNull(getSystemService(MediaProjectionManager::class.java).getMediaProjection(Activity.RESULT_OK,consent))
            projection!!.registerCallback(callback,handler)
            showBall()
            running=true
            setAuto(intent.getBooleanExtra("auto",false))
        }catch(e:Exception){note("启动失败，请重新授权");stopSelf()}
        return START_NOT_STICKY
    }
    private fun showBall(){
        val size=dp(54)
        val lp=Params(size,size,Params.TYPE_APPLICATION_OVERLAY,Params.FLAG_NOT_FOCUSABLE or Params.FLAG_NOT_TOUCH_MODAL,PixelFormat.TRANSLUCENT)
        lp.gravity=Gravity.TOP or Gravity.LEFT
        lp.x=resources.displayMetrics.widthPixels-size-dp(10);lp.y=dp(140)
        val v=ImageView(this).apply{
            setImageResource(R.drawable.ink);contentDescription="点击抓捕，长按退出"
            setOnClickListener{if(!busy) tap()}
            setOnLongClickListener{stopSelf();true}
        }
        val slop=ViewConfiguration.get(this).scaledTouchSlop
        var x=0;var y=0;var sx=0f;var sy=0f;var drag=false;var held=false
        val hold=Runnable{held=true;v.performLongClick()}
        v.setOnTouchListener{_,e->
            val dx=(e.rawX-sx).roundToInt();val dy=(e.rawY-sy).roundToInt()
            when(e.actionMasked){
                MotionEvent.ACTION_DOWN->{x=lp.x;y=lp.y;sx=e.rawX;sy=e.rawY;drag=false;held=false;handler.postDelayed(hold,650)}
                MotionEvent.ACTION_MOVE->if(!held && (drag || abs(dx)+abs(dy)>slop)){
                    drag=true;handler.removeCallbacks(hold)
                    lp.x=(x+dx).coerceIn(0,resources.displayMetrics.widthPixels-size)
                    lp.y=(y+dy).coerceIn(0,resources.displayMetrics.heightPixels-size)
                    wm.updateViewLayout(v,lp)
                }
                MotionEvent.ACTION_CANCEL->handler.removeCallbacks(hold)
                MotionEvent.ACTION_UP->{handler.removeCallbacks(hold);if(!drag && !held)v.performClick()}
            }
            true
        }
        wm.addView(v,lp);ball=v
    }
    private val gate=Stillness()
    private var live:Frozen?=null
    private var mask:BooleanArray?=null
    private var pending:List<Hit>?=null
    private var reference:IntArray?=null
    private var shown=0L
    private var exactMode=false
    private var blocked=false
    private var failures=0
    private val tick=Runnable{ if(auto && !busy && running)sample() }
    private val delayedSnap=Runnable{if(running && !busy)snap()}
    private val stall=Runnable{
        if(auto && running && !busy){
            if(++failures>=3){setAuto(false);note("取帧超时，监控已暂停")}
            else {resetWatch();later(500)}
        }
    }
    private fun later(ms:Long){
        handler.removeCallbacks(tick)
        if(auto && running && !busy)handler.postDelayed(tick,ms)
    }
    private val expire=Runnable{
        if(live!=null){clearInk();reference=null}
    }
    private fun clearInk(){
        handler.removeCallbacks(expire)
        live?.let{wm.removeViewImmediate(it)}
        live=null;mask=null
    }
    private fun resetWatch(){
        handler.removeCallbacks(tick);handler.removeCallbacks(stall)
        clearInk();gate.reset();pending=null;reference=null
        if(!busy){version++;detach()}
    }
    private fun setAuto(on:Boolean){
        if(!running)return
        auto=on;resetWatch()
        ball?.background=if(on)tile("91F1C6",32) else null
        val pad=if(on)dp(3) else 0
        ball?.setPadding(pad,pad,pad,pad)
        if(on){failures=0;later(400)}
    }
    private fun tap(){
        if(handler.hasCallbacks(delayedSnap)){
            handler.removeCallbacks(delayedSnap)
            setAuto(!auto)
        }else handler.postDelayed(delayedSnap,280)
    }
    private fun signature(f:android.media.Image):IntArray{
        val plane=f.planes[0];val bytes=plane.buffer
        val step=Stillness.STEP
        val cols=f.width/step;val rows=f.height/step
        val values=IntArray(cols*rows)
        val pos=IntArray(2)
        ball?.getLocationOnScreen(pos)
        val pad=dp(5)
        val edge=dp(26)
        for(y in 0 until rows){
            val py=y*step+step/2
            for(x in 0 until cols){
                val px=x*step+step/2
                val i=py*plane.rowStride+px*plane.pixelStride
                values[y*cols+x]=if(py<edge || py>f.height-edge ||
                    (px in pos[0]-pad..pos[0]+dp(54)+pad && py in pos[1]-pad..pos[1]+dp(54)+pad)) -1
                else ((bytes.get(i).toInt() and 255)+2*(bytes.get(i+1).toInt() and 255)+(bytes.get(i+2).toInt() and 255))/4
            }
        }
        return values
    }
    private fun sample(){
        if(!Settings.canDrawOverlays(this)){stopSelf();return}
        val exact=getSharedPreferences("mode",0).getBoolean("exact",false)
        if(exact!=exactMode){resetWatch();exactMode=exact}
        val token=version
        val hadInk=live!=null
        try{
            val size=screenSize()
            val r=reader?:ImageReader.newInstance(size.x,size.y,PixelFormat.RGBA_8888,3).also{reader=it}
            r.acquireLatestImage()?.close()
            r.setOnImageAvailableListener({source->
                if(token!=version || source!==reader || busy)return@setOnImageAvailableListener
                try{
                    val frame=source.acquireLatestImage()?:return@setOnImageAvailableListener
                    frame.use{
                        source.setOnImageAvailableListener(null,null)
                        vd?.surface=null
                        handler.removeCallbacks(stall);failures=0
                        if(hadInk && live==null)later(280) else consume(it,token)
                    }
                }catch(e:Exception){pauseFailure(e)}
            },handler)
            handler.postDelayed(stall,2600)
            attach(r)
        }catch(e:Exception){pauseFailure(e)}
    }
    private fun pauseFailure(e:Exception){
        android.util.Log.w("Xian","Monitor paused: "+e.javaClass.simpleName)
        setAuto(false);note("监控暂停，请检查共享状态")
    }
    private fun consume(frame:android.media.Image,token:Int){
        val sig=signature(frame)
        val now=SystemClock.uptimeMillis()
        val ref=reference
        if(live!=null){
            val moved=ref==null || gate.changed(ref,sig,mask)
            if(moved || now-shown>=4000){
                clearInk();reference=null
                // Keep the processed anchor until a clean frame confirms movement.
                later(280)
            }else later(270)
            return
        }
        val hits=pending
        if(hits!=null && ref!=null){
            pending=null
            if(gate.changed(ref,sig) || glyphMoved(ref,sig,hits,frame.width)){
                reference=null;gate.reset();later(300);return
            }
            if(hits.isNotEmpty()){
                val overlay=Frozen(this,null,hits,frame.width,frame.height)
                val lp=Params(-1,-1,Params.TYPE_APPLICATION_OVERLAY,Params.FLAG_LAYOUT_IN_SCREEN or
                        Params.FLAG_NOT_FOCUSABLE or Params.FLAG_NOT_TOUCHABLE,PixelFormat.TRANSLUCENT)
                lp.layoutInDisplayCutoutMode=Params.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
                lp.alpha=if(Build.VERSION.SDK_INT>=31) min(.78f,getSystemService(android.hardware.input.InputManager::class.java).maximumObscuringOpacityForTouch) else .9f
                mask=overlay.exclusion(Stillness.STEP)
                wm.addView(overlay,lp);live=overlay;shown=now;handler.postDelayed(expire,4000)
            }else reference=null
            later(if(live!=null)270 else 850)
            return
        }
        if(!blocked && gate.ready(sig,now)){
            reference=sig
            val bmp=bitmap(frame)
            blocked=true
            try{
                recognize(bmp,token,true)
            }catch(e:Exception){blocked=false;throw e}
        }else later(if(gate.idle())850 else 405)
    }
    private fun glyphMoved(a:IntArray,b:IntArray,hits:List<Hit>,width:Int):Boolean{
        val step=Stillness.STEP
        val cols=width/step
        for(hit in hits)for(g in hit){
            var count=0;var diff=0
            for(y in max(0,((g.y-g.h/2)/step).toInt())..min(a.size/cols-1,((g.y+g.h/2)/step).toInt()))
                for(x in max(0,((g.x-g.w/2)/step).toInt())..min(cols-1,((g.x+g.w/2)/step).toInt())){
                    val i=y*cols+x
                    if(a[i]>=0 && b[i]>=0){count++;if(abs(a[i]-b[i])>30)diff++}
                }
            if(diff>=2 && diff*10>count)return true
        }
        return false
    }
    @Suppress("DEPRECATION")
    private fun screenSize()=captureSize?:Point().also{wm.defaultDisplay.getRealSize(it)}
    private fun attach(r:ImageReader){
        val display=vd
        val dpi=resources.displayMetrics.densityDpi
        if(display==null)vd=requireNotNull(projection!!.createVirtualDisplay("Xian",r.width,r.height,dpi,DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,r.surface,null,handler))
        else{display.resize(r.width,r.height,dpi);display.surface=r.surface}
    }
    private fun bitmap(f:android.media.Image):Bitmap{
        val plane=f.planes[0]
        val padded=Bitmap.createBitmap(plane.rowStride/plane.pixelStride,f.height,Bitmap.Config.ARGB_8888)
        padded.copyPixelsFromBuffer(plane.buffer)
        return Bitmap.createBitmap(padded,0,0,f.width,f.height).also{if(it!==padded)padded.recycle()}
    }
    private fun detach(){
        runCatching{vd?.surface=null}
        reader?.close();reader=null
    }
    private fun restore(){
        version++;detach()
        result?.let{wm.removeViewImmediate(it)};result=null
        busy=false;ball?.visibility=View.VISIBLE;later(400)
    }
    private fun fail(msg:String){restore();note(msg)}
    @Suppress("DEPRECATION")
    private fun snap(){
        resetWatch()
        busy=true
        val token=++version
        ball?.visibility=View.INVISIBLE
        handler.postDelayed({
            if(token!=version)return@postDelayed
            try{
                val size=screenSize()
                val w=size.x;val h=size.y
                val r=ImageReader.newInstance(w,h,PixelFormat.RGBA_8888,2)
                reader=r
                r.setOnImageAvailableListener({source->
                    if(source!==reader || version!=token)return@setOnImageAvailableListener
                    try{
                        val frame=source.acquireLatestImage()?:return@setOnImageAvailableListener
                        val bmp=frame.use{bitmap(it)}
                        detach()
                        recognize(bmp,token)
                    }catch(e:Exception){fail("无法读取画面，请重试")}
                },handler)
                attach(r)
            }catch(e:Exception){note("屏幕共享已失效，请重新开始");stopSelf()}
        },220)
        handler.postDelayed({if(version==token && result==null)fail("抓捕超时，请重试")},10000)
    }
    private fun recognize(bmp:Bitmap,token:Int,continuous:Boolean=false){
        val exact=getSharedPreferences("mode",0).getBoolean("exact",false)
        recognizer.value.process(InputImage.fromBitmap(bmp,0)).addOnSuccessListener { page->
            if(version!=token)return@addOnSuccessListener
            val glyphs=mutableListOf<Glyph>()
            for(block in page.textBlocks)for(line in block.lines)for(e in line.elements){
                fun append(s:String,b:Rect?){
                    if(b==null || s.isEmpty() || b.isEmpty)return
                    val step=b.width().toFloat()/s.length
                    for((i,c) in s.withIndex())glyphs.add(Glyph(c,b.left+(i+.5f)*step,b.exactCenterY(),step,b.height().toFloat()))
                }
                if(e.symbols.isNotEmpty() && e.symbols.all{it.boundingBox!=null})
                    e.symbols.forEach{append(it.text,it.boundingBox)}
                else append(e.text,e.boundingBox)
            }
            val hits=matches(glyphs,exact)
            if(continuous){
                pending=hits
                later(50)
                return@addOnSuccessListener
            }
            val overlay=Frozen(this,bmp,hits)
            overlay.setOnClickListener{restore()}
            overlay.setOnLongClickListener{stopSelf();true}
            val lp=Params(-1,-1,Params.TYPE_APPLICATION_OVERLAY,Params.FLAG_LAYOUT_IN_SCREEN or Params.FLAG_NOT_FOCUSABLE,PixelFormat.TRANSLUCENT)
            lp.layoutInDisplayCutoutMode=Params.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            try{wm.addView(overlay,lp);result=overlay}catch(e:Exception){stopSelf()}
        } .addOnFailureListener{
            if(version==token){
                if(continuous) pauseFailure(it) else fail("中文识别失败，请重试")
            }
        }.addOnCompleteListener{
            if(continuous){blocked=false;bmp.recycle()}
        }
    }
    override fun onConfigurationChanged(c:android.content.res.Configuration){
        super.onConfigurationChanged(c)
        captureSize=null
        if(busy)restore() else {resetWatch();later(500)}
    }
    override fun onDestroy(){
        running=false;auto=false;clearInk();handler.removeCallbacksAndMessages(null)
        restore();ball?.let{wm.removeViewImmediate(it)};ball=null
        vd?.release();vd=null
        projection?.unregisterCallback(callback);projection?.stop();projection=null
        if(recognizer.isInitialized())recognizer.value.close()
        stopForeground(STOP_FOREGROUND_REMOVE)
        super.onDestroy()
    }
}
