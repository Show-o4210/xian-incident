package org.showcheer.xian

import android.app.*
import android.content.*
import android.graphics.*
import android.graphics.drawable.GradientDrawable
import android.media.projection.MediaProjectionManager
import android.net.Uri
import android.os.*
import android.provider.Settings
import android.view.*
import android.widget.*

fun Context.dp(i:Int)=(resources.displayMetrics.density*i+.5f).toInt()
fun col(c:String)=Color.parseColor("#"+c)
fun Context.tile(color:String,r:Int)=GradientDrawable().apply {
    setColor(col(color));cornerRadius=dp(r).toFloat()
}
class MainActivity:Activity(){
    private lateinit var go:Button
    private lateinit var label:TextView
    private lateinit var exact:Switch
    private lateinit var auto:Switch
    private var syncing=false
    private var awaiting=false
    private var requesting=false
    override fun onCreate(savedInstanceState:Bundle?){
        super.onCreate(savedInstanceState)
        val scroll=ScrollView(this)
        scroll.setBackgroundColor(col("10151F"))
        scroll.setOnApplyWindowInsetsListener{v,i->
            @Suppress("DEPRECATION")
            v.setPadding(0,i.systemWindowInsetTop,0,i.systemWindowInsetBottom)
            i
        }
        val page=LinearLayout(this).apply{
            orientation=LinearLayout.VERTICAL
            setPadding(dp(21),dp(26),dp(21),dp(28))
        }
        scroll.addView(page)
        fun <T:View> add(v:T,margin:Int,ht:Int=-2):T{
            page.addView(v,LinearLayout.LayoutParams(-1,if(ht>0) dp(ht) else ht).apply{topMargin=dp(margin)})
            return v
        }
        fun line(s:String,size:Int,color:String,gap:Int,bold:Boolean=false)=add(TextView(this).apply{
            text=s;textSize=size.toFloat();setTextColor(col(color));if(bold)setTypeface(null,Typeface.BOLD)
        },gap)
        line("●   ANDROID     /     01",13,"FF786D",0,true)
        line("西安事变",35,"F8F6F1",6,true)
        label=line("",15,"90EBC1",6)
        val card=LinearLayout(this).apply{
            orientation=LinearLayout.VERTICAL;background=tile("FFF9EC",18)
            setPadding(dp(20),dp(20),dp(20),dp(20))
        }
        add(card,22)
        fun row(s:String,size:Int,c:String,top:Int){
            card.addView(TextView(this).apply{
                text=s;textSize=size.toFloat();setTextColor(col(c));setPadding(0,dp(top),0,0)
                setTypeface(null,Typeface.BOLD)
            })
        }
        row("周末计划     /     试抓区",15,"AA4034",0)
        row("上午去听讲座",23,"171F30",18)
        row("中午去朋友介绍的店",23,"171F30",14)
        row("傍晚去河边捡石头",23,"171F30",14)
        exact=add(Switch(this).apply{
            text="只匹配原字";textSize=17f;isChecked=getSharedPreferences("mode",0).getBoolean("exact",false)
            setOnCheckedChangeListener{_,b->getSharedPreferences("mode",0).edit().putBoolean("exact",b).apply()}
        },12,48)
        auto=add(Switch(this).apply{
            text="连续监控";textSize=17f
            isChecked=HuntService.auto
            setOnCheckedChangeListener{_,b->
                if(!syncing && HuntService.running)
                    startService(Intent(this@MainActivity,HuntService::class.java).setAction("mode").putExtra("auto",b))
            }
        },0,46)
        go=add(Button(this).apply{
            textSize=18f;setTextColor(col("111928"));setTypeface(null,Typeface.BOLD)
            setOnClickListener{
                if(HuntService.running){
                    stopService(Intent(this@MainActivity,HuntService::class.java))
                }else if(!Settings.canDrawOverlays(this@MainActivity)){
                    awaiting=true
                    startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,Uri.parse("package:"+packageName)))
                }else begin()
            }
        },8,56)
        line("单击冻结，双击开关连续监控，长按退出。\n绿环表示监控中，画面停稳会自动圈选。",15,"D3DBEA",17).setLineSpacing(dp(4).toFloat(),1f)
        line("请选择整个屏幕。监控时低频取样，在本机识别，不存图、不上传。关闭监控后仍可手动抓捕。停止共享请点上方按钮。",13,"A1B0C6",16)
        setContentView(scroll)
    }
    private fun begin(){
        if(requesting)return
        requesting=true
        val manager=getSystemService(MediaProjectionManager::class.java)
        val request=if(Build.VERSION.SDK_INT>=34) manager.createScreenCaptureIntent(
            android.media.projection.MediaProjectionConfig.createConfigForDefaultDisplay())
            else manager.createScreenCaptureIntent()
        startActivityForResult(request,7)
    }
    private val update=object:Runnable{
        override fun run(){
            val active=HuntService.running
            val ok=Settings.canDrawOverlays(this@MainActivity)
            if(active){
                syncing=true;auto.isChecked=HuntService.auto;syncing=false
            }
            label.text=if(active && HuntService.auto)"●  连续监控中    ·    停稳后自动圈选" else if(active)"●  抓捕就绪    ·    点球试试" else if(ok)"待机    ·    等待屏幕共享授权" else "待机    ·    需要悬浮窗权限"
            go.text=if(active)"停止抓捕" else if(ok)"启动悬浮球" else "允许显示在其他应用上层"
            go.background=tile(if(active)"FFA291" else "91F1C6",16)
            go.postDelayed(this,650)
        }
    }
    override fun onResume(){
        super.onResume();update.run()
        if(awaiting && Settings.canDrawOverlays(this)){awaiting=false;begin()}
    }
    override fun onPause(){go.removeCallbacks(update);super.onPause()}
    override fun onActivityResult(code:Int,result:Int,data:Intent?){
        super.onActivityResult(code,result,data)
        requesting=false
        if(code==7 && result==RESULT_OK && data!=null)
            startForegroundService(Intent(this,HuntService::class.java).putExtra("projection",data).putExtra("auto",auto.isChecked))
    }
}
