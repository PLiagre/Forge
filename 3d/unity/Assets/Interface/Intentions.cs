using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Forge.Pont;

namespace Forge.Interface
{
    // Les intentions du pays, écrites comme `sim/intentions.py` les attend : les octets que le service lit de la main de l'IA comme de celle du joueur. Une maison que
    // le monde n'a pas confirmée n'ordonne rien.
    static class Intention
    {
        internal static string Chaine(string s) => "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";
        internal static string De(string type, string maison) => "{\"type\":\"" + type + "\",\"maison\":" + Chaine(!string.IsNullOrWhiteSpace(maison) ? maison : throw new ArgumentException("Maison non confirmée par le monde", nameof(maison)));
        internal static string N(long n) => n.ToString(CultureInfo.InvariantCulture);
    }

    // Trancher un événement, proposer une paix, répondre à celle d'un autre, dépenser les points du pays, régler son grenier.
    public static class IntentionsDuPays
    {
        public static string Trancher(string maison, string choix) => Intention.De("repondre_evenement", maison) + ",\"choix\":" + Intention.Chaine(choix) + "}";
        public static string ProposerLaPaix(string maison, string cible, TermesDePaix termes) => Intention.De("proposer_paix", maison) + ",\"cible\":" + Intention.Chaine(cible) + ",\"termes\":" + termes.EnJson + "}";
        public static string AccepterLaPaix(string maison, long proposition) => Intention.De("accepter_paix", maison) + ",\"proposition\":" + Intention.N(proposition) + "}";
        public static string RefuserLaPaix(string maison, long proposition) => Intention.De("refuser_paix", maison) + ",\"proposition\":" + Intention.N(proposition) + "}";
        public static string Depenser(string maison, string geste) => Intention.De("depenser_jauge", maison) + ",\"geste\":" + Intention.Chaine(!string.IsNullOrWhiteSpace(geste) ? geste : throw new ArgumentException("Geste absent", nameof(geste))) + "}";
        // La part de la récolte que le pays garde, en pour cent entiers.
        public static string FixerLaPart(string maison, int pourcent) => pourcent < 0 || pourcent > 100 ? throw new ArgumentOutOfRangeException(nameof(pourcent), pourcent, "un pour cent de 0 à 100 attendu")
            : Intention.De("fixer_part", maison) + ",\"part\":" + (pourcent / 100.0).ToString("0.##", CultureInfo.InvariantCulture) + "}";
        // Du grain du grenier rendu aux lieux du pays, en kilos entiers.
        public static string OuvrirLeGrenier(string maison, long kg) => kg <= 0 ? throw new ArgumentOutOfRangeException(nameof(kg), kg, "un poids de grain supérieur à zéro attendu") : Intention.De("ouvrir_grenier", maison) + ",\"kg\":" + Intention.N(kg) + "}";
    }

    // Les batailles du joueur : dire si le monde l'attend pour les livrer, en mener une, la remettre à son capitaine, ou s'y dérober.
    public static class IntentionsDeBataille
    {
        public static string Commander(string maison, bool lesSiennes) => Intention.De("commander_ses_batailles", maison) + ",\"valeur\":" + (lesSiennes ? "true" : "false") + "}";
        public static string Livrer(string maison, long bataille) => Intention.De("livrer_bataille", maison) + ",\"bataille\":" + Intention.N(bataille) + "}";
        // `confiee` fausse, le joueur la reprend à son capitaine.
        public static string Confier(string maison, long bataille, bool confiee = true) => Intention.De("confier_bataille", maison) + ",\"bataille\":" + Intention.N(bataille) + ",\"confiee\":" + (confiee ? "true" : "false") + "}";
        public static string SeDerober(string maison, long bataille) => Intention.De("se_derober", maison) + ",\"bataille\":" + Intention.N(bataille) + "}";
    }

    // Déclarer une guerre, et mener ses armées. La levée se répartit dans l'ordre des lieux servis, chacun jusqu'à sa part servie.
    public static class IntentionsDeGuerre
    {
        public static string Declarer(string maison, string cible) => Intention.De("declarer_guerre", maison) + ",\"cible\":" + Intention.Chaine(cible ?? throw new ArgumentNullException(nameof(cible))) + "}";
        public static string Lever(string maison, IEnumerable<(long cell, long rang, long hommes)> lieux, long vivresKg)
        {
            var liste = lieux.ToList(); if (liste.Count == 0) throw new ArgumentException("Aucun homme à lever", nameof(lieux)); if (vivresKg < 0) throw new ArgumentOutOfRangeException(nameof(vivresKg), "des vivres positifs ou nuls attendus");
            return Intention.De("lever_armee", maison) + ",\"lieux\":[" + string.Join(",", liste.Select(l => "[" + Intention.N(l.cell) + "," + Intention.N(l.rang) + "," + Intention.N(l.hommes) + "]")) + "],\"vivres_kg\":" + Intention.N(vivresKg) + "}";
        }
        public static string Marcher(string maison, long armee, long cell) => Intention.De("marcher", maison) + ",\"armee\":" + Intention.N(armee) + ",\"cell\":" + Intention.N(cell) + ",\"rang\":0}";
        public static string Assieger(string maison, long armee) => Intention.De("assieger", maison) + ",\"armee\":" + Intention.N(armee) + "}";
        public static string DonnerLAssaut(string maison, long armee) => Intention.De("donner_l_assaut", maison) + ",\"armee\":" + Intention.N(armee) + "}";
        public static string Renvoyer(string maison, long armee) => Intention.De("renvoyer_armee", maison) + ",\"armee\":" + Intention.N(armee) + "}";
        // Le plus d'hommes que la levée peut demander : la somme des parts des lieux, au plus les paysans libres servis.
        public static long Maximum(LeveeLue levee) => Math.Min(levee.Lieux.Sum(l => l.HommesMax), levee.Paysans);
        // `hommes` répartis dans l'ordre des lieux servis, chacun jusqu'à sa part ; les lieux qui ne donnent personne sont omis.
        public static List<(long cell, long rang, long hommes)> Repartir(LeveeLue levee, long hommes)
        {
            var lieux = new List<(long, long, long)>(); long reste = Math.Min(hommes, Maximum(levee));
            foreach (var l in levee.Lieux) { long n = Math.Min(l.HommesMax, reste); if (n > 0) { lieux.Add((l.CellId, l.Rang, n)); reste -= n; } }
            return lieux;
        }
    }
}
