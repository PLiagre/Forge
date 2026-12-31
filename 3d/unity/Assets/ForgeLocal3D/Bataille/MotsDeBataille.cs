using System.Collections.Generic;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;

namespace Forge.Bataille
{
    // Comment l'écran nomme et signe ce que le monde sert d'une bataille : les armes, ce que fait une troupe, ce qui vient d'arriver, comment elle finit. Aucun nombre n'en sort.
    public static class MotsDeBataille
    {
        const string B = "Bataille/";
        static readonly string[] ARMES = { "Piétons", "Tireurs", "Cavaliers" }, SIGNES = { B + "pietons", B + "tireurs", B + "cavaliers" };
        public static string Arme(ArmeDeTroupe a) => ARMES[(int)a];
        public static string SigneDeLArme(ArmeDeTroupe a) => SIGNES[(int)a];

        // Ce qu'une troupe est en train de faire, et son signe ; nul quand elle attend.
        public static (string dit, string icone) Fait(Attitude a)
        {
            switch (a)
            {
                case Attitude.Marche: return ("En marche", "Cabinet/pas"); case Attitude.Charge: return ("Charge", B + "charger"); case Attitude.Tir: return ("Tire", B + "tirer"); case Attitude.Melee: return ("Au corps à corps", B + "melee");
                case Attitude.Deroute: return ("En déroute", B + "deroute"); case Attitude.Partie: return ("A fui le champ", B + "fuyard"); case Attitude.Retiree: return ("S'est retirée", B + "replier"); default: return ("Attend", null);
            }
        }

        // Ce qui vient d'arriver à une troupe, dit du côté du joueur. `ami` : la troupe est à lui. Nul : rien à dire.
        public static (string dit, string icone, Ton ton)? Fait(FaitDeBataille f, IReadOnlyList<TroupeDeBataille> troupes, bool ami)
        {
            string Des(int i) => i < 0 || i >= troupes.Count ? null : Arme(troupes[i].Arme) + (ami ? "" : " ennemis"); string qui = Des(f.Troupe); Ton bon = ami ? Ton.Bon : Ton.Mauvais, mauvais = ami ? Ton.Mauvais : Ton.Bon;
            switch (f.Genre)
            {
                case FaitDeBataille.CHOC: return (qui + " au choc", B + "charger", bon); case FaitDeBataille.PIQUES: return (qui + " sur les piques", B + "tenir", mauvais);
                case FaitDeBataille.DEROUTE: return (qui + " en déroute", B + "deroute", mauvais); case FaitDeBataille.RALLIEMENT: return (qui + " ralliés", B + "moral", bon);
                case FaitDeBataille.SORTIE: return (qui + " hors du champ", B + "fuyard", mauvais); case FaitDeBataille.RETRAIT: return (qui + " retirés", B + "replier", mauvais);
                case FaitDeBataille.ESCALADE: return (qui + " sur le mur", B + "echelle", bon); case FaitDeBataille.PORTE_BRISEE: return ("Porte brisée", B + "porte", bon);
                default: return null;
            }
        }
        // Ce qui arrive à la place elle-même. `ami` : le joueur l'assaille.
        public static (string dit, string icone, Ton ton)? DeLaPlace(FaitDeBataille f, bool ami)
        {
            Ton bon = ami ? Ton.Bon : Ton.Mauvais; switch (f.Genre) { case FaitDeBataille.BRECHE: return ("Le mur est percé", B + "breche", bon); case FaitDeBataille.PORTE_OUVERTE: return ("Porte ouverte du dedans", B + "porte", bon); case FaitDeBataille.PORTE_BRISEE: return ("Porte brisée", B + "porte", bon); case FaitDeBataille.FEU: return ("Une maison brûle", "AlertesEtOrdres/incendie", Ton.Attention); default: return null; }
        }

        // Comment elle a fini, d'après la règle que le monde nomme. `gagne` : le joueur l'emporte ; nul, il ne faisait que regarder. `prise` : on se battait pour une ville, et elle est tombée ou non ; nul, en rase campagne.
        public static string Issue(string regle, bool? gagne, bool? prise = null)
        {
            if (prise != null) return prise.Value ? "La ville est prise." : regle == IssueDeBataille.NUIT ? "La nuit est tombée, la ville tient." : "L'assaut est repoussé.";
            string vaincus = gagne == null ? "Les vaincus" : gagne.Value ? "Les ennemis" : "Vos hommes"; return regle == IssueDeBataille.NUIT ? "La nuit a séparé les armées." : vaincus + (regle == IssueDeBataille.REPLI ? " se sont retirés." : " ont rompu.");
        }

        // Ce qu'il reste de courage : du vert à l'ambre, puis au rouge.
        public static Color Courage(float part) { Color bon = SocleInterface.Couleur("mousse"), moyen = SocleInterface.Couleur("ambre"), bas = SocleInterface.Couleur("braise"); return part > 0.5f ? Color.Lerp(moyen, bon, (part - 0.5f) * 2) : Color.Lerp(bas, moyen, part * 2); }
        public static string PourCent(float part) => Mathf.RoundToInt(Mathf.Clamp01(part) * 100) + " %";
        // « 1 h 05 », « 12 min ».
        public static string Duree(double secondes) { int m = Mathf.Max(0, (int)(secondes / 60)); return m >= 60 ? m / 60 + " h " + (m % 60).ToString("00") : m + " min"; }
    }
}
