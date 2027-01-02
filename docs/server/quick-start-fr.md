---
title: Démarrage rapide du serveur
description: Lancer DashHub Server avec Docker, ouvrir l'éditeur et lier un PC.
order: 30
---

# Démarrage rapide du serveur

DashHub Server, c'est DashHub sur une machine qui reste allumée : un Raspberry Pi, un NAS ou un petit serveur Linux. Il garde tes pages, les affiche sur tes écrans, pilote le Cast et lance tes automatisations, même quand tous tes PC sont éteints.

Ce guide couvre l'installation à la maison. La référence complète, en anglais, est dans [How DashHub Server works](overview.md).

## 1. Lancer le serveur

Il te faut une machine Linux avec [Docker](https://docs.docker.com/engine/install/) sur ton réseau local. L'image tourne sur amd64 et arm64, donc un Raspberry Pi 4 ou 5 convient.

1. Récupère le fichier Compose :

    ```sh
    mkdir dashhub && cd dashhub
    curl -O https://raw.githubusercontent.com/alexistb2904/DashHub/main/deploy/docker/compose.yaml
    ```

2. Si tu vis ailleurs, change `TZ: Europe/Paris` dans `compose.yaml`. Les horaires et les automatisations suivent ce fuseau.
3. Lance le serveur et lis son journal :

    ```sh
    docker compose up -d
    docker compose logs dashhub
    ```

Pour construire l'image toi-même, suis [Build it yourself](quick-start.md#build-it-yourself), en anglais.

## 2. Ouvrir l'éditeur

Le journal affiche deux adresses et un code de configuration :

```
DashHub server is running.
  Version:          0.1.20
  Screens and Cast: http://192.168.1.20:8770/
  Editor:           https://192.168.1.20:8771/edit
  Root certificate (DashHub server CA) fingerprint, SHA-256: 5c9f2e…
  First time: open the editor and enter this setup code: FAM8-2W2N-4QAS
  (also saved in /data/server/setup-code.txt)
```

Ouvre l'adresse de l'éditeur depuis un appareil de ton réseau. La première fois, le navigateur signale le certificat, car c'est le serveur qui l'a signé lui-même. Dans les détails du certificat, choisis celui du haut de la chaîne, dont le nom commence par DashHub server CA, et vérifie que son empreinte SHA-256 est celle du journal. Continue ensuite.

Saisis le code de configuration et choisis un mot de passe admin de 10 caractères ou plus. L'éditeur s'ouvre dans la langue de ton navigateur.

## 3. Les trois premières étapes

Dans l'éditeur, Réglages, Serveur affiche trois étapes. Les deux premières se cochent toutes seules une fois faites, la troisième quand tu confirmes le fuseau.

1. **Lier un PC et copier ses pages.** Dans Réglages, Serveur, appuie sur Lier un PC, garde le rôle Éditeur proposé pour ce premier PC, puis Créer le lien. Copie le lien en entier. Sur le PC, ouvre DashHub, Réglages, Serveur lié, choisis Serveur DashHub, colle le lien et appuie sur Lier ce PC. Appuie ensuite sur Envoyer mes pages au serveur.
2. **Ajouter un écran.** Scanne le code QR ou ouvre l'adresse des écrans sur un téléphone, une tablette ou le navigateur d'une TV. Autorise-le ensuite dans Réglages, Appareils. Sur un serveur, un navigateur est proposé en affichage seul : choisis Affiche et commande pour qu'il appuie sur les boutons.
3. **Vérifier le fuseau horaire.** Le serveur affiche le fuseau qu'il utilise. Appuie sur C'est bon s'il est correct, sinon change `TZ` dans `compose.yaml` et relance `docker compose up -d`.

## Ce qui tourne où

Le serveur fait tout ce qui ne demande pas de session Windows ou macOS : pages, widgets, Cast, minuteurs, flux, son, Home Assistant, webhooks et automatisations.

Ce qui demande un bureau reste sur le PC lié qui sait le faire : touches média, volume, presse-papiers, notifications, Discord, Voicemeeter, Steam, veille et arrêt. Ces actions apparaissent dans la bibliothèque du serveur sous le nom du PC, par exemple « PC Bureau · Alimentation » pour l'éteindre, le redémarrer ou le mettre en veille. Quand ce PC est éteint, l'action échoue tout de suite et n'est jamais rejouée plus tard.

## Si quelque chose bloque

- **L'éditeur refuse de s'ouvrir.** Il ne s'ouvre que depuis un réseau privé ou Tailscale, et jamais à travers un reverse proxy. Utilise l'adresse du serveur sur ton réseau.
- **« Ce serveur ne répond pas à ce nom ».** Dans `compose.yaml`, active la ligne `DASHHUB_HOSTS` et ajoutes-y ce nom, puis relance `docker compose up -d`. Un simple redémarrage du conteneur ne relit pas ce fichier.
- **Un PC lié a perdu son lien** (réinstallation, certificat changé). Dans Réglages, Serveur, sur la ligne du PC, appuie sur Lier à nouveau et colle ce lien sur le PC. Il garde sa place, ses tuiles et ses droits.

Les données vivent dans le volume `dashhub-data` : réglages, pages, mot de passe admin, autorité de certification et PC liés. Sauvegarde ce volume pour tout garder.
