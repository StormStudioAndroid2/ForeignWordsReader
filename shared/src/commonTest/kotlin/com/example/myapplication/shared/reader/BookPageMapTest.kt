package com.example.myapplication.shared.reader

import kotlin.test.Test
import kotlin.test.assertEquals

class BookPageMapTest {
    @Test
    fun eachTurnChangesThePageIncludingAcrossOneScreenResources() {
        val pages = BookPageMap(3)
        pages.record(0, 3)
        pages.record(1, 1)
        pages.record(2, 2)

        val turns = listOf(0 to 1, 0 to 2, 0 to 3, 1 to 1, 2 to 1, 2 to 2, 2 to 1, 1 to 1)
        assertEquals(listOf(1, 2, 3, 4, 5, 6, 5, 4), turns.map { (i, page) -> pages.currentPage(i, page) })
        assertEquals(6, pages.totalPages)
    }

    @Test
    fun everyScreenInALongBookKeepsItsNumberInBothDirections() {
        // Each pair of resources spans 25 screens, from 1 + 24 through 24 + 1.
        val counts = (1..24).flatMap { listOf(it, 25 - it) }
        val screens = counts.flatMapIndexed { resource, count ->
            (1..count).map { local -> resource to local }
        }
        val pages = BookPageMap(counts.size)
        for (resource in counts.indices.reversed()) pages.record(resource, counts[resource])

        for (index in screens.indices + screens.indices.reversed()) {
            val (resource, local) = screens[index]
            pages.record(resource, counts[resource])
            assertEquals(index + 1, pages.currentPage(resource, local), "Resource $resource, screen $local")
            assertEquals(600, pages.totalPages)
        }
    }

    @Test
    fun openingInTheMiddleNeverDisplaysTheResourceNumberAsTheBookNumber() {
        val pages = BookPageMap(4)
        pages.record(2, 19)
        pages.record(0, 5)
        assertEquals(0, pages.currentPage(2, 3))
        assertEquals(5, pages.currentPage(0, 5))
        assertEquals(0, pages.totalPages)

        pages.record(1, 10)
        assertEquals(18, pages.currentPage(2, 3))
        assertEquals(0, pages.totalPages)
        pages.record(3, 2)
        assertEquals(36, pages.totalPages)
        assertEquals(18, pages.currentPage(2, 3))
    }

    @Test
    fun repeatedAndCorrectedMeasurementsPreserveEarlierPagesAndUpdateLaterOffsets() {
        val pages = BookPageMap(3)
        pages.record(2, 5)
        pages.record(1, 8)
        pages.record(0, 3)
        pages.record(1, 8)
        assertEquals(16, pages.totalPages)
        pages.record(1, 6)
        assertEquals(3, pages.currentPage(0, 3))
        assertEquals(10, pages.currentPage(2, 1))
        assertEquals(14, pages.totalPages)
    }

    @Test
    fun invalidMeasurementsAndPageIndicesNeverInventPages() {
        val pages = BookPageMap(1)
        pages.record(-1, 5)
        pages.record(1, 1)
        pages.record(0, 0)
        assertEquals(0, pages.totalPages)
        pages.record(0, 1)
        pages.record(0, -1)
        assertEquals(1, pages.pageCount(0))
        assertEquals(1, pages.currentPage(0, 1))
        assertEquals(0, pages.currentPage(0, 2))
        assertEquals(0, pages.currentPage(-1, 1))
        assertEquals(0, pages.currentPage(0, 0))
        assertEquals(0, BookPageMap(0).totalPages)
    }
}
