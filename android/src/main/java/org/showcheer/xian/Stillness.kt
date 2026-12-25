package org.showcheer.xian

import kotlin.math.abs

// Luminance samples, one per 8 x 8 tile. Ignore the status and navigation edges.
class Stillness {
    companion object { const val STEP=8 }
    private var anchor:IntArray?=null
    private var since=0L
    private var processed=false
    fun reset(){anchor=null;processed=false}
    fun changed(a:IntArray,b:IntArray,ignore:BooleanArray?=null):Boolean{
        if(a.size!=b.size)return true
        var count=0
        val limit=a.size/250
        for(i in a.indices){
            if(a[i]>=0 && b[i]>=0 && abs(a[i]-b[i])>24 && ignore?.get(i)!=true && ++count>limit)return true
        }
        return false
    }
    fun ready(frame:IntArray,now:Long):Boolean{
        val base=anchor
        if(base==null || changed(base,frame)){
            anchor=frame;since=now;processed=false
        } else if(!processed && now-since>=800){
            processed=true
            return true
        }
        return false
    }
    fun idle()=processed
}
