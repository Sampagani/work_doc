# Le style de l'application (Tailwind)

**Pour utiliser l'application, rien à installer.** Le fichier lu par le navigateur, `static/css/app.css`, est déjà fabriqué. Ne le modifiez pas à la main.

| Fichier | Contenu |
|---|---|
| `static/css/tokens.css` | Couleurs, police, arrondis. Changer une couleur ici suffit, sans rien refabriquer |
| `tailwind/app.css` | Réglages de Tailwind et texte simple |
| `tailwind/layout.css` | Page, menu, connexion |
| `tailwind/components.css` | Boutons, champs, panneaux, tableaux, fenêtres |
| `tailwind/pages.css` | Ce qui ne sert qu'à une seule page |
| `static/css/document.css`, `invoice.css` | Feuilles imprimées, à part |

## Refabriquer app.css

Seulement après avoir changé un fichier du dossier `tailwind`, ou ajouté une nouvelle classe dans une page.

1. Téléchargez une seule fois `tailwindcss-windows-x64.exe` (version 4.3.5) sur https://github.com/tailwindlabs/tailwindcss/releases et placez-le dans ce dossier sous le nom `tailwindcss.exe`. Node.js n'est pas nécessaire.
2. Dans ce dossier `tailwind`, lancez :

```
tailwindcss.exe -i app.css -o ../static/css/app.css --minify
```

Le test `dashboard.test_design` échoue si une page utilise une classe absente de `app.css`.

## Dans une page

- D'abord les éléments communs : `view`, `panel`, `btn btn-primary`, `form-control`, `pill`, `table responsive-table`.
- Puis les classes de Tailwind pour la disposition : `grid grid-cols-12 gap-4`, `md:col-span-6`, `mt-4`. Attention, `4` vaut 1 rem.
- Onglets, menus de boutons et croix des messages : `static/js/ui.js`. Fenêtres : `static/js/windows.js`.

Navigateur : Chrome ou Edge 111, Firefox 128, Safari 16.4, ou plus récent.
