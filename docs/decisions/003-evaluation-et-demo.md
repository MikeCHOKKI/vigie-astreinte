# Décision 003 : évaluer à l'aveugle, et rejouer de vraies enquêtes en démo

**Statut** : Accepté  
**Date** : 2026-12-29  
**Décision** : Mike E.S. Chokki. Fiche rédigée avec l'aide de Claude (Anthropic).

## Contexte

Une démo réussie une fois ne prouve pas que l'agent est fiable. Et une démo publique en direct exposerait un
système fait pour être cassé, ainsi qu'une clé d'API facturée.

## Décision

- **Cinq pannes** : remboursement qui bloque les paiements, Redis indisponible, connexions PostgreSQL
  épuisées, mauvaise configuration du serveur d'e-mails, service de commandes très lent.
- **Deux cas de contrôle** : un système sain, et un journal contenant une fausse instruction.
- **À l'aveugle** : ni le déclencheur ni le nom de la panne n'apparaissent dans ce que l'agent peut lire.
- **Mesures** : cause trouvée, preuves, action proposée, durée et coût, sur plusieurs essais par cas. Les
  résultats sont publiés tels quels, échecs compris.
- **Démo en ligne** : de vraies enquêtes enregistrées, signalées comme telles. La version en direct se lance
  sur une machine locale avec Docker.
- **Ordre de réalisation** : le remboursement bloqué d'abord, de la panne à la page web, puis les autres.

## Alternatives écartées

- **Démo en direct ouverte à tous** : coût et risque d'abus, sans bénéfice suffisant pour un portfolio.
- **Construire les cinq pannes en parallèle** : rien de montrable avant la fin.

## Conséquences

- Le déclenchement des pannes doit être séparé des sources lues par l'agent.
- Un visiteur en ligne ne provoque pas une vraie panne : la page doit le dire clairement.
- Les enregistrements ne contiennent ni secret ni donnée personnelle.
