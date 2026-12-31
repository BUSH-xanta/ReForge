<div align="center">

# ReForge

**One workspace for your infrastructure.**  
**Единое рабочее пространство для серверной инфраструктуры.**

[![CI](https://github.com/BUSH-xanta/ReForge/actions/workflows/ci.yml/badge.svg)](https://github.com/BUSH-xanta/ReForge/actions/workflows/ci.yml)
![Status: experimental](https://img.shields.io/badge/status-experimental-d97706)
![Platform: web](https://img.shields.io/badge/platform-web-0f766e)
[![License: MIT](https://img.shields.io/badge/license-MIT-2563eb)](LICENSE)

[🇷🇺 Русский](#ru) · [🇬🇧 English README](README.en.md) · [Интерфейс / Interface](#interface) · [Обратная связь / Issues](https://github.com/BUSH-xanta/ReForge/issues)

<img src="docs/screenshots/dashboard.png" alt="ReForge web dashboard, initial implementation" width="900">

<sub>Веб-панель / Web dashboard · initial implementation</sub>

</div>

---

<a name="ru"></a>

## 🇷🇺 Русский

ReForge представляет собой экспериментальную панель с самостоятельным размещением для персональной серверной инфраструктуры. Цель проекта состоит в том, чтобы объединить каталог серверов, обзор состояния приложений, историю операций и проверяемые резервные копии в одном интерфейсе.

Главный принцип: наличие резервной копии не равно успешному восстановлению. Результат проверки должен опираться на фактические данные, а не на предполагаемый процент готовности.

### Что входит в проект

| Модуль | Назначение |
| :--- | :--- |
| **Inventory** | Реестр серверов и приложений |
| **Monitoring** | Снимки состояния и явные отметки об устаревших данных |
| **Protection** | Учёт резервных копий и истории операций |
| **Recovery** | Отдельный журнал проверок восстановления |
| **Workspace** | Панель управления и концепция интерактивного глобуса |

### Где смотреть актуальные версии

| Ветка | Состояние |
| :--- | :--- |
| [main](https://github.com/BUSH-xanta/ReForge/tree/main) | Исходная реализация веб-панели |
| [stage-05-checkpoint](https://github.com/BUSH-xanta/ReForge/tree/stage-05-checkpoint) | Контрольная точка более поздней реализации |
| [desktop-ux-stage-06](https://github.com/BUSH-xanta/ReForge/tree/desktop-ux-stage-06) | Веб-панель и отдельно экспериментальные макеты интерфейса |

Эти ветки содержат контрольные точки разработки, а не готовые стабильные релизы.

### Статус разработки

- Веб-панель и локальные проверки: реализованы на уровне экспериментальных сборок.
- Интерактивная Земля: отдельный офлайн-макет с демонстрационными данными, не подключённый к серверной части.
- Автоматический Deploy: отключён в контрольной точке Stage 05 и Stage 06.
- Windows-приложение с нативным установщиком: не выпущено.
- Полный интеграционный цикл на реальных VPS, внешнее хранение и доставка уведомлений: ещё не подтверждены.

Не используйте экспериментальные сборки для критичной инфраструктуры без собственной проверки и резервного плана.

<a name="en"></a>

## 🇬🇧 English

ReForge is an experimental self-hosted workspace for personal server infrastructure. The project aims to bring together a server inventory, application status, operation history, and recovery evidence.

A successful backup is not proof of recoverability. Recovery status should be grounded in observed results.

### Project modules

| Module | Purpose |
| :--- | :--- |
| **Inventory** | Server and application registry |
| **Monitoring** | Status snapshots and freshness indicators |
| **Protection** | Backup records and operation history |
| **Recovery** | Recovery-test evidence |
| **Workspace** | Web dashboard and interactive globe concept |

### Where to find current versions

The [main branch](https://github.com/BUSH-xanta/ReForge/tree/main) contains the initial web implementation. [Stage 05](https://github.com/BUSH-xanta/ReForge/tree/stage-05-checkpoint) is a later checkpoint, while [Stage 06](https://github.com/BUSH-xanta/ReForge/tree/desktop-ux-stage-06) adds separate offline UI concepts. These are development snapshots, not production releases.

### Development status

- Web dashboard and local checks: implemented in experimental builds.
- Interactive globe: a separate offline concept using demonstration data, not connected to the backend.
- Automatic Deploy is disabled in Stage 05 and 06.
- A native Windows installer has not been released.
- End-to-end live infrastructure verification, external storage and notification delivery have not yet been independently confirmed.

Do not use experimental builds for critical infrastructure without your own validation and a recovery plan.

---

<a name="interface"></a>

## 🖥️ Концепции интерфейса / Interface concepts

Концепция рабочего пространства: тёмный интерфейс с вращаемым глобусом. Автономные макеты используют демонстрационные данные и не подключены к серверам.

The desktop vision is a dark, interactive workspace centred on a rotatable globe. The standalone previews use synthetic data only and do not connect to servers.

| Макет / Preview | Описание / Description |
| :--- | :--- |
| [Первый макет / Original concept](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_UI_Concept.html) | Навигация по глобусу и компоновка интерфейса / Globe navigation and workspace layout |
| [Детализированный глобус / Detailed globe](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_UI_Concept_Detailed_Globe.html) | Географическая детализация, вращение и масштабирование / Geographic detail, rotation and zoom |
| [Локальный демореестр / Local inventory demo](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_Local_Demo_Inventory.html) | Демонстрационный реестр, фильтры, избранное, локальное сохранение и JSON / Editable synthetic registry, filters, favorites, local saving and JSON import/export |
| [Локальное рабочее пространство / Local workspace](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_Local_Workspace.html) | Ручной журнал и локальный реестр / Manual journal and local registry |
| [Рабочее пространство оператора / Operator workspace](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_Operator_Workspace.html) | Ручной журнал рассмотрения и отметки выполнения / Manual review and completion tracking |
| [Заметки Stage 06 / Stage 06 notes](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/desktop-ux-stage-06.md) | Объём работ и результаты проверок интерфейса / Scope and recorded UI validation |

Географические данные детализированного макета предоставлены проектом [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/). Эти макеты не являются нативными приложениями или панелями управления реальной инфраструктурой.

Geographic data in the detailed preview is from [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/). The previews are not native desktop builds or live infrastructure dashboards.

## 📚 Документация / Documentation

- [Архитектура / Architecture](docs/architecture.md)
- [Руководство оператора / Operator guide](docs/operations.md)
- [Контрольные точки / Development checkpoints](https://github.com/BUSH-xanta/ReForge/branches)
- [История CI / CI history](https://github.com/BUSH-xanta/ReForge/actions/workflows/ci.yml)

[Статус разработки и критерии релиза / Release readiness (RU)](docs/release-status.md)

## 🗺️ План развития / Roadmap

- [x] Базовая веб-панель / Initial web dashboard
- [x] Реестр серверов и приложений / Server and application registry
- [x] Автономные макеты глобуса / Offline globe interface concepts
- [ ] Интегрированный настольный интерфейс / Integrated desktop interface
- [ ] Нативный дистрибутив Windows / Native Windows distribution
- [ ] Сквозная проверка интеграций / End-to-end integration validation
- [ ] Публичные релизы и пользовательская документация / Versioned public releases and user documentation

## License / Лицензия

ReForge is distributed under the [MIT License](LICENSE). Third-party components and geographic data retain their respective licenses and notices.

ReForge распространяется по [лицензии MIT](LICENSE). Для сторонних компонентов и географических данных сохраняются их собственные лицензии и уведомления.

## 🤝 Обратная связь / Feedback

Предложения по проекту, воспроизводимые ошибки и исправления документации можно оставить в [GitHub Issues](https://github.com/BUSH-xanta/ReForge/issues). Не публикуйте приватные ключи, учётные данные, персональную информацию или сведения о реальной инфраструктуре.

For product suggestions, reproducible bugs and documentation corrections, use [GitHub Issues](https://github.com/BUSH-xanta/ReForge/issues). Do not include private keys, credentials, personal information or real infrastructure details in public issues.

---

<div align="center">
<sub>ReForge · Инфраструктура в фокусе / Infrastructure, in focus.</sub>
</div>
