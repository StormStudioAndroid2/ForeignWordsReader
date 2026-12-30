package com.example.myapplication.shared.reader

/**
 * Screen pages for one publication and one layout. Resource indices follow reading
 * order (zero-based). Page numbers start at one, with zero reserved for unknown.
 * The reader owns this map and serializes visible and background measurements.
 */
class BookPageMap(resourceCount: Int) {
    private val counts = IntArray(resourceCount)
    private val offsets = LongArray(resourceCount + 1)
    private var measuredPrefix = 0

    val totalPages: Int
        get() = if (measuredPrefix == counts.size) offsets.last().asPageNumber() else 0

    fun pageCount(resourceIndex: Int): Int = counts.getOrNull(resourceIndex) ?: 0

    fun record(resourceIndex: Int, pageCount: Int) {
        if (resourceIndex !in counts.indices || pageCount <= 0 || counts[resourceIndex] == pageCount) return
        counts[resourceIndex] = pageCount

        // A visible resource may arrive before the measuring navigator reaches it.
        // Rebuild only the affected part when a later layout corrects a measurement.
        measuredPrefix = minOf(measuredPrefix, resourceIndex)
        while (measuredPrefix < counts.size && counts[measuredPrefix] > 0) {
            offsets[measuredPrefix + 1] = offsets[measuredPrefix] + counts[measuredPrefix]
            measuredPrefix++
        }
    }

    fun currentPage(resourceIndex: Int, localPage: Int): Int {
        if (resourceIndex !in 0 until measuredPrefix || localPage !in 1..counts[resourceIndex]) return 0
        return (offsets[resourceIndex] + localPage).asPageNumber()
    }

    private fun Long.asPageNumber(): Int = if (this in 1..Int.MAX_VALUE.toLong()) toInt() else 0
}
