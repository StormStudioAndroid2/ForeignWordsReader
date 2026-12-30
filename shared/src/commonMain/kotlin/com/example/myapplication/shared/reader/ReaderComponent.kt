package com.example.myapplication.shared.reader

import com.arkivanov.decompose.value.Value

interface ReaderComponent {

    val model: Value<Model>
    val search: SearchComponent
    val words: WordsComponent

    fun onBackClicked()
    fun onPreviousClicked()
    fun onNextClicked()
    fun onLocatorChanged(locatorJson: String, readingProgress: Double)

    data class Model(
        val uriString: String,
        val status: Status = Status.Loading,
        val errorMessage: String? = null,
        val readingProgress: Double = 0.0,
        /** One-based screen number in the whole book, or zero until its offset is known. */
        val currentPage: Int = 0,
        /** Zero while any reading-order resource is still unmeasured for this layout. */
        val totalPages: Int = 0,
        val title: String
    )

    enum class Status {
        Loading,
        Ready,
        Error,
    }
}
