<div align="center">

# ReForge

**One workspace for your infrastructure.**  
**Единое рабочее пространство для серверной инфраструктуры.**

[![CI](https://github.com/BUSH-xanta/ReForge/actions/workflows/ci.yml/badge.svg)](https://github.com/BUSH-xanta/ReForge/actions/workflows/ci.yml)
![Status: experimental](https://img.shields.io/badge/status-experimental-d97706)
![Platform: web](https://img.shields.io/badge/platform-web-0f766e)
[![License: MIT](https://img.shields.io/badge/license-MIT-2563eb)](LICENSE)

[Русский](#-русский) · [English](#-english) · [Interface concepts](#interface-concepts) · [Issues](https://github.com/BUSH-xanta/ReForge/issues)

<img src="docs/screenshots/dashboard.png" alt="ReForge web dashboard, initial implementation" width="900">

<sub>Web dashboard · initial implementation</sub>

</div>

---

## 🇷🇺 Русский

ReForge — экспериментальная self-hosted панель для персональной серверной инфраструктуры. Цель проекта — объединить каталог серверов, обзор состояния приложений, историю операций и проверяемые резервные копии в одном интерфейсе.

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

### Статус разработки

- Веб-панель и локальные проверки: реализованы на уровне экспериментальных сборок.
- Интерактивная Земля: отдельный офлайн-макет с демонстрационными данными, не подключённый к серверной части.
- Автоматический Deploy: отключён в контрольной точке Stage 05 и Stage 06.
- Windows-приложение с нативным установщиком: не выпущено.
- Полный интеграционный цикл на реальных VPS, внешнее хранение и доставка уведомлений: ещё не подтверждены.

Не используйте экспериментальные сборки для критичной инфраструктуры без собственной проверки и резервного плана.

## 🇬🇧 English

ReForge is an experimental self-hosted workspace for personal server infrastructure. It brings together a server inventory, application status, operation history, and recovery evidence.

A successful backup is not proof of recoverability. Recovery status should be grounded in observed results.

| Module | Purpose |
| :--- | :--- |
| **Inventory** | Server and application registry |
| **Monitoring** | Status snapshots and freshness indicators |
| **Protection** | Backup records and operation history |
| **Recovery** | Recovery-test evidence |
| **Workspace** | Web dashboard and interactive globe concept |

The [main branch](https://github.com/BUSH-xanta/ReForge/tree/main) contains the initial web implementation. [Stage 05](https://github.com/BUSH-xanta/ReForge/tree/stage-05-checkpoint) is a later checkpoint, while [Stage 06](https://github.com/BUSH-xanta/ReForge/tree/desktop-ux-stage-06) adds separate offline UI concepts. These are development snapshots, not production releases.

Automatic Deploy is disabled in Stage 05 and 06. A native Windows installer and end-to-end live infrastructure verification are outstanding. External storage and notification delivery are not yet independently demonstrated.

## Interface concepts

The desktop vision is a dark, interactive workspace centred on a rotatable globe. The standalone previews use synthetic data only.

| Preview | Description |
| :--- | :--- |
| [Original concept](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_UI_Concept.html) | Globe navigation and workspace layout |
| [Detailed globe](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_UI_Concept_Detailed_Globe.html) | Geographic detail, rotation and zoom |
| [Local inventory demo](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/ReForge_Local_Demo_Inventory.html) | Editable synthetic registry, filters, favorites, local saving and JSON import/export |
| [Stage 06 notes](https://github.com/BUSH-xanta/ReForge/blob/desktop-ux-stage-06/docs/desktop-ux-stage-06.md) | Scope and recorded UI validation |

Geographic data in the detailed preview is from [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/). The previews are not native desktop builds or live infrastructure dashboards.

## Documentation

- [Architecture](docs/architecture.md)
- [Operator guide](docs/operations.md)
- [Development checkpoints](https://github.com/BUSH-xanta/ReForge/branches)
- [CI history](https://github.com/BUSH-xanta/ReForge/actions/workflows/ci.yml)

[Статус разработки и критерии релиза / Release readiness](docs/release-status.md)

## Roadmap

- [x] Initial web dashboard
- [x] Server and application registry
- [x] Offline globe interface concepts
- [ ] Integrated desktop interface
- [ ] Native Windows distribution
- [ ] End-to-end integration validation
- [ ] Versioned public releases and user documentation

## License / Лицензия

ReForge is distributed under the [MIT License](LICENSE). Third-party components and geographic data retain their respective licenses and notices.

ReForge распространяется по [лицензии MIT](LICENSE). Для сторонних компонентов и географических данных сохраняются их собственные лицензии и уведомления.

## Feedback

For product suggestions, reproducible bugs and documentation corrections, use [GitHub Issues](https://github.com/BUSH-xanta/ReForge/issues). Do not include private keys, credentials, personal information or real infrastructure details in public issues.

---

<div align="center">
<sub>ReForge · Infrastructure, in focus.</sub>
</div>
