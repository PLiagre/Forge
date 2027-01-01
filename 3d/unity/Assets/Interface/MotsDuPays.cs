using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface
{
    // Les mots et les icônes des écrans du pays : une masse, une durée, un refus, l'icône d'une alerte ou d'un bâtiment s'écrivent partout pareil.
    // Aucun seuil ne vit ici : ce qui est grave, le monde le dit.
    public static class MotsDuPays
    {
        public const string ABSENTE = "—", EN_LECTURE = "En attente du monde.", NON_COMMENCE = "Votre pays commence quand vous lancez le temps.";
        const string ILLISIBLE = "Le monde le refuse aujourd'hui.";
        // Les jauges et les réserves dans l'ordre où tous les écrans les montrent.
        public static readonly string[] JAUGES = { "concorde", "renom", "droit" }, POINTS = { "plume", "sceau", "epee" };
        static readonly NumberFormatInfo Fr = NumberFormatInfo.ReadOnly(new NumberFormatInfo { NumberDecimalSeparator = ",", NegativeSign = "−" });

        static readonly Dictionary<string, string> AlertesParSorte = new Dictionary<string, string>
        {
            ["siege"] = "AlertesEtOrdres/siege", ["attaque"] = "AlertesEtOrdres/attaque", ["bataille"] = "AlertesEtOrdres/bataille", ["famine"] = "AlertesEtOrdres/famine", ["reserve"] = "AlertesEtOrdres/sac_vide", ["incendie"] = "AlertesEtOrdres/incendie",
            ["peste"] = "AlertesEtOrdres/peste", ["fievre"] = "AlertesEtOrdres/fievre", ["guerre"] = "ModesDeCarte/guerres", ["perte"] = "Cabinet/bourg", ["prise"] = "Cabinet/bourg", ["defaite"] = "Bataille/defaite", ["victoire"] = "Bataille/victoire", ["evenement"] = "AlertesEtOrdres/evenement", ["complot"] = "Intrigue/brouille",
            ["vivres"] = "AlertesEtOrdres/sac_vide", ["grenier"] = "AlertesEtOrdres/grenier", ["chantier"] = "AlertesEtOrdres/chantier", ["offre"] = "AlertesEtOrdres/paix", ["paix"] = "AlertesEtOrdres/paix", ["hommage"] = "Cabinet/diplomatie",
            ["appel"] = "Diplomatie/appel", ["menace"] = "Diplomatie/menace", ["pacte"] = "Diplomatie/alliance", ["alliance"] = "Diplomatie/alliance", ["rupture"] = "Diplomatie/rupture", ["cadeau"] = "Diplomatie/cadeau", ["acheve"] = "AlertesEtOrdres/coche",
            ["dette"] = "Commerce/pret", ["route_perdue"] = "Commerce/peage", ["route_gagnee"] = "Commerce/peage", ["terre"] = "Cabinet/bourg", ["mission"] = "Missions/arbre", ["revolte"] = "AlertesEtOrdres/defi", ["refus"] = "AlertesEtOrdres/cadenas", ["ordre"] = "Etat/privilege",
            ["sans_heritier"] = "Cabinet/couronne", ["mariage"] = "Diplomatie/alliance", ["maladie"] = "AlertesEtOrdres/fievre", ["conseil"] = "Cabinet/sceau_cire", ["agent"] = "Intrigue/demasque", ["intrigue"] = "Intrigue/homme", ["excommunie"] = "Empire/cierge", ["election"] = "Empire/voix", ["titre"] = "Cabinet/couronne", ["empereur"] = "Missions/empereur", ["concile"] = "Missions/eglise", ["deuil"] = "Grandeurs/tombe", ["naissance"] = "Grandeurs/berceau",
        };
        // Une spécialité porte l'icône du bien qu'elle vend.
        static readonly Dictionary<string, string> BatimentsParNature = new Dictionary<string, string>
        {
            ["moulin"] = "Cabinet/moulin", ["marche"] = "Cabinet/echoppe", ["grange"] = "AlertesEtOrdres/grenier", ["caserne"] = "BarreDuPays/hommes", ["halle"] = "Batiments/halle", ["chatellenie"] = "Batiments/chatellenie", ["forteresse"] = "Cabinet/chateau", ["hotel_dieu"] = "Batiments/hotel_dieu",
            ["arsenal"] = "Batiments/arsenal", ["canal"] = "Batiments/canal", ["hospice"] = "Batiments/hospice", ["vignoble"] = "Commerce/vin", ["alpage"] = "Commerce/fromage", ["bergerie"] = "Matieres/laine", ["saline"] = "Commerce/sel", ["mine"] = "Matieres/fer", ["draperie"] = "Matieres/drap",
        };
        static readonly Dictionary<string, string> Grandeurs = new Dictionary<string, string> { ["concorde"] = "BarreDuPays/concorde", ["renom"] = "BarreDuPays/renom", ["droit"] = "BarreDuPays/droit", ["plume"] = "BarreDuPays/plume", ["sceau"] = "BarreDuPays/sceau", ["epee"] = "BarreDuPays/epee" };

        // Ce qu'un modificateur change, par la grandeur du moteur.
        static readonly Dictionary<string, string> GrandeursDuMoteur = new Dictionary<string, string>
        {
            ["recolte"] = "BarreDuPays/grain", ["prelevement"] = "BarreDuPays/tresor", ["natalite"] = "Grandeurs/berceau", ["mortalite"] = "Grandeurs/tombe", ["mort_ordinaire"] = "Grandeurs/tombe", ["departs"] = "Grandeurs/baluchon",
            ["cout_chantier"] = "AlertesEtOrdres/chantier", ["duree_chantier"] = "AlertesEtOrdres/sablier", ["commerce"] = "Cabinet/charrette", ["voyage"] = "Cabinet/chemins", ["levee"] = "BarreDuPays/hommes", ["siege"] = "AlertesEtOrdres/siege", ["impot"] = "Tresor/impot", ["ventes"] = "Commerce/balance",
        };

        // Une sorte neuve que le monde servirait prend l'icône de l'alerte ; un bâtiment neuf, celle du chantier.
        public static string IconeDAlerte(string sorte) => AlertesParSorte.TryGetValue(sorte, out var i) ? i : "AlertesEtOrdres/alerte";
        public static string IconeDuBatiment(string nature) => BatimentsParNature.TryGetValue(nature, out var i) ? i : "AlertesEtOrdres/chantier";
        public static string IconeDeGrandeur(string cle) => Grandeurs.TryGetValue(cle, out var i) ? i : "Cabinet/sceau_cire";
        public static string IconeDuModificateur(string grandeur) => grandeur != null && GrandeursDuMoteur.TryGetValue(grandeur, out var i) ? i : "Cabinet/sceau_cire";
        public static string IconeDuTemps(string cle) => "Temps/" + cle;
        public static Plaque Fanion(Gravite g) => g == Gravite.Danger ? Plaque.FanionDanger : g == Gravite.Attention ? Plaque.FanionAttention : g == Gravite.Bonne ? Plaque.FanionBonne : Plaque.FanionInformation;
        public static Ton TonDe(Gravite g) => g == Gravite.Danger ? Ton.Mauvais : g == Gravite.Attention ? Ton.Attention : g == Gravite.Bonne ? Ton.Bon : Ton.Normal;

        // Les grandeurs du monde dont le pays gagne à ce qu'elles baissent.
        static readonly HashSet<string> MIEUX_BASSES = new HashSet<string> { "departs", "mortalite", "mort_ordinaire", "cout_chantier", "duree_chantier", "voyage" };
        public static Ton TonDuModificateur(string grandeur, double valeur) => valeur == 0 ? Ton.Normal : valeur > 0 != MIEUX_BASSES.Contains(grandeur) ? Ton.Bon : Ton.Mauvais;

        // Une capitale devant, un point au bout.
        public static string Phrase(string s) => char.ToUpperInvariant(s[0]) + s.Substring(1) + (s.EndsWith(".") ? "" : ".");
        // Une masse au kilo près : le centième d'un kilo ne se lit pas sur le grain d'un pays.
        public static string Masse(double kg) => TexteDuMonde.Masse(Math.Round(kg, MidpointRounding.AwayFromZero));
        // Une entrée ou une sortie, avec son signe ; rien de bougé s'écrit « — ».
        public static string Flux(double kg) { double k = Math.Round(kg, MidpointRounding.AwayFromZero); return k == 0 ? ABSENTE : (k > 0 ? "+" : "") + TexteDuMonde.Masse(k); }
        public static Ton TonDuFlux(double kg) => Math.Round(kg) > 0 ? Ton.Bon : Math.Round(kg) < 0 ? Ton.Mauvais : Ton.Sourd;
        // Une réserve comme on la lit : en jours sous deux mois, en mois au-delà ; une dette ne laisse rien.
        public static string Duree(double? jours) => jours == null ? ABSENTE : jours < 1 ? "rien" : jours < 60 ? TexteDuMonde.Jours((long)Math.Floor(jours.Value)) : TexteDuMonde.Nombre((long)Math.Floor(jours.Value / 30)) + " mois";
        public static string Gens(long n) => TexteDuMonde.Nombre(n) + (n > 1 ? " habitants" : " habitant");
        public static string Hommes(long n) => TexteDuMonde.Nombre(n) + (n > 1 ? " hommes" : " homme");
        public static string Lieux(long n) => TexteDuMonde.Nombre(n) + (n > 1 ? " lieux" : " lieu");
        // Un lieu de campagne se nomme d'après son bourg : « campagne de Chambéry, au nord-est », « campagne du Souf ».
        static readonly string[] DE_LA_CAMPAGNE = { "campagne de ", "campagne d'", "campagne d’", "campagne du ", "campagne des " };
        public static bool EnCampagne(string lieu) => DE_LA_CAMPAGNE.Any(d => lieu.StartsWith(d, StringComparison.OrdinalIgnoreCase));
        // La place d'un lieu sans nom autour de son bourg, « à 69 km au sud-ouest », telle que le monde la dit ; nulle quand le lieu a un nom.
        public static string PlaceAuPays(string lieu) { if (!EnCampagne(lieu)) return null; int v = lieu.IndexOf(", ", StringComparison.Ordinal); return v < 0 ? "autour du bourg" : lieu.Substring(v + 2); }
        // La même, à l'étroit : « 69 km sud-ouest », « À l'est ».
        public static string PlaceCourte(string place) => place.StartsWith("à ", StringComparison.Ordinal) && place.Length > 2 && char.IsDigit(place[2]) ? place.Substring(2).Replace(" au ", " ").Replace(" à l'", " ").Replace(" à l’", " ") : Phrase(place).TrimEnd('.');
        // Ce qui arrive à un lieu, d'après le paysage servi.
        public static string EtatDuLieu(string etat) => etat == PaysageLu.SIEGE ? "Assiégé" : etat == PaysageLu.INCENDIE ? "En feu" : etat == PaysageLu.CHANTIER ? "En chantier" : throw new ArgumentException("état inconnu : " + etat);
        // Un nombre entier, arrondi vers le bas : 5,9 points n'en paient pas six.
        public static string Entier(double v) => Math.Floor(v + 1e-9).ToString("0", Fr);
        // Des points d'une réserve, sous son nom : « 30 points de Sceau », « 1 point d'Épée ».
        public static string PointsDe(double points, string reserve) => TexteDuMonde.Points(points) + " " + DossierTerritoire.De(reserve);
        public static string Signe(double v) => (v > 0 ? "+" : "") + v.ToString("0.#", Fr);
        // Une part sans signe : ce qui est fait, ce qui est pris.
        public static string Part(double fraction) => Math.Round(fraction * 100, fraction < .1 ? 1 : 0, MidpointRounding.AwayFromZero).ToString("0.#", Fr) + " %";
        // Un effet arrondi à l'entier, ou au dixième quand il n'atteint pas un pour cent.
        public static string PourCent(double fraction) => TexteDuMonde.Pourcentage(Math.Round(fraction, Math.Abs(fraction) < .01 ? 3 : 2, MidpointRounding.AwayFromZero));
        // Le jour et le mois ; l'année ne s'écrit que si on la demande.
        public static string Date(DateDuMonde d, bool annee = false) { string s = TexteDuMonde.Date(d); return annee ? s : s.Substring(0, s.LastIndexOf(' ')); }

        // Ce qui empêche un geste, tel que le monde le dit, si cela ne montre ni identifiant ni nombre nu ; sinon le journal le garde.
        public static string Raison(string refus, string maison)
        {
            if (refus == null) return null;
            if (!string.IsNullOrWhiteSpace(refus) && (maison == null ? TexteDuMonde.Interdit(refus) : TexteDuMonde.Interdit(refus, maison)) == null && TexteDuMonde.SansUnite(refus) == null) return Phrase(refus);
            Debug.Log("MotsDuPays : refus gardé au journal : " + refus); return ILLISIBLE;
        }

        // Un seigneur plausible n'est pas une maison de l'histoire : il ne se nomme pas comme elle.
        public static string Seigneur(SeigneurLu s) => s == null ? "Sans seigneur" : s.Sorte == DossierTerritoire.SORTE_PLAUSIBLE || s.Nom == null ? "Seigneur local"
            : s.Sorte == DossierTerritoire.SORTE_GRANDE_MAISON || s.Sorte == DossierTerritoire.SORTE_SEIGNEURIE ? "Maison " + DossierTerritoire.De(s.Nom) : s.Nom;

        // Ce que `cedant` cède dans une paix, en quelques mots.
        public static string Cede(EtatDuPays e, PartDePaix part, string cedant)
        {
            var dits = new List<string>(); if (part.Terres.Count > 0) dits.Add(string.Join(", ", part.Terres.Select(c => e.NomDeLaPart(c, cedant)))); if (part.GrainKg > 0) dits.Add(Masse(part.GrainKg) + " de grain"); if (part.Hommage) dits.Add(cedant == e.Maison ? "votre hommage" : "son hommage");
            return dits.Count == 0 ? "rien" : string.Join(", ", dits);
        }
    }
}
