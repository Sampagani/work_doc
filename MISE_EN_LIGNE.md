# Mettre Medical Soft en service

Les parties 1 à 3 sont utiles à tout cabinet. Les autres dépendent de votre besoin. Toutes les commandes se lancent dans le dossier `medical_soft`.

| Partie | Pour qui |
|---|---|
| 1. Démarrer | Tous |
| 2. Sauvegardes | Tous |
| 3. Double authentification | Tous |
| 4. Plusieurs postes et HTTPS | Dès qu'un deuxième appareil se connecte |
| 5. PostgreSQL | Plusieurs postes qui enregistrent en même temps |
| 6. Rappels aux patients | Selon votre choix |
| 7. Résultats du laboratoire | Si le laboratoire envoie du HL7 ou du FHIR |

> **Avant d'ouvrir l'application sur Internet**, vérifiez la loi de votre pays sur les données de santé : déclaration, hébergement autorisé, lieu de stockage. Ce guide ne remplace pas cet avis.

## 1. Démarrer

Dans `.env` :

```
DJANGO_DEBUG=False
```

Puis double-cliquez sur `Demarrer.bat`, ou lancez :

```bash
python -m django serve --settings=config.settings --pythonpath=.
```

Sur ce poste, ouvrez `http://localhost:8000`. Les erreurs sont notées dans `logs/serveur.log`.

**Important :** `serve` fait aussi, chaque minute, les travaux automatiques : sauvegarde, rappels, résultats du laboratoire. `runserver` ne les fait pas : gardez-le pour les essais.

Pour démarrer avec Windows : Planificateur de tâches, « Créer une tâche », déclencheur « À l'ouverture de session », action `Demarrer.bat`.

### Installer l'application

Dans Chrome ou Edge, ouvrez l'application, puis « Installer Medical Soft » dans la barre d'adresse. Sur un téléphone : menu, « Ajouter à l'écran d'accueil ». Il faut HTTPS, ou `localhost`. Sans connexion au poste serveur, une page le signale : aucun dossier patient n'est gardé dans le téléphone.

## 2. Sauvegardes

Page **Administration, Sauvegardes** (administrateurs seulement).

1. Créez la clé et **notez-la sur papier, hors du cabinet**. Sans elle, personne ne peut ouvrir une sauvegarde, vous compris.
2. Choisissez l'heure. Si le poste est éteint à cette heure-là, la sauvegarde se fait au prochain démarrage.
3. Indiquez un deuxième dossier : disque externe, autre poste, ou dossier synchronisé avec un service en ligne. Les fichiers sont chiffrés avant d'y être copiés. Pour protéger du vol et du feu, ce dossier doit être **hors du cabinet**.
4. Lancez une première sauvegarde, puis le test de restauration. Refaites ce test chaque mois.

Chaque sauvegarde contient la base et tous les fichiers. Sont gardées : 14 jours, puis une par semaine pendant 8 semaines, puis une par mois pendant 12 mois. Copiez aussi `.env` en lieu sûr : il n'est pas dans la sauvegarde.

La clé est aussi dans la base, pour les sauvegardes automatiques. Le chiffrement protège donc les copies placées ailleurs, pas le poste serveur : activez-y BitLocker.

### Restaurer

Arrêtez l'application, puis :

```bash
python -m django restore_backup "D:\copies\medical_soft_….msauv" --settings=config.settings --pythonpath=.
```

La commande demande la clé. Les données actuelles sont mises de côté, pas effacées. Sur un poste neuf : installez l'application, copiez `.env`, lancez `migrate`, puis cette commande.

## 3. Double authentification

Chaque médecin et chaque administrateur l'active dans **Mon profil**, avec une application comme Google Authenticator, Microsoft Authenticator ou Aegis. Gardez les codes de secours sur papier.

Avant toute mise en ligne, cochez « double authentification obligatoire » dans les réglages du cabinet. Chacun devra alors associer son téléphone à sa prochaine page.

Téléphone perdu : utilisez un code de secours, ou un administrateur annule la protection depuis la fiche du compte. Dernier recours, sur le poste serveur :

```bash
python -m django reset_two_factor identifiant --settings=config.settings --pythonpath=.
```

L'heure du poste serveur doit être juste, sinon les codes sont refusés.

## 4. Plusieurs postes et HTTPS

Sans HTTPS, les mots de passe et les dossiers passent en clair sur le réseau.

1. Téléchargez [Caddy](https://caddyserver.com/download) sur le poste serveur.
2. Copiez `Caddyfile.example` en `Caddyfile` et gardez un seul bloc :
   - **nom de domaine** : le certificat est automatique. Le nom doit pointer vers votre adresse et les ports 80 et 443 être ouverts ;
   - **réseau du cabinet seulement** : `tls internal`. Le nom choisi doit mener au poste serveur (box, ou fichier `hosts` de chaque poste). Lancez `caddy trust` sur le serveur, puis installez son certificat racine sur les autres postes.
3. Dans `.env`, avec votre nom :

```
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,cabinet.example.com
DJANGO_CSRF_TRUSTED_ORIGINS=https://cabinet.example.com
```

4. Démarrez l'application, puis, dans le dossier du `Caddyfile` :

```bash
caddy run
```

N'ouvrez jamais le port 8000 sur Internet. Pour travailler depuis chez vous sans rien ouvrir, un VPN est plus sûr qu'un nom de domaine public.

Quand HTTPS marche depuis plusieurs jours, ajoutez `DJANGO_HSTS_SECONDS=31536000`.

### Sans HTTPS, en attendant

À réserver à un réseau filaire dont vous êtes sûr. Ajoutez l'adresse du serveur à `DJANGO_ALLOWED_HOSTS`, mettez `DJANGO_SECURE_COOKIES=False`, puis :

```bash
python -m django serve --host 0.0.0.0 --settings=config.settings --pythonpath=.
```

## 5. PostgreSQL

SQLite suffit pour un poste, ou deux ou trois qui écrivent peu. Au-delà, passez à PostgreSQL.

1. Faites une sauvegarde et arrêtez l'application.
2. Installez [PostgreSQL](https://www.postgresql.org/download/) (essayé avec la version 16), puis, dans `psql` :

```sql
CREATE USER medical_soft WITH PASSWORD 'un-long-mot-de-passe';
CREATE DATABASE medical_soft OWNER medical_soft ENCODING 'UTF8' TEMPLATE template0;
```

3. Remplissez les lignes `DJANGO_DB_…` de `.env`.
4. Copiez vos données :

```bash
python -m django import_sqlite db.sqlite3 --settings=config.settings --pythonpath=.
```

La copie se fait en entier ou pas du tout, et chaque table est recomptée. `db.sqlite3` n'est pas modifié : pour revenir en arrière, remettez `#` devant `DJANGO_DB_NAME`. Ce que vous aurez saisi entre-temps restera dans PostgreSQL.

Les sauvegardes marchent de la même façon, et une sauvegarde faite avec SQLite se restaure dans PostgreSQL.

## 6. Rappels aux patients

Page **Rappels**. Un rappel ne part que si le patient a donné son accord (page « Consentements »). Le message ne contient ni nom, ni motif, ni rien de médical.

- **Sans fournisseur** : le bouton WhatsApp ouvre le message prêt, vous appuyez sur Envoyer. Gratuit.
- **Twilio** : `REMINDER_PROVIDER=twilio` et les lignes `TWILIO_…`. Pour WhatsApp, Twilio exige un modèle de message approuvé, avec les variables 1 (date), 2 (heure), 3 (nom du cabinet) et 4 (téléphone du cabinet).
- **Autre fournisseur de SMS** : `REMINDER_PROVIDER=http` et les lignes `SMS_HTTP_…`, d'après sa documentation.

Redémarrez, envoyez un rappel d'essai à votre propre numéro, puis activez l'envoi automatique dans les réglages des rappels. Chaque message est payant chez le fournisseur.

« Sans réponse » veut dire que le message est peut-être parti : l'application ne le renvoie jamais seule.

## 7. Résultats du laboratoire

Demandez au laboratoire : « Pouvez-vous envoyer les résultats en **HL7 v2 (ORU^R01)** ou en **FHIR R4 (JSON)**, dans un dossier, en rappelant **notre numéro de demande** (A123, imprimé sur l'ordonnance d'analyses) ? »

- **À la main** : page **Résultats du laboratoire**, envoyez le fichier.
- **Automatique** : `DJANGO_LAB_INBOX=C:\laboratoire` dans `.env`. Les fichiers lus vont dans `traites`, les autres dans `illisibles`.

La première fois, vous associez chaque analyse du laboratoire à celle de votre catalogue. Ensuite, un compte rendu se rattache seul si le numéro de demande, le nom, le prénom et la date de naissance concordent. Au moindre doute, il attend dans « À rattacher ».

L'application lit des fichiers. Elle ne se connecte pas elle-même au laboratoire (MLLP, SFTP) : son logiciel ou votre informaticien doit déposer les fichiers dans le dossier.

## Sans `serve`

Si vous utilisez un autre serveur, faites lancer cette commande chaque minute par le Planificateur de tâches :

```bash
python -m django run_jobs --settings=config.settings --pythonpath=.
```
