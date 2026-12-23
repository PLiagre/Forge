using System;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;

namespace Forge.Montagne
{
    // La saison de la cité suit la date du monde. Le service tient seul le temps : on relit son horloge, et le décor glisse d'une date
    // à l'autre à la vitesse qu'elle annonce, sans jamais sauter.
    public sealed class SaisonDeLaCite : MonoBehaviour
    {
        const float RELECTURE = 0.7f, RATTRAPAGE = 3; // secondes entre deux lectures ; secondes pour rejoindre une date lointaine
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(5);

        // Vrai quand une mesure ou une photographie pose elle-même sa saison : aucune cité ne suit alors la date.
        public static bool Suspendues { get; set; }

        public DateDuMonde? Date { get; private set; }    // la dernière date lue ; nulle avant la première
        public float Jour { get; private set; } = -1;     // le jour de l'année que montre le décor, avec sa fraction ; −1 avant la première
        public string Absence { get; private set; }
        public double Vitesse => vitesse;                 // les jours que le monde joue par seconde ; 0, le temps est suspendu

        int port; Ambiance ambiance; Task<Lecture<HorlogeLue>> lecture; float prochaine, lueA; double servi, vitesse, montre, pose = double.NaN;

        public void Suivre(int port, Ambiance ambiance) { this.port = port; this.ambiance = ambiance != null ? ambiance : throw new ArgumentNullException(nameof(ambiance)); }

        static double Compte(DateDuMonde d) => (double)d.Annee * Saison.JOURS + d.JourDeLAnnee;

        void Update()
        {
            if (ambiance == null || Suspendues) return;
            float ici = Time.realtimeSinceStartup;
            if (lecture == null && ici >= prochaine) { int p = port; lecture = Task.Run(() => { using (var client = new ClientHorloge(p, DELAI)) return client.Lire(); }); }
            if (lecture != null && lecture.IsCompleted)
            {
                var fini = lecture; lecture = null; prochaine = ici + RELECTURE; Absence = fini.IsFaulted ? "horloge : " + fini.Exception.GetBaseException().Message : fini.Result.Absence;
                if (Absence == null) { bool premiere = Date == null; Date = fini.Result.Donnees.Date; servi = Compte(fini.Result.Donnees.Date); vitesse = fini.Result.Donnees.JoursParSeconde; lueA = ici; if (premiere) montre = servi; }
            }
            if (Date == null) return; // pas de date, pas de saison devinée : le décor garde la sienne
            montre = Avancer(montre, servi, vitesse, ici - lueA, Time.unscaledDeltaTime);
            if (Math.Abs(montre - pose) < 0.02) return; pose = montre;
            Jour = (float)(montre % Saison.JOURS); ambiance.Appliquer(Saison.DuJour(Jour));
        }

        // Où en est le décor `duree` secondes plus tard : il vise la date servie, avancée de sa vitesse depuis sa lecture, d'un jour
        // au plus au-delà de ce qu'on a lu ; il s'en approche sans la dépasser, plus vite s'il en est loin.
        public static double Avancer(double montre, double servi, double vitesse, double depuis, double duree)
        {
            double vise = servi + Math.Min(vitesse * depuis, Math.Max(1, vitesse * RELECTURE)), ecart = vise - montre, pas = Math.Max(Math.Max(vitesse * 1.5, 1), Math.Abs(ecart) / RATTRAPAGE) * duree;
            return montre + Math.Max(-pas, Math.Min(pas, ecart));
        }
    }
}
