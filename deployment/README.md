# Server integration (not deployed)
Publish UTF-8 JSON files via the existing HTTPS /launcher/ alias. Write atomically, mode 0644. No tokens in public files.
- `/var/www/shining-sparks-launcher/news.json`: array of objects title, date, text. Populate from a bot receiving channel_post updates (integrate into existing bot, do not start a second polling consumer). Initial history requires separate authorized import. Cache remains on client if unavailable.
- `/var/www/shining-sparks-launcher/catalog.json`: object with servers array, public approved listings only: name, host, port, online, players_online, players_max, version. Export periodically from existing monitoring public catalog logic; do not export private or unapproved listings. Confirm actual server API/schema before deployment.
No change to website UI, payment or nginx required if existing alias remains operational.
