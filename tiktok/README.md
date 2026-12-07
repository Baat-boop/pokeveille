# Le Dernier Habitant (série TikTok automatique, 0 €)

Chaque jour à 17h07 (heure de Paris en hiver), GitHub Actions fabrique l'épisode du jour et l'envoie sur **Discord** avec sa légende. Tu n'as plus qu'à le publier.

**Ce que tu fais (≈ 1 min par jour)**
1. Dans Discord, ouvre le message « Épisode du jour », appuie sur la vidéo et enregistre-la.
2. Dans TikTok, appuie sur **+**, choisis la vidéo, colle la légende et ajoute un son d'ambiance tendance à volume bas (1 à 5 %).
3. Dans **Plus d'options**, active **« Contenu généré par IA »**, puis publie entre 18h et 20h.

- Épisode 1 = 7 décembre 2026 (date dans `debut.txt` : change-la pour décaler toute la saison).
- Refaire un épisode à la main : **Actions** → « Épisode TikTok du jour » → **Run workflow** → numéro.
- Autre salon Discord : ajouter le secret `TIKTOK_DISCORD_WEBHOOK_URL` (sinon le webhook de PokéVeille est utilisé).
- L'histoire est dans `saison1.txt` (une ligne = une phrase). Tester en local :
  `python tiktok/render.py 1 --voice fr_FR-tom-medium.onnx`

Outils gratuits utilisés : voix Piper (libre), Pillow + numpy (images et musique générées), ffmpeg (montage).
