# Application Darija — Guide de démarrage

## Installation (une seule fois)

1. Assure-toi d'avoir **Python** installé.
   - Vérifie en tapant dans un terminal : `python --version`
   - Si Python n'est pas installé : https://www.python.org/downloads/

2. Installe Flask :
   ```
   pip install flask
   ```

## Lancer l'application

Double-clique sur `lancer.bat` OU dans un terminal :

```
cd chemin\vers\darija
python app.py
```

L'application affichera quelque chose comme :

```
==================================================
  Application Darija démarrée !
==================================================
  Ordinateur : http://localhost:5000
  Téléphone  : http://192.168.1.XX:5000
  (Ton téléphone doit être sur le même Wi-Fi)
==================================================
```

## Accès depuis le téléphone

1. Connecte ton téléphone au **même réseau Wi-Fi** que ton ordinateur
2. Ouvre le navigateur de ton téléphone
3. Tape l'adresse IP affichée (ex: `http://192.168.1.XX:5000`)
4. Tu peux ajouter un raccourci sur ton écran d'accueil depuis le navigateur

## Arrêter l'application

Appuie sur `Ctrl+C` dans le terminal.

## Données

Tous tes mots sont sauvegardés dans le fichier `words.json` à côté de `app.py`.
Tu peux le sauvegarder pour ne pas perdre tes mots.
