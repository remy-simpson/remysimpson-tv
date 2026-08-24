# remysimpson TV — Simple Player

Application Windows simple pour ouvrir une playlist M3U locale/distante, choisir une catégorie et lire une chaîne avec Shaka Player intégré dans Qt WebEngine.

## État réel

- ✅ Parser M3U tolérant, entrée isolée comprise
- ✅ KODIPROP rattaché uniquement à sa chaîne
- ✅ User-Agent/Referer/Origin explicites
- ✅ ClearKey HEX et JWK Base64URL, multi-clé
- ✅ `ClearKeyConfig` normalisé et adaptateur Shaka
- ✅ Abstraction `PlaybackBackend`
- ✅ Tests sans réseau ni contenu réel
- ✅ GUI PySide6 avec catégories, chaînes, vidéo et logs
- ✅ Playlist locale, URL distante et test d'une entrée M3U collée
- ✅ Backend Shaka/Qt WebEngine intégré
- ⏳ EPG et SQLite
- ❌ ClearKey bout-en-bout non déclaré compatible avant un test vidéo+audio autorisé

## Choix de backend (provisoire et falsifiable)

Le candidat intégré est **Shaka Player dans Qt WebEngine (Chromium/EME/MSE)**. Shaka prend en charge DASH/HLS, une map `drm.clearKeys` multi-clé, des filtres réseau (manifestes et segments), les pistes et les timelines live. Qt WebEngine garde la vidéo dans la fenêtre PySide6.

Ce choix doit encore passer une matrice sur Windows : HLS clair, DASH clair, puis DASH+CENC ClearKey avec image **et** son. Les codecs disponibles dépendent du build Qt/Chromium. Tant que cette matrice n'est pas verte, l'application affiche « backend non validé » pour ClearKey.

Fallback prévu : Kodi + inputstream.adaptive lancé comme processus externe et piloté par l'application, uniquement lorsque son installation/capacité est vérifiée. VLC/mpv ne sont pas retenus comme preuve de support DRM : leur simple capacité DASH ne valide pas EME/ClearKey.

## Lancer simplement

```bat
py remysimpson_tv.py
```

Double-cliquer sur `remysimpson_tv.pyw` lance l'application sans console.

## Construire l'EXE

```bat
py build_exe.py
```

L'exécutable sera créé dans `dist/remysimpson-tv.exe`. Google Chrome doit rester installé car il fournit le moteur vidéo ClearKey validé.

## Lancer les tests du cœur

```bat
cd remysimpson-tv-pc
py -3.12 -m unittest discover -s tests -v
```

Le fichier `run.bat` historique reste présent uniquement pour compatibilité ; il n'est plus nécessaire.

## Règle de sécurité

Les clés ne doivent jamais entrer dans les logs. Les diagnostics ne montrent que le format, le nombre de clés et les étapes réussies/échouées. Les paramètres `username`, `password`, `token`, `key`, `authorization` et `license_key` sont masqués dans les URL journalisées.

## Prochaine étape

Créer un backend Shaka minimal avec un pont Qt WebChannel et un écran de diagnostic, puis exécuter la matrice de validation sur Windows avant de construire l'interface TV complète.
