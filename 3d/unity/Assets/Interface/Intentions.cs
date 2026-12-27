using System;
using System.Globalization;
using Forge.Pont;

namespace Forge.Interface
{
    // Les intentions du pays, écrites comme `sim/intentions.py` les attend : trancher un événement, proposer une paix, répondre à celle d'un autre.
    // Une maison que le monde n'a pas confirmée n'ordonne rien.
    public static class IntentionsDuPays
    {
        static string Chaine(string s) => "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";
        static string De(string type, string maison) => "{\"type\":\"" + type + "\",\"maison\":" + Chaine(!string.IsNullOrWhiteSpace(maison) ? maison : throw new ArgumentException("Maison non confirmée par le monde", nameof(maison)));
        static string N(long n) => n.ToString(CultureInfo.InvariantCulture);
        public static string Trancher(string maison, string choix) => De("repondre_evenement", maison) + ",\"choix\":" + Chaine(choix) + "}";
        public static string ProposerLaPaix(string maison, string cible, TermesDePaix termes) => De("proposer_paix", maison) + ",\"cible\":" + Chaine(cible) + ",\"termes\":" + termes.EnJson + "}";
        public static string AccepterLaPaix(string maison, long proposition) => De("accepter_paix", maison) + ",\"proposition\":" + N(proposition) + "}";
        public static string RefuserLaPaix(string maison, long proposition) => De("refuser_paix", maison) + ",\"proposition\":" + N(proposition) + "}";
    }
}
