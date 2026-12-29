# Décision 002 : enquêter en lecture seule, réparer après validation humaine

**Statut** : Accepté  
**Date** : 2026-12-29  
**Décision** : Mike E.S. Chokki. Fiche rédigée avec l'aide de Claude (Anthropic).

## Contexte

Un modèle d'IA peut se tromper, ou suivre une fausse instruction glissée dans un journal. Or redémarrer un
service ou modifier sa configuration suppose de piloter Docker, ce qui revient à contrôler la machine.

## Décision

- **Enquête** : l'agent lit librement l'état des services, les journaux, les métriques et les changements
  récents. Ces contenus sont des données, jamais des instructions.
- **Réparation** : l'agent ne peut que proposer une action d'une courte liste fermée (redémarrer un service,
  revenir à la configuration précédente). Un humain valide chaque action.
- **Exécution** : un petit composant séparé est seul à accéder à Docker. Il refuse toute action absente de
  la liste ou non validée. Le verrou est dans le code, pas dans le prompt.
- **Données sensibles** : les adresses e-mail, mots de passe et jetons sont masqués avant l'envoi au modèle
  et avant l'enregistrement d'une enquête.
- **Rapport** : cause, preuves citées, niveau de confiance et action proposée. « Je ne sais pas » est une
  réponse admise.
- **Limites** : le nombre d'étapes, la durée et le coût de chaque enquête sont plafonnés.

## Alternatives écartées

- **Laisser l'agent réparer seul** : une erreur ou un journal piégé suffirait à casser le système.
- **Donner à l'agent un accès direct à Docker, encadré par le prompt** : une consigne se contourne, une
  permission absente non.

## Conséquences

- La réparation attend un humain, même quand la cause est évidente.
- Le composant d'exécution et le masquage sont des points de sécurité : ils sont testés en priorité.
- Une panne hors de la liste d'actions peut être expliquée, mais pas réparée par Vigie.
