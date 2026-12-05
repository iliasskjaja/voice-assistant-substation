# poste-vocal : assistant vocal pour poste électrique 60/22 kV

![tests](https://github.com/iliasskjaja/voice-assistant-substation/actions/workflows/tests.yml/badge.svg)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

Un opérateur de poste a les mains prises et les yeux sur un synoptique. Ici il pose la question à voix haute
("quelle est la charge du départ 3 ?", "y a-t-il un défaut actif ?") et l'assistant répond à voix haute, à partir des mesures
et de l'état des protections du poste. Français et anglais.

Je l'ai fait en 2e année d'ingénierie (électrique / automatique) pour relier trois choses vues en cours :
les réseaux électriques et les régimes de neutre (M232), les réseaux industriels (M234) et les protections
numériques (S5). Le projet est écrit en Python, le noyau n'a aucune dépendance externe.

## Ce que fait le projet

- **Simulateur de poste 60/22 kV** : un transformateur 25 MVA, un jeu de barres 22 kV, 5 départs MT avec profil de charge journalier, tension, fréquence, image thermique du transformateur.
- **Protections ANSI** : 50/51 (maximum de courant, courbe CEI standard inverse), 50N/51N (terre, temps défini), 27/59 (tension), 81 (fréquence), 49 (surcharge et température d'huile), 87B (différentielle jeu de barres) et 86 (verrouillage après blackout).
- **Régime de neutre** : neutre MT à la terre par résistance (42,3 Ω), le courant de défaut terre est limité à environ 300 A.
- **Compréhension des phrases** : détection d'intention par mots-clés pondérés, numéro de départ en chiffres ou en lettres ("départ quatre", "feeder two"), tolérance aux fautes de reconnaissance vocale.
- **Réponses** dans la langue de la question, avec lecture des vraies valeurs du simulateur.
- **Manoeuvres avec confirmation** : "ouvre le départ 3" demande "confirme" avant d'agir, la demande expire au bout de 30 s, et une question comme "le départ 2 est-il fermé ?" ne déclenche jamais une manoeuvre.
- **Voix** : entrée avec Vosk (hors ligne) ou SpeechRecognition, sortie avec pyttsx3 ou gTTS. Sans ces paquets, mode texte avec la même logique.
- **Dashboard web** léger (bibliothèque standard) avec tableau des départs, alarmes actives et champ de question.
- **5 scénarios de démo** rejouables en une commande.

## Installation et utilisation

```bash
git clone https://github.com/iliasskjaja/voice-assistant-substation.git
cd voice-assistant-substation
pip install -r requirements-dev.txt     # pytest, matplotlib, numpy (tests et figures)

python -m poste_vocal scenario defaut_phase_d2   # rejoue un scénario
python -m poste_vocal ecoute                     # boucle interactive en texte
python -m poste_vocal dashboard --port 8080      # dashboard http://127.0.0.1:8080

# avec la voix (paquets optionnels, voir requirements-voice.txt)
python -m poste_vocal ecoute --stt sr --tts pyttsx3
python -m poste_vocal ecoute --stt vosk --vosk-model chemin/vers/vosk-model-small-fr --tts pyttsx3
```

Scénarios : `service_normal`, `surcharge_d3`, `defaut_phase_d2`, `defaut_terre_d4`, `blackout_jdb`.

## Structure

```
poste_vocal/
  simulator.py   poste, départs, protections, défauts
  intents.py     normalisation, numéro de départ, intention
  assistant.py   dialogue, réponses FR/EN, confirmation des manoeuvres
  speech.py      STT/TTS optionnels + mode texte
  scenarios.py   scénarios de démo + enregistrement des courbes
  dashboard.py   serveur web local
  cli.py         ligne de commande
tests/           pytest (113 tests) + jeux de phrases étiquetées
scripts/make_figures.py   régénère toutes les figures ci-dessous
docs/            figures, transcript de démo, results.json
```

## Résultats

Tout ce qui suit sort de `python scripts/make_figures.py` (voir `docs/results.json` et `docs/demo_transcript.txt`).

### Défaut biphasé à 25 km sur le départ 2

Courant de défaut 985 A, au-dessus du seuil 51 (240 A) et sous le seuil 50 (1600 A) : le départ 2 déclenche sur la courbe temporisée.
Temps théorique CEI SI (TMS 0,2) : 0,98 s. Temps relevé dans la simulation : 1,0 s (pas de calcul de 0,1 s).

![défaut D2](docs/figures/defaut_phase_d2.png)

### Surcharge du départ 3

Charge multipliée par 2,2 : alarme 49 à 5,1 s (courant au-dessus de In = 160 A), déclenchement 51 à 17,4 s, soit environ 12 s après le début de la surcharge.

![surcharge D3](docs/figures/surcharge_d3.png)

### Défaut jeu de barres : blackout du poste

La différentielle 87B ouvre l'arrivée et les 5 départs, le relais 86 bloque le réenclenchement. L'assistant refuse de fermer le départ 1
tant que le poste n'est pas réarmé, puis l'accepte après réarmement et confirmation.

![blackout](docs/figures/blackout_jdb.png)

### Dashboard

Capture du dashboard pendant un défaut terre sur le départ 4 (51N déclenché, 299 A) :

![dashboard](docs/figures/dashboard.png)

### Exemple de dialogue (scénario `defaut_terre_d4`)

```
operateur: Y a-t-il un défaut actif ?
assistant: Oui, 1 défaut actif. protection 51N sur D4, défaut terre, 299 A.
operateur: What is the status of feeder four?
assistant: Feeder 4, Rural Ouled Teima, is open after a protection trip, 51N.
```

### Reconnaissance des intentions

Deux jeux de phrases dans `tests/` : 81 phrases utilisées pour régler les mots-clés (81/81) et 28 phrases écrites ensuite, plus libres,
sans retoucher le code pour les faire passer (25/28). Les 3 phrases ratées : "coupe le départ 3", "remets le départ 4 en service" et
"tu sais faire quoi". Aucune ne déclenche de manoeuvre. Pour les couvrir il faut ajouter des synonymes dans `intents.py`.

![intentions](docs/figures/intentions.png)

## Tests

```bash
python -m pytest -q      # 113 passed
```

Ils couvrent la courbe CEI (valeur de la norme à I/Is = 10), les temps de déclenchement 50, 51 et 51N, la surcharge, le blackout sur défaut jeu de barres et le verrouillage,
la reproductibilité de la simulation, les phrases étiquetées, la confirmation et l'expiration des manoeuvres, l'API du dashboard et la boucle
vocale avec des faux STT/TTS. Le workflow GitHub Actions (`.github/workflows/tests.yml`) les lance sur Python 3.10, 3.11 et 3.12.

## Hypothèses du modèle

- Puissance de court-circuit au jeu de barres 22 kV : 200 MVA. Câble MT : 0,35 Ω/km.
- Courant de défaut biphasé calculé avec la source et le câble en série ; défaut terre limité par la résistance de neutre.
- Réglages : Is(51) = 1,2 In, TMS 0,2, seuil 50 = 8 In, 51N = 60 A à 0,5 s.
- Image thermique du transformateur du premier ordre, constante de temps de 20 min.
- Les noms de départs et les charges sont des valeurs choisies pour le projet.

## Pistes

- Remplacer le simulateur par une lecture Modbus TCP ou CEI 61850 d'un vrai poste (lien avec M234).
- Ajouter la protection directionnelle 67N et le déclencheur-réenclencheur sur départ aérien.
- Commandes en arabe.

## Licence

MIT, voir [LICENSE](LICENSE).
