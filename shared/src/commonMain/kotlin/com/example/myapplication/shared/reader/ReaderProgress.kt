package com.example.myapplication.shared.reader

import kotlin.math.roundToInt

object ReaderProgress {
    /** Format a slider fraction without rounding the underlying reading location. */
    fun format(progress: Double): String {
        val fraction = if (progress.isNaN()) 0.0 else progress.coerceIn(0.0, 1.0)
        val tenths = (fraction * 1000).roundToInt()
        return "${tenths / 10},${tenths % 10}%"
    }
}
