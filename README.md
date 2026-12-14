# Amazon Telegram Bot v2 — senza Keepa
Usare solo se il monitoraggio automatico è consentito dalle condizioni del sito. Nessun aggiramento di CAPTCHA. Ricerca limitata alla prima pagina, massimo 20 candidati; dati energetici solo se esplicitamente riconoscibili nel testo. Non legge etichette in immagini. Prezzo e disponibilità possono variare. Lo sconto usa il prezzo barrato o il massimo osservato, non il prezzo minimo legale dei 30 giorni. Lo storico parte da zero.

## Installazione GitHub
1. Creare un repository privato e caricare tutti i file, inclusa la cartella nascosta .github/workflows. Non caricare token.
2. Creare il bot con @BotFather, inviare /start al nuovo bot. Recuperare il proprio chat ID con una chiamata locale a https://api.telegram.org/bot<TOKEN>/getUpdates (non condividere URL o token).
3. Repository Settings > Secrets and variables > Actions > New repository secret: TELEGRAM_TOKEN e TELEGRAM_CHAT_ID.
4. Actions > Monitor Amazon > Run workflow. Controllare i log. Consentire scrittura del workflow se necessario. La scansione parte ogni 30 minuti circa; GitHub può ritardarla e il piano gratuito ha quote mensili, verificare i consumi e non abilitare spesa extra.
5. I comandi /budget 350, /btu 12000, /sconto 15, /offerte, /pausa, /riprendi vengono letti alla scansione successiva. /offerte mostra gli ultimi prezzi osservati, non prezzi live.

## Locale
Python 3.12, pip install -r requirements.txt, playwright install chromium. Impostare TELEGRAM_TOKEN e TELEGRAM_CHAT_ID come variabili d'ambiente e lanciare python bot.py. Pianificare con cron se desiderato. Non eseguire contemporaneamente alla versione cloud.
