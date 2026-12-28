using System;
using System.Threading.Tasks;
using Forge.Pont;

namespace Forge.Montagne
{
    // Une lecture du monde tenue à jour : une à la fois, hors du fil d'affichage, relue quand son sujet change, quand un jour passe ou quand on la dit périmée, jamais plus souvent que
    // `entre`. Ce qu'on a lu reste montré pendant qu'on relit le même sujet ; d'un autre sujet, il s'efface aussitôt.
    public sealed class Relecture<T> where T : class
    {
        const float APRES_UN_ECHEC = 2; readonly string nom; readonly float entre; Task<Lecture<T>> vol; string parti; long partiAu; float prochaine; bool perime;

        // `nom` : ce qu'on lit, pour dire ce qui manque ; `entre` : les secondes qui séparent au moins deux lectures.
        public Relecture(string nom, float entre = .5f) { this.nom = nom; this.entre = entre; }

        public T Donnees { get; private set; } public string Absence { get; private set; } public string Sujet { get; private set; } public long Jour { get; private set; } = -1;
        public bool EnVol => vol != null;
        // Rien n'est en chemin, et ce qui se montre est de ce jour au moins.
        public bool AJour(long jour) => vol == null && !perime && Donnees != null && Absence == null && Jour >= jour;
        public void Perimer() { perime = true; prochaine = 0; }

        // À chaque image. `sujet` : ce qu'il faut lire, nul s'il n'y a rien ; `jour` : celui que le monde montre. Rend vrai quand ce qui se montre a changé.
        public bool Pas(string sujet, long jour, float t, Func<Lecture<T>> lire)
        {
            bool change = false;
            if (vol != null && vol.IsCompleted)
            {
                var fini = vol; vol = null; var l = fini.IsFaulted ? Lecture<T>.Absent(nom + " : " + fini.Exception.GetBaseException().Message) : fini.Result; if (!l.Presente) prochaine = Math.Max(prochaine, t + APRES_UN_ECHEC);
                if (parti == sujet) { Sujet = sujet; Absence = l.Absence; if (l.Presente) { Donnees = l.Donnees; Jour = partiAu; } change = true; }
            }
            if (Sujet != null && Sujet != sujet) { Donnees = null; Absence = null; Sujet = null; Jour = -1; change = true; }
            if (sujet == null || vol != null || t < prochaine || Sujet == sujet && Absence == null && !perime && Jour >= jour) return change;
            parti = sujet; partiAu = jour; perime = false; prochaine = t + entre; vol = Task.Run(lire); return change;
        }
    }
}
