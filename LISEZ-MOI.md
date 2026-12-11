# SIRAMINA — Site de vente en ligne

Vitrine + commande en ligne + espace admin pour SIRAMINA (costumes africains, prêt-à-porter, habillement de classe).

## Lancer le site sur votre ordinateur

Il faut seulement **Python 3** (déjà installé sur Mac ; sur Windows : python.org).

- **Mac** : double-cliquez sur `demarrer.command`
- **Windows** : double-cliquez sur `demarrer.bat`
- ou dans un terminal : `python3 server.py`

Ensuite :
- Site client : http://localhost:8000
- Espace admin : http://localhost:8000/admin

Au **premier lancement**, un mot de passe admin est créé et écrit dans `data/MOT_DE_PASSE_ADMIN.txt`.
Connectez-vous, changez-le dans **Réglages**, puis supprimez ce fichier.
(Vous pouvez aussi choisir le mot de passe : `SIRAMINA_ADMIN_PASSWORD=monmotdepasse python3 server.py`.)

## Ce que fait le site

**Pour le client (parcours simple, sans compte) :**
1. Il parcourt la vitrine (photos + vidéos), filtre par catégorie et Homme/Femme/Enfant.
2. Il choisit sa **taille standard** ou **sur mesure** (formulaire de mesures, ou « je donnerai mes mesures plus tard »).
3. Il donne son nom, son numéro WhatsApp et l'adresse de livraison.
4. Il choisit le paiement : **Wave, Orange Money, paiement à la livraison** (Sénégal), **Western Union / Ria / MoneyGram, virement/carte** (diaspora).
5. Il reçoit un **numéro de commande** et un bouton pour **envoyer la commande sur WhatsApp** en un clic.
6. Il peut **suivre sa commande** avec son numéro + son téléphone.

Pour la diaspora : prix affichés en **FCFA, € ou $**, frais de livraison par zone (Europe, Amérique, Afrique…), et seuls les moyens de paiement possibles depuis l'étranger sont proposés.
Un bouton WhatsApp « Besoin d'aide ? » est présent sur toutes les pages.

**Pour SIRAMINA (admin, utilisable depuis un téléphone) :**
- **Articles** : ajouter / modifier / masquer un article, envoyer des **photos et vidéos** depuis le téléphone, choisir la photo principale, marquer en « coup de cœur » (mis en avant sur l'accueil).
- **Commandes** : voir chaque commande (mesures comprises), changer le statut (Nouvelle → Confirmée → En confection → Prête → Expédiée → Livrée), écrire au client sur WhatsApp avec un message déjà prêt, notes internes. Alerte quand une nouvelle commande arrive.
- **Réglages** : textes d'accueil, catégories, numéros WhatsApp, réseaux sociaux, frais et délais de livraison, instructions de paiement, taux €/$.

Six articles de démonstration sont créés au départ : modifiez-les (ajoutez vos photos) ou supprimez-les.

## Mettre le site en ligne

Le serveur n'a besoin que de Python 3 (aucune dépendance). Il fonctionne sur tout hébergement qui lance Python :
un VPS (OVH, Hostinger, DigitalOcean…), Render, Railway, PythonAnywhere, etc.

- Commande de démarrage : `python3 server.py` (le port se règle avec la variable `PORT`).
- Les dossiers `data/` (base de données) et `uploads/` (photos/vidéos) doivent être sur un **disque permanent** et **sauvegardés** régulièrement.
- Activez le **HTTPS** (certificat gratuit Let's Encrypt, ou automatique chez Render/Railway) et un nom de domaine (ex. siramina.com / siramina.sn).

## Fichiers

| Fichier | Rôle |
|---|---|
| `server.py` | Serveur : API, base de données SQLite, envois de fichiers, sécurité admin |
| `public/index.html`, `public/js/app.js` | Site client |
| `public/admin.html` | Espace admin |
| `public/css/style.css` | Design noir & bronze |
| `data/` | Base de données (commandes, articles, réglages) |
| `uploads/` | Photos et vidéos envoyées |
