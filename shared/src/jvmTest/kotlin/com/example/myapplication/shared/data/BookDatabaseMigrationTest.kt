package com.example.myapplication.shared.data

import app.cash.sqldelight.db.QueryResult
import app.cash.sqldelight.driver.jdbc.sqlite.JdbcSqliteDriver
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull

class BookDatabaseMigrationTest {
    @Test
    fun newDatabaseHasNoPageCache() {
        JdbcSqliteDriver(JdbcSqliteDriver.IN_MEMORY).use { driver ->
            BookDatabase.Schema.create(driver)
            driver.assertNoPageCache()
        }
    }

    @Test
    fun versionFiveDropsOnlyTheObsoleteCache() {
        JdbcSqliteDriver(JdbcSqliteDriver.IN_MEMORY).use { driver ->
            BookDatabase.Schema.create(driver)
            // Installed v5 databases can contain a populated, disposable table.
            driver.exec("CREATE TABLE book_page_cache (id INTEGER PRIMARY KEY, page_counts TEXT NOT NULL)")
            driver.exec("INSERT INTO book_page_cache VALUES (1, '12,1,18')")
            driver.exec("INSERT INTO book VALUES ('id', 'uri', 'Title', 'Author', NULL, 42)")

            BookDatabase.Schema.migrate(driver, 5L, BookDatabase.Schema.version)

            driver.assertNoPageCache()
            assertEquals("Title", BookLibraryStore(driver).getBook("uri")?.title)
            assertEquals("ok", driver.scalar("PRAGMA integrity_check"))
        }
    }

    @Test
    fun migrationPreservesBothInstalledVersionFourSchemas() {
        assertEquals(6L, BookDatabase.Schema.version)
        for (hasForms in listOf(false, true)) {
            JdbcSqliteDriver(JdbcSqliteDriver.IN_MEMORY).use { driver ->
                driver.exec("PRAGMA foreign_keys = ON")
                if (hasForms) {
                    // A fresh v4 install already included surface forms.
                    BookDatabase.Schema.create(driver)
                } else {
                    driver.exec("""
                        CREATE TABLE book (
                          id TEXT NOT NULL PRIMARY KEY, uri_string TEXT NOT NULL UNIQUE,
                          title TEXT NOT NULL, author TEXT NOT NULL, cover_uri_string TEXT,
                          last_opened_at_millis INTEGER NOT NULL
                        )
                    """)
                    BookDatabase.Schema.migrate(driver, 1L, 4L)
                }
                driver.exec("INSERT INTO book VALUES ('id', 'uri', 'Title', 'Author', NULL, 42)")
                driver.exec("""
                    INSERT INTO book_analysis_metadata
                      (book_id, language, nlp_provider, udpipe_version, model_id, model_version,
                       index_version, state, pipeline_fingerprint)
                    VALUES ('id', 'en', 'udpipe', '1', 'model', 'v1', 1, 'Completed', 'previous')
                """)
                driver.exec("""
                    INSERT INTO book_lemma_total (book_id, language, lemma, total_count, tf_idf_score)
                    VALUES ('id', 'en', 'cat', 3, 0.1)
                """)
                if (hasForms) driver.exec("INSERT INTO book_lemma_surface_form VALUES ('id','en','cat','cats',3)")

                BookDatabase.Schema.migrate(driver, 4L, BookDatabase.Schema.version)
                driver.assertNoPageCache()
                val store = BookLibraryStore(driver)
                val book = assertNotNull(store.getBook("uri"))
                assertEquals(42L, book.lastOpenedAtMillis)
                assertNull(book.coverUriString)
                assertEquals("previous", store.getProcessingStatus("id", "en")?.pipelineFingerprint)
                assertEquals(3L, store.getLemmaCounts("id").single().totalCount)
                val words = store.getLemmaSurfaceForms("id").map { it.surfaceWord }
                assertEquals(if (hasForms) listOf("cats") else emptyList(), words)
                assertEquals("ok", driver.scalar("PRAGMA integrity_check"))
                assertNull(driver.scalar("PRAGMA foreign_key_check"))
                assertEquals("total_count", driver.scalar(
                    "SELECT name FROM pragma_index_info('book_lemma_total_rank') WHERE seqno = 2"
                ))
            }
        }
    }

    private fun JdbcSqliteDriver.assertNoPageCache() {
        assertNull(scalar("SELECT name FROM sqlite_master WHERE name = 'book_page_cache'"))
    }

    private fun JdbcSqliteDriver.exec(sql: String) {
        execute(null, sql, 0)
    }

    private fun JdbcSqliteDriver.scalar(sql: String): String? =
        executeQuery(null, sql, { cursor ->
            QueryResult.Value(if (cursor.next().value) cursor.getString(0) else null)
        }, 0).value
}
