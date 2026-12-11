# SIRAMINA — Site de vente en ligne

Vitrine + commande en ligne + espace admin pour SIRAMINA (costumes africains, prêt-à-porter, habillement de classe).

## Mettre le site en ligne sur Vercel (à faire une seule fois)

1. **Importer le projet** : sur [vercel.com/new](https://vercel.com/new), choisissez le dépôt GitHub `siramina`, laissez « Framework Preset : Other » et cliquez **Deploy**.
2. **Base de données** : dans le projet → onglet **Storage** → **Create Database** → **Neon** (Postgres, offre gratuite) → **Connect** au projet.
   Cela ajoute automatiquement la variable `DATABASE_URL`.
3. **Photos et vidéos** : onglet **Storage** → **Create** → **Blob** → accès **Public** → **Connect** au projet.
   Cela ajoute automatiquement la variable `BLOB_READ_WRITE_TOKEN`.
4. **Mot de passe admin** : **Settings** → **Environment Variables** → ajoutez
   `SIRAMINA_ADMIN_PASSWORD` = le mot de passe de votre choix (8 caractères minimum).
5. **Redéployer** : onglet **Deployments** → sur le dernier déploiement, menu **⋯** → **Redeploy**.

C'est fini : le site est sur `https://<votre-projet>.vercel.app`, l'admin sur `/admin`.
Ensuite, chaque modification envoyée sur GitHub est mise en ligne automatiquement.

Le mot de passe admin n'est lu qu'au tout premier démarrage. Pour le changer ensuite, utilisez **Admin → Réglages**.
Pour un nom de domaine (ex. siramina.com) : **Settings → Domains**.

## Lancer le site sur votre ordinateur (facultatif)

Il faut seulement **Python 3**. Double-cliquez sur `demarrer.command` (Mac) ou `demarrer.bat` (Windows), ou lancez `python3 server.py`.
Site : http://localhost:8000 — admin : http://localhost:8000/admin.
En local, la base est dans `data/` et les fichiers dans `uploads/` ; le mot de passe initial est écrit dans `data/MOT_DE_PASSE_ADMIN.txt`.

## Ce que fait le site

**Pour le client (parcours simple, sans compte) :**
1. Il parcourt la vitrine (photos + vidéos), filtre par catégorie et Homme/Femme/Enfant.
2. Il choisit sa **taille standard** ou **sur mesure** (formulaire de mesures, ou « je donnerai mes mesures plus tard »).
3. Il donne son nom, son numéro WhatsApp et l'adresse de livraison.
4. Il choisit le paiement : **Wave, Orange Money, paiement à la livraison** (Sénégal), **Western Union / Ria / MoneyGram, virement/carte** (diaspora).
5. Il reçoit un **numéro de commande** et un bouton pour **envoyer la commande sur WhatsApp** en un clic.
6. Il peut **suivre sa commande** avec son numéro + son téléphone.

Pour la diaspora : prix affichés en **FCFA, € ou $**, frais de livraison par zone, et seuls les moyens de paiement possibles depuis l'étranger sont proposés.

**Pour SIRAMINA (admin, utilisable depuis un téléphone) :**
- **Articles** : ajouter / modifier / masquer un article, envoyer des **photos et vidéos** depuis le téléphone (jusqu'à 500 Mo par fichier en ligne), choisir la photo principale, « coup de cœur ».
- **Commandes** : chaque commande avec les mesures, statut (Nouvelle → Confirmée → En confection → Prête → Expédiée → Livrée), message WhatsApp prêt pour le client, notes internes.
- **Réglages** : textes, catégories, numéros, réseaux sociaux, frais de livraison, instructions de paiement, taux €/$, mot de passe.

Six articles de démonstration sont créés au départ : modifiez-les (ajoutez vos photos) ou supprimez-les.

## Fichiers

| Fichier | Rôle |
|---|---|
| `api/index.py` | API (commandes, articles, admin) — fonction Vercel, Python sans dépendance |
| `vercel.json` | Configuration Vercel |
| `server.py` | Lancement local |
| `public/` | Site client (`index.html`, `js/app.js`), admin (`admin.html`), design (`css/style.css`) |
