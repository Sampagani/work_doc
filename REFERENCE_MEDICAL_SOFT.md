# Medical Soft : document de référence complet

> Application Django de gestion de cabinet médical : patients, rendez-vous, consultations, ordonnances, analyses, certificats, facturation, messagerie et calcul de risque cardiovasculaire.

**Version analysée :** le code corrigé du dossier `medical_soft/` de ce dépôt. Si ces corrections ne sont pas installées sur votre PC, votre application se comporte différemment sur les points des sections [6.4](#64-ce-que-les-corrections-ont-changé) et [18.1](#181-bugs-critiques-corrigés).

**Mise à jour du lot 1 :** la section [6](#6-rôles-et-droits-daccès) est à jour. Les autres sections décrivent l'application avant le lot 1 : modèles, adresses et formulaires ajoutés depuis n'y figurent pas encore, et la section 6 fait foi.

**Mise à jour du lot 2 :**

- **Langue :** l'interface est en français. Les libellés anglais cités dans ce document sont les anciens ; les valeurs enregistrées en base n'ont pas changé.
- **Réglages du cabinet :** modèle `dashboard.ClinicSettings` (une seule ligne), page `/dashboard/settings/`, réservée à l'administrateur. Nom, adresse, téléphone, logo, en-tête imprimé, horaires, jours fermés, premier jour de la semaine, durée d'un rendez-vous (5 à 240 minutes). Ces valeurs remplacent les horaires et la durée écrits en dur (section 3.3).
- **Accueil :** `dashboard/home.py` choisit les blocs selon le rôle. Trois niveaux : « Maintenant » (consultation en cours et salle d'attente), « À traiter » (`todo_list`, du plus grave au moins grave), puis les rendez-vous, la recette et les impayés.
- **Recherche :** `medical_records/search.py`, commune à la liste, à l'agenda et au menu. Elle tient compte des accents ; l'alerte de doublon, elle, les ignore.
- **Nouvelles adresses :** `/dashboard/settings/` et `/dashboard/medicaltests/update/<id>/`.
- **Fichiers locaux :** Font Awesome 6.5.1 et Chart.js 4 sont dans `static/`. Aucune page ne charge de fichier depuis Internet.

**Mise à jour du lot 3 :**

- **Nouveaux modèles (`medical_records`) :** `Problem` (maladies suivies), `Vaccination`, `DiagnosisCode` (catalogue CIM-10), `ConsultationDiagnosis`, `ConsultationTemplate`, `ConsultationDraft`, `ConsultationAddendum`.
- **Nouveaux modèles (`prescriptions`) :** `PrescriptionTemplate` et `PrescriptionTemplateItem`. Une ligne d'ordonnance a aussi matin, midi, soir et coucher ; `dosage` est leur total.
- **CIM-10 :** 305 codes courants sont fournis, pas la liste officielle complète. Pour en ajouter : `python -m django import_cim10 fichier.csv --settings=config.settings --pythonpath=.` (colonnes code et libellé).
- **Verrouillage :** une consultation terminée refuse, côté serveur, toute modification des constantes, de l'examen, des actes, de l'ECG, des ordonnances, et toute nouvelle analyse demandée depuis sa page. Les corrections passent par `ConsultationAddendum`. Restent possibles : ajouter un fichier, et supprimer la consultation entière pour un prescripteur.
- **Brouillon :** un par consultation et par utilisateur. La consultation ne se termine pas tant qu'un brouillon n'est ni enregistré ni effacé.
- **Fin de traitement :** `prescriptions/services.py` la calcule d'après la ligne la plus courte ; la date se corrige à la main. Le traitement en cours ne connaît que les ordonnances faites dans l'application.
- **Fichiers :** `medical_records/dossier.py`, `record_views.py`, `cim10.py`, `prescriptions/services.py`.

**Mise à jour du lot 4 :**

- **Analyses (`analyses`) :** `ReferenceRange` (bornes normales et critiques par sexe et âge), `TestPanel` (bilans), `LabDocument` (comptes rendus). Un résultat garde son texte, sa valeur, son unité, ses bornes et son signalement du jour de la saisie : modifier le catalogue ne change pas les anciens résultats.
- **Statuts :** demandé, reçu en partie, reçu, lu. Un résultat ajouté ou corrigé redevient « à lire ». Les résultats saisis avant ce lot sont marqués « Résultats saisis » ; seuls ceux des 7 derniers jours sont mis à lire.
- **Bornes fournies :** valeurs courantes de l'adulte, sans source officielle. À vérifier avec celles du laboratoire avant usage.
- **Scores (`riskcalculation`) :** `RiskAssessment` enregistre SCORE2, SCORE2-Diabetes, CHA₂DS₂-VASc, HAS-BLED et DFG (CKD-EPI 2021). SCORE2-Diabetes utilise désormais les seuils ESC 2023 : 5, 10 et 20 %, à tout âge.
- **SCORE2-OP :** toujours désactivé, et l'ancien calcul faux est supprimé du code. Les coefficients de la publication restent à obtenir et à vérifier.
- **Interactions (`prescriptions/safety.py`) :** aucune règle n'est fournie. L'administrateur charge un CSV `type;dci;autre;niveau;message` dans « Catalogues ». « Contre-indiqué » et « Déconseillé » bloquent jusqu'à confirmation ; « Précaution » prévient seulement.
- **Médicaments :** import CSV depuis « Catalogues », ou `python -m django import_medicines fichier.csv --settings=config.settings --pythonpath=.`. Les noms de colonnes de la nomenclature officielle n'ont pas été vérifiés sur le vrai fichier : faire d'abord un essai à blanc.
- **ECG :** rythme, fréquence, axe, PR, QRS, QT ; QTc selon Fridericia.
- **Fichiers :** `analyses/services.py`, `analyses/common.py`, `riskcalculation/services.py`, `medical_records/charts.py`, `medicine_import.py`, `tables.py`, `static/js/charts.js`.

**Mise à jour du lot 5 :**

- **Paiements (`billing`) :** chaque `Payment` garde sa date, son montant, son mode et la personne qui encaisse. `amount_paid` est la somme des paiements valides. Un revenu est compté le jour du paiement, et non plus le jour de la facture.
- **Anciennes factures :** elles gardent leur numéro. Le montant déjà payé devient un paiement « Non précisé », daté du jour de la facture. Les totaux ne changent pas.
- **Numéros :** factures, reçus et dépenses ont chacun leur suite, sans trou. Rien n'est effacé : une annulation garde l'auteur, la date et le motif. Seule la suppression définitive d'un patient retire ses factures.
- **Caisse (`CashClosing`) :** après la clôture, la journée est verrouillée. Annuler ensuite un paiement crée un remboursement daté du jour. Seul un médecin peut rouvrir une caisse. La secrétaire et le remplaçant voient les 7 derniers jours non clôturés.
- **Assurance :** la part de l'assurance est indicative. L'application n'envoie rien à la CNAS ni à la CASNOS. La facture garde l'assurance du jour où elle est créée.
- **Agenda (`appointments`) :** `Room`, `AppointmentType`, `DoctorSchedule`, `DoctorLeave`. Durée retenue : le motif, sinon le médecin, sinon le cabinet. Un horaire ou un chevauchement gênant avertit sans bloquer.
- **Rendez-vous manqués :** marqués à l'ouverture de l'accueil ou de l'agenda, à partir du lendemain, sur les 31 derniers jours. Réglable dans « Réglages du cabinet ».
- **Exports :** vrais fichiers `.xlsx`, sans bibliothèque ajoutée ; un texte n'est jamais lu comme une formule. Chaque export est noté dans le journal d'accès.
- **Messages :** la page demande les nouveaux messages toutes les 5 secondes, et la cloche toutes les 30 secondes, seulement si l'onglet est visible.
- **Réglages :** `/appointments/setup/` (motifs, salles, assurances, administrateur), `/appointments/doctor/<numéro>/` (horaires et congés, le médecin ou l'administrateur).
- **Fichiers :** `billing/services.py`, `billing/reports.py`, `billing/words.py`, `appointments/services.py`, `appointments/agenda.py`, `medical_records/spreadsheet.py`, `static/js/agenda.js`, `static/js/conversation.js`. Tests : `billing/test_lot5.py`.

**Mise à jour du lot 6 :**

- **Impression (`documents`) :** un seul moteur pour les ordonnances, demandes, lettres, certificats, consentements et résumés. `engine.py` décrit le contenu, `pdf.py` fabrique le PDF, `document_page.html` montre l'aperçu et sert de secours. Les anciens modèles d'impression HTML sont remplacés ; les adresses « print » restent les mêmes.
- **Module à installer :** `reportlab`, dans `requirements.txt`. S'il manque, ou si un texte est en arabe, l'application propose l'impression depuis le navigateur.
- **En-tête et pied de page :** page `/dashboard/settings/letterhead/`, réservée à l'administrateur, avec un aperçu. Texte à gauche, texte à droite, logo (à gauche ou au centre), pied de page de 4 lignes, ou une image à la place. Les mots `{cabinet}`, `{adresse}`, `{telephone}`, `{medecin}`, `{specialite}`, `{ordre}` et `{identifiants}` sont remplacés à l'impression ; une ligne dont un mot est vide disparaît. Tout passe par `documents/letterhead.py`, pour le PDF comme pour les factures, reçus et relevés.
- **Recto verso :** une ordonnance de plus d'une page s'imprime en deux temps (`documents/duplex.html`) : le recto part tout seul, la page attend que la feuille soit remise, puis imprime le verso. « Suite au verso » est écrit en bas du recto. La case « Recto verso » de la page d'impression permet de s'en passer, et `?all=1` ouvre toutes les pages pour une imprimante qui sait faire.
- **Papier déjà imprimé :** en-tête décoché, le nom, l'âge et la date gardent les positions A5 d'avant. En A4, elles sont agrandies en proportion.
- **Date :** une ordonnance ou une demande imprimée porte la date de sa création, et non plus celle du jour de l'impression.
- **Exemplaires (`IssuedDocument`, `DocumentPrint`) :** un aperçu n'est pas compté. Chaque PDF demandé reçoit un numéro d'exemplaire ; le rouvrir n'en crée pas un autre. La mention DUPLICATA concerne les certificats.
- **Certificats :** numéro par an (`2026-0001`). Le texte est copié dans le certificat : changer un modèle ne change aucun certificat déjà écrit. Après l'impression, plus de modification ; l'annulation, avec motif, remplace la suppression.
- **Anciens certificats :** numérotés par ordre de date. On ne sait pas s'ils ont déjà été imprimés : leur prochaine copie est donc un duplicata.
- **Cachet et signature (`accounts.Doctor`) :** seul le médecin les ajoute, les change et ouvre les fichiers. Ils ne s'impriment que s'il imprime lui-même, ou s'il a coché l'autorisation pour l'équipe. C'est une image, pas une signature électronique.
- **Vérification (`/documents/verify/`) :** réservée au cabinet tant que « adresse Internet de l'application » est vide. Ensuite, elle est publique et le QR code s'imprime. Elle montre le type, la date, le médecin et les initiales, jamais le diagnostic ni les médicaments.
- **Lettres :** `Colleague` est le carnet de confrères. Les éléments joints sont copiés à chaque enregistrement de la lettre. Un ECG en image ajoute une page ; un ECG en PDF est à joindre à part.
- **Consentements (`Consent`) :** une décision n'est jamais effacée, elle est seulement retirée. Le texte proposé se règle dans « Réglages du cabinet ».
- **Tests :** `documents/test_lot6.py`.

**Mise à jour du lot 7** (mode d'emploi : `MISE_EN_LIGNE.md`) **:**

- **Démarrage :** `python -m django serve` (ou `Demarrer.bat`) lance Waitress et, chaque minute, les travaux automatiques. `runserver` ne lance pas ces travaux ; `run_jobs` les fait une fois.
- **Sauvegardes (`system`) :** un fichier `.msauv` par sauvegarde, avec la base et `media/`. Chiffrement AES-256-GCM, clé dérivée par scrypt. Chaque fichier est relu après l'écriture. Commandes `backup_now` et `restore_backup`.
- **Clé de sauvegarde :** aussi gardée dans la base, pour les sauvegardes automatiques. Elle protège les copies extérieures, pas le poste serveur.
- **PostgreSQL :** utilisé dès que `DJANGO_DB_NAME` est rempli. `import_sqlite` copie toutes les tables et compare le nombre de lignes. Les sauvegardes ont le même format avec les deux bases.
- **`TemporaryRouter` :** certaines anciennes migrations écrivent dans la base « default » ; ce routeur les dirige vers la base provisoire pendant une copie ou un test.
- **Double authentification (`TwoFactor`) :** codes TOTP (RFC 6238), chaque code sert une fois, 8 codes de secours. Tant que le code n'est pas donné, aucune page ne s'ouvre. Dépannage : `reset_two_factor`.
- **Rappels (`reminders`) :** seulement avec le dernier consentement « rappel » accepté. Un seul rappel par rendez-vous, date et heure. Un envoi sans réponse du fournisseur n'est jamais refait seul.
- **Laboratoire (`lab_import`) :** HL7 v2 (ORU^R01) et FHIR R4 (JSON). Rattachement automatique si le numéro de demande `A<n°>`, le nom, le prénom et la date de naissance concordent, si toutes les analyses sont associées et si aucun résultat différent n'existe. Sinon, « À rattacher ». Une unité différente de celle du catalogue n'est jamais comparée aux bornes. Pas de connexion directe (MLLP, SFTP).
- **Application installable :** `/manifest.webmanifest` et `/sw.js`. Le navigateur ne garde que les fichiers statiques et la page « hors ligne », jamais un dossier patient.
- **Tests :** `system/test_lot7.py`. Toute la suite passe avec SQLite et avec PostgreSQL 16.

**Comment lire les constats :**

| Marque | Sens |
|---|---|
| ✅ Testé | Reproduit en exécutant l'application sur une base temporaire, avec des patients fictifs |
| 📖 Lu | Constaté dans le code, non exécuté |
| 💡 Avis | Jugement ou recommandation |

**Ce qui n'a pas été examiné :** votre vraie base de données, le dossier `media` (photos et fichiers des patients), l'impression sur une vraie imprimante, la webcam, la dictée vocale et la justesse médicale des calculateurs.

---

## Sommaire

1. [L'essentiel en une page](#1-lessentiel-en-une-page)
2. [Architecture technique](#2-architecture-technique)
3. [Tous les paramètres](#3-tous-les-paramètres)
4. [Données : modèles et champs](#4-données--modèles-et-champs)
5. [Toutes les relations](#5-toutes-les-relations)
6. [Rôles et droits d'accès](#6-rôles-et-droits-daccès)
7. [Fonctionnalités par module](#7-fonctionnalités-par-module)
8. [Parcours utilisateur](#8-parcours-utilisateur)
9. [Interface (UI)](#9-interface-ui)
10. [Interactions écran par écran](#10-interactions-écran-par-écran)
11. [Documents imprimables](#11-documents-imprimables)
12. [Règles de calcul et règles métier](#12-règles-de-calcul-et-règles-métier)
13. [Toutes les adresses (routes)](#13-toutes-les-adresses-routes)
14. [Tous les formulaires](#14-tous-les-formulaires)
15. [Points d'accès JSON](#15-points-daccès-json)
16. [Commandes, administration et outils internes](#16-commandes-administration-et-outils-internes)
17. [Critique UX](#17-critique-ux)
18. [Bugs et risques](#18-bugs-et-risques)
19. [Code et fonctions inutilisés](#19-code-et-fonctions-inutilisés)
20. [Plan d'action proposé](#20-plan-daction-proposé)
21. [Glossaire](#21-glossaire)

---

## 1. L'essentiel en une page

**À quoi sert l'application.** Suivre un patient de la salle d'attente à la facture : rendez-vous, liste d'attente, consultation, documents imprimés, facture créée automatiquement à la fin.

**Pour qui.** Un cabinet avec un ou plusieurs médecins et une secrétaire. L'orientation est cardiologique : ECG, calculateurs SCORE2, certificat de bonne santé cardiaque.

| Élément | Nombre |
|---|---|
| Modules (apps Django) | 11 |
| Modèles de données | 27 |
| Champs | 208 |
| Relations | 38 |
| Adresses (hors administration) | 85 |
| Formulaires | 27 |
| Fichiers d'écran (templates) | 86, dont 12 inutilisés |
| Lignes de Python (hors migrations) | environ 6 200 |

**Points forts**

- Le parcours de consultation est complet et tout part d'une seule page.
- Les ordonnances vont vite : recherche de médicament, valeurs par défaut, impression A5 recto verso.
- Le rapport patient montre ce qui a changé d'une ordonnance à l'autre et l'évolution des analyses.
- Les 115 pages parcourues automatiquement en compte médecin se sont ouvertes sans erreur ✅.

**À traiter en premier**

1. Le calculateur **SCORE2-OP est désactivé** : ses coefficients sont à remplacer et à faire valider.
2. Aucun fichier `manage.py` ni `requirements.txt` : l'installation n'est pas reproductible ([18.4](#184-installation-et-exploitation)).
3. Les réglages du cabinet sont à vérifier : horaires, jour de fermeture et fuseau horaire.

Les 7 bugs critiques et les 19 bugs importants trouvés à l'analyse sont traités ([section 18](#181-bugs-critiques-corrigés)).

---

## 2. Architecture technique

### 2.1 Composants

| Couche | Technologie | Remarque |
|---|---|---|
| Serveur | Django (projet généré avec la 5.0, testé avec la 5.1.15) | Votre version exacte est inconnue, faute de `requirements.txt` |
| Base de données | SQLite, fichier `db.sqlite3`, ou PostgreSQL (lot 7) | SQLite convient à un petit cabinet sur un seul poste serveur |
| Écrans | Templates Django rendus par le serveur | Pas de React ni de Vue |
| Style | Tailwind 4.3.5, fabriqué d'avance dans `static/css/app.css` | Source : dossier `tailwind` |
| Icônes | Font Awesome 6 | **Chargé depuis Internet** (cdnjs) |
| Graphiques | Chart.js | Local dans `base.html`, chargé depuis Internet dans le rapport de revenus |
| JavaScript | JavaScript simple et jQuery 3.6 (local) | |
| Images | Pillow | Redimensionnement des photos de patients |
| Historique | django-simple-history | Conserve les anciennes versions de certaines fiches |
| Fichiers statiques | WhiteNoise | |

Paquets déclarés dans l'application : `django-bootstrap5`, `django-crispy-forms` avec le pack Bootstrap 5, `djangorestframework`, `django-simple-history`, `django-cors-headers`, `django-chartjs`, `whitenoise`, `Pillow`. `djangorestframework` est installé, mais aucune API REST n'est définie. `docxtpl` et des outils Windows sont utilisés seulement par `prescriptions/utils.py`, un fichier que rien n'appelle.

### 2.2 Modules

| Module | Responsabilité | Dépend surtout de |
|---|---|---|
| `accounts` | Utilisateurs, rôles, connexion, protection des accès | aucun |
| `medical_records` | Patients, antécédents, liste d'attente, consultations, actes, ECG, fichiers, médicaments | `accounts` |
| `appointments` | Rendez-vous et calendrier | `medical_records` |
| `prescriptions` | Ordonnances normales et spéciales | `medical_records` |
| `analyses` | Demandes d'analyses et résultats | `medical_records` |
| `orientations` | Lettres d'orientation et certificats | `medical_records` |
| `billing` | Factures, paiements, revenus | `medical_records` |
| `riskcalculation` | SCORE2, SCORE2-OP, SCORE2-Diabetes | `medical_records` |
| `messaging` | Messages entre utilisateurs | `accounts` |
| `dashboard` | Catalogues : médicaments, analyses, actes | `medical_records`, `analyses` |
| `progressive_web_app` | Coquille vide : l'application n'est pas installable sur téléphone | aucun |

### 2.3 Chemin d'une requête

```mermaid
flowchart LR
    N[Navigateur] --> S[SecurityMiddleware] --> W[WhiteNoise] --> SE[Session] --> CO[CORS] --> CS[CSRF] --> AU[Authentification]
    AU --> ST{StaffAccessMiddleware}
    ST -- non connecté --> L[Page de connexion]
    ST -- rôle patient --> F[Refus 403]
    ST -- médecin ou secrétaire --> V[Vue] --> T[Écran HTML]
    V <--> D[(SQLite)]
```

---

## 3. Tous les paramètres

### 3.1 Variables du fichier `.env`

| Variable | Défaut | Rôle |
|---|---|---|
| `DJANGO_SECRET_KEY` | aucun, **obligatoire** | Clé de chiffrement des sessions. L'application refuse de démarrer sans elle. À garder secrète |
| `DJANGO_DEBUG` | `False` | `True` sur le poste de développement seulement |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Adresses autorisées, séparées par des virgules |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | vide | Origines autorisées pour les formulaires en HTTPS |
| `DJANGO_CORS_ALLOWED_ORIGINS` | vide | Autres sites autorisés à lire l'application |
| `DJANGO_SECURE_COOKIES` | l'inverse de `DEBUG` | Cookies envoyés en HTTPS uniquement. **À mettre à `False` si le cabinet utilise l'application en HTTP local**, sinon la connexion échoue |

### 3.2 Réglages fixes (`config/settings.py`)

| Réglage | Valeur | Commentaire |
|---|---|---|
| `LANGUAGE_CODE` | `fr` | Dates en français, mais textes d'écran en anglais |
| `CLINIC_OPENING_TIME`, `CLINIC_CLOSING_TIME` | 9 h, 17 h | 💡 Heures utilisées pour les suivis. À adapter au cabinet |
| `CLINIC_CLOSED_WEEKDAYS` | `{4}` (vendredi) | 💡 Jours sans suivi ; 0 = lundi, 6 = dimanche |
| `TIME_ZONE` | `Europe/Paris` | 💡 La monnaie affichée est le DA. Si le cabinet est en Algérie, utiliser `Africa/Algiers` : sinon l'heure est décalée d'une heure en été |
| `AUTH_USER_MODEL` | `accounts.UserProfile` | Utilisateur personnalisé |
| `LOGIN_URL` | `accounts:login` | |
| `STATIC_ROOT` | `staticfiles` | |
| `STORAGES` | WhiteNoise compressé | Remplace `STATICFILES_STORAGE` depuis le lot 7 |
| `MEDIA_ROOT` | `media/` | Photos, ECG et fichiers des patients |
| `CRISPY_TEMPLATE_PACK` | `bootstrap5` | |
| `HOSPITAL_NAME`, `HOSPITAL_ADDRESS`, `HOSPITAL_CONTACT` | textes d'exemple (« My Clinic »…) | Jamais personnalisés ; ils ne servent qu'à un modèle de lettre inutilisé |
| `PWA_APP_*` | nom et couleur | Utilisés par le manifeste depuis le lot 7 |
| `LOGGING` | console, pour `prescriptions` | |

### 3.3 Valeurs écrites en dur dans le code

Aucun écran ne permet de les changer.

| Valeur | Réglage actuel | Module |
|---|---|---|
| Durée d'un rendez-vous | 20 minutes | `appointments` |
| Jours affichés dans le calendrier | 6 jours, du samedi au jeudi | `appointments` |
| Patients par page | 15 | `medical_records` |
| Rendez-vous par page | 10 | `appointments` |
| Factures par page | 10 | `billing` |
| Certificats par page | 15 | `orientations` |
| Consultations par page dans l'historique | 5 | `medical_records` |
| Ordonnances listées | 10 dernières | `prescriptions` |
| Médicaments sur le recto de l'ordonnance | 10 | `prescriptions` |
| Validité d'une ordonnance | 30 jours | `prescriptions` |
| Patient « en retard » | 90 jours ou plus sans visite | `medical_records` |
| Patient « vu récemment » | moins de 30 jours | `medical_records` |
| Taille maximale des photos | 300 × 300 pixels | `medical_records` |
| Délais de suivi proposés | 1 ou 2 semaines ; 1, 2 ou 3 mois | `medical_records` |
| Valeurs par défaut d'un médicament prescrit | 1.0, comprimé, par jour, 3 mois | `prescriptions` |
| Monnaie | « DA », écrite dans les textes | `billing` |
| Langue de la dictée vocale | `fr-FR` | `medical_records`, `orientations` |

---

## 4. Données : modèles et champs

Tableaux générés depuis le code. « Obligatoire » décrit la règle du modèle ; un formulaire peut être plus strict.

> **Attention :** deux modèles différents s'appellent `MedicalTest`. Celui de `analyses` sert réellement aux demandes d'analyses. Celui de `medical_records`, avec `TestOrder`, n'a aucun bouton dans l'interface.

#### `accounts.UserProfile`

Table `accounts_userprofile` · tri par défaut : aucun · historique des modifications : oui · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `password` | CharField | oui |  | max 128 |
| `last_login` | DateTimeField | non |  |  |
| `is_superuser` | BooleanField | non | `False` |  |
| `username` | CharField | oui |  | max 150 ; unique |
| `first_name` | CharField | non |  | max 150 |
| `last_name` | CharField | non |  | max 150 |
| `email` | CharField | non |  | max 254 |
| `is_staff` | BooleanField | non | `False` |  |
| `is_active` | BooleanField | non | `True` |  |
| `date_joined` | DateTimeField | non | `now()` |  |
| `user_type` | CharField | non | `'patient'` | max 20 ; valeurs : `doctor` (Doctor), `secretary` (Secretary), `patient` (Patient) |
| `profile_image` | FileField | non |  | max 100 ; dossier `media/profile_images/` |
| `phone_number` | CharField | non |  | max 20 |
| `address` | CharField | non |  | max 255 |
| `social_media_accounts` | JSONField | non |  |  |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |
| `groups` | ManyToManyField | non |  | → `auth.Group` ; suppression : **—** ; accès inverse `user_profiles_groups` |
| `user_permissions` | ManyToManyField | non |  | → `auth.Permission` ; suppression : **—** ; accès inverse `user_profiles_permissions` |

Propriétés et méthodes : `save_without_historical_record`.

#### `accounts.Doctor`

Table `accounts_doctor` · tri par défaut : aucun · historique des modifications : oui · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `user_profile` | OneToOneField | oui |  | → `accounts.UserProfile` ; suppression : **CASCADE** ; accès inverse `doctor_profile` ; clé primaire |
| `speciality` | CharField | oui |  | max 100 |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |

Propriétés et méthodes : `save_without_historical_record`.

#### `accounts.Secretary`

Table `accounts_secretary` · tri par défaut : aucun · historique des modifications : oui · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `user_profile` | OneToOneField | oui |  | → `accounts.UserProfile` ; suppression : **CASCADE** ; accès inverse `secretary_profile` ; clé primaire |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |

Propriétés et méthodes : `save_without_historical_record`.

#### `medical_records.Patient`

Table `medical_records_patient` · tri par défaut : aucun · historique des modifications : oui · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `legacy_uuid` | CharField | non |  | max 36 ; unique ; Reference UUID from the old system. Can be left blank. |
| `first_name` | CharField | oui |  | max 100 |
| `last_name` | CharField | oui |  | max 100 |
| `date_of_birth` | DateField | oui |  |  |
| `gender` | CharField | oui |  | max 10 ; valeurs : `male` (Male), `female` (Female), `other` (Other) |
| `phone_number` | CharField | non |  | max 20 |
| `address` | CharField | non |  | max 255 |
| `profile_image` | FileField | non |  | max 100 ; dossier `media/patient_images/` |
| `height` | CharField | non |  | max 10 |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |

Propriétés et méthodes : `clean`, `age`, `save_without_historical_record`.

#### `medical_records.WaitingList`

Table `medical_records_waitinglist` · tri par défaut : `added_at` · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `patient` | OneToOneField | oui |  | → `medical_records.Patient` ; suppression : **CASCADE** ; accès inverse `waiting_list_entry` |
| `added_at` | DateTimeField | auto |  | rempli à la création |

#### `medical_records.MedicalHistory`

Table `medical_records_medicalhistory` · tri par défaut : aucun · historique des modifications : oui · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `patient` | OneToOneField | oui |  | → `medical_records.Patient` ; suppression : **CASCADE** ; accès inverse `medical_history` |
| `past_illnesses` | TextField | non |  |  |
| `surgeries` | TextField | non |  |  |
| `allergies` | TextField | non |  |  |
| `vaccinations` | TextField | non |  |  |
| `family_history` | TextField | non |  |  |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |

Propriétés et méthodes : `save_without_historical_record`.

#### `medical_records.Consultation`

Table `medical_records_consultation` · tri par défaut : aucun · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `patient` | ForeignKey | oui |  | → `medical_records.Patient` ; suppression : **CASCADE** ; accès inverse `patient_consultations` |
| `doctor` | ForeignKey | oui |  | → `accounts.UserProfile` ; suppression : **CASCADE** ; accès inverse `doctor_consultations` |
| `started_at` | DateTimeField | auto |  | rempli à la création |
| `ended_at` | DateTimeField | non |  |  |
| `type` | CharField | non | `'general'` | max 20 ; valeurs : `general` (General), `specialist` (Specialist), `follow_up` (Follow-up) |
| `status` | CharField | non | `'scheduled'` | max 20 ; valeurs : `scheduled` (Scheduled), `in_progress` (In Progress), `completed` (Completed), `cancelled` (Cancelled) |
| `blood_pressure` | CharField | non |  | max 20 |
| `temperature` | CharField | non |  | max 10 |
| `heart_rate` | IntegerField | non |  |  |
| `weight` | CharField | non |  | max 10 |
| `chief_complaint` | TextField | non |  |  |
| `physical_examination` | TextField | non |  |  |
| `clinical_notes` | TextField | non |  |  |
| `diagnosis` | TextField | non |  |  |

#### `medical_records.MedicalAct`

Table `medical_records_medicalact` · tri par défaut : aucun · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `name` | CharField | oui |  | max 200 |
| `description` | TextField | non |  |  |
| `price` | DecimalField | non |  | 10 chiffres dont 2 décimales |

#### `medical_records.ConsultationAct`

Table `medical_records_consultationact` · tri par défaut : aucun · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `consultation` | ForeignKey | oui |  | → `medical_records.Consultation` ; suppression : **CASCADE** ; accès inverse `consultationact_set` |
| `medical_act` | ForeignKey | oui |  | → `medical_records.MedicalAct` ; suppression : **CASCADE** ; accès inverse `consultationact_set` |
| `performed_at` | DateTimeField | auto |  | rempli à la création |
| `notes` | TextField | non |  |  |
| `price` | DecimalField | non |  | 10 chiffres dont 2 décimales |

#### `medical_records.MedicalTest`

Table `medical_records_medicaltest` · tri par défaut : aucun · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `name` | CharField | oui |  | max 200 |
| `description` | TextField | non |  |  |

#### `medical_records.TestOrder`

Table `medical_records_testorder` · tri par défaut : aucun · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `consultation` | ForeignKey | oui |  | → `medical_records.Consultation` ; suppression : **CASCADE** ; accès inverse `test_orders` |
| `test` | ForeignKey | oui |  | → `medical_records.MedicalTest` ; suppression : **CASCADE** ; accès inverse `testorder_set` |
| `ordered_at` | DateTimeField | auto |  | rempli à la création |
| `status` | CharField | non | `'ordered'` | max 20 ; valeurs : `ordered` (Ordered), `in_progress` (In Progress), `completed` (Completed), `cancelled` (Cancelled) |
| `results` | TextField | non |  |  |

#### `medical_records.Medicine`

Table `medical_records_medicine` · tri par défaut : aucun · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `Nom` | CharField | non |  | max 255 |
| `Dci` | CharField | non |  | max 255 |
| `Classe_therapeutique` | CharField | non |  | max 255 |
| `Classe_pharmacologique` | CharField | non |  | max 255 |
| `Dosage` | CharField | non |  | max 255 |
| `Princeps` | CharField | non |  | max 255 |
| `Conditionnement` | CharField | non |  | max 255 |
| `Laboratoire` | CharField | non |  | max 255 |
| `Fome_galenique` | CharField | non |  | max 255 |
| `Prix` | CharField | non |  | max 255 |
| `Type` | CharField | non |  | max 255 |
| `Remboursable` | CharField | non |  | max 255 |

#### `medical_records.ECG`

Table `medical_records_ecg` · tri par défaut : aucun · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `consultation` | ForeignKey | non |  | → `medical_records.Consultation` ; suppression : **CASCADE** ; accès inverse `ecgs` |
| `ecg_pdf` | FileField | non |  | max 100 ; dossier `media/ecg_pdfs/` |
| `notes` | TextField | non |  |  |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |

#### `medical_records.ConsultationFile`

Table `medical_records_consultationfile` · tri par défaut : aucun · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `consultation` | ForeignKey | oui |  | → `medical_records.Consultation` ; suppression : **CASCADE** ; accès inverse `files` |
| `file` | FileField | oui |  | max 100 ; dossier `media/consultation_files/` |
| `description` | TextField | non |  |  |
| `uploaded_at` | DateTimeField | auto |  | rempli à la création |

#### `appointments.Appointment`

Table `appointments_appointment` · tri par défaut : aucun · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `patient` | ForeignKey | oui |  | → `medical_records.Patient` ; suppression : **CASCADE** ; accès inverse `appointments` |
| `date` | DateField | oui |  |  |
| `start_time` | TimeField | oui |  |  |
| `end_time` | TimeField | oui |  |  |
| `status` | CharField | non | `'scheduled'` | max 20 ; valeurs : `scheduled` (Scheduled), `completed` (Completed), `missed` (Missed), `cancelled` (Cancelled) |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |
| `notes` | TextField | non |  |  |

Propriétés et méthodes : `clean`.

#### `analyses.MedicalTest`

Table `analyses_medicaltest` · tri par défaut : aucun · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `name_en` | CharField | non |  | max 255 |
| `name_fr` | CharField | oui |  | max 255 |
| `normal_range` | CharField | non |  | max 255 |
| `en_premier` | BooleanField | non | `False` |  |

#### `analyses.AnalysesTest`

Table `analyses_analysestest` · tri par défaut : aucun · historique des modifications : oui · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `doctor` | ForeignKey | oui |  | → `accounts.UserProfile` ; suppression : **CASCADE** ; accès inverse `analyses_tests` |
| `patient` | ForeignKey | oui |  | → `medical_records.Patient` ; suppression : **CASCADE** ; accès inverse `analyses_tests` |
| `consultation` | ForeignKey | oui |  | → `medical_records.Consultation` ; suppression : **CASCADE** ; accès inverse `analyses_tests` |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |

Propriétés et méthodes : `save_without_historical_record`.

#### `analyses.MedicalTestResult`

Table `analyses_medicaltestresult` · tri par défaut : aucun · historique des modifications : oui · dans l'admin : non

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `analyses_test` | ForeignKey | oui |  | → `analyses.AnalysesTest` ; suppression : **CASCADE** ; accès inverse `test_results` |
| `medical_test` | ForeignKey | oui |  | → `analyses.MedicalTest` ; suppression : **PROTECT** ; accès inverse `test_results` |
| `test_result` | CharField | non |  | max 255 |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |

Propriétés et méthodes : `save_without_historical_record`.

#### `billing.Invoice`

Table `billing_invoice` · tri par défaut : aucun · historique des modifications : non · dans l'admin : non

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `consultation` | OneToOneField | oui |  | → `medical_records.Consultation` ; suppression : **CASCADE** ; accès inverse `invoice` |
| `patient` | ForeignKey | oui |  | → `medical_records.Patient` ; suppression : **CASCADE** ; accès inverse `invoices` |
| `invoice_date` | DateField | auto |  | rempli à la création |
| `total_amount` | DecimalField | oui |  | 10 chiffres dont 2 décimales |
| `status` | CharField | non | `'pending'` | max 20 ; valeurs : `pending` (Pending), `partially_paid` (Partially Paid), `paid` (Paid), `cancelled` (Cancelled) |
| `amount_paid` | DecimalField | non | `0` | 10 chiffres dont 2 décimales |
| `discount_amount` | DecimalField | non | `0` | 10 chiffres dont 2 décimales |
| `notes` | TextField | non |  |  |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |

Propriétés et méthodes : `unpaid_amount`.

#### `billing.InvoiceItem`

Table `billing_invoiceitem` · tri par défaut : aucun · historique des modifications : non · dans l'admin : non

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `invoice` | ForeignKey | oui |  | → `billing.Invoice` ; suppression : **CASCADE** ; accès inverse `items` |
| `medical_act` | ForeignKey | oui |  | → `medical_records.MedicalAct` ; suppression : **PROTECT** ; accès inverse `invoiceitem_set` |
| `price` | DecimalField | oui |  | 10 chiffres dont 2 décimales |

#### `prescriptions.Prescription`

Table `prescriptions_prescription` · tri par défaut : aucun · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `doctor` | ForeignKey | oui |  | → `accounts.UserProfile` ; suppression : **PROTECT** ; accès inverse `prescriptions_created` |
| `patient` | ForeignKey | oui |  | → `medical_records.Patient` ; suppression : **CASCADE** ; accès inverse `prescriptions` |
| `consultation` | ForeignKey | oui |  | → `medical_records.Consultation` ; suppression : **CASCADE** ; accès inverse `prescriptions` |
| `prescription_id` | CharField | non | `uuid4()` | max 50 ; unique |
| `created_at` | DateTimeField | non | `now()` |  |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |
| `valid_until` | DateField | non | `default_valid_until()` |  |
| `type` | BooleanField | non | `False` |  |

Propriétés et méthodes : `default_valid_until`.

#### `prescriptions.PrescriptionItem`

Table `prescriptions_prescriptionitem` · tri par défaut : aucun · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `prescription` | ForeignKey | oui |  | → `prescriptions.Prescription` ; suppression : **CASCADE** ; accès inverse `items` |
| `medicine` | ForeignKey | oui |  | → `medical_records.Medicine` ; suppression : **PROTECT** ; accès inverse `prescriptionitem_set` |
| `dosage` | DecimalField | non | `1.0` | 4 chiffres dont 1 décimales |
| `form` | CharField | non | `'comprime'` | max 50 ; valeurs : `comprime` (Comp.), `solution_injectable` (Inj.), `sirop` (Sirop), `gelule` (Gélule), `pommade` (Pom.), `creme` (Crème), `suppositoire` (Supp.), `capsule` (Caps.), `collyre` (Collyre), `boite` (Boite), `autre` (Autre) |
| `frequency` | CharField | non | `'jour'` | max 10 ; valeurs : `jour` (Jour), `semaine` (Semaine), `15jr` (15 Jours), `21jr` (21 Jours), `mois` (Mois), `boite` (Boite), `---` (---) |
| `quantity` | CharField | non | `'3mois'` | max 10 ; valeurs : `3mois` (3 mois), `1mois` (1 mois), `21jours` (21 jours), `15jours` (15 jours), `7jours` (7 jours), `boite` (Boite), `---` (---) |
| `instructions` | TextField | non |  |  |

#### `prescriptions.PrintPosition`

Table `prescriptions_printposition` · tri par défaut : aucun · historique des modifications : non · dans l'admin : non

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `field_name` | CharField | oui |  | max 100 ; unique |
| `x_position` | IntegerField | non | `0` |  |
| `y_position` | IntegerField | non | `0` |  |

#### `orientations.OrientationLetter`

Table `orientations_orientationletter` · tri par défaut : `-referral_date` · historique des modifications : non · dans l'admin : non

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `doctor` | ForeignKey | oui |  | → `accounts.UserProfile` ; suppression : **PROTECT** ; accès inverse `orientation_letters` |
| `patient` | ForeignKey | oui |  | → `medical_records.Patient` ; suppression : **CASCADE** ; accès inverse `orientation_letters` |
| `consultation` | ForeignKey | oui |  | → `medical_records.Consultation` ; suppression : **CASCADE** ; accès inverse `orientation_letters` |
| `referral_date` | DateField | auto |  | rempli à la création |
| `patient_age` | IntegerField | non |  |  |
| `atcds` | TextField | non |  |  |
| `motif` | TextField | non | `"Motif d'orientation"` |  |
| `object_of_orientation` | TextField | non | `'To be determined'` |  |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |

#### `orientations.MedicalCertificate`

Table `orientations_medicalcertificate` · tri par défaut : `-certificate_date` · historique des modifications : non · dans l'admin : non

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `doctor` | ForeignKey | oui |  | → `accounts.UserProfile` ; suppression : **PROTECT** ; accès inverse `medical_certificates` |
| `patient` | ForeignKey | oui |  | → `medical_records.Patient` ; suppression : **CASCADE** ; accès inverse `medical_certificates` |
| `consultation` | ForeignKey | oui |  | → `medical_records.Consultation` ; suppression : **CASCADE** ; accès inverse `medical_certificates` |
| `certificate_date` | DateField | auto |  | rempli à la création |
| `certificate_type` | CharField | non | `'general'` | max 20 ; valeurs : `general` (General Medical Certificate), `sick_leave` (Sick Leave Certificate), `chronic_illness` (Chronic Illness Certificate), `good_heart` (Certificate of good heart health), `no_contraindication` (Certificate of no contraindication), `return_work` (Return to work) |
| `diagnosis` | TextField | non |  |  |
| `notes` | TextField | non |  |  |
| `sick_leave_start_date` | DateField | non |  |  |
| `sick_leave_end_date` | DateField | non |  |  |
| `sick_leave_reason` | TextField | non |  |  |
| `chronic_illness_pathology` | TextField | non |  |  |
| `chronic_illness_treatments` | TextField | non |  |  |
| `number_of_day` | IntegerField | non |  |  |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |

Propriétés et méthodes : `save`.

#### `messaging.Conversation`

Table `messaging_conversation` · tri par défaut : `-updated_at` · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `created_at` | DateTimeField | auto |  | rempli à la création |
| `updated_at` | DateTimeField | auto |  | mis à jour à chaque enregistrement |
| `participants` | ManyToManyField | oui |  | → `accounts.UserProfile` ; suppression : **—** ; accès inverse `conversations` |

Propriétés et méthodes : `get_absolute_url`, `get_other_participant`, `get_last_message`, `get_unread_message_count`.

#### `messaging.Message`

Table `messaging_message` · tri par défaut : `timestamp` · historique des modifications : non · dans l'admin : oui

| Champ | Type | Obligatoire | Défaut | Détails |
|---|---|---|---|---|
| `id` | BigAutoField | auto |  | clé primaire |
| `conversation` | ForeignKey | oui |  | → `messaging.Conversation` ; suppression : **CASCADE** ; accès inverse `messages` |
| `sender` | ForeignKey | oui |  | → `accounts.UserProfile` ; suppression : **CASCADE** ; accès inverse `sent_messages` |
| `content` | TextField | oui |  |  |
| `timestamp` | DateTimeField | auto |  | rempli à la création |
| `is_read` | BooleanField | non | `False` |  |

Propriétés et méthodes : `mark_as_read`.

---

## 5. Toutes les relations

### 5.1 Vue d'ensemble

```mermaid
erDiagram
    UserProfile ||--o| Doctor : user_profile
    UserProfile ||--o| Secretary : user_profile
    Patient ||--o| WaitingList : patient
    Patient ||--o| MedicalHistory : patient
    Patient ||--o{ Consultation : patient
    UserProfile ||--o{ Consultation : doctor
    Consultation ||--o{ ConsultationAct : consultation
    MedicalAct ||--o{ ConsultationAct : medical_act
    Consultation ||--o{ TestOrder : consultation
    medical_records_MedicalTest ||--o{ TestOrder : test
    Consultation ||--o{ ECG : consultation
    Consultation ||--o{ ConsultationFile : consultation
    Patient ||--o{ Appointment : patient
    UserProfile ||--o{ AnalysesTest : doctor
    Patient ||--o{ AnalysesTest : patient
    Consultation ||--o{ AnalysesTest : consultation
    AnalysesTest ||--o{ MedicalTestResult : analyses_test
    analyses_MedicalTest ||--o{ MedicalTestResult : medical_test
    Consultation ||--o| Invoice : consultation
    Patient ||--o{ Invoice : patient
    Invoice ||--o{ InvoiceItem : invoice
    MedicalAct ||--o{ InvoiceItem : medical_act
    UserProfile ||--o{ Prescription : doctor
    Patient ||--o{ Prescription : patient
    Consultation ||--o{ Prescription : consultation
    Prescription ||--o{ PrescriptionItem : prescription
    Medicine ||--o{ PrescriptionItem : medicine
    UserProfile ||--o{ OrientationLetter : doctor
    Patient ||--o{ OrientationLetter : patient
    Consultation ||--o{ OrientationLetter : consultation
    UserProfile ||--o{ MedicalCertificate : doctor
    Patient ||--o{ MedicalCertificate : patient
    Consultation ||--o{ MedicalCertificate : consultation
    UserProfile }o--o{ Conversation : participants
    Conversation ||--o{ Message : conversation
    UserProfile ||--o{ Message : sender
```

### 5.2 Tableau complet

| Règle | Sens |
|---|---|
| `CASCADE` | L'élément lié est **supprimé aussi** |
| `PROTECT` | La suppression de la cible est **bloquée** |
| `SET_NULL` | Le lien est vidé, l'élément reste |

| Modèle | Champ | Cardinalité | Vers | À la suppression de la cible | Accès inverse |
|---|---|---|---|---|---|
| `accounts.UserProfile` | `groups` | N ↔ N | `auth.Group` | — | `user_profiles_groups` |
| `accounts.UserProfile` | `user_permissions` | N ↔ N | `auth.Permission` | — | `user_profiles_permissions` |
| `accounts.Doctor` | `user_profile` | 1 → 1 | `accounts.UserProfile` | CASCADE | `doctor_profile` |
| `accounts.Secretary` | `user_profile` | 1 → 1 | `accounts.UserProfile` | CASCADE | `secretary_profile` |
| `medical_records.WaitingList` | `patient` | 1 → 1 | `medical_records.Patient` | CASCADE | `waiting_list_entry` |
| `medical_records.MedicalHistory` | `patient` | 1 → 1 | `medical_records.Patient` | CASCADE | `medical_history` |
| `medical_records.Consultation` | `patient` | N → 1 | `medical_records.Patient` | CASCADE | `patient_consultations` |
| `medical_records.Consultation` | `doctor` | N → 1 | `accounts.UserProfile` | CASCADE | `doctor_consultations` |
| `medical_records.ConsultationAct` | `consultation` | N → 1 | `medical_records.Consultation` | CASCADE | `consultationact_set` |
| `medical_records.ConsultationAct` | `medical_act` | N → 1 | `medical_records.MedicalAct` | CASCADE | `consultationact_set` |
| `medical_records.TestOrder` | `consultation` | N → 1 | `medical_records.Consultation` | CASCADE | `test_orders` |
| `medical_records.TestOrder` | `test` | N → 1 | `medical_records.MedicalTest` | CASCADE | `testorder_set` |
| `medical_records.ECG` | `consultation` | N → 1 | `medical_records.Consultation` | CASCADE | `ecgs` |
| `medical_records.ConsultationFile` | `consultation` | N → 1 | `medical_records.Consultation` | CASCADE | `files` |
| `appointments.Appointment` | `patient` | N → 1 | `medical_records.Patient` | CASCADE | `appointments` |
| `analyses.AnalysesTest` | `doctor` | N → 1 | `accounts.UserProfile` | CASCADE | `analyses_tests` |
| `analyses.AnalysesTest` | `patient` | N → 1 | `medical_records.Patient` | CASCADE | `analyses_tests` |
| `analyses.AnalysesTest` | `consultation` | N → 1 | `medical_records.Consultation` | CASCADE | `analyses_tests` |
| `analyses.MedicalTestResult` | `analyses_test` | N → 1 | `analyses.AnalysesTest` | CASCADE | `test_results` |
| `analyses.MedicalTestResult` | `medical_test` | N → 1 | `analyses.MedicalTest` | PROTECT | `test_results` |
| `billing.Invoice` | `consultation` | 1 → 1 | `medical_records.Consultation` | CASCADE | `invoice` |
| `billing.Invoice` | `patient` | N → 1 | `medical_records.Patient` | CASCADE | `invoices` |
| `billing.InvoiceItem` | `invoice` | N → 1 | `billing.Invoice` | CASCADE | `items` |
| `billing.InvoiceItem` | `medical_act` | N → 1 | `medical_records.MedicalAct` | PROTECT | `invoiceitem_set` |
| `prescriptions.Prescription` | `doctor` | N → 1 | `accounts.UserProfile` | PROTECT | `prescriptions_created` |
| `prescriptions.Prescription` | `patient` | N → 1 | `medical_records.Patient` | CASCADE | `prescriptions` |
| `prescriptions.Prescription` | `consultation` | N → 1 | `medical_records.Consultation` | CASCADE | `prescriptions` |
| `prescriptions.PrescriptionItem` | `prescription` | N → 1 | `prescriptions.Prescription` | CASCADE | `items` |
| `prescriptions.PrescriptionItem` | `medicine` | N → 1 | `medical_records.Medicine` | PROTECT | `prescriptionitem_set` |
| `orientations.OrientationLetter` | `doctor` | N → 1 | `accounts.UserProfile` | PROTECT | `orientation_letters` |
| `orientations.OrientationLetter` | `patient` | N → 1 | `medical_records.Patient` | CASCADE | `orientation_letters` |
| `orientations.OrientationLetter` | `consultation` | N → 1 | `medical_records.Consultation` | CASCADE | `orientation_letters` |
| `orientations.MedicalCertificate` | `doctor` | N → 1 | `accounts.UserProfile` | PROTECT | `medical_certificates` |
| `orientations.MedicalCertificate` | `patient` | N → 1 | `medical_records.Patient` | CASCADE | `medical_certificates` |
| `orientations.MedicalCertificate` | `consultation` | N → 1 | `medical_records.Consultation` | CASCADE | `medical_certificates` |
| `messaging.Conversation` | `participants` | N ↔ N | `accounts.UserProfile` | — | `conversations` |
| `messaging.Message` | `conversation` | N → 1 | `messaging.Conversation` | CASCADE | `messages` |
| `messaging.Message` | `sender` | N → 1 | `accounts.UserProfile` | CASCADE | `sent_messages` |

### 5.3 Ce que chaque suppression entraîne

| Si l'on supprime… | Conséquence |
|---|---|
| **Un patient** | Tout son dossier disparaît : consultations, ordonnances, analyses, certificats, lettres, rendez-vous **et factures**. Une secrétaire peut le faire ✅ |
| **Une consultation** | Actes, ordonnances, analyses, certificats, lettres, ECG, fichiers **et facture** disparaissent |
| **Un médecin** | Refusé, avec un message, s'il a des consultations ou des documents ✅. ⚠️ Depuis `/admin`, ses consultations peuvent encore être effacées avec lui |
| **Un médicament déjà prescrit** | Refusé, avec un message ✅ |
| **Un acte déjà facturé** | Refusé, avec un message ✅ |
| **Une analyse du catalogue déjà demandée** | Refusé, avec un message ✅ |

💡 Pour un médecin qui part, désactivez son compte (`is_active`) au lieu de le supprimer.

### 5.4 Historique des modifications

Les modèles marqués « historique : oui » gardent chaque ancienne version. Aucun écran de l'application ne permet de la consulter.

---

## 6. Rôles et droits d'accès

Les droits sont tous définis dans `accounts/permissions.py`. Une page absente de ce fichier est ouverte à l'équipe de soins seulement.

### 6.1 Rôles

| Rôle | `user_type` | Accès |
|---|---|---|
| Visiteur | non connecté | Accueil et page de connexion |
| Patient | `patient`, **valeur par défaut** | Accueil seulement, refus 403 ailleurs |
| Médecin | `doctor` | Tout, sauf la gestion des comptes |
| Remplaçant | `replacement` | Comme le médecin, sans les revenus |
| Infirmier | `nurse` | Dossiers, constantes, allergies ; ne prescrit pas, ne modifie pas l'examen |
| Secrétaire | `secretary` | Accueil, dossiers, rendez-vous, factures ; ne prescrit pas |
| Comptable | `accountant` | Factures, revenus, messagerie |
| Administrateur | `is_staff` ou `is_superuser` | Comptes et `/admin/`, **en plus** de son rôle |

> **Piège ✅ :** un compte créé avec `createsuperuser` reçoit le rôle *patient*. Il gère les comptes et `/admin/`, mais il ne peut pas prescrire. Donnez-lui le rôle `doctor` si c'est un médecin.

### 6.2 Matrice des droits ✅

| Action | Médecin | Remplaçant | Infirmier | Secrétaire | Comptable |
|---|:-:|:-:|:-:|:-:|:-:|
| Voir, ajouter, modifier un patient | ✔ | ✔ | ✔ | ✔ | ✘ |
| Ajouter une allergie | ✔ | ✔ | ✔ | ✔ | ✘ |
| Retirer une allergie, déclarer « aucune » | ✔ | ✔ | ✔ | ✘ | ✘ |
| Archiver, restaurer un patient | ✔ | ✔ | ✘ | ✔ | ✘ |
| Rendez-vous et liste d'attente | ✔ | ✔ | ✔ | ✔ | ✘ |
| Démarrer ou supprimer une consultation | ✔ | ✔ | ✘ | ✘ | ✘ |
| Saisir les constantes | ✔ | ✔ | ✔ | ✔ | ✘ |
| Créer ou annuler une ordonnance | ✔ | ✔ | ✘ | ✘ | ✘ |
| Imprimer une ordonnance, un certificat | ✔ | ✔ | ✔ | ✔ | ✘ |
| Créer, modifier, supprimer un certificat | ✔ | ✔ | ✘ | ✘ | ✘ |
| Supprimer une analyse | ✔ | ✔ | ✘ | ✘ | ✘ |
| Factures et paiements | ✔ | ✔ | ✔ | ✔ | ✔ |
| Revenus | ✔ | ✘ | ✘ | ✘ | ✔ |

Réservé à l'administrateur : comptes, journal d'accès, suppression définitive d'un patient archivé.

### 6.3 Protections du lot 1 ✅

| Sujet | Règle |
|---|---|
| Connexion | Blocage de 15 minutes après 5 échecs pour un même compte et un même poste, ou 20 échecs pour un compte |
| Inactivité | Déconnexion après 30 minutes, avertissement 2 minutes avant |
| Journal d'accès | Ouverture, modification, impression, suppression et refus, avec utilisateur, date et adresse du poste. Non modifiable, dans `/admin/accounts/accesslog/` |
| Allergies | Liste structurée (substance, réaction, gravité), affichée en rouge sur chaque page du patient. L'ancien texte libre est toujours affiché et contrôlé |
| Ordonnance | Enregistrement bloqué si une allergie correspond au nom, à la DCI ou à la classe ; la confirmation est écrite sur l'ordonnance |
| Constantes | Valeurs impossibles refusées. Valeurs anormales signalées à partir de 18 ans, selon des seuils modifiables dans `/admin/medical_records/vitalthreshold/` |
| Fichiers | PDF, JPEG et PNG, contenu vérifié, 10 Mo au plus |
| Patient | Archivage réversible. Suppression définitive en tapant le nom |
| Ordonnance annulée | Conservée avec le motif, non imprimable |

**Limites à connaître**

- Le contrôle des allergies compare des mots. Il ne connaît pas les allergies croisées ni les fautes d'orthographe : « pénicilline » ne bloque l'amoxicilline que si la classe du médicament contient « pénicilline ».
- Les seuils livrés sont des valeurs adultes courantes. Un médecin doit les valider.
- Le journal garde le nom du patient après une suppression définitive.
- Une consultation supprimée par un médecin emporte encore ses ordonnances.
- La liste des factures montre encore les totaux du jour à la secrétaire.

Nouveaux réglages de `.env` : `DJANGO_LOGIN_MAX_FAILURES`, `DJANGO_LOGIN_LOCK_MINUTES`, `DJANGO_SESSION_TIMEOUT_MINUTES`, `DJANGO_MAX_UPLOAD_MB`. Depuis le lot 7 : `DJANGO_DB_*`, `DJANGO_HSTS_SECONDS`, `DJANGO_LAB_INBOX`, `REMINDER_PROVIDER`, `TWILIO_*` et `SMS_HTTP_*`, décrits dans `.env.example`.

### 6.4 Ce que les corrections ont changé

| Avant | Après |
|---|---|
| Une personne non connectée pouvait lire une consultation | Connexion obligatoire partout, sauf accueil et connexion |
| N'importe qui pouvait s'inscrire comme médecin | Seul un administrateur crée des comptes |
| N'importe quel compte pouvait supprimer un médecin | Réservé à l'administrateur |
| Fichiers des patients accessibles par leur adresse | Connexion obligatoire |
| Clé secrète et mode debug écrits dans le code | Déplacés dans `.env` |
| Protection CSRF désactivée sur la consultation | Réactivée |

---

## 7. Fonctionnalités par module

### 7.1 Patients (`medical_records`)

- Liste paginée, recherche par nom ou téléphone.
- Quatre indicateurs : total, liste d'attente, vus depuis moins de 30 jours, en retard.
- Filtres : tous, récents, en retard, en attente, jamais vus.
- Fiche : identité, sexe, date de naissance, taille, téléphone, adresse, photo.
- Photo par fichier ou webcam.
- Antécédents : maladies, chirurgies, allergies, vaccinations, antécédents familiaux.
- Saisie rapide des résultats de la dernière demande d'analyses depuis la fiche.
- **Liste d'attente** : ajouter, retirer, démarrer la consultation. Un patient n'y figure qu'une fois.
- **Rapport patient** en trois onglets : consultations et actes, évolution des ordonnances, évolution des analyses.

### 7.2 Consultation (`medical_records`)

- En-tête du dossier (voir 9.4), puis type, numéro et date de la visite, lien vers la précédente.
- Tout sur une page : constantes et examen ouverts ; antécédents, actes, ECG, fichiers et courbes repliés, avec leur nombre.
- À droite : traitement en cours, courbe de tension, prochain rendez-vous.
- Sous chaque constante : dernière valeur connue avant cette visite, alerte haute ou basse, IMC sous le poids (catégorie à partir de 18 ans).
- Une courbe par constante déjà mesurée.
- Dictée vocale en français dans les zones de texte.
- Actes avec prix copié au moment de l'ajout.
- Fin de consultation : statut « terminée » et facture créée automatiquement.
- Historique : 5 par page, avec actes, analyses et ordonnances.

Statuts prévus : `scheduled`, `in_progress`, `completed`, `cancelled`. L'interface n'utilise que `in_progress` et `completed`.

### 7.3 Rendez-vous (`appointments`)

- Calendrier par jour, semaine ou mois, par médecin ou par salle ; déplacement à la souris.
- Liste des rendez-vous à venir, recherche par patient.
- Heure de fin calculée selon le motif, le médecin ou le cabinet. Créneaux libres et rendez-vous répétés.
- Statuts : prévu, confirmé, arrivé, en consultation, terminé, manqué, annulé.
- Liste des rendez-vous manqués avec relances et taux d'absence par mois.
- Suivi planifié depuis la consultation, au premier créneau libre.
- Avertissement si deux rendez-vous se chevauchent.

### 7.4 Ordonnances (`prescriptions`)

- **Normale** : recherche dès 2 lettres, ajout ligne par ligne, refus des doublons.
- **Spéciale** (maladie chronique) : préremplie avec la dernière ordonnance spéciale.
- Par ligne : dosage, forme, fréquence, durée, instructions.
- Impression A5 avec choix d'inclure la date et le nom du patient.
- Liste des 10 dernières, détail, suppression par l'auteur ou un administrateur.

### 7.5 Analyses (`analyses`)

- Demande par cases à cocher, à partir du catalogue.
- Saisie des résultats, avec valeurs normales affichées.
- Impression A5, liste, détail, suppression.
- Champ `en_premier` : place une analyse en tête de liste ✅.

### 7.6 Lettres et certificats (`orientations`)

- Lettre d'orientation préremplie avec antécédents, allergies et motif.
- Six certificats : général, arrêt de travail, maladie chronique, bonne santé cardiaque, absence de contre-indication, reprise du travail.
- Le formulaire de certificat affiche seulement les champs du type choisi.
- Nombre de jours d'arrêt calculé automatiquement.

### 7.7 Facturation (`billing`)

- Liste groupée par date avec sous-totaux de la page.
- Paiements séparés avec reçu, remise et annulation avec motif, note, statut ; facture et relevé à imprimer.
- Caisse du jour avec clôture, dépenses, exports Excel.
- Statuts : en attente, partiellement payée, payée, annulée.
- Impayés par patient, avec ancienneté et relances.
- Revenus par jour, semaine et mois, par médecin, acte et mode de paiement ; bénéfice.

### 7.8 Risque cardiovasculaire (`riskcalculation`)

| Calculateur | Âge | Données demandées |
|---|---|---|
| SCORE2 | 40 à 69 ans | sexe, tabac, région, tension systolique, cholestérol total, HDL |
| SCORE2-OP (**désactivé**) | 70 à 89 ans | sexe, tabac, région, tension systolique |
| SCORE2-Diabetes | 40 à 69 ans | les mêmes que SCORE2, plus âge du diabète, HbA1c, DFG |

Depuis le lot 4, chaque résultat est enregistré dans le dossier. CHA₂DS₂-VASc, HAS-BLED et DFG CKD-EPI 2021 s'ajoutent à cette liste.

### 7.9 Messagerie (`messaging`)

- Conversations à deux entre utilisateurs.
- Recherche d'un destinataire, compteur de messages non lus dans le menu.
- Indicateur « envoyé » ou « lu ».
- Nouveaux messages affichés sans recharger la page ; patient lié à un message ; tâches.

### 7.10 Catalogues (`dashboard`)

| Catalogue | Ajouter | Modifier | Supprimer |
|---|:-:|:-:|:-:|
| Médicaments | ✔ | ✔ | ✔ |
| Analyses | ✔ | **✘** | ✔ |
| Actes médicaux | ✔ | ✔ | ✔ |

Le menu « Dashboard » mène à ces catalogues. Il n'existe pas de tableau de bord avec des statistiques d'activité.

---

## 8. Parcours utilisateur

### 8.1 Parcours principal

```mermaid
flowchart TD
    A[Accueil] --> B[Liste des patients]
    B -->|nouveau| C[Créer la fiche] --> B
    B --> D[Ajouter à la liste d'attente]
    D -->|médecin : Start| E[Consultation en cours]
    E --> F[Constantes et examen]
    F --> G[Actes]
    F --> H[Ordonnance] --> P[Impression A5]
    F --> I[Analyses] --> P
    F --> J[Certificat ou lettre] --> P
    G --> K[End Consultation]
    K --> L[Facture créée]
    L --> M[Paiement ou remise]
    E --> R[Suivi planifié]
```

### 8.2 Vie d'une consultation

```mermaid
stateDiagram-v2
    [*] --> in_progress: Start
    in_progress --> completed: End Consultation (facture créée)
    in_progress --> completed: autre consultation démarrée (facture créée s'il y a des actes)
```

### 8.3 Vie d'une facture

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> partially_paid: paiement partiel
    pending --> paid: total net atteint
    partially_paid --> paid: total net atteint
    pending --> cancelled: choix manuel
```

### 8.4 Journée type

| Moment | Secrétaire | Médecin |
|---|---|---|
| Matin | Consulte le calendrier | |
| Arrivée du patient | Cherche ou crée la fiche, ajoute à la liste d'attente | |
| Appel | | Clique sur « Start » |
| Consultation | | Examen, actes, documents |
| Fin | | « End Consultation » |
| Départ | Ouvre la facture, enregistre le paiement | |
| Soir | Rendez-vous manqués | Revenus |

---

## 9. Interface (UI)

### 9.1 Structure

| Zone | Contenu |
|---|---|
| Menu de gauche, ordinateur | Nom du cabinet, recherche d'un patient, parties du menu avec leurs pages, « Ma journée », compte connecté |
| Menu du bas, téléphone et tablette (moins de 992 px) | Quatre parties et « Plus », qui ouvre le menu de gauche |
| Centre | Bandeau des allergies, puis la page. Il n'y a plus de barre en haut |
| Connexion et double authentification | Date, horaires et heure du cabinet à côté de la saisie. Aucune donnée de patient |

Le menu est décrit dans `dashboard/navigation.py`. Chacun n'y voit que les pages que `accounts/permissions.py` lui ouvre. « Catalogues » et « Réglages » sont deux parties séparées. Une partie dépliée à la main le reste sur les autres pages, sur ce navigateur.

**Ma journée** : rendez-vous du jour, patients qui attendent (même sans rendez-vous), consultation en cours, temps libre entre deux rendez-vous. Un médecin voit les siens et ceux sans médecin ; l'infirmier et le secrétariat voient tout. Huit lignes au plus. Elle est calculée à l'ouverture de chaque page.

### 9.2 Menu pendant une consultation

Le menu principal est réduit à des icônes nommées, puis viennent le patient et quatre groupes : Dossier, Créer, Historique et rapport (replié), Calculs de risque (replié). Un groupe replié s'ouvre quand sa page est affichée.

### 9.3 Organisation du style

| Fichier (`static/css` ou `tailwind`) | Contenu |
|---|---|
| `tokens.css` | Police, couleurs, tailles, arrondis, ombres. Une couleur se change ici |
| `layout.css` | Page, menu de gauche, menu du téléphone, largeurs, connexion |
| `components.css` | Boutons, champs, bandeau des allergies, portraits, messages, cartes, tableaux |
| `pages.css` | Ce qui ne sert qu'à une page (agenda, consultation, messagerie…) |
| `document.css`, `invoice.css` | Documents et factures imprimés |

Règles de présentation (décembre 2026, d'après les conseils de Hallmark pour un écran de travail) :

- un seul bouton plein par groupe d'actions ; les autres ont un trait clair, et dans une ligne de tableau ils sont en texte simple ;
- trois graisses : 400, 600 pour les noms et boutons, 700 pour les titres ;
- un panneau est blanc sur le fond de la page, sans trait autour ; dans un panneau, un cadre est gris clair ;
- le choix en cours d'une série (Jour, Semaine, Mois) est une pastille blanche ;
- le dossier montre ce qui est rempli, puis « Non renseigné : … » (`medical_records/templatetags/record_facts.py`) ;
- les montants s'écrivent avec une espace : 29 650,00 DA (`floatformat:"2g"`) ;
- sur téléphone, un formulaire `data-fold` se replie derrière « Filtrer » ;
- à l'accueil, la journée tient sur une ligne : horaires, rendez-vous et heure actuelle (`dashboard/day_strip.py`), sur ordinateur seulement.

Une page n'écrit ni bloc `<style>` ni couleur : `dashboard/test_design.py` le vérifie. Le bandeau des allergies se colle en haut de l'écran. La police est Atkinson Hyperlegible Next (licence libre, `static/fonts`), choisie car 0 et O, 1 et l y restent différents. Un patient sans photo est montré par ses initiales (`includes/avatar.html`).

### 9.3 bis Couleurs

| Couleur | Code | Usage |
|---|---|---|
| Fond | `#edf2f7` | Fond des pages |
| Nuit | `#0f2c55` | Menu et connexion |
| Bleu | `#1450a3` | Boutons principaux, liens, onglet actif |
| Ambre | `#f2b233` | L'heure actuelle et les compteurs, rien d'autre |
| Rouge foncé | `#a61b1b` | Allergies |
| Verts, jaunes et rouges clairs | `--color-success-soft`, `--color-warning-soft`, `--color-danger-soft` | Fond d'un état : bon, à surveiller, à traiter |

Une couleur ne dit jamais seule un état : le mot est toujours écrit. Un bouton bleu plein est l'action principale de la page, les autres sont en contour, « Supprimer » et « Annuler un paiement » en rouge.

| Élément | Règle |
|---|---|
| Rendez-vous | Prévu : bleu clair ; confirmé : bleu ; arrivé : jaune clair ; en consultation : ambre ; terminé : vert clair ; manqué : rouge clair ; annulé : barré |
| Résultat critique | Rouge foncé, en tête de liste |

### 9.4 Composants

Panneaux, onglets, tableaux, étiquettes d'état, fenêtres de confirmation, listes déroulantes, boutons avec icône, photos rondes, pagination. Pas de mode sombre.

Classes communes à toutes les pages :

| Classe | Rôle |
|---|---|
| `.view`, `.view-head`, `.view-actions` | La page, son titre et ses boutons |
| `.panel`, `.panel-head`, `.panel-body`, `.panel-form` | Une partie encadrée, un formulaire |
| `.fold` | Une partie repliée |
| `.lines`, `.lines-links` | Une liste, une liste dont chaque ligne s'ouvre |
| `.table .responsive-table` | Un tableau qui devient une suite de fiches sur téléphone (`data-label` donne le titre) |
| `.window` | Une fenêtre |
| `.filters`, `.choices` | Recherche et filtres, choix entre plusieurs vues |
| `.figures` | Montants en tête de page |
| `.pill` et `pill-info`, `-success`, `-warning`, `-alert`, `-danger`, `-muted` | Un état |

**Règles communes** (vérifiées par `dashboard/test_design.py`) :

| Sujet | Règle |
|---|---|
| Nouvel onglet | Seulement un fichier (PDF, photo) ou WhatsApp, toujours avec la petite icône. Une impression reste dans le même onglet, avec « Retour » |
| Boutons de la page | En haut à droite : retour, autres, danger, action principale |
| Boutons d'un formulaire | En bas à gauche (`.form-actions`) : « Enregistrer », puis « Annuler ». « Supprimer » à droite |
| Champ | Son nom est toujours écrit au-dessus. Le texte gris à l'intérieur ne donne qu'un exemple |
| Largeur | Une liste prend toute la place ; un formulaire fait 900 pixels (`.width-form`) |
| Mots | « Nouveau… » pour créer, « Ouvrir », « Chercher » (texte), « Afficher » (date), « Tout afficher » |
| Rouge plein | Seulement dans la fenêtre qui pose la question |

**Tailwind.** Toutes les pages lisent `static/css/tokens.css` (couleurs) et `static/css/app.css`, fabriqué à partir de `medical_soft/tailwind` (`app.css`, `layout.css`, `components.css`, `pages.css`). Mode d'emploi : `medical_soft/tailwind/LISEZMOI.md`. Le style et les scripts de Bootstrap ont été retirés ; onglets, menus et croix des messages sont dans `static/js/ui.js`. Le paquet Python `django-bootstrap5` reste : il écrit seulement le HTML des champs.

**En-tête du dossier.** Une page qui donne `record_tab` dans son contexte affiche le nom du patient, « Créer », le bouton principal, le bandeau des allergies et sept onglets : Résumé, Consultation, Dossier complet, Ordonnances, Analyses, Documents, Factures. La liste est dans `dashboard/navigation.py` (`RECORD_TABS`, `record_head`). Si une consultation est ouverte, le bouton propose de la reprendre et jamais d'en commencer une autre, car cela terminerait et facturerait la première.

### 9.5 Adaptation au téléphone

Essai fait en 390 × 844 pixels ✅ :

| Écran | Résultat |
|---|---|
| Accueil, consultation, formulaires | Correct, tout s'empile |
| Agenda | La grille défile sur le côté, la page ne déborde pas |
| Patients, factures, documents, catalogues | Chaque ligne devient une fiche, boutons visibles |
| Menu | En bas de l'écran, au pouce. Essayé de 320 à 1920 pixels |

💡 L'application est pensée pour l'ordinateur et reste utilisable en dépannage sur téléphone.

---

## 10. Interactions écran par écran

### 10.1 Liste des patients

| Élément | Action |
|---|---|
| Champ de recherche | Actif dès l'ouverture ; recherche au clic ou avec Entrée |
| Filtres | Immédiats, **mais seulement sur les 15 patients de la page** |
| Indicateurs « Seen » et « Overdue » | Calculés **sur la page affichée**, pas sur tous les patients |
| Start | Démarre la consultation ; ferme et facture celle restée ouverte pour ce patient |
| Icônes de ligne | Voir, modifier, mettre en attente, prendre rendez-vous |

### 10.2 Fiche patient (ajout et modification)

| Élément | Action |
|---|---|
| Bouton webcam | Ouvre une fenêtre, prend la photo, montre l'aperçu. Exige HTTPS ou `localhost` |
| Onglet « Medical History » (modification) | Enregistre les antécédents, puis revient à la fiche |

### 10.3 Page de consultation

| Zone | Interaction |
|---|---|
| Terminer la consultation | Demande une confirmation qui montre le montant, verrouille, crée la facture. À 0 DA, la fenêtre prévient |
| Constantes | Enregistrées avec leur bouton, et aussi avant tout autre enregistrement de la page. Une valeur refusée arrête l'envoi et garde la saisie |
| Examen | Motif, examen, notes, diagnostic, avec micro et phrases. Brouillon automatique, texte dicté compris |
| Antécédents, maladies suivies et vaccins | Antécédents enregistrés sans rechargement |
| Actes | Ajout et retrait seulement si la consultation est en cours. Le retrait est réservé au médecin |
| ECG | Fichier, mesures et notes |
| Fichiers | Plusieurs fichiers, une description pour chacun |
| Prochain rendez-vous | Premier créneau libre après le délai choisi |

Une partie dépliée le reste jusqu'à la fermeture de l'onglet du navigateur. Après un enregistrement, la page revient à la partie concernée. Quitter la page avec une saisie non enregistrée affiche un avertissement. Script : `static/js/consultation.js`.

Actions envoyées au serveur : `save_vitals`, `save_examination`, `order_test`, `add_act`, `save_ecg`, `upload_files`, `end_consultation`, `schedule_appointment`.

### 10.4 Dictée vocale

- Bouton rouge pour démarrer, jaune pendant l'écoute ; il s'arrête après chaque phrase.
- Le texte est ajouté à la suite de l'existant.
- Un seul champ à la fois ; le bouton est désactivé si le navigateur ne le permet pas.
- Repose sur `webkitSpeechRecognition` : surtout Chrome et Edge.
- 💡 Selon le navigateur, **la voix peut être envoyée au fournisseur du navigateur**. À vérifier pour des données médicales.

### 10.5 Ordonnance

1. Taper au moins 2 lettres.
2. Choisir dans la liste.
3. Cliquer sur **Add** ; une ligne apparaît avec les valeurs par défaut.
4. Ajuster dosage, forme, fréquence, durée, instructions.
5. **Create Prescription**.

Sur une ordonnance spéciale, retirer une ligne déjà enregistrée la supprime tout de suite, après confirmation.

### 10.6 Rendez-vous

| Élément | Action |
|---|---|
| Prev, Next | Semaine précédente ou suivante, recherche conservée |
| Recherche de patient | Propositions dès la première lettre |
| Heure de début | La fin se remplit seule |
| Menu de statut | Change le statut en un clic, sans confirmation |

L'heure actuelle est une ligne ambre, et la grille s'ouvre à cette heure-là.

### 10.7 Factures, analyses, documents, messagerie

| Écran | Interaction |
|---|---|
| Facture | Deux formulaires séparés : statut, puis paiement et remise |
| Impayés | Lien vers chaque facture |
| Revenus | Trois onglets, tableau et graphique |
| Analyses | Cases à cocher ; suppression après confirmation |
| Certificat | Le choix du type affiche ou masque les champs |
| Nouveau message | Recherche dès 2 lettres, avec 0,3 s d'attente |
| Conversation | Défile jusqu'au dernier message, zone de texte qui s'agrandit |

### 10.8 Une seule fenêtre

Toutes les questions passent par la même fenêtre, dans la page (`templates/includes/windows.html`, `static/js/windows.js`). Il n'y a plus de boîte grise du navigateur ni de fenêtre de Bootstrap.

| Cas | Ce qui s'ouvre |
|---|---|
| Supprimer, retirer, archiver, terminer la consultation | La fenêtre pose la question. Le curseur est sur « Annuler » quand l'action est dangereuse |
| Annuler une facture, un paiement, une dépense, une ordonnance, un certificat ; rouvrir la caisse | La même fenêtre demande aussi le motif, obligatoire |
| Déplacer un rendez-vous sur un créneau gênant | La même fenêtre |
| Phrases toutes faites, webcam, nouveau confrère dans une lettre | Une fenêtre du même dessin |
| Supprimer un patient | Une page, car il faut taper son nom et voir ce qui sera effacé |
| Retrait de la liste d'attente | Aucune question |

Dans une page, il suffit d'écrire `data-confirm="La question ?"` sur le formulaire, le bouton ou le lien. Les pages de confirmation restent et servent si JavaScript ne marche pas.

---

## 11. Documents imprimables

| Document | Format | Particularités |
|---|---|---|
| Ordonnance | A5 portrait | Recto 10 médicaments, suite au verso ; impression guidée en deux temps |
| Analyses | A5 portrait | Liste numérotée, **nom anglais** |
| Lettre d'orientation | A5 portrait | Texte type « Cher(e) collègue » |
| Certificats | A5 portrait | Un modèle par type (6), plus un modèle par défaut |

*Remplacé au lot 6, voir la mise à jour en tête du document.* Les impressions étaient conçues pour du **papier à en-tête déjà imprimé** : positions fixes en millimètres et pas de coordonnées du cabinet sur la page. Imprimer à l'échelle 100 %.

Défauts constatés :

| Défaut | Preuve |
|---|---|
| Une analyse sans nom anglais s'imprime « **None** » | ✅ |
| La lettre d'orientation s'imprime **sans date** | ✅ |
| Fautes dans les certificats : « reprondre », « à partie de », « chirurigical » | 📖 |
| Le certificat de maladie chronique n'imprime pas les traitements, et le formulaire ne montre jamais ce champ | 📖 |

---

## 12. Règles de calcul et règles métier

### 12.1 Facturation

| Calcul | Formule |
|---|---|
| Total | Somme des prix des actes de la consultation |
| Reste à payer | total − payé − remise |
| Payée | montant payé = total − remise (un montant supérieur est refusé) |
| Revenu du rapport | Somme des paiements valides, au jour du paiement |

> **Depuis le lot 5, les paiements s'additionnent ✅.** Pour un patient qui paie 500 puis 700, saisir **700** au second paiement.

- Le statut se calcule seul à partir des paiements et de la remise ✅.
- Une remise au-dessus de la limite (Réglages du cabinet, 10 % au départ) est réservée au médecin et à l'administrateur. Les autres peuvent garder ou baisser une remise plus haute, pas l'augmenter ✅.
- La remise se saisit en dinars ou en pourcentage du total. Seul le montant en dinars est gardé ; le pourcentage est écrit dans le motif.
- Un acte coché « ajouter au début de chaque consultation » (Catalogues > Actes médicaux) est noté tout seul, au tarif du patient. Sans prix, il n'est pas ajouté ✅.
- Une facture de 0 DA n'est créée qu'après un avertissement ✅.
- Une consultation restée ouverte et vide est fermée sans facture quand une autre commence ✅.
- Un acte oublié s'ajoute depuis la facture, avec un motif ✅.
- Le prix est copié : changer le tarif d'un acte ne modifie pas les anciennes factures.

### 12.2 Consultation et santé

| Règle | Détail |
|---|---|
| IMC | poids ÷ taille² |
| Consultation unique | En démarrer une ferme et facture les autres consultations en cours du même patient |
| Arrêt de travail | Fin − début + 1 : le premier et le dernier jour comptent |
| Changement d'ordonnance | Comparaison avec la précédente : ajouté, supprimé, augmenté, diminué, identique |

### 12.3 Calculateurs de risque

Méthode commune aux trois :

1. Centrer les valeurs, par exemple pour SCORE2 : `(âge − 60) / 5`, `(tension − 120) / 20`, `(cholestérol − 6)`, `(HDL − 1,3) / 0,5`.
2. Calculer un score linéaire `LP` avec des coefficients par sexe et des interactions avec l'âge.
3. Risque brut : `1 − S0^exp(LP)`. Pour SCORE2-OP : `1 − S0^exp(LP − LPmoyen)`.
4. Calibrer par région : `1 − exp(−exp(e1 + e2 × ln(−ln(1 − risque brut))))`.

**Coefficients de région présents dans le code** (`e1 ; e2`)

| Région | SCORE2 et Diabetes, homme | SCORE2 et Diabetes, femme | SCORE2-OP, homme | SCORE2-OP, femme |
|---|---|---|---|---|
| Faible | −0,5699 ; 0,7476 | −0,7380 ; 0,7019 | −0,61 ; 0,89 | −0,85 ; 0,82 |
| Modéré | −0,1565 ; 0,8009 | −0,3143 ; 0,7701 | 0,01 ; 1,25 | −0,10 ; 1,10 |
| Élevé | 0,3207 ; 0,9360 | 0,5710 ; 0,9369 | **0,08 ; 0,15** | 0,38 ; 1,09 |
| Très élevé | 0,5836 ; 0,8294 | 0,9412 ; 0,8329 | 0,05 ; 0,70 | 0,38 ; 0,69 |

Les valeurs SCORE2 de la région « faible » et les survies de base (0,9605 homme, 0,9776 femme) correspondent à celles d'un [plan d'analyse d'essai clinique](https://cdn.clinicaltrials.gov/large-docs/92/NCT06789692/SAP_002.pdf), d'après un extrait de recherche. Les autres n'ont pas été comparées à une source.

**Seuils d'affichage**

| Calculateur | Âge | Faible à modéré | Élevé | Très élevé |
|---|---|---|---|---|
| SCORE2 | moins de 50 ans | moins de 2,5 % | 2,5 à 7,5 % | 7,5 % et plus |
| SCORE2 | 50 à 69 ans | moins de 5 % | 5 à 10 % | 10 % et plus |
| SCORE2-OP | 70 à 89 ans | moins de 7,5 % | 7,5 à 15 % | 15 % et plus |
| SCORE2-Diabetes | 40 à 69 ans | moins de 5 % (faible), 5 à 10 % (modéré) | 10 à 20 % | 20 % et plus |

Tous les seuils sont à faire valider par un médecin.

---

## 13. Toutes les adresses (routes)

Toutes demandent un compte médecin, secrétaire ou `is_staff`, **sauf** `/`, `/logout/` et `/accounts/login/`. La dernière colonne indique le contrôle supplémentaire présent dans la vue. L'administration est sous `/admin/`.

| Adresse | Nom | Vue | Écran (template) | Contrôle de rôle dans la vue |
|---|---|---|---|---|
| `/accounts/signup/` | `accounts:signup` | `signup` | `accounts/signup.html` | teste doctor/secretary  |
| `/accounts/login/` | `accounts:login` | `custom_login` | `accounts/login.html` | —  |
| `/accounts/profiles/` | `accounts:profile_list` | `UserProfileListView` | `accounts/user_profile_list.html` | LoginRequiredMixin  |
| `/accounts/profile/<int:pk>/` | `accounts:profile_detail` | `UserProfileDetailView` | `accounts/user_profile_detail.html` | teste doctor/secretary; LoginRequiredMixin  |
| `/accounts/profile/<int:pk>/edit/` | `accounts:profile_edit` | `UserProfileUpdateView` | `accounts/user_profile_form.html` | teste doctor/secretary; SelfOrAdminRequiredMixin; LoginRequiredMixin; UserPassesTestMixin  |
| `/accounts/profile/<int:pk>/delete/` | `accounts:profile_delete` | `UserProfileDeleteView` | `accounts/user_profile_confirm_delete.html` | AdminRequiredMixin; LoginRequiredMixin; UserPassesTestMixin  |
| `/` | `home` | `home` | `home.html` | —  |
| `/logout/` | `logout` | `LogoutView` | `registration/logged_out.html` | —  |
| `/medical/patients/` | `medical_records:patient_list` | `patient_list` | `medical_records/patient_list.html` | teste doctor/secretary  |
| `/medical/patients/add/` | `medical_records:patient_add` | `patient_add` | `medical_records/patient_form.html` | teste doctor/secretary  |
| `/medical/patients/<int:pk>/` | `medical_records:patient_detail` | `patient_detail` | `medical_records/patient_form.html`, `medical_records/patient_detail.html` | teste doctor/secretary  |
| `/medical/patients/<int:pk>/edit/` | `medical_records:patient_edit` | `patient_edit` | `medical_records/patient_form.html` | teste doctor/secretary  |
| `/medical/patients/<int:pk>/delete/` | `medical_records:patient_delete` | `patient_delete` | `medical_records/patient_confirm_delete.html` | teste doctor/secretary  |
| `/medical/patients/<int:pk>/add_to_waiting/` | `medical_records:add_to_waiting_list` | `add_to_waiting_list` | — | teste doctor/secretary  |
| `/medical/patients/<int:pk>/remove_from_waiting/` | `medical_records:remove_from_waiting_list` | `remove_from_waiting_list` | — | teste doctor/secretary  |
| `/medical/patients/<int:pk>/start_consultation/` | `medical_records:start_consultation` | `start_consultation` | — | teste doctor  |
| `/medical/patients/<int:patient_pk>/medical_history/add/` | `medical_records:medical_history_add` | `medical_history_add` | `medical_records/medical_history_form.html` | teste doctor/secretary  |
| `/medical/patients/<int:patient_pk>/medical_history/` | `medical_records:medical_history_detail` | `medical_history_detail` | `medical_records/medical_history_detail.html` | teste doctor/secretary  |
| `/medical/patients/<int:patient_pk>/medical_history/edit/` | `medical_records:medical_history_edit` | `medical_history_edit` | `medical_records/medical_history_form.html` | teste doctor/secretary  |
| `/medical/consultation/<int:consultation_id>/` | `medical_records:consultation_page` | `ConsultationView` | `medical_records/consultation_page.html` | LoginRequiredMixin  |
| `/medical/consultation/<int:consultation_id>/history/` | `medical_records:consultation_history` | `consultation_history` | `medical_records/consultation_history_list.html` | —  |
| `/medical/consultation/<int:pk>/delete/` | `medical_records:consultation_delete` | `consultation_delete` | — | teste doctor  |
| `/medical/api/medicines/search` | `medical_records:search_medicines` | `search_medicines` | — | —  |
| `/medical/save_medical_history/<int:pk>/` | `medical_records:save_medical_history` | `save_medical_history` | — | teste doctor/secretary  |
| `/medical/patient/<int:patient_id>/report/` | `medical_records:patient_report` | `patient_report_view` | `medical_records/report_page.html` | —  |
| `/appointments/` | `appointments:appointment_list` | `appointment_list` | `appointments/appointment_list.html` | teste doctor/secretary  |
| `/appointments/add/` | `appointments:appointment_add` | `appointment_add` | `appointments/appointment_form.html` | teste doctor/secretary  |
| `/appointments/<int:pk>/` | `appointments:appointment_detail` | `appointment_detail` | `appointments/appointment_detail.html` | teste doctor/secretary  |
| `/appointments/<int:pk>/edit/` | `appointments:appointment_edit` | `appointment_edit` | `appointments/appointment_form.html` | teste doctor/secretary  |
| `/appointments/<int:pk>/delete/` | `appointments:appointment_delete` | `appointment_delete` | `appointments/appointment_confirm_delete.html` | teste doctor/secretary  |
| `/appointments/<int:pk>/status/<str:status>/` | `appointments:appointment_status_update` | `appointment_status_update` | — | teste doctor/secretary  |
| `/appointments/missed/` | `appointments:missed_appointments_list` | `missed_appointments_list` | `appointments/missed_appointments.html` | teste doctor/secretary  |
| `/appointments/search_patients/` | `appointments:search_patients` | `search_patients` | — | —  |
| `/prescriptions/create/` | `prescriptions:create_prescription` | `create_prescription` | `prescriptions/prescriptions_form.html` | —  |
| `/prescriptions/create/special/` | `prescriptions:special_prescription_form` | `special_prescription_form` | `prescriptions/prescription_type_form.html` | —  |
| `/prescriptions/create/special/submit/` | `prescriptions:create_or_update_special_prescription` | `create_or_update_special_prescription` | `prescriptions/prescription_type_form.html` | —  |
| `/prescriptions/delete-item/<int:item_id>/` | `prescriptions:delete_prescription_item` | `delete_prescription_item` | — | —  |
| `/prescriptions/special/edit/<int:consultation_id>/` | `prescriptions:special_prescription_form_delete_item` | `special_prescription_form_delete_item` | `prescriptions/prescription_type_form_dell_item.html` | —  |
| `/prescriptions/<int:pk>/` | `prescriptions:prescription_detail` | `prescription_detail` | `prescriptions/prescription_detail.html` | —  |
| `/prescriptions/<int:pk>/print/` | `prescriptions:print_prescription_html` | `print_prescription_html` | `documents/document_page.html` | —  |
| `/prescriptions/api/medicines/search/` | `prescriptions:search_medicines` | `search_medicines` | — | —  |
| `/prescriptions/list/<int:consultation_id>/` | `prescriptions:prescription_list` | `prescription_list` | `prescriptions/prescriptions_list.html` | —  |
| `/prescriptions/<int:pk>/delete/` | `prescriptions:prescription_delete` | `prescription_delete` | `prescriptions/prescription_confirm_delete.html` | is_staff  |
| `/analyses/create/<int:consultation_id>/` | `analyses:analyses_test_create` | `analyses_test_create` | `analyses/analyses_test_form.html` | —  |
| `/analyses/<int:pk>/` | `analyses:analyses_test_detail` | `analyses_test_detail` | `analyses/analyses_test_detail.html` | —  |
| `/analyses/<int:pk>/print/` | `analyses:print_analyses_test` | `print_analyses_test` | `documents/document_page.html` | —  |
| `/analyses/<int:pk>/update_results/` | `analyses:analyses_test_update_results` | `analyses_test_update_results` | `analyses/analyses_test_results_form.html` | —  |
| `/analyses/<int:pk>/delete/` | `analyses:analyses_test_delete` | `analyses_test_delete` | — | —  |
| `/analyses/consultation/<int:consultation_id>/` | `analyses:patient_analyses_list` | `patient_analyses_list` | `analyses/patient_analyses_list.html` | —  |
| `/dashboard/medicines/` | `dashboard:medicine_list` | `MedicineListView` | `dashboard/medicine_list.html` | LoginRequiredMixin  |
| `/dashboard/medicines/create/` | `dashboard:medicine_create` | `MedicineCreateView` | `dashboard/medicine_form.html` | LoginRequiredMixin  |
| `/dashboard/medicines/update/<int:pk>/` | `dashboard:medicine_update` | `MedicineUpdateView` | `dashboard/medicine_form.html` | LoginRequiredMixin  |
| `/dashboard/medicines/delete/<int:pk>/` | `dashboard:medicine_delete` | `MedicineDeleteView` | `dashboard/medicine_confirm_delete.html` | LoginRequiredMixin  |
| `/dashboard/medicaltests/` | `dashboard:medicaltest_list` | `MedicalTestListView` | `dashboard/medicaltest_list.html` | LoginRequiredMixin  |
| `/dashboard/medicaltests/create/` | `dashboard:medicaltest_create` | `MedicalTestCreateView` | `dashboard/medicaltest_form.html` | LoginRequiredMixin  |
| `/dashboard/medicaltests/delete/<int:pk>/` | `dashboard:medicaltest_delete` | `MedicalTestDeleteView` | `dashboard/medicaltest_confirm_delete.html` | LoginRequiredMixin  |
| `/dashboard/medicalacts/` | `dashboard:medicalact_list` | `MedicalActListView` | `dashboard/medicalact_list.html` | LoginRequiredMixin  |
| `/dashboard/medicalacts/create/` | `dashboard:medicalact_create` | `MedicalActCreateView` | `dashboard/medicalact_form.html` | LoginRequiredMixin  |
| `/dashboard/medicalacts/update/<int:pk>/` | `dashboard:medicalact_update` | `MedicalActUpdateView` | `dashboard/medicalact_form.html` | LoginRequiredMixin  |
| `/dashboard/medicalacts/delete/<int:pk>/` | `dashboard:medicalact_delete` | `MedicalActDeleteView` | `dashboard/medicalact_confirm_delete.html` | LoginRequiredMixin  |
| `/billing/` | `billing:invoice_list` | `invoice_list` | `billing/invoice_list.html` | —  |
| `/billing/<int:pk>/` | `billing:invoice_detail` | `invoice_detail` | `billing/invoice_detail.html` | —  |
| `/billing/patient/<int:patient_id>/` | `billing:patient_invoice_list` | `patient_invoice_list` | `billing/patient_invoice_list.html` | —  |
| `/billing/unpaid/` | `billing:unpaid_invoice_list` | `unpaid_invoice_list` | `billing/unpaid_invoice_list.html` | —  |
| `/billing/revenue/` | `billing:revenue_report` | `revenue_report` | `billing/revenue_report.html` | —  |
| `/orientations/letter/create/<int:consultation_id>/` | `orientations:orientation_letter_create` | `orientation_letter_create` | `orientations/orientation_letter_form.html` | —  |
| `/orientations/letter/<int:pk>/` | `orientations:orientation_letter_detail` | `orientation_letter_detail` | `orientations/orientation_letter_detail.html` | —  |
| `/orientations/letter/<int:pk>/update/` | `orientations:orientation_letter_update` | `orientation_letter_update` | `orientations/orientation_letter_form.html` | —  |
| `/orientations/letter/<int:pk>/delete/` | `orientations:orientation_letter_delete` | `orientation_letter_delete` | `orientations/orientation_letter_confirm_delete.html` | —  |
| `/orientations/letter/<int:pk>/print/` | `orientations:orientation_letter_print` | `orientation_letter_print` | `documents/document_page.html` | —  |
| `/orientations/patient/<int:patient_id>/letters/` | `orientations:patient_orientation_letters` | `patient_orientation_letters` | `orientations/patient_orientation_letters.html` | —  |
| `/orientations/certificate/create/<int:consultation_id>/` | `orientations:medical_certificate_create` | `medical_certificate_create` | `orientations/medical_certificate_form.html` | —  |
| `/orientations/certificate/<int:pk>/` | `orientations:medical_certificate_detail` | `medical_certificate_detail` | `orientations/medical_certificate_detail.html` | —  |
| `/orientations/certificate/<int:pk>/update/` | `orientations:medical_certificate_update` | `medical_certificate_update` | `orientations/medical_certificate_form.html` | —  |
| `/orientations/certificate/<int:pk>/delete/` | `orientations:medical_certificate_delete` | `medical_certificate_delete` | `orientations/medical_certificate_confirm_delete.html` | —  |
| `/orientations/certificate/<int:pk>/print/` | `orientations:medical_certificate_print` | `medical_certificate_print` | `orientations/print/certificate_print_general.html`, `orientations/print/certificate_print_sick_leave.html`, `orientations/print/certificate_print_chronic_illness.html`, `orientations/print/certificate_print_good_heart.html`, `orientations/print/certificate_print_no_contraindication.html`, `orientations/print/certificate_print_return_work.html`, `orientations/print/certificate_print_default.html` | —  |
| `/orientations/patient/<int:patient_id>/certificates/` | `orientations:patient_medical_certificates` | `patient_medical_certificates` | `orientations/patient_medical_certificates.html` | —  |
| `/riskcalculation/score2/<int:consultation_id>/` | `riskcalculation:calculate_score2` | `calculate_score2_view` | `riskcalculation/calculate_score2.html` | —  |
| `/riskcalculation/score2_op/<int:consultation_id>/` | `riskcalculation:calculate_score2_op` | `calculate_score2_op_view` | `riskcalculation/calculate_score2_op.html` | —  |
| `/riskcalculation/score2_diabetes/<int:consultation_id>/` | `riskcalculation:calculate_score2_diabetes` | `calculate_score2_diabetes_view` | `riskcalculation/calculate_score2_diabetes.html` | —  |
| `/messaging/` | `messaging:inbox` | `inbox_view` | `messaging/inbox.html` | —  |
| `/messaging/conversation/<int:pk>/` | `messaging:conversation_detail` | `conversation_detail_view` | `messaging/conversation_detail.html` | —  |
| `/messaging/start/` | `messaging:start_conversation` | `start_conversation_view` | `messaging/start_conversation.html` | —  |
| `/messaging/ajax/search-users/` | `messaging:ajax_search_users` | `ajax_search_users_for_messaging` | — | —  |
| `/media/(?P<path>.*)` | `media` | `serve` | — | —  |

---

## 14. Tous les formulaires

Tableaux générés depuis le code. Les lignes d'ordonnance et les cases d'analyses utilisent en plus du HTML écrit directement dans la page.

#### `accounts.UserRegistrationForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `username` | Nom d’utilisateur | TextInput | oui | max_length=150 |
| `user_type` | User type | RadioSelect | oui | doctor, secretary |
| `password1` | Mot de passe | PasswordInput | oui |  |
| `password2` | Confirmation du mot de passe | PasswordInput | oui |  |

#### `accounts.UserProfileUpdateForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `first_name` | Prénom | TextInput | non | max_length=150 |
| `last_name` | Nom | TextInput | non | max_length=150 |
| `email` | Adresse électronique | EmailInput | non | max_length=254 |
| `phone_number` | Phone number | TextInput | non | max_length=20 |
| `address` | Address | Textarea | non | max_length=255 |
| `profile_image` | Profile image | ClearableFileInput | non | max_length=100 |

#### `accounts.DoctorProfileUpdateForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `speciality` | Speciality | TextInput | oui | max_length=100 |

#### `medical_records.PatientForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `first_name` | First name | TextInput | oui | max_length=100 |
| `last_name` | Last name | TextInput | oui | max_length=100 |
| `date_of_birth` | Date of birth | DateInput | oui |  |
| `gender` | Gender | Select | oui | male, female, other |
| `height` | Height (cm) | TextInput | non | max_length=10 |
| `phone_number` | Phone number | TextInput | non | max_length=20 |
| `address` | Address | TextInput | non | max_length=255 |
| `profile_image` | Profile image | ClearableFileInput | non | max_length=100 |
| `captured_image_data` | Captured image data | HiddenInput | non |  |

#### `medical_records.MedicalHistoryForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `past_illnesses` | Past illnesses | Textarea | non |  |
| `surgeries` | Surgeries | Textarea | non |  |
| `allergies` | Allergies | Textarea | non |  |
| `vaccinations` | Vaccinations | Textarea | non |  |
| `family_history` | Family history | Textarea | non |  |

#### `medical_records.VitalsForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `blood_pressure` | Blood pressure | TextInput | non | max_length=20 ; exemple : 120/80 mmHg |
| `temperature` | Temperature | TextInput | non | max_length=10 ; exemple : temperature C |
| `heart_rate` | Heart rate | TextInput | non | exemple : heart rate bpm |
| `weight` | Weight | TextInput | non | max_length=10 ; exemple : weight kg |

#### `medical_records.ExaminationForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `chief_complaint` | Chief complaint | Textarea | non |  |
| `physical_examination` | Physical examination | Textarea | non |  |
| `clinical_notes` | Clinical notes | Textarea | non |  |
| `diagnosis` | Diagnosis | Textarea | non |  |

#### `medical_records.TestOrderForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `test` | Test | Select | oui | liste depuis MedicalTest |

#### `medical_records.MedicalActForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `medical_act` | Medical act | Select | oui | liste depuis MedicalAct |
| `notes` | Notes | Textarea | non |  |

#### `medical_records.ScheduleAfterAnalysisForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `schedule_after` | Schedule after | Select | non | 1_week, 2_weeks, 1_month, 2_months, 3_months |

#### `appointments.AppointmentForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `patient` | Patient | Select | oui | liste depuis Patient |
| `date` | Date | DateInput | oui |  |
| `start_time` | Start time | TimeInput | oui |  |
| `end_time` | End time | TimeInput | non |  |
| `notes` | Notes | Textarea | non |  |

Validation spécifique : `clean_date`, `clean`.

#### `analyses.AnalysesTestForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `medical_tests` | Medical tests | CheckboxSelectMultiple | oui | liste depuis MedicalTest |

#### `analyses.MedicalTestResultForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `test_result` | Test Result | TextInput | non | max_length=255 |
| `id` | Id | HiddenInput | non |  |

#### `analyses.AnalysesTestResultsForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|

#### `prescriptions.PrescriptionForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|

#### `prescriptions.PrescriptionItemForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `medicine_search` | Medicine search | TextInput | non | exemple : Search medicine... |
| `medicine` | Medicine | HiddenInput | oui | liste depuis Medicine |
| `dosage` | Dosage | NumberInput | oui |  |
| `form` | Form | Select | oui | comprime, solution_injectable, sirop, gelule, pommade, creme, suppositoire, capsule, collyre, boite, autre |
| `frequency` | Frequency | Select | oui | jour, semaine, 15jr, 21jr, mois, boite, --- |
| `quantity` | Quantity | Select | oui | 3mois, 1mois, 21jours, 15jours, 7jours, boite, --- |
| `instructions` | Instructions | TextInput | non |  |
| `id` | Id | HiddenInput | non |  |

#### `prescriptions.DynamicPrescriptionItemForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `medicine_search` | Medicine search | TextInput | non | exemple : Search medicine... |
| `medicine` | Medicine | HiddenInput | oui | liste depuis Medicine |
| `dosage` | Dosage | NumberInput | oui |  |
| `form` | Form | Select | oui | comprime, solution_injectable, sirop, gelule, pommade, creme, suppositoire, capsule, collyre, boite, autre |
| `frequency` | Frequency | Select | oui | jour, semaine, 15jr, 21jr, mois, boite, --- |
| `quantity` | Quantity | Select | oui | 3mois, 1mois, 21jours, 15jours, 7jours, boite, --- |
| `instructions` | Instructions | TextInput | non |  |
| `id` | Id | HiddenInput | non |  |

#### `orientations.OrientationLetterForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `patient_age` | Patient age | NumberInput | non |  |
| `atcds` | ATCDs | Textarea | non |  |
| `motif` | Motif | Textarea | non |  |
| `object_of_orientation` | Object of Orientation | Textarea | oui |  |

#### `orientations.MedicalCertificateForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `certificate_type` | Certificate type | Select | oui | general, sick_leave, chronic_illness, good_heart, no_contraindication, return_work |
| `diagnosis` | Diagnosis | Textarea | non |  |
| `notes` | Notes | Textarea | non |  |
| `sick_leave_start_date` | Sick Leave Start Date | DateInput | non |  |
| `sick_leave_end_date` | Sick Leave End Date | DateInput | non |  |
| `sick_leave_reason` | Sick Leave Reason | Textarea | non |  |
| `chronic_illness_pathology` | Chronic Illness Pathology | Textarea | non |  |
| `chronic_illness_treatments` | Chronic Illness Treatments | Textarea | non |  |
| `number_of_day` | Number of Days | NumberInput | non |  |

#### `messaging.MessageForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `content` |  | Textarea | oui | exemple : Your message... |

#### `messaging.StartConversationForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `recipient_username` | Search User | TextInput | oui | max_length=150 ; exemple : Enter username, first or last name to search... |
| `recipient` | Recipient | HiddenInput | oui | liste depuis UserProfile |
| `initial_message` | Initial Message | Textarea | oui | exemple : Start the conversation... |

Validation spécifique : `clean_recipient`.

#### `riskcalculation.Score2Form`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `age` | Age | NumberInput | oui | min_value=40 ; max_value=69 ; exemple : 40-69 years |
| `sex` | Sex | Select | oui | male, female |
| `smoker` | Smoker | CheckboxInput | non |  |
| `region` | Region | Select | oui | low, moderate, high, very_high |
| `sbp` | Systolic Blood Pressure (mmHg) | NumberInput | oui | min_value=100 ; max_value=225 ; exemple : 100-225 mmHg |
| `total_cholesterol` | Total Cholesterol (mmol/L) | NumberInput | oui | min_value=3.0 ; max_value=9.0 ; exemple : 3.0-9.0 mmol/L |
| `hdl` | HDL Cholesterol (mmol/L) | NumberInput | oui | min_value=0.65 ; max_value=1.94 ; exemple : 0.65-1.94 mmol/L |

#### `riskcalculation.Score2OPForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `age` | Age | NumberInput | oui | min_value=70 ; max_value=89 ; exemple : 70-89 years |
| `sex` | Sex | Select | oui | male, female |
| `smoker` | Smoker | CheckboxInput | non |  |
| `region` | Region | Select | oui | low, moderate, high, very_high |
| `sbp` | Systolic Blood Pressure (mmHg) | NumberInput | oui | min_value=100 ; max_value=225 ; exemple : 100-225 mmHg |

#### `riskcalculation.Score2DiabetesForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `age` | Age | NumberInput | oui | min_value=40 ; max_value=69 ; exemple : 40-69 years |
| `sex` | Sex | Select | oui | male, female |
| `smoker` | Smoker | CheckboxInput | non |  |
| `region` | Region | Select | oui | low, moderate, high, very_high |
| `sbp` | Systolic Blood Pressure (mmHg) | NumberInput | oui | min_value=100 ; max_value=225 ; exemple : 100-225 mmHg |
| `total_cholesterol` | Total Cholesterol (mmol/L) | NumberInput | oui | min_value=3.0 ; max_value=9.0 ; exemple : 3.0-9.0 mmol/L |
| `hdl` | HDL Cholesterol (mmol/L) | NumberInput | oui | min_value=0.65 ; max_value=1.94 ; exemple : 0.65-1.94 mmol/L |
| `diabetes_age` | Age of Diabetes Diagnosis | NumberInput | oui | min_value=0 ; exemple : years |
| `hba1c` | HbA1c (mmol/mol) | NumberInput | oui | min_value=20 ; max_value=150 ; exemple : 20-150 mmol/mol |
| `egfr` | eGFR (mL/min/1.73m²) | NumberInput | oui | min_value=15 ; max_value=120 ; exemple : 15-120 mL/min/1.73m² |

#### `dashboard.MedicineForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `Nom` | Nom | TextInput | non | max_length=255 |
| `Dci` | Dci | TextInput | non | max_length=255 |
| `Classe_therapeutique` | Classe therapeutique | TextInput | non | max_length=255 |
| `Classe_pharmacologique` | Classe pharmacologique | TextInput | non | max_length=255 |
| `Dosage` | Dosage | TextInput | non | max_length=255 |
| `Princeps` | Princeps | TextInput | non | max_length=255 |
| `Conditionnement` | Conditionnement | TextInput | non | max_length=255 |
| `Laboratoire` | Laboratoire | TextInput | non | max_length=255 |
| `Fome_galenique` | Fome galenique | TextInput | non | max_length=255 |
| `Prix` | Prix | TextInput | non | max_length=255 |
| `Type` | Type | TextInput | non | max_length=255 |
| `Remboursable` | Remboursable | TextInput | non | max_length=255 |

#### `dashboard.MedicalTestForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `name_en` | Test Name (English) | TextInput | non | max_length=255 |
| `name_fr` | Test Name (French) | TextInput | oui | max_length=255 |
| `normal_range` | Normal Range | TextInput | non | max_length=255 |
| `en_premier` | Display First | CheckboxInput | non |  |

#### `dashboard.MedicalActForm`

| Champ | Étiquette | Composant | Obligatoire | Limites / valeurs |
|---|---|---|---|---|
| `name` | Name | TextInput | oui | max_length=200 |
| `description` | Description | Textarea | non |  |
| `price` | Price | NumberInput | oui | min_value=0 |

---

## 15. Points d'accès JSON

| Adresse | Paramètre | Réponse (données fictives) |
|---|---|---|
| `/appointments/search_patients/` | `q` | `[{"id": 1, "name": "Test Fictif"}]` |
| `/prescriptions/api/medicines/search/` | `q` | `[{"id": 1, "Nom": "Doli", "Dci": "para"}]` |
| `/medical/api/medicines/search` | `q` | Recherche de médicaments, non utilisée par les écrans |
| `/messaging/ajax/search-users/` | `q` | `{"users": [{"id": 2, "username": "sec", "full_name": "", "profile_image_url": null}]}` |
| `/medical/save_medical_history/<id>/` | formulaire POST | Enregistre les antécédents |

Il n'existe pas d'API pour une application mobile. Un projet Expo devrait d'abord en faire créer une.

---

## 16. Commandes, administration et outils internes

| Commande | Rôle | État |
|---|---|---|
| `generate_appointments` | Crée de faux rendez-vous (paquet `faker`) | 📖 À ne jamais lancer sur la vraie base |
| `import_medicines` | Importe `scraped_data.csv` | Réécrit au lot 4 : importe un fichier CSV et affiche le nombre de lignes ajoutées, modifiées ou ignorées |

`manage.py` étant absent du dossier fourni, les commandes se lancent avec :

```bash
python -m django <commande> --settings=config.settings
```

**Administration `/admin/`.** La plupart des modèles y sont ; la colonne « dans l'admin » de la [section 4](#4-données--modèles-et-champs) donne le détail. 📖 Ne créez pas d'utilisateur depuis l'admin : le mot de passe n'y serait pas chiffré et la connexion échouerait. Utilisez « signup » avec un compte administrateur.

**Filtres de template :** `get_item`, `is_number`, `status_color`, `remove_field`, `get_latest_consultation`, `get_other_participant_for_conversation`.

**Compteur global :** le nombre de messages non lus est calculé à chaque page.

---

## 17. Critique UX

### 17.1 Ce qui fonctionne bien

- Le menu de gauche change en consultation et rassemble les bons outils.
- Le patient reste visible (photo, âge, statut), ce qui limite les erreurs de dossier.
- Les boutons suivent un code couleur régulier.
- La recherche de patient est prête dès l'ouverture de la page.

### 17.2 Ce qui gêne

| # | Problème | Effet | Amélioration |
|---|---|---|---|
| U1 | Anglais et français mélangés : « Liste des factures » avec les colonnes « Discount, Paid, Unpaid » | Confusion | Tout passer en français |
| U2 | À l'accueil, « **Voir les Patients** » est en bleu sur bleu : illisible ✅ | Le bouton principal semble vide | Texte blanc |
| U3 | **Sans Internet, les icônes disparaissent** : boutons d'action vides ✅ | Voir, modifier, supprimer deviennent indiscernables | Héberger Font Awesome dans `static/` |
| U4 | Heure de fin fausse à l'écran : « 13:00 - **01:20** Après-midi » ✅ | Lecture difficile | Format 24 h partout |
| U5 | Filtres et compteurs limités à la page | Chiffres trompeurs dès 16 patients | Calculer sur tous les patients |
| U6 | Le vendredi n'existe pas dans le calendrier | Un rendez-vous ce jour-là n'apparaît que dans la liste | Afficher 7 jours ou le rendre réglable |
| U7 | L'onglet « Consultation Notes » de la fiche est toujours vide, son bouton ne fait rien 📖 | Fait croire qu'il n'y a pas d'historique | Y afficher les vraies consultations |
| U8 | L'accueil ne montre aucune information utile | Un clic perdu à chaque connexion | Rendez-vous du jour, attente, impayés |
| U9 | 15 liens de même importance en consultation | Recherche visuelle | Grouper : Documents, Analyses, Risque |
| U10 | Suppression sans distinction de gravité | Risque d'erreur | Demander de taper le nom pour un patient |
| U11 | Pas de bouton « Supprimer le patient », mais l'adresse fonctionne | Incohérent | Choisir : bouton réservé au médecin, ou retrait |
| U12 | Allergies absentes de l'écran d'ordonnance | **Risque pour le patient** | Les afficher en rouge en haut |
| U13 | Titre de suppression d'un médicament : « Delete Medical Test », nom vide, « Cancel » mène aux analyses 📖 | On ne sait pas ce qu'on supprime | Corriger la page |
| U14 | Dernier onglet non mémorisé après enregistrement 📖 | On repart à « Vitals » | Réparer la mémorisation |

### 17.3 Accessibilité

- Plusieurs boutons à icône n'ont ni texte ni étiquette pour lecteur d'écran.
- Les icônes d'action sont petites, surtout au doigt.
- Le sens repose parfois sur la seule couleur.
- Les pages sont déclarées `lang="en"` alors que le contenu est en partie français.

---

## 18. Bugs et risques

### 18.1 Bugs critiques corrigés

La colonne « Bug » décrit l'ancien comportement. Chaque correction est couverte par des tests (`medical_records/test_critical_bugs.py`).

| # | Bug | Preuve | État dans la version 2 |
|---|---|---|---|
| **C1** | **SCORE2-OP incohérent.** Homme de 75 ans, non-fumeur, tension 120 : 13,3 % en région faible, 14,4 % en modérée, **57,9 % en élevée**, puis 30,8 % en très élevée. La région « élevée » dépasse la « très élevée », et le risque y varie à peine avec la tension et le tabac | ✅ | **Calculateur désactivé**, avec un message. À réactiver (`SCORE2_OP_ENABLED`) une fois les coefficients remplacés par ceux de la [publication](https://doi.org/10.1093/eurheartj/ehab312) et validés par un médecin |
| **C2** | **Antécédents perdus** : dans « Edit Patient », l'onglet « Medical History » affiche une erreur et n'enregistre rien. L'enregistrement marche depuis la page de consultation | ✅ | Corrigé : l'onglet enregistre |
| **C3** | **Revenus sous-estimés** : facture de 2000, remise 500, payé 1500. Le rapport affiche **1000** au lieu de 1500 | ✅ | Corrigé pour les jours, semaines et mois. Les anciens montants se recalculent seuls |
| **C4** | **Terminer deux fois** une consultation : erreur 500 | ✅ | Corrigé : message « déjà terminée », une seule facture |
| **C5** | **Acte sans prix** : erreur 500 à la fin. La consultation passe quand même à « terminée » | ✅ | Corrigé : la fin est refusée avec le nom de l'acte, rien n'est enregistré à moitié. Le prix est obligatoire dans le catalogue (0 = gratuit) |
| **C6** | **Consultation non facturée** : en démarrer une autre ferme la première sans créer de facture | ✅ | Corrigé : la facture est créée et un message prévient. Une consultation vide est fermée sans facture. **Les consultations déjà fermées sans facture ne sont pas rattrapées** |
| **C7** | **Supprimer une analyse du catalogue efface les résultats des patients** | ✅ | Corrigé : suppression refusée avec un message si l'analyse a été utilisée |

### 18.2 Bugs importants corrigés

La colonne « Bug » décrit l'ancien comportement. Tests : `medical_records/test_important_bugs.py`.

| # | Bug | Maintenant |
|---|---|---|
| I1 | Le suivi planifié utilise l'heure UTC : 05:16 enregistré à 06:16 heure locale. Il peut aussi tomber la nuit ou un jour de fermeture | premier créneau libre de 9 h à 17 h, jamais le vendredi (réglable dans `config/settings.py`) |
| I2 | Deux rendez-vous au même moment sont acceptés sans avertissement | enregistré, avec un avertissement qui nomme l'autre patient |
| I3 | Un rendez-vous passé ne peut plus être modifié, même pour une note | modifiable tant que la date ne change pas |
| I4 | Un rendez-vous à 23:50 est refusé | accepté, la fin est limitée à 23:59 |
| I5 | Modifier une lettre d'orientation **remplace les antécédents enregistrés** par le texte automatique | le texte enregistré est affiché et conservé |
| I6 | Fichier envoyé sans description : « 1 file(s) uploaded successfully! », mais **rien n'est enregistré** | le fichier est enregistré, avec ou sans description |
| I7 | Réenregistrer un ECG avec des notes vides efface les anciennes notes | les notes existantes sont affichées dans le formulaire |
| I8 | « Save & Print » n'imprime pas l'ordonnance spéciale | ouvre la page d'impression |
| I9 | Paiement non numérique : erreur 500. Paiement supérieur au total : accepté | refusé avec un message, rien n'est enregistré |
| I10 | N'importe quel texte est accepté comme statut de facture ou de rendez-vous | seuls les statuts prévus sont acceptés |
| I11 | Les factures **annulées** apparaissent dans les impayés | seules les factures en attente ou partiellement payées, une seule fois chacune |
| I12 | Page des factures d'un patient (`/billing/patient/<id>/`) : erreur 500, écran manquant | écran créé, lien « All invoices » dans la facture |
| I13 | Une photo PNG transparente n'est pas redimensionnée ; un PNG simple est converti en JPEG sous le nom `.png` | réduite dans son format, orientation et transparence conservées |
| I14 | Adresse `?week=abc` : erreur 500 | la semaine en cours s'affiche |
| I15 | Le conseil peut contredire le niveau : à 45 ans avec 8 %, « Very High » s'affiche avec le conseil « High Risk » | le conseil suit le niveau affiché |
| I16 | aucun message de réussite après une suppression dans les catalogues | message affiché |
| I17 | Suppression d'un médecin ayant des documents : erreur 500 au lieu d'une explication | refusé avec un message, y compris si le médecin a des consultations |
| I18 | SCORE2 refuse le sexe « other » | aucun sexe présélectionné, le médecin choisit |
| I19 | Les analyses marquées `en_premier` s'affichent en dernier (tri inversé) | elles s'affichent en premier |

### 18.3 Sécurité et confidentialité

| Risque | Détail |
|---|---|
| Fichiers non contrôlés | N'importe quel type est accepté, y compris une page HTML ✅. Limiter à PDF et images, avec une taille maximale |
| Actions par simple lien | Liste d'attente, début de consultation et statut de rendez-vous changent sur un simple lien (GET). Passer en POST |
| Messages de debug | Des `print()` peuvent écrire des données cliniques dans la console 📖 |
| Base et fichiers non chiffrés | Chiffrer le disque du PC serveur (BitLocker) |
| Ressources externes | Les pages appellent cdnjs, jsdelivr et imgur |
| Pas de limite d'essais de mot de passe | À ajouter avant toute mise en ligne |
| Droits de la secrétaire | Corrigé par le lot 1 : elle ne prescrit plus et ne supprime plus de patient |
| Ancienne clé secrète | Elle était dans le code : utiliser une nouvelle clé |

### 18.4 Installation et exploitation

| Manque | Conséquence |
|---|---|
| `manage.py` | Commandes habituelles indisponibles (il existe peut-être sur votre PC) |
| `requirements.txt` | Réinstallation incertaine |
| Migration en retard : `prescriptions/0008_alter_prescription_patient` | Le code et la base ne sont pas parfaitement alignés ✅ |
| Tests | 11 tests sur les accès, réussis ✅ ; les 2 anciens tests d'ordonnances échouent ✅ ; 36 tests sur les bugs corrigés, réussis ✅ |
| Sauvegarde | Automatique et chiffrée depuis le lot 7, page « Sauvegardes ». Le fichier `.env` est à copier à part |

---

## 19. Code et fonctions inutilisés

**Écrans jamais appelés**

`widgets/medicine_widget`

**Fonctions prêtes mais sans bouton**

| Élément | Remarque |
|---|---|
| `/medical/patients/<id>/delete/` | Suppression d'un patient |
| `/medical/patients/<id>/medical_history/` | Lecture seule des antécédents |
| `/prescriptions/<id>/` | Détail d'une ordonnance |
| Demande `order_test` et `TestOrder` | Remplacées par le module `analyses` |
| Enchaînement après création d'un patient (`next_action`) | Le serveur sait enchaîner vers la consultation ou l'attente, aucun bouton ne le propose. 💡 Facile à activer et très utile |
| `PrintPosition` | Position d'impression réglable, non branchée |
| `prescriptions/utils.py` | Impression Word propre à Windows |

**Phrases toutes faites, non branchées.** `static/data/` contient 500 phrases en français, qu'aucun écran n'utilise :

| Fichier | Phrases |
|---|---|
| `chief_complaints.json` (motifs) | 140 |
| `clinical_notes.json` (notes) | 130 |
| `diagnoses.json` (diagnostics) | 115 |
| `physical_examinations.json` (examens) | 115 |

💡 Les brancher sur la page d'examen ferait gagner beaucoup de temps de saisie.

---

## 20. Plan d'action proposé

Les étapes sont dans l'ordre conseillé.

| Étape | Contenu | Résultat |
|---|---|---|
| **0. Tout de suite** | Copier `db.sqlite3` et `media/` sur un disque externe | Rien à perdre |
| **1. Base saine** | Installer les corrections de sécurité ; ajouter `manage.py`, `requirements.txt`, la migration manquante ; réparer les tests | Application réinstallable |
| **2. Bugs critiques** | Fait dans la version 2. Reste : valider SCORE2-OP | Dossiers et revenus fiables |
| **3. Bugs importants** | I1 à I19 : fait. Reste : limites sur les fichiers, actions en POST | Plus d'erreurs 500 connues |
| **4. Confort** | Français partout, accueil utile, allergies visibles, icônes locales, phrases toutes faites | Consultation plus rapide |
| **5. Téléphone** | Adapter les tableaux, rendre l'application installable (PWA) | Usage mobile sans réécriture |
| **6. Plus tard** | Statistiques, rappels de rendez-vous, API si une application Expo devient utile | Évolution |

**Décisions à prendre par le cabinet**

1. La secrétaire peut-elle créer des ordonnances et des certificats ? **Tranché : non (lot 1).**
2. Qui peut supprimer un patient ?
3. Quels jours et quelle durée pour les rendez-vous ?
4. Le montant saisi doit-il s'ajouter au paiement précédent ou le remplacer ?
5. L'application restera-t-elle sur le réseau du cabinet, ou sera-t-elle en ligne ?

---

## 21. Glossaire

| Terme | Sens |
|---|---|
| ATCD | Antécédents |
| DCI | Dénomination commune internationale d'un médicament |
| DFG (eGFR) | Débit de filtration glomérulaire, fonction des reins |
| HbA1c | Hémoglobine glyquée |
| IMC (BMI) | Indice de masse corporelle |
| SCORE2 | Estimation du risque cardiovasculaire à 10 ans |
| Template | Fichier d'un écran |
| Vue | Fonction Python qui prépare une page |
| Migration | Fichier qui met à jour la structure de la base |
| Middleware | Contrôle appliqué à chaque requête |
| CSRF | Protection contre l'envoi de formulaires piégés |
| PWA | Site installable comme une application |
| Erreur 500 | Panne du serveur sur une page |
