# Style Tailwind (essai : accueil et agenda)

**Pour utiliser l'application, rien à installer.** Le fichier lu par le navigateur, `static/css/app.css`, est déjà fabriqué.

Il faut le refabriquer seulement après avoir changé une classe dans une page passée à Tailwind, ou `tailwind/app.css`, ou `static/css/layout.css`. Changer une couleur dans `static/css/tokens.css` ne demande rien.

1. Téléchargez une seule fois `tailwindcss-windows-x64.exe` (version 4.3.5) sur https://github.com/tailwindlabs/tailwindcss/releases et placez-le dans ce dossier sous le nom `tailwindcss.exe`. Node.js n'est pas nécessaire.
2. Dans ce dossier `tailwind`, lancez :

```
tailwindcss.exe -i app.css -o ../static/css/app.css --minify
```

Le test `dashboard.test_design` échoue si `app.css` est en retard sur les pages.

## Passer une autre page à Tailwind

1. Ajouter la page dans les lignes `@source` de `app.css`.
2. Dans la page, sous le titre : `{% block page_styles %}{% include 'includes/tailwind_styles.html' %}{% endblock %}`.
3. Remplacer les classes de Bootstrap et de `pages.css`. Les boutons, panneaux, étiquettes et champs gardent leur nom.

Navigateur : Chrome ou Edge 111, Firefox 128, Safari 16.4, ou plus récent.
