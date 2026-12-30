using System;
using System.Collections.Generic;
using Forge.Montagne;
using Unity.Mathematics;

namespace Forge.Bataille
{
    // Ce qu'un homme sait faire, dans l'ordre où la table des gestes le range. Les premiers bouclent ; de `Frappe` à la fin, on les joue une fois.
    public enum Mouvement : byte { Garde, Pret, Marche, Trot, Course, Charge, Fuite, Joie, Grimpe, Pousse, Vise, Frappe, Frappe2, Pare, Tire, Recharge, Mort1, Mort2 }

    // Un geste d'un corps tel que le calcul des hommes le lit. `instant` : le moment, de 0 à 1, où le coup porte, où le trait part.
    public struct GesteCuit { public int debut, images; public float cadence, vitesse, duree, instant; public float3 main; public bool boucle; }

    // Les corps qui font une armée, et la table de leurs gestes.
    public static class Soldats
    {
        public const string MILICIEN = "milicien", SERGENT = "sergent", HOMME_D_ARMES = "homme_d_armes", VOUGIER = "vougier", ARBALETRIER = "arbaletrier", ARCHER = "archer", CAVALIER = "cavalier", CAVALIER_LEGER = "cavalier_leger";
        public static readonly string[] CORPS = { MILICIEN, SERGENT, HOMME_D_ARMES, VOUGIER, ARBALETRIER, ARCHER, CAVALIER, CAVALIER_LEGER };
        public const int PREMIER_A_CHEVAL = 6, NIVEAUX = 4;     // les corps à cheval ferment la liste ; chacun a quatre niveaux de détail
        public static readonly int GESTES = Enum.GetValues(typeof(Mouvement)).Length;
        static readonly string[] NOMS = { "garde", "pret", "marche", "trot", "course", "charge", "fuite", "joie", "grimpe", "pousse", "vise", "frappe", "frappe2", "pare", "tire", "recharge", "mort1", "mort2" };
        public static bool Boucle(Mouvement g) => g < Mouvement.Frappe;

        // Ce qu'un corps fait quand un geste n'est pas de son métier : un piéton ne trotte pas, un vougier ne tire pas, un cavalier ne grimpe pas.
        static Mouvement ADefautDe(Mouvement g) => g switch { Mouvement.Trot => Mouvement.Course, Mouvement.Grimpe => Mouvement.Marche, Mouvement.Pousse => Mouvement.Marche, Mouvement.Vise => Mouvement.Pret, Mouvement.Tire => Mouvement.Frappe, Mouvement.Recharge => Mouvement.Pret, Mouvement.Frappe2 => Mouvement.Frappe, _ => Mouvement.Garde };

        // La table : `GESTES` lignes par corps, dans l'ordre de `corps`. Un corps sans ses gestes de base se refuse en les nommant.
        public static GesteCuit[] Table(IReadOnlyList<CorpsDeMontagne> corps)
        {
            var table = new GesteCuit[corps.Count * GESTES];
            for (int c = 0; c < corps.Count; c++)
                for (int g = 0; g < GESTES; g++)
                {
                    int k = Array.FindIndex(corps[c].liste, x => x.nom == NOMS[g]); if (k < 0) k = Array.FindIndex(corps[c].liste, x => x.nom == NOMS[(int)ADefautDe((Mouvement)g)]);
                    if (k < 0) throw new InvalidOperationException("« " + corps[c].id + " » ne sait pas ce geste : " + NOMS[g]); var lu = corps[c].liste[k];
                    table[c * GESTES + g] = new GesteCuit { debut = lu.debut, images = lu.images, cadence = lu.cadence, vitesse = math.max(lu.vitesse, 0.01f), duree = Boucle((Mouvement)g) ? lu.images / lu.cadence : (lu.images - 1) / lu.cadence, instant = lu.instant, main = lu.main, boucle = Boucle((Mouvement)g) };
                }
            return table;
        }
    }
}
