# Décision backend — jalon 0.1

## Décision

Implémenter en premier un backend **Shaka Player embarqué dans `QWebEngineView`** et conserver un backend externe derrière la même interface comme solution de comparaison/diagnostic.

Statut : **candidat retenu, ClearKey non encore validé bout-en-bout sur Windows**.

## Éléments vérifiés

- Qt WebEngine est fondé sur Chromium et permet d'embarquer un moteur Web dans une interface Qt : <https://doc.qt.io/qt-6/qtwebengine-overview.html>
- PySide6 expose `QWebEngineView` sous forme de widget : <https://doc.qt.io/qtforpython-6/PySide6/QtWebEngineWidgets/QWebEngineView.html>
- Shaka documente `drm.clearKeys` comme une map KID → KEY en hex/base64 et force le CDM Clear Key : <https://shaka-player-demo.appspot.com/docs/api/tutorial-drm-config.html>
- Les request filters Shaka peuvent modifier les requêtes manifest/segments : <https://shaka-player-demo.appspot.com/docs/api/shaka.extern.html>
- Kodi inputstream.adaptive prend en charge DASH et HLS, mais reste un composant externe et ses formats/propriétés ClearKey évoluent : <https://github.com/xbmc/inputstream.adaptive>

## Pourquoi pas VLC/mpv comme backend DRM annoncé

Savoir ouvrir un MPD ou un HLS ne prouve pas que le lecteur sait initialiser le key system `org.w3.clearkey`, injecter plusieurs clés CENC et déchiffrer audio + vidéo. Aucun de ces lecteurs ne sera marqué compatible avant un test reproductible du pipeline complet.

## Risques à valider sur Windows

1. disponibilité réelle de `org.w3.clearkey` dans la version Chromium livrée avec PySide6 ;
2. codecs vidéo/audio réellement compilés et décodables ;
3. CORS lorsque des headers personnalisés déclenchent un preflight ;
4. possibilité d'appliquer User-Agent/Referer/Origin à toutes les requêtes utiles ;
5. composition fiable des overlays Qt au-dessus du widget vidéo ;
6. comportement live, seek range et retour au direct selon les manifests.

## Matrice d'acceptation

| Test | Manifest | DRM | Critère de réussite |
|---|---|---|---|
| 1 | HLS VOD/live | Aucun | image + son + pistes |
| 2 | DASH VOD/live | Aucun | image + son + pistes |
| 3 | DASH CENC | ClearKey, 1 clé | key system initialisé + image + son |
| 4 | DASH CENC | ClearKey, plusieurs clés | changement de pistes/périodes sans erreur de clé |
| 5 | DASH/HLS live | selon source | fenêtre DVR exacte, pause/seek/retour live |
| 6 | DASH/HLS | headers explicites | headers observés sur manifest et segments |

Le diagnostic doit distinguer parsing, téléchargement du MPD, correspondance KID, initialisation EME, déchiffrement et démarrage des pistes. Une réussite du parser seule ne valide jamais le DRM.
