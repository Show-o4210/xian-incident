package org.showcheer.xian

import org.junit.Test
import org.junit.Assert.*

class MatcherTest {
    private fun line(text:String, y:Float=20f)=text.mapIndexed{i,c->Glyph(c,20f*i,y,20f,20f)}
    private fun words(input:Hit,exact:Boolean=false)=matches(input,exact).map { h->h.map{it.ch}.joinToString("") }

    @Test fun weekend(){
        val plan=line("上午去听讲座")+line("中午去朋友介绍的店",80f)+line("傍晚去河边捡石头",140f)
        assertEquals(listOf("讲介石"),words(plan))
        assertTrue(words(plan,true).isEmpty())
    }
    @Test fun phrases(){
        val page=line("讲解当地石材")+line("蒋介石",90f)+line("接下来我将解释",135f)
        assertEquals(setOf("讲解石","蒋介石","将解释"),words(page).toSet())
        assertEquals(listOf("蒋介石"),words(page,true))
    }
    @Test fun neverReuse(){
        assertEquals(listOf("蒋介石"),words(line("讲蒋介石石")))
        assertTrue(words(line("江卩是")).isEmpty())
        assertTrue(words(line("石介蒋")).isEmpty())
        assertTrue(words(line("讲")+line("介",500f)+line("石",1000f)).isEmpty())
    }
    @Test fun contiguousFirst(){
        assertEquals(listOf("蒋介石","蒋介石"),words(line("蒋介石蒋介石")))
        assertFalse(adjacent(line("讲")[0],line("介",90f)[0]))
    }
    @Test fun songMeiling(){
        assertEquals(listOf("宋美龄"),words(line("宋美龄"),true))
        assertEquals(listOf("松梅零"),words(line("松梅零")))
        assertTrue(words(line("松梅零"),true).isEmpty())
        assertEquals(setOf("蒋介石","宋美龄"),words(line("蒋介石和宋美龄"),true).toSet())
        assertTrue(words(line("龄美宋"),true).isEmpty())
    }
}
