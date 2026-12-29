using System;
using System.Collections.Generic;
using System.Linq;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Ce qu'on fait auprès d'une chose d'un jardin ou d'une cour : le geste, l'outil, ce qu'on en dit, et qui s'en charge — 0 l'homme,
    // 1 la femme, 2 le grand fils ou la grande fille, 4 l'ancien. `metier` : celui des seuls foyers qui y travaillent, nul si c'est tout le
    // monde. `dehors` : on ne le fait pas par grand froid. `loin` : on y vient de plus loin que son voisinage.
    public sealed class Tache
    {
        public readonly string geste, charge, dit, metier; public readonly int membre; public readonly bool dehors, loin;
        public Tache(int membre, string geste, string charge, string dit, string metier = null, bool dehors = false, bool loin = false) { this.membre = membre; this.geste = geste; this.charge = charge; this.dit = dit; this.metier = metier; this.dehors = dehors; this.loin = loin || metier != null; }
    }

    // Où l'on se tient quand on n'est ni à l'atelier, ni aux champs : derrière un drap plein de légumes, au lavoir, sur les tréteaux et
    // devant eux, dans son jardin et dans sa cour.
    public sealed partial class LieuxDeLaCite
    {
        public readonly List<Halte> Etalages = new List<Halte>(), Lavoirs = new List<Halte>();                              // qui vend à même le sol ; qui lave au bassin
        public readonly List<Halte> Planches = new List<Halte>(), Public = new List<Halte>(), Besognes = new List<Halte>(); // sur les tréteaux ; devant eux ; à ce qu'une cour ou un jardin demande
        readonly Dictionary<Halte, Tache> taches = new Dictionary<Halte, Tache>();
        public Tache Tache(Halte h) => taches.TryGetValue(h, out var t) ? t : null;

        // Ce que le site dit de ceux qui vivent dans cette maison : nobles, marchands, clercs, artisans, tanneurs, petites gens, paysans.
        public string Classe(int lot) => lot >= 0 && lot < site.Lots.Count ? site.Lots[lot].Classe : null;

        // ---------- Le marché ----------

        // Un marchand derrière ce qu'il vend, deux chalands devant. `derriere`, `devant` : à combien de son milieu ils se tiennent.
        void Vendre(List<Halte> ou, string sorte, Detail d, Repere r, float derriere, float devant, float ecart)
        {
            float2 place = r.Ou(0, derriere); ou.Add(new Halte { sorte = sorte, nom = d.piece, abord = place, ou = Au(place), cap = Cap(-r.z), lot = etals });
            foreach (float x in new[] { -ecart, ecart }) { var h = Tenir(sorte == "change" ? "changeur" : "chaland", d.piece, r.Ou(x, devant), r.Ou(x * 0.4f, 0)); if (h != null) { h.lot = etals; Chalands.Add(h); } }
            etals++;
        }

        // Trois farceurs sur le plancher, où l'on monte par l'escabeau ; devant eux, trois rangs de curieux, les petits au premier.
        const float PLANCHER = 1.07f;
        static readonly (float x, float z, float tourne)[] FARCEURS = { (-0.95f, -0.3f, -0.7f), (0.72f, -0.38f, 0.7f), (-0.12f, 0.3f, 0) };
        void LesTreteaux(Detail d, Repere r)
        {
            float3 Sur(float x, float z, float h) { float2 p = r.Ou(x, z); return new float3(p.x, d.ou.y + h, p.y); } int troupe = Public.Count + Planches.Count;
            foreach (var (x, z, tourne) in FARCEURS)
                Planches.Add(new Halte { sorte = "planches", nom = d.piece, abord = r.Ou(2.45f, -0.74f), ou = Sur(x, z, PLANCHER), cap = Cap(-r.z) + tourne, lot = troupe, entree = new[] { Sur(2.0f, -0.74f, 0.24f), Sur(1.62f, -0.74f, 0.78f), Sur(1.25f, -0.62f, PLANCHER), Sur(x, z, PLANCHER) } });
            for (int rang = 0; rang < 3; rang++)
            {
                int n = 4 + rang; float loin = 2.9f + 0.95f * rang;
                for (int k = 0; k < n; k++)
                {
                    float2 jeu = (new Unity.Mathematics.Random(Graine(rang * 8 + k, 75))).NextFloat2(-0.16f, 0.16f); float a = (k - (n - 1) / 2f) * 0.95f / loin; math.sincos(a, out float s, out float c); var h = Tenir("public", d.piece, r.Ou(s * loin * 1.05f + jeu.x, -0.3f - c * loin + jeu.y), r.Ou(0, -0.2f));
                    if (h != null) { h.lot = rang; Public.Add(h); }
                }
            }
        }

        // Deux de chaque côté du bassin, entre les poteaux de son toit, penchées sur l'eau. On passe sous l'égout, pas entre les poteaux.
        static readonly float2 SOUS_LE_LAVOIR = new float2(1.87f, 1.17f);
        void LeLavoir(Detail d, Repere r)
        {
            foreach (float cote in new[] { -1f, 1f }) foreach (float x in new[] { -0.9f, 0.9f })
                { float2 p = r.Ou(x, cote * 1.14f); var ou = new float3(p.x, d.ou.y, p.y); Lavoirs.Add(new Halte { sorte = "lavoir", nom = d.piece, abord = r.Ou(x, cote * 1.95f), ou = ou, cap = Cap(-cote * r.z), entree = new[] { ou } }); }
        }

        // ---------- Le camp des marchands ----------

        // Ils ont du sel, des aiguilles et des nouvelles : on vient à leur feu des maisons d'alentour, là où ni tente ni bête n'est dans le passage.
        static readonly Tache[] AU_CAMP = { new Tache(0, "parler", null, "Marchande au camp des marchands", loin: true), new Tache(2, "debout", null, "Écoute les nouvelles du chemin", loin: true), new Tache(4, "parler", null, "Demande des nouvelles du chemin", loin: true) };
        static bool EstUnCamp(Detail d) => d.raison == "camp" && d.piece == "feu_de_camp";
        static Emprise LAire(Detail feu) => Emprise.De(feu.ou.xz, feu.cap, -2.6f, 2.6f); // le feu regarde la route : c'est de ce côté qu'on cherche d'abord un passage
        void LeCamp(Detail feu)
        {
            var pris = new List<float2>();
            for (int k = 0; k < 12 && pris.Count < AU_CAMP.Length; k++)
            {
                math.sincos(math.radians(feu.cap + 150 * k), out float s, out float c); float2 ou = feu.ou.xz + new float2(s, c) * 1.3f; if (pris.Any(q => math.distance(q, ou) < 1)) continue; var h = Tenir("besogne", "camp", ou, feu.ou.xz); if (h == null) continue;
                taches[h] = AU_CAMP[pris.Count]; Besognes.Add(h); pris.Add(ou);
            }
        }

        // ---------- Les jardins et les cours ----------

        static readonly Tache BECHE = new Tache(0, "piocher", "houe", "Bêche son jardin", null, true), SARCLE = new Tache(1, "gratter", null, "Sarcle ses légumes", null, true), RACLE = new Tache(0, "gratter", "racloir", "Racle une peau", "tanneurs"),
            VOLAILLE = new Tache(1, "debout", "panier", "Donne du grain à ses poules"), ETEND = new Tache(1, "vendre", null, "Étend son linge"), BOIS = new Tache(0, "marteler", "hache", "Fend du bois"), CHAUFFE = new Tache(4, "debout", null, "Se chauffe au feu");
        // Par pièce, sans son numéro. Le métier d'une cour est celui des ateliers du monde : un étendoir sans tisserand reste vide.
        static readonly Dictionary<string, Tache> TACHES = new Dictionary<string, Tache>(StringComparer.Ordinal)
        {
            { "planche_chou", BECHE }, { "planche_nue", BECHE }, { "planche_poireau", SARCLE }, { "planche_feve", SARCLE }, { "planche_herbes", SARCLE }, { "planche_fleurs", new Tache(2, "gratter", null, "Soigne ses fleurs", null, true) },
            { "carre_de_simples", new Tache(4, "gratter", null, "Cueille des simples", null, true) }, { "vigne", new Tache(0, "gratter", null, "Taille sa vigne", null, true) }, { "rosiers", new Tache(4, "gratter", null, "Taille ses rosiers", null, true) },
            { "billot", BOIS }, { "pile_de_troncs", new Tache(0, "scier", "scie", "Scie une bille de bois") }, { "enclume", new Tache(0, "marteler", "forge", "Bat le fer", "forgerons") }, { "meule_a_aiguiser", new Tache(2, "gratter", "racloir", "Affûte une lame") },
            { "poulailler", VOLAILLE }, { "poule", VOLAILLE }, { "auge", new Tache(2, "debout", "panier", "Donne à manger à ses bêtes") }, { "mangeoire", new Tache(2, "debout", "panier", "Donne à manger à ses bêtes") }, { "fumier", new Tache(0, "piocher", "houe", "Retourne son fumier") }, { "foin", new Tache(0, "maconner", null, "Ramasse son foin") },
            { "linge", ETEND }, { "cuvier", new Tache(1, "gratter", null, "Lave son linge") }, { "rame_a_drap", new Tache(1, "vendre", null, "Tend un drap sur les rames", "tisserands") }, { "cuve_de_teinture", new Tache(0, "enfourner", "pelle", "Remue la teinture", "tisserands") },
            { "cuve_de_tan", new Tache(0, "enfourner", "pelle", "Remue les peaux dans la cuve", "tanneurs") }, { "chevalet_a_peaux", RACLE }, { "peau_tendue", RACLE }, { "feu_de_camp", CHAUFFE },
            { "tombe", new Tache(4, "prier", null, "Prie sur une tombe") }, { "ballots", new Tache(2, "maconner", null, "Range ses ballots") }, { "barque_retournee", new Tache(0, "marteler", "hache", "Radoube sa barque") }, { "filets", new Tache(4, "vendre", null, "Ravaude ses filets") },
            { "banc", null }, { "banc_de_pierre", null }, // on n'y fait que s'asseoir
        };
        static string Espece(string piece) { int n = piece.Length; return n > 2 && piece[n - 2] == '_' && char.IsDigit(piece[n - 1]) ? piece.Substring(0, n - 2) : piece; }
        // Le genre d'une cour qu'on ouvre d'abord : là où l'on travaille, là où l'on se retrouve. Les jardins se ressemblent, il y en a cent.
        static float Attrait(string sorte)
        {
            switch (sorte)
            {
                case "lavoir": case "débarcadère": case "cimetière": case "tannage": case "étendage": case "cabanes": case "jardin noble": case "chantier de bois": case "charron": case "entrepôt": case "simples": return 9;
                case "terrain vague": return 3;
                case "lessive": case "linges": case "rames": case "peaux": case "bûcher": return 1.6f; case "basse-cour": case "ombrage": case "closerie": return 1.2f; case "potager": case "vigne": case "aire à foin": return 0.8f; default: return 0.45f;
            }
        }

        // Les cours et les jardins où l'on verra quelqu'un. On y marche partout, entre ce qui s'y dresse, en entrant par la porte.
        const int COURS = 165; const float PAR_PLACE = 48; // au plus ; les mètres carrés que demande chacun de ceux qui y travaillent
        static List<Scene> Choisir(IEnumerable<Scene> scenes)
        {
            if (scenes == null) return new List<Scene>(); float Part(Scene s) => (math.hash(new uint2(s.graine, 76)) & 0xffff) / 65536f;
            return scenes.Where(s => s.sorte == "terrain vague" || s.choses.Any(c => TACHES.ContainsKey(Espece(c.piece)))).OrderByDescending(s => Attrait(s.sorte) * (0.25f + Part(s))).ThenBy(s => s.graine).Take(COURS).ToList();
        }
        // Le sol d'une scène et le pas qui mène à sa porte ; au bord de l'eau, celui qui la sépare de la berge.
        static Emprise Ouverte(Scene s) => new Emprise { origine = s.coin, sens = s.sens, bornes = new float4(0, s.mur.HasValue || s.descente.HasValue ? 0 : -1.3f, s.largeur, s.fond + (s.mur.HasValue ? 1.3f : s.descente.HasValue ? 0.8f : 0)) };

        // Où les petits courent quand la place et la rue sont trop pleines : entre les cabanes, dans un terrain vague, autour du linge.
        static readonly HashSet<string> OU_L_ON_JOUE = new HashSet<string>(StringComparer.Ordinal) { "cabanes", "terrain vague", "basse-cour", "étendage", "linges", "lessive", "aire à foin", "chantier de bois", "cimetière" }; const int RONDES = 26;
        void Gambader(Scene s)
        {
            if (!OU_L_ON_JOUE.Contains(s.sorte)) return; var r = new Unity.Mathematics.Random(math.max(1u, math.hash(new uint2(s.graine, 78)))); int avant = jeux.Count;
            for (int k = 0; k < 14 && jeux.Count == avant && jeux.Count < RONDES; k++) Jouer(s.Ici(r.NextFloat(1.6f, math.max(1.7f, s.largeur - 1.6f)), r.NextFloat(1.6f, math.max(1.7f, s.fond - 1.6f))), r.NextUInt(1, uint.MaxValue));
        }

        // À chacun sa chose : devant elle, derrière ou à côté, là où il y a de quoi se tenir.
        void LaCour(Scene s, KitCharge kit)
        {
            int n = s.descente.HasValue ? 3 : math.clamp((int)(s.largeur * s.fond / PAR_PLACE), 1, 4); var pris = new List<float2>(); var faits = new Dictionary<string, int>();
            foreach (var c in s.choses.Where(c => TACHES.TryGetValue(Espece(c.piece), out var t) && t != null).OrderBy(c => math.hash(new float3(c.ou, 77))))
            {
                if (n <= 0) return; string espece = Espece(c.piece); var tache = TACHES[espece]; faits.TryGetValue(tache.dit, out int deja); if (deja >= 2) continue; var p = kit.Piece(kit.Rang(c.piece)); var r = new Repere(new float3(c.ou.x, 0, c.ou.y), c.cap); float2 bas = new float2(p.bas.x, p.bas.z), haut = new float2(p.haut.x, p.haut.z), m = (bas + haut) / 2;
                foreach (var (a, b) in new[] { (m.x, bas.y - 0.42f), (m.x, haut.y + 0.42f), (bas.x - 0.42f, m.y), (haut.x + 0.42f, m.y) })
                {
                    float2 ou = r.Ou(a, b); if (!Voies.Libre(ou) || pris.Any(q => math.distance(q, ou) < 1.2f)) continue; float2 vers = r.Ou(math.clamp(a, bas.x, haut.x), math.clamp(b, bas.y, haut.y));
                    var h = new Halte { sorte = "besogne", nom = s.sorte, abord = ou, ou = Au(ou), cap = Cap(vers - ou) }; Besognes.Add(h); taches[h] = tache; pris.Add(ou); faits[tache.dit] = deja + 1; n--; break;
                }
            }
        }
    }
}
