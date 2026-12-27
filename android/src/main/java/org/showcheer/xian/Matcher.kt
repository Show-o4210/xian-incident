package org.showcheer.xian

import kotlin.math.*

data class Glyph(val ch: Char, val x: Float, val y: Float, val w: Float, val h: Float)
typealias Hit = List<Glyph>

private val names = listOf("蒋介石", "宋美龄")

private fun distance(a: Glyph,b: Glyph) =
    hypot(a.x-b.x,(a.y-b.y)*1.3f) / max(1f,(a.h+b.h)/2)

fun adjacent(a: Glyph,b: Glyph): Boolean =
    abs(a.y-b.y)<.48f*max(a.h,b.h) && b.x>a.x &&
    b.x-a.x <= (a.w+b.w)/2 + .55f*max(a.h,b.h)

fun matches(input: List<Glyph>, exact: Boolean = false): List<Hit> {
    val used=hashSetOf<Glyph>()
    val hits=mutableListOf<Hit>()
    for((n,name) in names.withIndex()){
        val table=nameSounds[n]
        val slots = Array(3){mutableListOf<Glyph>()}
        for (g in input) {
            val i = if(exact) name.indexOf(g.ch) else table.indexOfFirst { g.ch in it }
            if(i>=0) slots[i].add(g)
        }
        if(slots.any { it.isEmpty() }) continue
        // Prefer complete words, then pairs, then short reading-order links.
        fun options(b: Glyph, side: Int) = slots[side].asSequence().filter {
            val (l,r) = if(side==0) it to b else b to it
            if(abs(l.y-r.y)<.5f*max(l.h,r.h)) l.x<r.x else l.y<r.y
        }.filter { distance(it,b)<38 }.sortedBy { distance(it,b) }.take(6).toList()
        val choices=mutableListOf<Pair<Float,Hit>>()
        for (b in slots[1]) {
            val right=options(b,2)
            for (a in options(b,0)) for(c in right) {
                val len=distance(a,b)+distance(b,c)
                val pairs=listOf(adjacent(a,b),adjacent(b,c)).count{it}
                if (pairs==0 && len>19) continue
                choices.add((len-100f*pairs) to listOf(a,b,c))
            }
        }
        hits.addAll(choices.sortedBy { it.first }.mapNotNull { (_,hit) ->
            if(hit.any { it in used }) null else hit.also { used.addAll(it) }
        })
    }
    return hits
}
