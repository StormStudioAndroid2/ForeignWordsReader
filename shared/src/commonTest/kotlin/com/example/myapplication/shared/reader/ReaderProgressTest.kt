package com.example.myapplication.shared.reader

import kotlin.test.Test
import kotlin.test.assertEquals

class ReaderProgressTest {
    @Test
    fun alwaysShowsOneDecimalDigit() {
        assertEquals("0,0%", ReaderProgress.format(0.0))
        assertEquals("0,1%", ReaderProgress.format(0.001))
        assertEquals("24,3%", ReaderProgress.format(0.243))
        assertEquals("50,0%", ReaderProgress.format(0.5))
        assertEquals("100,0%", ReaderProgress.format(1.0))
    }

    @Test
    fun roundsToTheNearestTenthOfAPercent() {
        assertEquals("24,3%", ReaderProgress.format(0.24349))
        assertEquals("24,4%", ReaderProgress.format(0.2435))
        assertEquals("25,0%", ReaderProgress.format(0.2499))
        assertEquals("100,0%", ReaderProgress.format(0.9999))
    }

    @Test
    fun keepsInvalidAndOutOfBoundsValuesInRange() {
        assertEquals("0,0%", ReaderProgress.format(Double.NaN))
        assertEquals("0,0%", ReaderProgress.format(-0.2))
        assertEquals("100,0%", ReaderProgress.format(1.2))
    }
}
