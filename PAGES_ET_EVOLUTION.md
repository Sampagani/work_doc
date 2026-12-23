# Medical Soft : fonctionnalités page par page et évolution

Ce document liste les 40 écrans de l'application (une page regroupe voir, ajouter, modifier et supprimer quand il s'agit du même sujet). Pour chacun : ce qu'il fait aujourd'hui et ce qui l'amènerait au niveau d'un logiciel médical professionnel.

Le détail technique (champs, relations, règles) est dans [REFERENCE_MEDICAL_SOFT.md](REFERENCE_MEDICAL_SOFT.md).

## L'essentiel

- **Base solide :** le parcours complet existe déjà, de l'accueil du patient à la facture.
- **Fait, la sécurité du patient (lot 1) :** allergies en rouge sur chaque page du patient, ordonnance bloquée en cas d'allergie, prescription réservée au médecin, journal d'accès.
- **Fait, le quotidien (lot 2) :** accueil du jour selon le rôle, interface en français, recherche partout, réglages du cabinet, écrans pour téléphone.
- **Fait, le dossier structuré (lot 3) :** maladies et diagnostics codés, vaccins, ligne de temps, consultation verrouillée après la fin, ordonnances renouvelées en un clic.
- **Fait, les analyses et les scores (lot 4) :** résultats chiffrés et signalés, courbes, résultats à lire sur l'accueil, scores enregistrés.
- **Fait, l'agenda et la caisse (lot 5) :** agenda par médecin et par salle, paiements séparés avec reçu, caisse clôturée chaque jour, dépenses, relances, tâches.
- **Premier écart restant, des bases à charger :** interactions et nomenclature des médicaments ; SCORE2-OP reste désactivé.
- **Fait, les documents (lot 6) :** vrais PDF en A4 ou A5, en-tête, cachet et signature, certificats numérotés, modèles modifiables, carnet de confrères.
- **Mise en ligne :** le code est prêt (lot 7). Restent à faire au cabinet : créer la clé de sauvegarde, choisir le dossier hors du cabinet, et installer HTTPS avant tout accès extérieur.

## Les 7 lots

| Lot | Contenu | Évolutions | Pourquoi dans cet ordre |
|:-:|---|:-:|---|
| **1** ✅ | Sécurité du patient et droits d'accès (**programmé**) | 23 | Évite un accident ou une fuite |
| **2** ✅ | Accueil utile, français partout, défauts visibles (**programmé**) | 19 | Gain immédiat chaque jour |
| **3** ✅ | Dossier et consultation structurés (**programmé**) | 20 | Consultation plus rapide et plus complète |
| **4** ✅ | Analyses, alertes et scores (**programmé**, sauf SCORE2-OP ; deux bases restent à charger) | 21 | S'appuie sur les données du lot 3 |
| **5** ✅ | Agenda, caisse et gestion du cabinet (**programmé**) | 31 | Organisation et revenus fiables |
| **6** ✅ | Documents professionnels en PDF (**programmé** ; le QR code attend la mise en ligne) | 13 | Image du cabinet, traçabilité |
| **7** ✅ | Mise en ligne, sauvegardes, connexions externes (**programmé** ; à mettre en service avec `MISE_EN_LIGNE.md`) | 7 | Protège les données du cabinet |

Dans les tableaux, la colonne « Lot » renvoie à cette liste. La marque ✅ signale une fonction déjà programmée.

## 1. Accès et comptes

### Page 1. Accueil

`/`

**Aujourd'hui**

- Rendez-vous du jour, salle d'attente, consultations en cours, résultats à lire, impayés.
- Blocs affichés selon le rôle ; le comptable voit la recette et les impayés.
- Recette et consultations du jour et du mois, comparées au mois précédent à la même date (médecin et comptable).
- Tâches à faire aujourd'hui ou en retard.
- Un résultat reste affiché jusqu'à ce qu'un médecin le marque comme lu ; les valeurs critiques et les demandes urgentes passent en premier.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 2 ✅ | Vrai tableau de bord : rendez-vous du jour, salle d'attente, consultation en cours, impayés, résultats à lire |
| 2 ✅ | Contenu adapté au rôle : médecin, secrétaire, administrateur |
| 5 ✅ | Recette du jour et du mois, nombre de consultations, comparaison avec le mois précédent |

### Page 2. Connexion

`/accounts/login/`

**Aujourd'hui**

- Nom d'utilisateur et mot de passe.
- Blocage de 15 minutes après 5 échecs, déconnexion après 30 minutes sans activité.
- Changement de mot de passe par l'utilisateur. Pas de mot de passe oublié.
- Double authentification avec le téléphone, codes de secours, poste connu pendant 30 jours. L'administrateur peut la rendre obligatoire.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 1 ✅ | Blocage temporaire après plusieurs échecs |
| 1 ✅ | Déconnexion automatique après inactivité |
| 1 ✅ | Changement de mot de passe par l'utilisateur |
| 7 ✅ | Double authentification pour les médecins et les administrateurs |

### Page 3. Création de compte

`/accounts/signup/`

**Aujourd'hui**

- Réservée à l'administrateur.
- Rôles : médecin, remplaçant, infirmier, secrétaire, comptable.
- Le médecin ajoute ensuite, dans son profil, son numéro d'ordre, son cachet et sa signature. Lui seul peut changer ces images.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 1 ✅ | Rôles plus fins : médecin, remplaçant, infirmier, secrétaire, comptable |
| 6 ✅ | Pour un médecin : numéro d'ordre, cachet et signature, repris sur les documents |

### Page 4. Liste des comptes

`/accounts/profiles/`

**Aujourd'hui**

- Liste de l'équipe : dernière connexion, état, activation et désactivation.
- Lien vers chaque profil.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 1 ✅ | Activer ou désactiver un compte ici, sans passer par `/admin` |
| 1 ✅ | Dernière connexion et état du compte |

### Page 5. Profil : voir, modifier, supprimer

`/accounts/profile/<id>/ · edit/ · delete/`

**Aujourd'hui**

- Nom, contact, photo, spécialité, dernière connexion.
- Chacun modifie le sien ; l'administrateur modifie tous les profils.
- Suppression refusée si le médecin a des consultations ou des documents.
- Horaires, congés et durée de consultation de chaque médecin.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 1 ✅ | Protéger aussi la suppression depuis `/admin` |
| 5 ✅ | Horaires, jours de congé et durée de consultation propres à chaque médecin |


## 2. Patients

### Page 6. Liste des patients

`/medical/patients/`

**Aujourd'hui**

- Recherche par nom, téléphone, date de naissance ou numéro de dossier (`n°12`), 15 patients par page.
- Filtres et compteurs sur tous les patients : vus depuis 30 jours, non vus depuis 90 jours, en attente, nouveaux.
- Démarrer une consultation, mettre en attente, prendre rendez-vous.
- Liste d'attente : heure d'arrivée, temps d'attente et priorité ; les urgences passent en premier.
- Export Excel, réservé au médecin et noté dans le journal d'accès.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 2 ✅ | Filtres et compteurs calculés sur **tous** les patients |
| 2 ✅ | Recherche par date de naissance et numéro de dossier |
| 2 ✅ | Alerte si le patient existe déjà (même nom et même date de naissance) |
| 5 ✅ | File d'attente avec heure d'arrivée, temps d'attente, priorité et urgence |
| 5 ✅ | Export Excel, limité aux personnes autorisées |

### Page 7. Ajouter ou modifier un patient

`/medical/patients/add/ · <id>/edit/`

**Aujourd'hui**

- Identité, sexe, naissance, taille, téléphone, adresse.
- Photo par fichier ou webcam.
- Groupe sanguin, profession, tabac, contact d'urgence, médecin traitant.
- Assurance : organisme, numéro, taux de prise en charge.
- Allergies saisies dès la création du dossier.
- Onglet des antécédents en modification.
- Alerte avant d'enregistrer un patient qui existe déjà.
- Enregistrer, puis consulter ou mettre en attente.
- Consentements : texte à imprimer, décision datée, document signé, retrait possible.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 1 ✅ | Allergies en liste structurée : substance, réaction, gravité |
| 2 ✅ | Boutons « Enregistrer et consulter » et « Enregistrer et mettre en attente » |
| 3 ✅ | Groupe sanguin, profession, tabac, contact d'urgence, médecin traitant |
| 5 ✅ | Assurance : organisme, numéro, taux de prise en charge |
| 6 ✅ | Consentement du patient, daté et conservé |

### Page 8. Fiche patient

`/medical/patients/<id>/`

**Aujourd'hui**

- Bandeau des allergies et des maladies graves ; liste des allergies à compléter sur place.
- Cinq onglets : profil, antécédents, vaccins, consultations, analyses.
- Maladies suivies et traitement en cours, visibles dès l'ouverture.
- Dossier complet sur une ligne de temps, avec un filtre par type.
- Solde, assurance et tâches en cours ; accès direct aux factures.
- Archiver et restaurer le dossier.
- Saisie rapide des derniers résultats d'analyses.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 1 ✅ | Bandeau rouge permanent : allergies et maladies graves |
| 2 ✅ | Remplir l'onglet des consultations avec les vraies visites |
| 3 ✅ | Dossier complet sur une ligne de temps : visites, ordonnances, analyses, documents, rendez-vous |
| 3 ✅ | Liste des problèmes actifs et des traitements en cours |
| 5 ✅ | Solde du patient et lien vers ses factures |

### Page 9. Suppression d'un patient

`/medical/patients/<id>/delete/`

**Aujourd'hui**

- Réservée à l'administrateur, sur un dossier déjà archivé, en tapant le nom du patient.
- Efface tout le dossier, factures et fichiers compris, sans retour possible.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 1 ✅ | Remplacer la suppression par un **archivage** réversible |
| 1 ✅ | Suppression définitive réservée à l'administrateur, en tapant le nom du patient |

### Page 10. Antécédents

`/medical/patients/<id>/medical_history/ · add/ · edit/`

**Aujourd'hui**

- Six zones de texte : maladies graves, maladies, chirurgies, allergies (ancien texte), vaccins, famille.
- Maladies codées CIM-10, avec début (année, mois ou jour) et état.
- Carnet de vaccination ; les rappels des 30 prochains jours et en retard sont sur l'accueil.
- Mode de vie ; antécédents obstétricaux pour les patientes, à masquer dans les réglages du cabinet.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 3 ✅ | Maladies chroniques codées (CIM-10), avec date de début et état |
| 3 ✅ | Carnet de vaccination avec dates et rappels |
| 3 ✅ | Antécédents obstétricaux et mode de vie, si utile à la spécialité |

### Page 11. Rapport patient

`/medical/patient/<id>/report/`

**Aujourd'hui**

- Cinq onglets : consultations et actes, ordonnances, analyses, constantes, scores, avec des courbes.
- Page à part pour comparer deux visites, les différences en couleur.
- Résumé PDF du dossier, avec les parties choisies.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 4 ✅ | Courbes des analyses et des constantes dans le temps |
| 6 ✅ | Résumé PDF du dossier, à remettre à un confrère |
| 3 ✅ | Comparaison de deux visites côte à côte |


## 3. Consultation

### Page 12. Page de consultation

`/medical/consultation/<id>/`

**Aujourd'hui**

- Constantes : tension, température, pouls, poids, SpO2, glycémie, fréquence respiratoire, tour de taille, douleur ; IMC et graphiques. Valeurs impossibles refusées, valeurs anormales signalées.
- Antécédents, examen avec dictée vocale, actes, ECG, fichiers (PDF, JPEG, PNG, 10 Mo au plus).
- Suivi planifié au premier créneau libre.
- Fin de consultation avec facture automatique.
- Modèles par motif, 500 phrases toutes faites, diagnostics CIM-10.
- Brouillon gardé pendant la frappe.
- Consultation verrouillée après la fin ; une correction est ajoutée, datée et signée.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 1 ✅ | Allergies visibles en permanence |
| 1 ✅ | Contrôle des valeurs impossibles et couleur pour les valeurs anormales (seuils fixés par le médecin) |
| 1 ✅ | Fichiers limités aux PDF et images, avec une taille maximale |
| 3 ✅ | Constantes en plus : SpO2, glycémie, fréquence respiratoire, tour de taille, douleur |
| 3 ✅ | Brancher les 500 phrases toutes faites déjà présentes dans le projet |
| 3 ✅ | Diagnostic codé CIM-10, avec recherche |
| 3 ✅ | Modèles de consultation par motif (HTA, diabète, douleur thoracique…) |
| 3 ✅ | Enregistrement automatique du brouillon |
| 3 ✅ | Verrouillage après la fin ; toute correction est ajoutée, datée et signée |
| 4 ✅ | Interprétation d'ECG structurée : rythme, fréquence, axe, PR, QRS, QTc |

### Page 13. Historique des consultations

`/medical/consultation/<id>/history/`

**Aujourd'hui**

- Cinq visites par page, avec actes, analyses et ordonnances.
- Recherche par date, diagnostic ou médicament.
- Bouton « Reprendre » pour l'examen ou le traitement.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 3 ✅ | Recherche par date, diagnostic ou médicament |
| 3 ✅ | Bouton « Reprendre » pour copier l'examen ou le traitement précédent |


## 4. Rendez-vous

### Page 14. Agenda et liste

`/appointments/`

**Aujourd'hui**

- Calendrier par jour, semaine ou mois, par médecin ou par salle, heures sur 24 h. Les jours fermés sont masqués, sauf s'ils contiennent un rendez-vous.
- Liste des rendez-vous à venir, recherche par patient.
- Un rendez-vous se déplace à la souris ; un créneau gênant demande une confirmation.
- Changement de statut en un clic. « Arrivé » met le patient en salle d'attente.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 2 ✅ | Heures au format 24 h et jours affichés réglables |
| 1 ✅ | Changement de statut protégé (POST), pour éviter un clic accidentel |
| 5 ✅ | Agenda jour, semaine, mois, **par médecin et par salle** |
| 5 ✅ | Déplacer un rendez-vous à la souris |
| 5 ✅ | Statuts « confirmé », « arrivé », « en consultation » |

### Page 15. Ajouter, voir, modifier, supprimer un rendez-vous

`/appointments/add/ · <id>/ · <id>/edit/ · <id>/delete/`

**Aujourd'hui**

- Durée selon le motif, le médecin ou le cabinet.
- Créneaux libres proposés, et rendez-vous répétés.
- Avertissement en cas de chevauchement.
- Page « Rappels aux patients » (`/reminders/`) : les rendez-vous du lendemain, l'accord de chacun et l'état du rappel.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 5 ✅ | Médecin, motif et durée variable selon le type |
| 5 ✅ | Proposition des créneaux libres |
| 5 ✅ | Rendez-vous répétés pour le suivi chronique |
| 7 ✅ | Rappel par SMS ou WhatsApp, avec l'accord du patient |

### Page 16. Rendez-vous manqués

`/appointments/missed/`

**Aujourd'hui**

- Patients absents, délai écoulé, dernière visite, relances, taux d'absence par mois.
- Un rendez-vous oublié est marqué « manqué » à partir du lendemain, à l'ouverture de l'accueil ou de l'agenda (31 derniers jours).

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 5 ✅ | Bouton « Reprogrammer » et suivi des relances |
| 5 ✅ | Marquage automatique en « manqué » en fin de journée |
| 5 ✅ | Taux d'absence par mois |


## 5. Ordonnances

### Page 17. Nouvelle ordonnance

`/prescriptions/create/`

**Aujourd'hui**

- Recherche par nom ou DCI dès 2 lettres.
- Matin, midi, soir, coucher, avec total calculé ; forme, fréquence, durée, instructions.
- Modèles et favoris par maladie, créés à partir d'une ordonnance.
- Doublons refusés.
- Rappel du DFG quand la créatinine est connue.
- Interactions et contre-indications : la page dit « non vérifiées » tant qu'aucune base n'est chargée.
- Réservée au médecin et au remplaçant. Une allergie qui correspond bloque l'enregistrement jusqu'à confirmation.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 1 ✅ | **Allergies en rouge en haut de l'écran**, avec blocage à confirmer si le nom ou la DCI correspond |
| 1 ✅ | Création réservée au médecin ; la secrétaire peut seulement imprimer |
| 3 ✅ | Posologie claire : matin, midi, soir, coucher |
| 3 ✅ | Modèles et favoris par maladie |
| 4 (à compléter) | Alerte d'interactions et de contre-indications. Le contrôle est programmé, mais **aucune base n'est fournie** : il reste à charger une base officielle ou sous licence |
| 4 ✅ | Rappel de la fonction rénale (DFG) quand elle est connue |

### Page 18. Ordonnance spéciale (maladie chronique)

`/prescriptions/create/special/ · special/edit/<id>/`

**Aujourd'hui**

- Préremplie avec la dernière ordonnance spéciale.
- Renouvellement en un clic ; lignes modifiées, ajoutées et retirées en couleur.
- Date de fin de traitement ; alerte 15 jours avant sur l'accueil et la fiche patient.
- Ouvre la page d'impression après l'enregistrement.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 3 ✅ | Renouvellement en un clic, avec les changements mis en évidence |
| 3 ✅ | Date de fin de traitement et alerte avant l'échéance |

### Page 19. Liste, détail et annulation d'ordonnances

`/prescriptions/list/<id>/ · <id>/ · <id>/cancel/`

**Aujourd'hui**

- Toutes les ordonnances du patient, 20 par page, avec recherche et bouton « Refaire ».
- Annulation avec motif par l'auteur, ou par un administrateur qui est aussi médecin. L'ordonnance reste visible et ne s'imprime plus.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 1 ✅ | Annuler au lieu de supprimer, avec le motif |
| 3 ✅ | Toutes les ordonnances, avec recherche et bouton « Refaire » |

### Page 20. Impression de l'ordonnance

`/prescriptions/<id>/print/`

**Aujourd'hui**

- Aperçu, puis PDF en A4 ou A5, avec en-tête ou pour papier déjà imprimé.
- Cachet et signature du médecin, date et nom du patient au choix.
- Code de vérification ; QR code dès que l'adresse Internet de l'application est réglée.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 6 ✅ | En-tête, cachet et signature imprimés, sans papier préimprimé |
| 6 ✅ | Format A4 ou A5 au choix, et vrai PDF |
| 6 ✅ | QR code pour vérifier l'authenticité (exige une application en ligne) |


## 6. Analyses

### Page 21. Demande d'analyses

`/analyses/create/<id>/`

**Aujourd'hui**

- Cases à cocher par catégorie, analyses prioritaires en tête, avec recherche et bilans groupés.
- Mention « urgent » et précisions, imprimées.
- Imagerie : enregistrée et imprimée sur une demande à part.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 4 ✅ | Bilans groupés : lipidique, rénal, thyroïdien, préopératoire |
| 4 ✅ | Recherche, catégories et mention « urgent » |
| 4 ✅ | Demandes d'imagerie : écho, radio, scanner, IRM |

### Page 22. Liste, détail et suppression d'analyses

`/analyses/consultation/<id>/ · <id>/`

**Aujourd'hui**

- Demandes du patient avec leur statut : demandé, reçu en partie, reçu, lu.
- Résultats avec unité, valeurs normales et signalement en couleur ; documents du laboratoire.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 4 ✅ | Statuts : demandé, reçu, **lu par le médecin** |
| 4 ✅ | Liste des résultats en attente de lecture, sur l'accueil |
| 1 ✅ | Suppression réservée au médecin |

### Page 23. Saisie des résultats

`/analyses/<id>/update_results/`

**Aujourd'hui**

- Un champ par analyse, avec l'unité et les valeurs normales du patient. Un texte (« négatif ») reste possible.
- Une autre unité que celle du catalogue n'est pas comparée.
- PDF ou photo du compte rendu.
- Page « Résultats du laboratoire » (`/lab/`) : lecture des fichiers HL7 et FHIR. Au moindre doute sur le patient, une personne rattache.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 4 ✅ | Résultat en nombre, avec unité et bornes selon le sexe et l'âge |
| 4 ✅ | Signalement automatique : bas, normal, élevé, critique |
| 4 ✅ | Joindre le PDF du laboratoire |
| 7 ✅ | Import automatique depuis un laboratoire (HL7 ou FHIR), si le laboratoire le propose |

### Page 24. Impression des analyses

`/analyses/<id>/print/`

**Aujourd'hui**

- PDF en A4 ou A5, liste numérotée avec le nom français.
- En-tête et renseignements cliniques, repris de la consultation et modifiables.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 2 ✅ | Corriger « None » quand le nom anglais manque, et imprimer en français |
| 6 ✅ | En-tête et renseignements cliniques pour le laboratoire |


## 7. Lettres et certificats

### Page 25. Lettre d'orientation

`/orientations/letter/create/<id>/ · <id>/ · update/ · delete/ · print/`

**Aujourd'hui**

- Préremplie avec les antécédents, les allergies et le motif.
- S'imprime avec sa date.
- Destinataire choisi dans le carnet de confrères.
- Traitement, analyses et ECG joints au choix.
- Réponse du confrère : attendue, reçue, avec son courrier. Une page liste les réponses attendues.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 2 ✅ | Ajouter la date sur l'impression |
| 6 ✅ | Carnet de confrères : nom, spécialité, téléphone |
| 6 ✅ | Choix des éléments à joindre : traitement, analyses, ECG |
| 6 ✅ | Suivi de la réponse du confrère |

### Page 26. Certificat médical

`/orientations/certificate/create/<id>/ · <id>/ · update/ · cancel/ · print/`

**Aujourd'hui**

- Six modèles d'origine, dont l'arrêt de travail avec calcul des jours ; le médecin peut en ajouter et les modifier.
- Un numéro par an et par certificat. Une seconde impression porte la mention DUPLICATA.
- Une fois imprimé, il ne se modifie plus : il s'annule avec un motif.
- Le certificat de maladie chronique imprime la maladie et les traitements.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 2 ✅ | Corriger les fautes et le certificat de maladie chronique |
| 1 ✅ | Création réservée au médecin |
| 6 ✅ | Numéro unique et duplicata identifié |
| 6 ✅ | Éditeur de modèles, sans toucher au code |

### Page 27. Documents du patient

`/documents/patient/<id>/`

**Aujourd'hui**

- Lettres, certificats, ordonnances, demandes, fichiers et consentements dans une seule liste, avec filtre et recherche.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 6 ✅ | Un seul écran « Documents » : lettres, certificats, ordonnances, fichiers, avec filtre |


## 8. Risque cardiovasculaire

Tous ces calculs doivent être validés par un médecin avant usage. Un logiciel qui aide à décider d'un traitement peut aussi être soumis à la réglementation des dispositifs médicaux : à vérifier dans votre pays.

### Page 28. SCORE2

`/riskcalculation/score2/<id>/`

**Aujourd'hui**

- Risque à 10 ans, de 40 à 69 ans. Niveau et conseil.
- Résultat enregistré, avec courbe et simulation.
- Valeurs reprises du dossier, avec leur date ; la région de risque est choisie par le médecin.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 4 ✅ | Enregistrer chaque résultat dans le dossier, avec sa courbe |
| 4 ✅ | Remplir seul l'âge, la tension et le cholestérol connus |
| 4 ✅ | Simuler l'effet d'un arrêt du tabac ou d'une baisse de tension |

### Page 29. SCORE2-OP

`/riskcalculation/score2_op/<id>/`

**Aujourd'hui**

- **Désactivé** : les coefficients sont incohérents.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 4 | Remettre les coefficients de la [publication officielle](https://doi.org/10.1093/eurheartj/ehab312), les tester sur des cas connus, puis réactiver. **Non fait** : les coefficients n'ont pas pu être vérifiés à la source |

### Page 30. SCORE2-Diabetes

`/riskcalculation/score2_diabetes/<id>/`

**Aujourd'hui**

- Risque du patient diabétique, avec HbA1c et DFG.
- Résultat enregistré, avec courbe et simulation.
- Trois autres calculateurs : CHA₂DS₂-VASc, HAS-BLED et DFG, sources affichées.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 4 ✅ | Mêmes améliorations que SCORE2 |
| 4 ✅ | Autres scores de cardiologie : CHA₂DS₂-VASc, HAS-BLED, DFG CKD-EPI, avec la source affichée |


## 9. Facturation

### Page 31. Liste des factures

`/billing/`

**Aujourd'hui**

- Groupées par date, avec total, remise, payé et reste.
- Filtres par période, statut, médecin et patient ; export Excel des factures filtrées.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 2 ✅ | Écran entièrement en français |
| 5 ✅ | Filtres par période, statut et médecin |
| 5 ✅ | Export Excel pour le comptable |

### Page 32. Détail d'une facture

`/billing/<id>/`

**Aujourd'hui**

- Paiements séparés et additionnés : date, montant, mode, personne qui encaisse.
- Facture et reçu à imprimer, numérotés sans trou.
- Acte ajouté après la consultation ; remise et annulation avec auteur et motif.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 5 ✅ | **Paiements séparés** : date, montant, mode, encaissé par. Les montants s'additionnent |
| 5 ✅ | Reçu et facture à imprimer, avec numérotation continue |
| 5 ✅ | Actes ajoutés après la fin de la consultation |
| 5 ✅ | Toute annulation ou remise garde son auteur et son motif |

### Page 33. Factures d'un patient

`/billing/patient/<id>/`

**Aujourd'hui**

- Toutes les factures du patient, solde total, relevé de compte à imprimer.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 5 ✅ | Relevé de compte imprimable et solde total |

### Page 34. Impayés

`/billing/unpaid/`

**Aujourd'hui**

- Une fiche par patient, la dette la plus ancienne en premier.
- Total général, montants par ancienneté, relances.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 5 ✅ | Ancienneté de la dette, total général et suivi des relances |

### Page 35. Revenus

`/billing/revenue/`

**Aujourd'hui**

- Par jour, semaine et mois, en tableau et en graphique.
- Par médecin, par acte et par mode de paiement ; dépenses et bénéfice sur la période choisie.
- Caisse du jour avec clôture, tenue aussi par la secrétaire.
- Revenus visibles par le médecin et le comptable seulement.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 1 ✅ | Accès réservé au médecin et au comptable |
| 5 ✅ | Caisse du jour avec clôture |
| 5 ✅ | Dépenses et bénéfice |
| 5 ✅ | Revenus par médecin, par acte et par mode de paiement |


## 10. Messagerie

### Page 36. Boîte de réception, conversation, nouveau message

`/messaging/ · conversation/<id>/ · start/`

**Aujourd'hui**

- Conversations à deux, messages lus et non lus.
- Les nouveaux messages arrivent seuls, en quelques secondes.
- Un message peut renvoyer vers un patient.
- Page « Tâches » : quoi, pour qui, pour quand.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 5 ✅ | Arrivée des messages en direct |
| 5 ✅ | Lien vers un patient dans un message |
| 5 ✅ | Tâches : « rappeler ce patient », avec date et responsable |


## 11. Catalogues

### Page 37. Médicaments

`/dashboard/medicines/ · create/ · update/ · delete/`

**Aujourd'hui**

- Liste, ajout, modification, suppression.
- DCI, classe, dosage, prix, numéro d'enregistrement.
- Import CSV avec essai à blanc ; un médicament retiré du marché reste dans les anciennes ordonnances.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 2 ✅ | Corriger la page de suppression, qui affichait « Delete Medical Test » |
| 4 (à compléter) | Import et mise à jour depuis la nomenclature officielle de votre pays. L'import est programmé ; il reste à charger votre fichier |
| 4 ✅ | Statut « retiré du marché » au lieu d'une suppression |

### Page 38. Analyses

`/dashboard/medicaltests/ · create/ · update/ · delete/`

**Aujourd'hui**

- Ajout, modification et suppression.
- Unité, catégorie, bornes normales et critiques selon le sexe et l'âge.
- Bouton « Ajouter les analyses courantes », à vérifier avec les valeurs de votre laboratoire.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 2 ✅ | Ajouter la modification |
| 4 ✅ | Unité, bornes par sexe et âge, catégorie |

### Page 39. Actes médicaux

`/dashboard/medicalacts/ · create/ · update/ · delete/`

**Aujourd'hui**

- Nom, catégorie, durée, description et prix obligatoire.
- Tarif particulier par assurance, et historique des prix.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 5 ✅ | Durée, catégorie et tarif par assurance |
| 5 ✅ | Historique des changements de prix |


## 12. Administration

### Page 40. Administration Django

`/admin/`

**Aujourd'hui**

- Toutes les données brutes, pour l'administrateur.
- Journal d'accès et seuils des constantes.
- Outil technique, à éviter au quotidien.
- Page « Réglages du cabinet » (`/dashboard/settings/`), réservée à l'administrateur.
- Page « Sauvegardes » (`/system/backups/`) : état, clé, sauvegarde immédiate, test de restauration, téléchargement.

**Évolution proposée**

| Lot | Fonction |
|:-:|---|
| 1 ✅ | **Journal d'accès** : qui a ouvert, modifié ou imprimé quel dossier, et quand |
| 2 ✅ | Page « Réglages du cabinet » : nom, adresse, logo, horaires, jours fermés, durée des rendez-vous |
| 7 ✅ | Page « Sauvegardes » : dernière sauvegarde, bouton de sauvegarde, test de restauration |

## 13. Fonctions communes à toutes les pages

| Lot | Fonction |
|:-:|---|
| 1 ✅ | Actions sensibles en POST, et plus aucune donnée clinique écrite dans la console |
| 2 ✅ | Interface entièrement en français |
| 2 ✅ | Icônes et bibliothèques hébergées dans l'application, pour fonctionner sans Internet |
| 2 ✅ | Recherche de patient depuis n'importe quelle page |
| 2 ✅ | Présentation adaptée au téléphone et à la tablette |
| 7 ✅ | Sauvegarde automatique chaque jour, chiffrée, avec une copie hors du cabinet |
| 7 ✅ | PostgreSQL à la place de SQLite quand plusieurs postes écrivent en même temps |
| 7 ✅ | HTTPS, serveur de production et application installable (PWA) |

## 14. Ce que le code ne peut pas régler seul

| Sujet | Ce qu'il faut |
|---|---|
| Interactions entre médicaments | Une base officielle ou sous licence. Des règles inventées seraient dangereuses |
| Scores et seuils d'alerte | La validation écrite d'un médecin |
| Protection des données de santé | Vérifier la loi de votre pays avant toute mise en ligne |
| Factures et reçus | Faire vérifier par votre comptable les mentions obligatoires et les règles fiscales |
| Signature électronique | Vérifier sa valeur légale pour une ordonnance |
| Texte du consentement | Le faire valider selon la loi de votre pays |
| SMS et WhatsApp automatiques | Un compte chez un fournisseur payant, et l'accord du patient |
| Résultats du laboratoire | Un laboratoire qui envoie du HL7 ou du FHIR et rappelle notre numéro de demande |
| Accès depuis l'extérieur | Un nom de domaine, un poste serveur allumé et HTTPS, ou un VPN |

## 15. Décisions du cabinet

1. La secrétaire peut-elle créer une ordonnance ou un certificat ? **Appliqué : non.**
2. Qui voit les revenus ? **Appliqué : le médecin et le comptable.** Le remplaçant ne les voit pas.
3. Chaque médecin voit-il tous les patients ? *Proposition : oui, avec un journal d'accès.*
4. Combien de médecins et de postes utilisent l'application en même temps ?
5. L'application reste-t-elle au cabinet, ou sera-t-elle en ligne ?
