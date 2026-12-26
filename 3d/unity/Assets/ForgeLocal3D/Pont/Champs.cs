using System;
using System.Collections.Generic;
using System.Globalization;

namespace Forge.Pont
{
    // Ce que les lecteurs d'une ville partagent : une clé, la sorte de sa valeur, et le refus qui la nomme. Un chemin pointé dit où elle
    // est dans la réponse : « ateliers[3].bras ».
    internal static class Champs
    {
        // Le même contrat que le service, d'un texte déjà lu.
        internal static Lecture<T> Relire<T>(string json, string prefixe, Func<Dictionary<string, object>, T> lire) where T : class
        {
            try { return Lecture<T>.De(lire(LecteurJson.LireObjet(json))); }
            catch (ErreurJson erreur) { return Lecture<T>.Absent(prefixe + erreur.Message); }
            catch (ServiceLocal.Refusee refus) { return Lecture<T>.Absent(prefixe + refus.Message); }
        }

        internal static double Nombre(Dictionary<string, object> o, string chemin) => ServiceLocal.Nombre(ServiceLocal.Valeur(o, chemin), chemin);
        internal static double Kilos(Dictionary<string, object> o, string chemin)
        {
            double v = Nombre(o, chemin); return v > -1e-3 ? Math.Max(0, v) : throw ServiceLocal.Refus(chemin, "un nombre ≥ 0", v); // un reste de soustraction n'est pas une dette
        }
        internal static double Part(Dictionary<string, object> o, string chemin) { double v = Nombre(o, chemin); return v >= 0 && v <= 1 ? v : throw ServiceLocal.Refus(chemin, "une part de 0 à 1", v); }
        internal static bool Vrai(Dictionary<string, object> o, string chemin) { object v = ServiceLocal.Valeur(o, chemin); return v is bool b ? b : throw ServiceLocal.Refus(chemin, "vrai ou faux", v); }
        internal static bool Nul(Dictionary<string, object> o, string chemin) => ServiceLocal.Valeur(o, chemin) == null;
        internal static int LotOuRien(Dictionary<string, object> o, string chemin) => Nul(o, chemin) ? -1 : (int)ServiceLocal.Entier(o, chemin, 0);
        internal static string Texte(Dictionary<string, object> o, string chemin) { object v = ServiceLocal.Valeur(o, chemin); return v is string t && t.Length > 0 ? t : throw ServiceLocal.Refus(chemin, "un texte non vide", v); }
        internal static string TexteOuNul(Dictionary<string, object> o, string chemin) => Nul(o, chemin) ? null : Texte(o, chemin);
        internal static Dictionary<string, object> Objet(Dictionary<string, object> o, string chemin) { object v = ServiceLocal.Valeur(o, chemin); return v as Dictionary<string, object> ?? throw ServiceLocal.Refus(chemin, "un objet", v); }

        internal static List<object> Liste(Dictionary<string, object> o, string chemin) { object v = ServiceLocal.Valeur(o, chemin); return v as List<object> ?? throw ServiceLocal.Refus(chemin, "un tableau", v); }
        internal static List<double> Nombres(Dictionary<string, object> o, string chemin) => Liste(o, chemin).ConvertAll(v => v is double d ? d : throw ServiceLocal.Refus(chemin, "des nombres", v));
        internal static List<int> Lots(Dictionary<string, object> o, string chemin) => Liste(o, chemin).ConvertAll(v => v is double d && d >= 0 && d == Math.Floor(d) ? (int)d : throw ServiceLocal.Refus(chemin, "des rangs de lots", v));
        internal static List<string> Textes(Dictionary<string, object> o, string chemin) => Liste(o, chemin).ConvertAll(v => v as string ?? throw ServiceLocal.Refus(chemin, "des textes", v));
        internal static IEnumerable<(Dictionary<string, object> objet, string chemin)> Objets(Dictionary<string, object> o, string chemin)
        {
            var l = Liste(o, chemin); for (int i = 0; i < l.Count; i++) { string p = chemin + "[" + i.ToString(CultureInfo.InvariantCulture) + "]"; yield return (l[i] as Dictionary<string, object> ?? throw ServiceLocal.Refus(p, "un objet", l[i]), p); }
        }
    }
}
