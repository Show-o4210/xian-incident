package org.showcheer.xian

import org.junit.Test
import org.junit.Assert.*

class StillnessTest {
    private val still=IntArray(1000){160}
    private val next=still.copyOf().apply{fill(50,80,100)}

    @Test fun oneScanUntilScroll(){
        val gate=Stillness()
        assertFalse(gate.ready(still,0))
        assertFalse(gate.ready(still,799))
        assertTrue(gate.ready(still,800))
        assertFalse(gate.ready(still,9900))
        assertFalse(gate.ready(next,10000))
        assertFalse(gate.ready(next,10799))
        assertTrue(gate.ready(next,10800))
    }
    @Test fun resetOnModeSwitch(){
        val gate=Stillness()
        gate.ready(still,0)
        assertTrue(gate.ready(still,810))
        gate.reset()
        assertFalse(gate.ready(still,910))
        assertTrue(gate.ready(still,1800))
    }
    @Test fun rejectStaleAndIgnoreInk(){
        val gate=Stillness()
        assertTrue(gate.changed(still,next))
        assertFalse(gate.changed(still,next,BooleanArray(1000){it in 80..99}))
        assertFalse(gate.changed(still,still.copyOf().apply{fill(-1,80,100)}))
        assertFalse(gate.changed(still,still.copyOf().apply{fill(10,12,15)}))
        assertTrue(gate.changed(still,IntArray(100)))
    }
    @Test fun continuousScrollNeverTriggers(){
        val gate=Stillness()
        repeat(40){assertFalse(gate.ready(if(it%2==0)still else next,it*405L))}
    }
}
