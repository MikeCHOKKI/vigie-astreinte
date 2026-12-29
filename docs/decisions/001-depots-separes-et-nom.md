# Décision 001 : deux dépôts séparés, et le nom « Vigie »

**Statut** : Accepté  
**Date** : 2026-12-29  
**Décision** : Mike E.S. Chokki. Fiche rédigée avec l'aide de Claude (Anthropic).

## Contexte

Ce dépôt contenait une ébauche de chatbot Rasa, abandonnée avec son but. Il accueille désormais un agent
IA d'astreinte, qui enquête sur les pannes de NexusFlow, un ensemble de microservices déjà publié.

## Décision

- NexusFlow et Vigie restent dans **deux dépôts**. Vigie se branche sur NexusFlow de l'extérieur, par des
  interfaces standard : journaux, métriques et contrôles de santé.
- L'agent s'appelle **Vigie**, et son dépôt `vigie-astreinte`.

## Alternatives écartées

- **Tout fusionner** : cela mélangerait le système surveillé et l'outil qui le surveille.
- **Un dépôt nommé `vigie`** : environ 740 dépôts publics contiennent ce mot le 2026-12-29, dont des outils
  de supervision. Le projet serait difficile à retrouver.
- **« Main courante »** : plus original, mais le nom évoque un registre plutôt qu'une enquête.

## Conséquences

- NexusFlow reste utilisable sans Vigie.
- Une évolution qui touche les deux projets demande deux commits, un par dépôt.
- Le code Rasa sera retiré au démarrage du développement ; il reste dans l'historique Git.
