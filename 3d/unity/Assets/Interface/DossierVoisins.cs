using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface
{
    public sealed class DossierVoisins : MonoBehaviour
    {
        Feuillet feuillet;
        LectureDossier gestes, maisons;
        NomsDesTerres noms;
        double prochaine;
        public string TexteAffiche { get; private set; }
        public void Initialiser(Transform toile, Transform barre, int port, float x)
        {
            gestes = LectureDossier.Locale(port); maisons = LectureDossier.Locale(port); noms = NomsDesTerres.Local(port);
            feuillet = gameObject.AddComponent<Feuillet>(); feuillet.Initialiser(toile, "Les autres maisons");
            EmblemeCommande.Icone(barre, "Autres maisons", x, () =>
            {
                if (feuillet.Ouvert) feuillet.Fermer(); else feuillet.Ouvrir();
            }, "Les autres maisons : ouvre ou ferme le journal de leurs ordres.");
        }
        void Ecrire(string texte) { TexteAffiche = texte; feuillet.Ecrire(texte); }
        void LateUpdate()
        {
            if (feuillet == null || !feuillet.Ouvert) return;
            double maintenant = Time.realtimeSinceStartupAsDouble;
            if (!gestes.EnCours && !maisons.EnCours && maintenant >= prochaine)
            {
                prochaine = maintenant + 2;
                _ = gestes.Actualiser("/ia"); _ = maisons.Actualiser("/maisons");
            }
            try
            {
                if (gestes.Erreur != null || maisons.Erreur != null) throw new ArgumentException(gestes.Erreur ?? maisons.Erreur);
                if (gestes.Document == null || maisons.Document == null) { Ecrire("Lecture des autres maisons…"); return; }
                Ecrire(Decrire(gestes.Document, maisons.Document, (c, r) => DossierMaison.NomDuLieu(noms, c, r, maintenant)));
            }
            catch (Exception e)
            {
                Ecrire(e.Message.Contains("ia désactivée") ? "Les autres maisons ne sont pas actives dans cette partie." : Indisponible(e.Message));
            }
        }
        static Dictionary<string, object> Objet(object brut) => brut as Dictionary<string, object>
            ?? throw new ArgumentException("Objet du journal absent");
        static string Masse(Dictionary<string, object> donnees, string cle) => TexteDuMonde.Masse(DocumentDuMonde.Nombre(donnees, cle));
        public static string Indisponible(string raison) => "Journal indisponible : " + TexteDuMonde.Absence(raison);
        public static string Decrire(DocumentDuMonde document, DocumentDuMonde registre, Func<long, string> nomDuBourg)
        {
            if (nomDuBourg == null) throw new ArgumentNullException(nameof(nomDuBourg));
            return Decrire(document, registre, (c, r) => r == 0 ? nomDuBourg(c) : throw new ArgumentException("Nom du lieu non fourni"));
        }
        // `nomDuLieu(terre, rang)` : le rang 0 est le bourg, les rangs ≥ 1 ses lieux.
        public static string Decrire(DocumentDuMonde document, DocumentDuMonde registre, Func<long, long, string> nomDuLieu)
        {
            if (nomDuLieu == null) throw new ArgumentNullException(nameof(nomDuLieu));
            if (document.Annee == null) throw new ArgumentException("Date non transmise");
            var liste = DocumentDuMonde.Tableau(registre.Champs, "maisons");
            if (liste.Count == 0 || liste.Count != DocumentDuMonde.Entier(registre.Champs, "nombre"))
                throw new ArgumentException("Registre des maisons incomplet");
            var noms = liste.Select(Objet).ToDictionary(m => DocumentDuMonde.Texte(m, "id"),
                m => DocumentDuMonde.Valeur(m, "nom") as string ?? "Maison non nommée");
            double actives = DocumentDuMonde.Nombre(document.Champs, "maisons_actives_30j");
            if (actives < -1 || Math.Floor(actives) != actives) throw new ArgumentException("Mesure des maisons actives invalide");
            var texte = new StringBuilder("Journal du " + TexteDuMonde.Date(new DateDuMonde(document.Annee.Value, document.JourDeLAnnee.Value)) + "\n");
            texte.AppendLine("Activité des premiers 30 jours : " + (actives == -1 ? "mesure en cours"
                : TexteDuMonde.Nombre((long)actives) + (actives == 1 ? " maison" : " maisons")));
            // Ce que les syndics du joueur font dans ses villes y figure aussi : le livre de la ville le dit, ce journal ne parle que des autres.
            var releve = DocumentDuMonde.Tableau(document.Champs, "releve").Select(Objet).Where(e => !e.ContainsKey("syndics")).ToList();
            if (releve.Count == 0) texte.AppendLine("\nAucun ordre transmis.");
            var vus = new HashSet<string>();
            foreach (var e in releve.OrderByDescending(e => DocumentDuMonde.Entier(e, "tick")))
            {
                long tick = DocumentDuMonde.Entier(e, "tick");
                if (tick > document.Tick) throw new ArgumentException("Ordre daté après le journal");
                var intention = DocumentDuMonde.Objet(e, "intention");
                string id = DocumentDuMonde.Texte(intention, "maison"), type = DocumentDuMonde.Texte(intention, "type");
                // Une route a une terre, un ordre donné à une ville a la sienne ; un ordre de part ou de grenier n'a pas de `cell`.
                bool route = type == "tracer_route";
                long cell = route || intention.ContainsKey("cell") ? DocumentDuMonde.Entier(intention, "cell") : -1;
                if (!vus.Add(tick + "/" + id + "/" + type + "/" + cell)) throw new ArgumentException("Ordre dupliqué dans le journal");
                long ecart = document.Tick - tick; // un tick dure un jour
                texte.AppendLine("\n" + (noms.TryGetValue(id, out string nom) ? nom : "Maison absente du registre") + " · "
                    + (ecart == 0 ? "ce jour" : "il y a " + TexteDuMonde.Jours(ecart)));
                texte.AppendLine(route ? "Tracer une route à " + nomDuLieu(cell, 0) : "Ordre non interprété par cette vue");
                texte.AppendLine(e.ContainsKey("refus") ? "Refus : " + DocumentDuMonde.Texte(e, "refus") : "Ordre reçu. Achèvement non renseigné.");
                var raison = DocumentDuMonde.Objet(e, "raison");
                string regle = DocumentDuMonde.Texte(raison, "regle");
                if (regle == "route_vers_le_champ") { RouteVersLeChamp(texte, raison, route, cell, nomDuLieu); continue; }
                if (regle != "route_si_bourg_affame")
                { texte.AppendLine("Raison non interprétée par cette vue."); continue; }
                var bourg = DocumentDuMonde.Objet(raison, "bourg");
                long population = DocumentDuMonde.Entier(bourg, "population");
                texte.AppendLine("Bourg affamé : " + TexteDuMonde.Nombre(population) + (population <= 1 ? " habitant, " : " habitants, ")
                    + TexteDuMonde.Jours(DocumentDuMonde.Entier(bourg, "duree_faim_ticks")) + " de faim.");
                texte.AppendLine("Dette alimentaire : " + Masse(bourg, "dette_alimentaire_kg") + " · Nourriture : " + Masse(bourg, "nourriture_kg"));
            }
            return texte.ToString();
        }
        // La raison de `proposer_route_vers_le_champ` (`jeu/sim/programme_ia.py`) : `champs_nourriture_kg` tient les vivres
        // des lieux de rang ≥ 1 dans l'ordre des rangs, d'où le champ visé à l'indice `champ_vise − 1`.
        static void RouteVersLeChamp(StringBuilder texte, Dictionary<string, object> raison, bool route, long cell, Func<long, long, string> nomDuLieu)
        {
            if (!route) throw new ArgumentException("Raison de route sur un ordre sans terre");
            var champs = DocumentDuMonde.Tableau(raison, "champs_nourriture_kg");
            long vise = DocumentDuMonde.Entier(raison, "champ_vise");
            if (vise < 1 || vise > champs.Count) throw new ArgumentException("Champ visé hors des lieux de la terre");
            if (!(champs[(int)vise - 1] is double vivres) || double.IsNaN(vivres) || double.IsInfinity(vivres))
                throw new ArgumentException("Vivres du champ visé invalides");
            texte.AppendLine("Faim du bourg : " + TexteDuMonde.Jours(DocumentDuMonde.Entier(raison, "faim_du_bourg_ticks")) + " sur le dernier mois.");
            texte.AppendLine("Champ visé : " + nomDuLieu(cell, vise) + ", " + TexteDuMonde.Masse(vivres) + " de vivres, le plus plein des "
                + TexteDuMonde.Nombre(champs.Count) + (champs.Count == 1 ? " lieu" : " lieux") + " autour du bourg.");
            texte.AppendLine("Coût : " + TexteDuMonde.Jours(DocumentDuMonde.Entier(raison, "journees")) + " de travail, " + Masse(raison, "cout_kg")
                + " · Grenier : " + Masse(raison, "grenier_nourriture_kg") + " · Réserve voulue : " + Masse(raison, "reserve_voulue_kg") + ".");
        }
        void OnDestroy() { gestes?.Vider(); maisons?.Vider(); }
    }
}
