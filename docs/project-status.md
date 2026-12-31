# Состояние проекта ForeignWordsReader

Дата обзора: 15 ноября 2026 года. Основа обзора — текущая ветка
`words-page-enhancement` вместе с незакоммиченными изменениями. Наличие кода
означает, что сценарий реализован в исходниках; готовность к выпуску отдельно
зависит от сборки и проверки на устройстве.

## Что реализовано

### Мобильное приложение и библиотека

- Android-приложение на Compose и iOS-приложение на SwiftUI используют общие
  модели, навигацию и хранилище Kotlin Multiplatform. EPUB открываются через
  соответствующие платформенные версии Readium. Основные границы описаны в
  [архитектуре приложения](domains/app-architecture.md),
  [Android-домене](domains/android-product-app.md) и
  [iOS-домене](domains/ios-swift-product-app.md).
- Можно импортировать локальный EPUB, получить его название, автора и обложку,
  увидеть книгу в библиотеке и открыть её повторно. Библиотека сортируется по
  времени последнего открытия и показывает состояние обработки книги. См.
  [контракт библиотеки](domains/library-domain.md) и
  [общее состояние библиотеки](../shared/src/commonMain/kotlin/com/example/myapplication/shared/main/DefaultMainComponent.kt).
- Android сохраняет доступ к выбранному файлу через SAF, iOS — через
  security-scoped bookmarks. Последняя доступная книга открывается при запуске,
  а позиция чтения сохраняется и восстанавливается платформенным runtime.

### Чтение и работа со словами

- На Android и iOS есть постраничное отображение EPUB, переход по прогрессу
  книги, поиск по открытому изданию, переход к найденному месту и подсветка
  результата. Состояние поиска общее, исполнение поиска принадлежит Readium на
  каждой платформе. См. [домен читателя и поиска](domains/reader-search-domain.md).
- Над ползунком отображается прогресс чтения с одним знаком после запятой,
  например `24,3%`. На обеих платформах ползунок и надпись используют
  значение `readingProgress` из позиции Readium. Общая функция
  [ReaderProgress.format](../shared/src/commonMain/kotlin/com/example/myapplication/shared/reader/ReaderProgress.kt)
  округляет только отображаемый процент.
  При перетаскивании процент показывает выбранную позицию. Переход к ней
  происходит, когда читатель отпускает ползунок.
- После импорта или открытия книги запускается фоновый анализ текста. Общий
  конвейер использует UDPipe, отбирает леммы, рассчитывает оценки с помощью
  встроенной базы глобальных частот и сохраняет индекс в SQLDelight. Повторный
  анализ зависит от версии модели, индекса и отпечатка конвейера. См.
  [обработку книг](domains/book-preprocessing.md),
  [нативный runtime](domains/native-udpipe-runtime.md) и
  [хранилище](domains/database-storage.md).
- Окно **Frequent words** на обеих платформах показывает до 100 отобранных
  слов текущей книги, их реальные формы и число появлений. Список берётся из
  сохранённого индекса, не пересортировывается интерфейсом. В строках есть
  действия **Dictionary** и **Translate**. См.
  [Android UI](../app-android/src/main/kotlin/com/example/myapplication/android/ui/reader/ReaderWordsOverlay.kt)
  и [iOS UI](../app-ios-swift/app-ios-swift/reader-platform/ReaderView.swift).
- На Android выделение текста в читалке предлагает **Dictionary**,
  **Translate** и **Copy**. Для словаря реализован выбор установленного
  обработчика с возможностью запомнить выбор. На iOS словарь и перевод из
  списка слов уже открывают системные поверхности. Подробности — в
  [описании контекстного меню](reader-selection-context-menu-implementation-handoff.md).

## Что находится в работе

- **Меню выделенного текста на iOS.** В рабочем дереве добавлены действия
  **Dictionary**, **Translate** и **Copy** через Readium. Словарь открывает
  системный контроллер; перевод на iOS 17.4+ использует системную презентацию
  в приложении, а в симуляторе показывает сообщение об ограничении. Код есть в
  [контроллере EPUB](../app-ios-swift/app-ios-swift/reader-platform/IosEpubReaderViewController.swift)
  и [ReaderView](../app-ios-swift/app-ios-swift/reader-platform/ReaderView.swift),
  но проверка сценария на iOS ещё не зафиксирована как выполненная.

## Что осталось реализовать

### Продуктовые функции

1. **Оглавление и настройки чтения.** Кнопки **Contents** и **Settings**
   отображаются в обеих читалках, но отключены: [Android](../app-android/src/main/kotlin/com/example/myapplication/android/ui/reader/ReaderProgressBar.kt),
   [iOS](../app-ios-swift/app-ios-swift/reader-platform/ReaderView.swift).
2. **Единое поведение действий Previous/Next.** iOS передаёт их в reader
   runtime, Android пока оставляет методы без действия. Этот разрыв отмечен в
   [контракте читателя](domains/reader-search-domain.md#current-platform-note).
3. **Анализ других языков.** Текущая модель UDPipe и конвейер обработки
   поддерживают английский (`en`). Для следующего языка понадобятся модель,
   правила обработки и частотные данные; это расширение за пределами
   текущего MVP. См. [контракт модели](domains/native-udpipe-runtime.md#model-asset-contract).
4. **Закладки и отдельный словарь пользователя**, если они входят в следующий
   продуктовый этап. В [домене читателя](domains/reader-search-domain.md#feature-examples)
   они приведены как будущие функции; сейчас соответствующих экранов и
   постоянного хранилища нет.

### Проверка и подготовка к выпуску

1. Собрать текущие Android и iOS изменения и проверить на устройстве или
   симуляторе импорт, чтение, поиск, список слов, прогресс чтения, меню
   выделения, возврат из системных поверхностей и восстановление позиции.
   Системный перевод выделенного текста на iOS 17.4+ требует отдельной
   проверки на физическом устройстве.
2. Добавить предметные тесты для корневой навигации, компонента библиотеки и
   состояний поиска. Эти контракты описаны в
   [матрице проверок](agent-harness.md#current-coverage-status), но текущий
   набор тестов покрывает главным образом обработку книг, хранилище и окно
   слов. Мобильные smoke-тесты также нужно расширять по мере стабилизации
   reader-сценариев.
3. Согласовать статусы планов с кодом. Документы
   [Reader Words UX Plan](reader-words-ux-plan.md) и
   [External Dictionary and Translation Plan](external-dictionary-translation-plan.md)
   всё ещё называют себя планами без изменений приложения, хотя часть
   описанного поведения уже реализована.

Desktop-модуль и вторичный Compose-проект для iOS остаются шаблонными. Они не
являются текущими продуктовыми приложениями и потребуют отдельного решения о
поддержке, если появятся в целевых платформах.

## Что проверяют тесты

- [Общий ReaderProgressTest](../shared/src/commonTest/kotlin/com/example/myapplication/shared/reader/ReaderProgressTest.kt)
  проверяет округление до десятых долей процента, формат значений от
  `0,0%` до `100,0%` и обработку некорректных входных данных.
- [ReaderProgressTest на Android](../app-android/src/androidTest/kotlin/com/example/myapplication/android/ReaderProgressTest.kt)
  проверяет изменение процента при перелистывании, предпросмотр при
  перетаскивании ползунка и переход после его отпускания.
- [ReaderProgressTests на iOS](../app-ios-swift/app-ios-swiftUITests/LibrarySmokeTests.swift)
  проверяет изменение процента при перелистывании и восстановление позиции
  после перезапуска. Если нет доступной книги для восстановления, тест
  пропускается.
- На обеих платформах есть проверки библиотеки и доступности кнопки импорта.
  На Android это [отдельный тест](../app-android/src/androidTest/kotlin/com/example/myapplication/android/LibrarySmokeTest.kt).
- [BookDatabaseMigrationTest](../shared/src/jvmTest/kotlin/com/example/myapplication/shared/data/BookDatabaseMigrationTest.kt)
  проверяет создание базы, [обновление до версии 6](domains/database-storage.md#app-database-contract)
  и сохранность данных. Тест охватывает оба варианта схемы версии 4 и схему версии 5.
