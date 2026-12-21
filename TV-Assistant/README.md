# TV Assistant 1.3.317

Переименованная сборка приложения для управления Android TV и встроенного ТВ-лаунчера.

- Название приложения: **TV Assistant**
- Версия приложения: **1.3.317**
- Базовый upstream-релиз: **1.3.308**
- Android package: `com.p8495pstar.tvassistant`
- Package ТВ-лаунчера: `com.p8495pstar.tvassistant.launcher`
- Слайдшоу: программный лимит количества фото снят. Фото отправляются небольшими пакетами по 8 файлов; конечное количество ограничено свободным местом на телевизоре.

## Установка

После успешной сборки скачайте [TV-Assistant-1.3.317.apk](https://github.com/p8495p-star/Android-TV-APK/raw/refs/heads/main/TV-Assistant/TV-Assistant-1.3.317.apk).

**Важно:** из-за отдельного Android package ID приложение устанавливается рядом с исходным TVCleanzer, а не поверх него. Данные прежней установки автоматически не переносятся.

## Совместимость Android 16

Для диагностики SIGSEGV на Infinix с Android 16 сборка фиксирует `path_provider_android 2.2.22` и `shared_preferences_android 2.4.29` — версии до перехода этих Android-плагинов на Dart JNI. Workflow проверяет отсутствие `jni`, `jni_flutter` и `libdartjni.so` в итоговом APK.

## Сведения об исходнике

Сборка основана на upstream release v1.3.308. Авторство и уведомления о сторонних компонентах сохранены в исходном дереве сборки; см. `UPSTREAM-NOTICE.md`.
