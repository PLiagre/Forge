using System;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;

namespace Forge.Bataille
{
    // Le temps de la bataille : il joue le film que le monde a rendu, et demande la suite au dernier moment, pour qu'un ordre donné s'applique aussitôt que possible. Il ne calcule rien : quand la suite
    // tarde, le film attend.
    public sealed class Meneur
    {
        public static readonly float[] VITESSES = { 1, 2, 4, 8 }; public const float ORDINAIRE = 2; const float AU_MOINS = 0.22f, AU_PLUS = 1.6f, REPIT = 1.5f; // en secondes réelles : l'avance qu'on prend sur la fin du film ; avant de redemander ce que le service a refusé
        readonly Func<int, Lecture<BatailleLue>> jouer; readonly Func<double, double> montrer; readonly Film film; Task<Lecture<BatailleLue>> vol; double partie; float dure = 0.25f, vitesse = ORDINAIRE; double muetJusque;

        public BatailleLue Lue { get; private set; }           // la dernière réponse : l'état, les ordres et l'issue du moment
        public string Absence { get; private set; }            // pourquoi le monde ne répond pas ; nul, il répond
        public bool EnPause { get; private set; } = true;
        public float Vitesse { get => vitesse; set { vitesse = Mathf.Clamp(value, VITESSES[0], VITESSES[^1]); } }
        public bool EnVol => vol != null;
        // Tout a été joué et montré : l'issue se dit.
        public bool Finie => Lue.Etat == BatailleLue.FINIE && film.Temps >= film.Fin;
        public bool Attend => !EnPause && !Finie && film.Temps >= film.Fin; // le film attend le monde

        // `jouer` : tant de pas de plus, et ce qu'ils ont donné, hors du fil principal ; `montrer` : avance les armées de tant de secondes de bataille, et rend ce que le film en avait.
        public Meneur(BatailleLue bataille, Film film, Func<int, Lecture<BatailleLue>> jouer, Func<double, double> montrer) { Lue = bataille; this.film = film; this.jouer = jouer; this.montrer = montrer; }

        public void Basculer() => EnPause = !EnPause;
        public void Arreter() => EnPause = true;
        public void Reprendre() => EnPause = false;
        public void Accelerer() { if (EnPause) { Reprendre(); return; } int i = Array.FindIndex(VITESSES, v => v > vitesse); if (i >= 0) vitesse = VITESSES[i]; }
        public void Ralentir() { int i = Array.FindLastIndex(VITESSES, v => v < vitesse); if (i >= 0) vitesse = VITESSES[i]; }

        // À chaque image, `duree` secondes réelles plus tard.
        public void Pas(float duree, double maintenant)
        {
            Ramasser(maintenant); if (!EnPause) montrer(Math.Min(duree, 0.1f) * vitesse); else montrer(0);
            if (vol != null || EnPause || Lue.Etat != BatailleLue.EN_COURS || maintenant < muetJusque) return; float reste = (float)(film.Fin - film.Temps) / vitesse, avance = Mathf.Clamp(dure * 1.5f + 0.1f, AU_MOINS, AU_PLUS); if (reste > avance) return;
            int pas = Mathf.Clamp(Mathf.CeilToInt(avance * vitesse / film.PasS), 1, 4); partie = maintenant; vol = Task.Run(() => jouer(pas));
        }
        void Ramasser(double maintenant)
        {
            if (vol == null || !vol.IsCompleted) return; var fini = vol; vol = null; dure = Mathf.Lerp(dure, (float)(maintenant - partie), 0.35f); Lecture<BatailleLue> lu = fini.IsFaulted ? null : fini.Result;
            if (lu == null || !lu.Presente) { Absence = fini.IsFaulted ? fini.Exception.GetBaseException().Message : lu.Absence; muetJusque = maintenant + REPIT; return; } Absence = null; Recevoir(lu.Donnees);
        }
        // Le monde a joué : ses pas neufs vont au film, le reste dit où en est la bataille.
        public void Recevoir(BatailleLue suite) { film.Ajouter(suite.Deroulement, suite.Issue, suite.Ordres); Lue = suite; }
    }
}
