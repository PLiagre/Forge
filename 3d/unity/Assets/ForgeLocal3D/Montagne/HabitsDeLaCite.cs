using System.Collections.Generic;
using Unity.Mathematics;
using UnityEngine;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // L'habit dit le quartier, la bourse et le métier : la laine brute et les teintes passées chez les petites gens et les paysans, le noir,
    // le gris et l'écru autour des Prêcheurs, les couleurs franches chez le marchand, l'écarlate et l'azur au pied du château ; la bure d'un
    // frère, le rouge du guet. La boue aussi : elle monte plus haut là où la rue n'est pas pavée.
    public sealed partial class PeupleDeLaCite
    {
        static Color C(int rvb) => new Color(((rvb >> 16) & 255) / 255f, ((rvb >> 8) & 255) / 255f, (rvb & 255) / 255f);
        // La laine telle qu'elle vient ; la garance, la guède, la gaude et leurs mélanges, passés par le soleil ; les mêmes, francs et chers ; le deuil et la règle.
        static readonly Color[] BURES = { C(0x6d6250), C(0x7d5f40), C(0x5d5a3a), C(0x857a68), C(0x5c5448), C(0x9a8763), C(0x6b5a4a), C(0x8c7a5e), C(0x74695a) },
            TEINTES = { C(0x6f4238), C(0x464d59), C(0x5d6353), C(0x84744f), C(0x64464c), C(0x875f50), C(0x5c6a76), C(0x6d7556), C(0x97845c), C(0x7b5b60), C(0x505f5e) },
            RICHES = { C(0x642a2b), C(0x36425a), C(0x385445), C(0x876f3e), C(0x46364a), C(0x7d3630), C(0x375470), C(0x946c40) }, SOBRES = { C(0x2b2826), C(0x3a3531), C(0x6a665f), C(0x8e887c), C(0xbdb4a0), C(0x4c4036) };
        static readonly Color[] LINGES = { C(0xd8d0be), C(0xc9bfa8), C(0xe0d8c6), C(0xbfb6a0) }, CHAUSSES = { C(0x3d3a36), C(0x4a3a2c), C(0x5a5048), C(0x4a4038) }, CHEVEUX = { C(0x3a2a1c), C(0x2c2018), C(0x5b4028), C(0x7a5a34), C(0x4a3626) }, BLANCS = { C(0x9a948a), C(0xb9b4aa), C(0x7d776e) };
        static Color Un(Color[] choix, ref Random r) => choix[r.NextInt(choix.Length)];

        // Ce que porte un quartier : la part des étoffes franches et chères, celle des teintes passées, celle du noir et du gris ; le reste est de
        // laine brute. `boue` : ce qu'une rue y laisse au bas d'une robe.
        struct Mise { public float riche, teinte, sobre, boue; public Mise(float riche, float teinte, float sobre, float boue) { this.riche = riche; this.teinte = teinte; this.sobre = sobre; this.boue = boue; } }
        static readonly Dictionary<string, Mise> MISES = new Dictionary<string, Mise>
        {
            { "nobles", new Mise(0.72f, 0.2f, 0.05f, 0.12f) }, { "marchands", new Mise(0.42f, 0.38f, 0.1f, 0.25f) }, { "clercs", new Mise(0.05f, 0.15f, 0.68f, 0.28f) }, { "artisans", new Mise(0.08f, 0.55f, 0.05f, 0.45f) },
            { "tanneurs", new Mise(0.03f, 0.3f, 0.12f, 0.75f) }, { "petites gens", new Mise(0.01f, 0.32f, 0.05f, 0.7f) }, { "paysans", new Mise(0.02f, 0.3f, 0.02f, 0.75f) },
        };
        static Color Etoffe(in Mise m, ref Random r) { float t = r.NextFloat(); return Un(t < m.riche ? RICHES : t < m.riche + m.teinte ? TEINTES : t < m.riche + m.teinte + m.sobre ? SOBRES : BURES, ref r); }

        void Vetir(Personne p, Foyer f, ref Random r)
        {
            if (!MISES.TryGetValue(lieux.Classe(f.lot) ?? "", out var m)) m = MISES["artisans"]; bool elle = p.corps == FEMME || p.corps == DAME;
            if (f.metier == MARCHANDS) m.riche = math.max(m.riche, 0.4f); if (f.niveau == 3) m.riche = math.max(m.riche, 0.25f); if (p.corps == NOBLE || p.corps == DAME) m.riche = 1; // la boutique et la maison de pierre habillent mieux que la rue où elles sont
            p.robe = Etoffe(m, ref r); p.cheveux = Un(p.membre == 4 ? BLANCS : CHEVEUX, ref r);
            // Une femme : son voile, de lin ou de couleur, et son tablier. Un homme : son chaperon et ses chausses ; à l'ouvrage, une coiffe de lin.
            p.chaperon = elle ? r.NextFloat() < 0.62f ? Un(LINGES, ref r) : Etoffe(m, ref r) : p.corps == OUVRIER ? r.NextFloat() < 0.6f ? Un(LINGES, ref r) : Etoffe(m, ref r) : Etoffe(m, ref r);
            p.chausses = elle ? r.NextFloat() < 0.5f ? Un(LINGES, ref r) : Etoffe(m, ref r) : r.NextFloat() < m.riche ? Etoffe(m, ref r) : Un(CHAUSSES, ref r);
            p.boue = math.saturate(m.boue + (f.metier == PAYSANS && !f.noble ? 0.12f : 0) + r.NextFloat(-0.2f, 0.25f)); if (p.corps == DAME) p.chaperon = Un(LINGES, ref r); if (p.corps == MOINE) p.robe = p.chaperon = Un(FROCS, ref r);
        }
        static readonly Color[] FROCS = { C(0x5c5448), C(0x665e53), C(0x544b40) }; // la bure d'un ordre qui ne teint pas sa laine

        // Le guet : un gambison au rouge de Savoie, plus ou moins passé, et des chausses de tous les jours.
        static void Armer(Personne p, ref Random r) { var rouge = C(0x74302c); p.robe = p.chaperon = Color.Lerp(rouge, C(0x7f5a4c), r.NextFloat(0, 0.55f)); p.chausses = Un(CHAUSSES, ref r); p.boue = r.NextFloat(0.2f, 0.5f); }

        // Qui campe devant une ville est vêtu pour la route : de laine brute et de teintes passées. Un homme sur trois porte la couleur de son seigneur sur le dos, d'autres sur la tête.
        internal static FouleDeMontagne.Passant VetirAuCamp(int corps, Color couleur, uint graine)
        {
            var r = new Random(graine | 1); var m = MISES["paysans"]; bool elle = corps == FEMME, siens = !elle && r.NextFloat() < 0.38f, coiffe = !elle && !siens && r.NextFloat() < 0.3f; Color.RGBToHSV(couleur, out float t, out float s, out float v); Color drap = Color.HSVToRGB(t, math.saturate(s * r.NextFloat(0.72f, 0.95f)), math.min(v, 0.72f) * r.NextFloat(0.8f, 1.05f));
            Color robe = siens ? drap : Etoffe(m, ref r), chaperon = coiffe ? drap : elle || r.NextFloat() < 0.35f ? Un(LINGES, ref r) : Etoffe(m, ref r), chausses = elle ? Etoffe(m, ref r) : Un(CHAUSSES, ref r);
            return new FouleDeMontagne.Passant { chaperon = FouleDeMontagne.Teinte(chaperon, r.NextFloat(0.3f, 0.85f)), robe = FouleDeMontagne.Teinte(robe, r.NextFloat(0, 0.35f)), chausses = FouleDeMontagne.Teinte(chausses, r.NextFloat()), cheveux = FouleDeMontagne.Teinte(Un(CHEVEUX, ref r), 1, FouleDeMontagne.CHEVEUX_DU_CORPS) };
        }

        // Qui veille aux murs a un corps de soldat : la première teinte y va à la casaque, la deuxième au drap de dessous, et le fer garde la sienne. Un sur deux porte la livrée de son seigneur.
        internal static FouleDeMontagne.Passant VetirAuxMurs(Color couleur, uint graine)
        {
            var r = new Random(graine * 3 | 1); var m = MISES["paysans"]; Color.RGBToHSV(couleur, out float t, out float s, out float v); Color Livree(ref Random q) => Color.HSVToRGB(t, math.saturate(s * q.NextFloat(0.74f, 0.96f)), math.min(v, 0.74f) * q.NextFloat(0.82f, 1.06f)); bool siens = r.NextFloat() < 0.55f;
            return new FouleDeMontagne.Passant { chaperon = FouleDeMontagne.Teinte(siens ? Livree(ref r) : Etoffe(m, ref r), r.NextFloat(0.2f, 0.7f)), robe = FouleDeMontagne.Teinte(siens || r.NextFloat() < 0.4f ? Etoffe(m, ref r) : Livree(ref r)), chausses = FouleDeMontagne.Teinte(Un(CHAUSSES, ref r), r.NextFloat()), cheveux = Vector4.one };
        }

        // Un farceur ne porte rien que de voyant, et aucun n'est vêtu comme l'autre.
        static readonly (int robe, int chaperon, int chausses)[] COSTUMES = { (0xa88c3c, 0x7d3630, 0x385445), (0x86322c, 0xb8984a, 0x375470), (0x375470, 0xd8d0be, 0x86322c) };
        static void Costumer(Personne p, int rang) { var (robe, chaperon, chausses) = COSTUMES[rang % COSTUMES.Length]; p.corps = HOMME; p.robe = C(robe); p.chaperon = C(chaperon); p.chausses = C(chausses); p.boue = 0.1f; }
    }
}
