using System.Collections.Generic;
using Forge.Pont;

namespace Forge.Montagne
{
    // L'icône de chaque chose que le monde nomme dans la ville, d'après son code : un usage, un métier, un bien ou une matière, un mouvement de grain, une vue du
    // plan. Un code que l'écran ne connaît pas encore prend l'icône de sa famille ; un test vérifie que chaque code servi a la sienne.
    public static class SignesDeLaVille
    {
        public const string VILLE = "Cabinet/ville", CHATEAU = "Cabinet/chateau", MURS = "Cabinet/murs", LOGIS = "Cabinet/logis", PARCELLE = "Cabinet/plan", RUINE = "AlertesEtOrdres/incendie", CHANTIER = "AlertesEtOrdres/chantier", PASTILLE = "Cabinet/pastille",
            HABITANTS = "ModesDeCarte/population", BRAS = "BarreDuPays/hommes", GRAIN = "BarreDuPays/grain", GRENIER = "AlertesEtOrdres/grenier", JOURS = "AlertesEtOrdres/sablier", FIEVRE = "AlertesEtOrdres/fievre", MORTS = "Grandeurs/tombe", ALERTE = "AlertesEtOrdres/alerte", CHEMIN = "Cabinet/chemins", EAU = "Cabinet/eau", HALLE = "Cabinet/echoppe", PAIN = "Matieres/pain", CONSIGNE = "BarreDuPays/plume";

        static readonly HashSet<string> USAGES = new HashSet<string> { "logis", "echoppe", "etable", "puits", "moulin", "four", "scierie", "forge", "tannerie", "tissage" };
        static readonly HashSet<string> MATIERES = new HashSet<string> { "farine", "pain", "planches", "outils", "cuir", "drap", "bois", "fagots", "charbon", "fer", "peaux", "laine", "pierre" };
        static readonly Dictionary<string, string> MOUVEMENTS = new Dictionary<string, string>
        {
            { "recolte", GRAIN }, { "villages", "Cabinet/charrette" }, { "ventes", HALLE }, { "salaires", CHANTIER }, { "secours", GRENIER }, { "commerce", "Cabinet/charrette" }, { "moulins", "Cabinet/moulin" }, { "repas", PAIN }, { "levee", "Cabinet/couronne" }, { "levees", "Cabinet/couronne" },
            { "droits", "Cabinet/four" }, { "departs", "Grandeurs/baluchon" }, { "guerre", "AlertesEtOrdres/attaque" }, { "gestes", CONSIGNE }, { "pertes", "AlertesEtOrdres/sac_vide" }, { "feux", RUINE },
        };
        static readonly Dictionary<string, string> VUES = new Dictionary<string, string> { { ClientQuartiers.EAU, EAU }, { ClientQuartiers.FOULE, HABITANTS }, { ClientQuartiers.FIEVRE, FIEVRE }, { ClientQuartiers.FEU, RUINE }, { ClientQuartiers.CHEMINS, CHEMIN } };

        public static string Usage(string code) => code != null && USAGES.Contains(code) ? "Cabinet/" + code : LOGIS;
        public static string Matiere(string code) => code != null && MATIERES.Contains(code) ? "Matieres/" + code : "Cabinet/coffre";
        public static string Mouvement(string code) => MOUVEMENTS.TryGetValue(code, out string icone) ? icone : GRAIN;
        public static string Vue(string code) => VUES.TryGetValue(code, out string icone) ? icone : PARCELLE;
        // Un métier a l'icône de l'atelier où il travaille ; ceux qui n'en ont pas, la leur.
        public static string Metier(string code, string usage) => usage != null ? Usage(usage) : code == "ouvriers" ? CHANTIER : code == "malades" ? FIEVRE : code == "paysans" ? GRAIN : HABITANTS;
        // Ce qu'on bâtit ou qu'on a choisi : le château, les murs, ou la maison par ce qu'on y fait.
        public static string Ouvrage(string ouvrage, string usage) => ouvrage == ClientCite.FORTERESSE ? CHATEAU : ouvrage == ClientCite.ENCEINTE || ouvrage == ClientCite.REPARATION ? MURS : Usage(usage);
    }
}
