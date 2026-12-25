package org.showcheer.xian

import android.graphics.*
import android.view.View
import android.content.Context
import android.os.SystemClock
import kotlin.math.*

class Frozen(ctx:Context,val image:Bitmap?,val hits:List<Hit>,
             private val sourceW:Int=requireNotNull(image).width,
             private val sourceH:Int=requireNotNull(image).height):View(ctx){
    private val ink=Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val start=SystemClock.uptimeMillis()
    private val colors=listOf("FF3038","00B9ED","FF9617","946BFF","00C67D","FF479E").map(::col)
    private val groups=hits.map { hit->
        val list=mutableListOf<RectF>()
        hit.forEachIndexed{i,g->
            val b=RectF(g.x-g.w/2,g.y-g.h/2,g.x+g.w/2,g.y+g.h/2)
            if(i>0 && adjacent(hit[i-1],g))list.last().union(b) else list.add(b)
        }
        list
    }
    override fun onDraw(c:Canvas){
        val t=(SystemClock.uptimeMillis()-start)/1000f
        if(image==null){
            // Live ink shares physical pixels with the captured display. Navigation
            // insets clip the window but must never shrink the drawing.
            val origin=IntArray(2)
            getLocationOnScreen(origin)
            c.save()
            c.translate(-origin[0].toFloat(),-origin[1].toFloat())
            drawInk(c,resources.displayMetrics.density,t)
            c.restore()
            if(t<2f)postInvalidateOnAnimation()
            return
        }
        val scale=min(width.toFloat()/sourceW,height.toFloat()/sourceH)
        if(image!=null)c.drawColor(Color.BLACK)
        c.save()
        c.translate((width-sourceW*scale)/2,(height-sourceH*scale)/2)
        c.scale(scale,scale)
        if(image!=null)c.drawBitmap(image,0f,0f,null)
        val unit=resources.displayMetrics.density/scale
        drawInk(c,unit,t)
        c.restore()
        if(t<2f)postInvalidateOnAnimation()
        if(image!=null)drawFooter(c)
    }
    // Rasterize the same final ink path on the motion grid. Ignore these pixels
    // while the animated overlay is on screen, without retaining a screenshot.
    fun exclusion(step:Int):BooleanArray{
        val b=Bitmap.createBitmap(sourceW/step,sourceH/step,Bitmap.Config.ARGB_8888)
        val c=Canvas(b)
        c.scale(1f/step,1f/step)
        drawInk(c,resources.displayMetrics.density,3f)
        val mask=BooleanArray(b.width*b.height){i->b.getPixel(i%b.width,i/b.width)!=0}
        b.recycle()
        return mask
    }
    private fun drawInk(c:Canvas,unit:Float,t:Float){
        ink.strokeCap=Paint.Cap.ROUND;ink.strokeJoin=Paint.Join.ROUND
        for((j,boxes) in groups.withIndex()){
            val color=colors[j%colors.size]
            var last:RectF?=null
            for((i,b) in boxes.withIndex()){
                val phase=t*3.6f-2*i-min(j,8)*.13f
                val x=b.centerX();val y=b.centerY()
                val rx=b.width()*.55f+3*unit;val ry=b.height()*.57f+3*unit
                ink.style=Paint.Style.STROKE;ink.color=color;ink.strokeWidth=2.7f*unit
                last?.let{r->
                    val dx=x-r.centerX();val dy=y-r.centerY()
                    fun edge(a:Float,h:Float)=1f/max(1f,hypot(dx/a,dy/h))
                    val a=edge(r.width()*.55f+3*unit,r.height()*.57f+3*unit)
                    val end=1-edge(rx,ry)
                    val f=a+(end-a)*(phase+1).coerceIn(0f,1f)
                    if(f>a)c.drawLine(r.centerX()+dx*a,r.centerY()+dy*a,r.centerX()+dx*f,r.centerY()+dy*f,ink)
                }
                if(phase<=0)break
                val path=Path()
                for(k in 0..(phase.coerceAtMost(1f)*80).toInt()){
                    val angle=-1.95f+6.85f*k/80
                    val px=(rx+unit*sin(angle*3+i))*cos(angle)
                    val py=(ry+.65f*unit*sin(angle*4))*sin(angle)-.065f*px
                    if(k==0)path.moveTo(x+px,y+py) else path.lineTo(x+px,y+py)
                }
                c.drawPath(path,ink)
                if(boxes.size>1 && phase>.93f){
                    val cx=max(7*unit,x-.7f*rx);val cy=max(7*unit,y-.82f*ry)
                    ink.style=Paint.Style.FILL;c.drawCircle(cx,cy,7*unit,ink)
                    ink.color=Color.BLACK;ink.textSize=10*unit;ink.textAlign=Paint.Align.CENTER;ink.isFakeBoldText=true
                    c.drawText((i+1).toString(),cx,cy+3.6f*unit,ink)
                }
                last=b
            }
        }
    }
    private fun drawFooter(c:Canvas){
        val d=resources.displayMetrics.density
        val x=width/2f;val y=height-d*74
        ink.style=Paint.Style.FILL;ink.color=col("F2101927")
        c.drawRoundRect(x-117*d,y-22*d,x+117*d,y+22*d,24*d,24*d,ink)
        ink.textSize=14*d;ink.color=col("91F1C6");ink.textAlign=Paint.Align.CENTER
        c.drawText("命中 ${hits.size} 组    ·    轻点画面返回",x,y+5*d,ink)
    }
}
