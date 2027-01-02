# Les deux chaînes

Deux chaînes font avancer Forge chaque jour, en parallèle. Chacune prend une
fonctionnalité de [CAP.md](../CAP.md) et la mène au bout, en mode direct :
une seule session conçoit, code, teste, pousse et fusionne. Personne ne la
relit.

| | la chaîne simulation | la chaîne ville | la feuille de route |
|---|---|---|---|
| **où** | le VPS | le PC | le VPS |
| **modèle** | Opus 5.6 pilote ; Sonnet 5.6 code, en sous-agent | Opus 5.6 seul | Opus 5.6 |
| **quand** | tous les jours, dès 6 h | tous les jours, dès 6 h, PC allumé | le dimanche |
| **quoi** | les fonctionnalités S : le monde (`jeu/`) | les fonctionnalités V : tout Unity (`3d/`), une de ville puis une de carte, d'interface ou de bataille | relit ce qui est livré, réécrit la suite et ses prompts |

Les modèles, l'heure et le rythme : [`atelier.toml`](../atelier.toml).

## Une journée

1. Le réveil passe toutes les dix minutes sur le VPS, toutes les heures sur le
   PC. Si la chaîne travaille déjà, il s'en va.
2. La chaîne reprend sa fonctionnalité en cours, ou prend la première « à
   faire » de sa lettre, et appelle sa session. Un appel dure quatre heures au
   plus ; coupé, il reprend où il en était.
3. La session livre par petites PR `direct/<clé>-…`. Son seul contrôle : elle
   joue les tests de ce qu'elle touche, puis la CI rapide (moins de cinq
   minutes) fusionne seule. La CI ne joue pas Unity : la chaîne ville joue ses
   tests elle-même et regarde ses captures.
4. Quand tout le « Fini quand » est vrai, sa dernière PR passe la ligne d'état
   à « livrée ». La chaîne s'arrête là pour la journée, et prend la suivante le
   lendemain.

## Quand ça coince

| ce qui arrive | ce que fait la chaîne |
|---|---|
| le quota manque | elle attend et réessaie au réveil suivant ; rien n'est perdu |
| le PC est éteint | la chaîne ville reprend sa session quand il se rallume |
| la CI est rouge | la session la lit, corrige et repousse |
| une question se pose | la session prend le choix réversible et le dit dans la PR ; l'irréversible, l'argent et les droits ne se font pas |
| trois jours sans une seule PR fusionnée | une issue `chaine-arretee` prévient le propriétaire, la chaîne passe à la suivante, et la mise à jour du dimanche réécrit la fonctionnalité. Fermer l'issue la relance |
| huit appels dans la journée sans finir | la suite attend le lendemain |
| la nuit est rouge (les preuves longues) | elle ne retient rien ; la mise à jour du dimanche en fait une fonctionnalité de réparation |

## Pour le propriétaire

- **Changer le cap** : modifier [CAP.md](../CAP.md), ou l'écrire sur une issue,
  que la mise à jour du dimanche lira.
- **Suivre** : l'issue « Feuille de route du … », chaque dimanche ; les PR
  fusionnées ; sur chaque machine, `python3 -m atelier etat`.
- **Jouer** : `pc\Jouer.cmd --carte` lance le build de la nuit.
- **Arrêter ou relancer les chaînes** : `pc\Disponibilite.cmd` ouvre une
  fenêtre, avec un bouton par chaîne, « Tout arrêter » et « Tout relancer ».
  Ailleurs, ce sont les variables GitHub `VPS_ACTIF` et `PC_ACTIF`. L'appel en
  cours finit le sien.

```bash
gh variable set VPS_ACTIF -R PLiagre/Forge --body non   # la simulation et la feuille
gh variable set PC_ACTIF  -R PLiagre/Forge --body non   # la ville, et le build de la nuit
```

## Installer

Sur le VPS, sous `hermes` : `~/Forge/atelier/vps.sh installer`. Une autre
chaîne, celle de Larsen, vit sur la même machine : elle garde sa ligne de
crontab et ses dossiers, et partage l'abonnement.

Sur le PC, rien : les runners de GitHub sont en service, et `chaine-pc.yml` les
réveille. `gh workflow run chaine-pc.yml -f sonde=true` vérifie que la chaîne
peut y travailler, sans rien changer.
