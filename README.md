<div align="center">

# ReForge

**One workspace for your infrastructure.**  
**Единое рабочее пространство для серверной инфраструктуры.**

[![CI](https://github.com/BUSH-xanta/ReForge/actions/workflows/ci.yml/badge.svg)](https://github.com/BUSH-xanta/ReForge/actions/workflows/ci.yml)
![Status: experimental](https://img.shields.io/badge/status-experimental-d97706)
![Platform: web](https://img.shields.io/badge/platform-web-0f766e)
[![License: MIT](https://img.shields.io/badge/license-MIT-2563eb)](LICENSE)

[🇷🇺 Русский](#russian) · [🇬🇧 English below](#english) · [English README](README.en.md) · [Обратная связь / Issues](https://github.com/BUSH-xanta/ReForge/issues)

<img src="docs/screenshots/dashboard.png" alt="ReForge web dashboard, initial implementation" width="900">

<sub>Веб-панель / Web dashboard · initial implementation</sub>

</div>

---

<a name="russian"></a>

## Русская версия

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

### 🖥️ Концепции интерфейса

Дизайн рабочего пространства: тёмный интерфейс с вращаемым глобусом. Автономные макеты используют демонстрационные данные и не подключены к серверам.

| Макет | Описание |
| :--- | :--- |
| [Первый макет](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_UI_Concept.html) | Навигация по глобусу и компоновка интерфейса |
| [Детализированный глобус](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_UI_Concept_Detailed_Globe.html) | Географическая детализация, вращение и масштабирование |
| [Локальный демореестр](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_Local_Demo_Inventory.html) | Демонстрационный реестр, фильтры, избранное, локальное сохранение и JSON |
| [Локальное рабочее пространство](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_Local_Workspace.html) | Ручной журнал и локальный реестр |
| [Рабочее пространство оператора](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_Operator_Workspace.html) | Ручной журнал рассмотрения и отметки выполнения |
| [Заметки Stage 06](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/desktop-ux-stage-06.md) | Объём работ и результаты проверок интерфейса |

Географические данные предоставлены проектом [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/). Эти макеты не являются нативными приложениями или панелями управления реальной инфраструктурой.

### 📚 Документация

- [Архитектура](docs/architecture.md)
- [Руководство оператора](docs/operations.md)
- [Контрольные точки](https://github.com/BUSH-xanta/ReForge/branches)
- [История CI](https://github.com/BUSH-xanta/ReForge/actions/workflows/ci.yml)
- [Статус разработки и критерии релиза](docs/release-status.md)

### 🗺️ План развития

- [x] Базовая веб-панель
- [x] Реестр серверов и приложений
- [x] Автономные макеты глобуса
- [ ] Интегрированный настольный интерфейс
- [ ] Нативный дистрибутив Windows
- [ ] Сквозная проверка интеграций
- [ ] Публичные релизы и пользовательская документация

### 📄 Лицензия

ReForge распространяется по [лицензии MIT](LICENSE). Для сторонних компонентов и географических данных сохраняются их собственные лицензии и уведомления.

### 🤝 Обратная связь

Предложения по проекту, воспроизводимые ошибки и исправления документации можно оставить в [GitHub Issues](https://github.com/BUSH-xanta/ReForge/issues). Не публикуйте приватные ключи, учётные данные, персональную информацию или сведения о реальной инфраструктуре.

---

## English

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


### 🖥️ Interface concepts

The desktop vision is a dark, interactive workspace centred on a rotatable globe. The standalone previews use synthetic data only and do not connect to servers.

| Preview | Description |
| :--- | :--- |
| [Original concept](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_UI_Concept.html) | Globe navigation and workspace layout |
| [Detailed globe](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_UI_Concept_Detailed_Globe.html) | Geographic detail, rotation and zoom |
| [Local inventory demo](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_Local_Demo_Inventory.html) | Editable synthetic registry, filters, favorites, local saving and JSON import/export |
| [Local workspace](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_Local_Workspace.html) | Manual journal and local registry |
| [Operator workspace](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_Operator_Workspace.html) | Manual review and completion tracking |
| [Stage 06 notes](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/desktop-ux-stage-06.md) | Scope and recorded UI validation |

Geographic data in the detailed preview is from [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/). The previews are not native desktop builds or live infrastructure dashboards.

### 📚 Documentation

- [Architecture](docs/architecture.md)
- [Operator guide](docs/operations.md)
- [Development checkpoints](https://github.com/BUSH-xanta/ReForge/branches)
- [CI history](https://github.com/BUSH-xanta/ReForge/actions/workflows/ci.yml)
- [Release readiness (Russian)](docs/release-status.md)

### 🗺️ Roadmap

- [x] Initial web dashboard
- [x] Server and application registry
- [x] Offline globe interface concepts
- [ ] Integrated desktop interface
- [ ] Native Windows distribution
- [ ] End-to-end integration validation
- [ ] Versioned public releases and user documentation

### 📄 License

ReForge is distributed under the [MIT License](LICENSE). Third-party components and geographic data retain their respective licenses and notices.

### 🤝 Feedback

For product suggestions, reproducible bugs and documentation corrections, use [GitHub Issues](https://github.com/BUSH-xanta/ReForge/issues). Do not include private keys, credentials, personal information or real infrastructure details in public issues.

