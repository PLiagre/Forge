#!/usr/bin/env bash
# Le réveil des chaînes du VPS.
#
#   atelier/vps.sh installer             poser les deux lignes de crontab (rejouable)
#   atelier/vps.sh simulation|feuille    un passage, appelé par la crontab
#
# Un autre projet a sa propre chaîne sur cette machine : ce script ne lit pas
# ~/.atelier/config, ne touche qu'aux lignes de crontab qui portent son nom, et
# range tout dans ~/.atelier/forge.
set -euo pipefail
ICI="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ETAT="$HOME/.atelier/forge"
# Le PATH de cron vaut /usr/bin:/bin ; pytest vit dans l'environnement Python.
export TZ=Europe/Paris
export PATH="$HOME/.atelier/venv/bin:$HOME/.local/bin:$PATH"
mkdir -p "$ETAT/verrous"

case "${1:-}" in
  installer)
    actuelle="$(crontab -l 2>/dev/null || true)"
    {
      printf '%s\n' "$actuelle" | grep -vF "$ICI/atelier/vps.sh" || true
      echo "*/10 * * * * $ICI/atelier/vps.sh simulation >> $ETAT/simulation.log 2>&1"
      echo "5-59/10 * * * 0,1 $ICI/atelier/vps.sh feuille >> $ETAT/feuille.log 2>&1"
    } | crontab -
    crontab -l
    ;;
  simulation|feuille)
    # La copie principale suit master : c'est le code qui tourne. Une main qui
    # l'a mise sur une autre branche suspend la chaîne.
    if [[ "$(git -C "$ICI" branch --show-current)" != "master" ]]; then
      echo "la copie principale n'est pas sur master : passage suspendu"
      exit 0
    fi
    flock -w 300 "$ETAT/verrous/pull.lock" git -C "$ICI" pull --quiet --ff-only || echo "master non rafraîchi"
    cd "$ICI"
    exec python3 -m atelier passer "$1"
    ;;
  *)
    echo "usage : vps.sh installer|simulation|feuille" >&2
    exit 2
    ;;
esac
